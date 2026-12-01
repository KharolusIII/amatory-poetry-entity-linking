"""Independent candidate retrieval with a query trace and immutable snapshots."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from itertools import islice
import json
from math import ceil, fsum, isfinite
from pathlib import Path
import re
import ssl
from time import perf_counter, time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..contracts import Candidate
from ..jaiio_v1 import JsonTransport, WikidataCandidateGenerator, latin_stem
from .entity_types import project_type
from .references import QID
from .storage import digest, read_json, utc_now, write_json
from .wikidata_evidence import class_evidence, item_values, redirected_qid

ENDPOINT = "https://www.wikidata.org/w/api.php"
USER_AGENT = "CatuloEL-EJS2027/0.2 (https://github.com/KharolusIII/amatory-poetry-entity-linking)"
PROPERTIES = ("P31", "P279", "P17", "P131", "P361", "P460", "P138", "P1566", "P569", "P570", "P571", "P576", "P580", "P582", "P585")
GENERATED_ORIGINS = {"surface", "lemma", "heuristic_stem", "vowel_length", "uv_initial", "ij_initial", "ae_e"}


def contextual_orthography(origin, value):
    if origin not in {"uv_initial", "ij_initial"}:
        return True
    # Consonantal u/i precede a vowel. Avoid generating forms like Jtalus.
    return len(value) > 1 and unicodedata.normalize("NFD", value[1].casefold())[0] in "aeiouy"


@dataclass(frozen=True)
class Query:
    value: str
    language: str
    origin: str
    evidence: str | None = None


class WikidataPaused(RuntimeError):
    pass


def _retry_after_seconds(value, now):
    if not value:
        return 0
    if value.strip().isdigit():
        return int(value)
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0, ceil(date.timestamp() - now))
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


class VerifiedTransport(JsonTransport):
    def __init__(self, ca_bundle=None, *, pause_path=None):
        self.context = ssl.create_default_context(cafile=ca_bundle)
        self.pause_path = pause_path
        self.network_calls = 0

    def _defer(self, state, url, params, status, headers, error):
        now = time()
        code = error.get("code")
        reason = code or f"HTTP {status}"
        initial_delay = 5 if code == "maxlag" else 30
        lag = error.get("lag", 0)
        lag = ceil(lag) if isinstance(lag, (int, float)) and isfinite(lag) else 0
        streak = state.get("streak", 0)
        delay = max(min(900, initial_delay * 2 ** min(streak, 8)), lag,
                    _retry_after_seconds(headers.get("Retry-After"), now))
        deadline = now + delay
        event = {"received_utc": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                 "endpoint": url, "params": params,
                 "cache_key": sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest(),
                 "http_status": status, "error_code": code, "reported_lag": error.get("lag"),
                 "retry_after": headers.get("Retry-After"), "database_lag": headers.get("X-Database-Lag"),
                 "squid_error": headers.get("X-Squid-Error"),
                 "resume_utc": datetime.fromtimestamp(deadline, timezone.utc).isoformat()}
        if self.pause_path is not None:
            write_json(self.pause_path, {"reason": reason, "resume_after": deadline, "streak": streak + 1,
                                         "events": [*state.get("events", []), event]}, immutable=False)
        raise WikidataPaused(f"Wikidata {reason}. Retry in at least {delay} seconds; "
                             f"resume at {event['resume_utc']}. Cached requests are preserved.")

    def get(self, url, params, user_agent, timeout):
        state = read_json(self.pause_path) if self.pause_path is not None and self.pause_path.is_file() else {}
        remaining = ceil(state.get("resume_after", 0) - time())
        if remaining > 0:
            raise WikidataPaused(f"Wikidata {state['reason']}. Retry in at least {remaining} seconds; "
                                 "cached requests are preserved.")
        request = Request(f"{url}?{urlencode(params)}",
                          headers={"User-Agent": user_agent, "Accept": "application/json"})
        self.network_calls += 1
        try:
            with urlopen(request, timeout=timeout, context=self.context) as response:
                status, headers, data = response.status, response.headers, json.load(response)
        except HTTPError as exc:
            if exc.code not in (429, 502, 503, 504):
                raise
            with exc:
                self._defer(state, url, params, exc.code, exc.headers, {})
        if not isinstance(data, dict):
            raise ValueError("Wikidata response must be a JSON object")
        error = data.get("error", {})
        if error.get("code") in {"maxlag", "cirrussearch-too-busy-error"}:
            self._defer(state, url, params, status, headers, error)
        expected = {"wbsearchentities": ("search", list), "wbgetentities": ("entities", dict)}.get(params.get("action"))
        if not error and expected and not isinstance(data.get(expected[0]), expected[1]):
            raise ValueError(f"Wikidata response has no valid {expected[0]} field")
        if not error and state.get("streak"):
            write_json(self.pause_path, {**state, "resume_after": 0, "streak": 0}, immutable=False)
        return data


def query_plan(mention, config, lexicon):
    surface, lemma = mention.surface.strip().casefold(), (mention.lemma or mention.surface).strip().casefold()
    forms = [(surface, "surface", None), (lemma, "lemma", None)]
    if config["morphology"] and " " not in lemma:
        forms.append((latin_stem(lemma), "heuristic_stem", None))
    for word in dict.fromkeys((surface, lemma)):
        normal = "".join(c for c in unicodedata.normalize("NFD", word) if c not in "\u0304\u0306")
        forms.append((unicodedata.normalize("NFC", normal), "vowel_length", None))
        if len(word) >= 5 and word.isalpha():
            for rule in config["orthography"]:
                a, b = {"uv_initial": ("u", "v"), "ij_initial": ("i", "j"), "ae_e": ("ae", "e")}[rule]
                if rule == "ae_e" and a in word:
                    forms.append((word.replace(a, b, 1), rule, None))
                elif rule != "ae_e" and word.startswith((a, b)):
                    forms.append(((b if word.startswith(a) else a) + word[1:], rule, None))
    additions = [entry for word in dict.fromkeys((surface, lemma))
                 for entry in (lexicon.get(word, []) if config.get("include_lexicon", True) else ())
                 if not entry.get("types") or project_type(mention.entity_type, "literal") in entry["types"]]
    if any(not entry["evidence"].strip() or not entry["kind"].strip() for entry in additions):
        raise ValueError("Curated query expansions require evidence and a category")
    # Curated names are queried before heuristic expansions.
    planned = [Query(value, lang, origin, evidence)
               for value, origin, evidence in forms[:2] for lang in config["languages"]]
    planned.extend(Query(entry["form"], lang, entry["kind"], entry["evidence"])
                   for entry in additions for lang in config["languages"]
                   if lang in entry.get("languages", config["languages"]))
    planned.extend(Query(value, lang, origin, evidence)
                   for value, origin, evidence in forms[2:] if len(value) >= 4 for lang in config["languages"])
    unique = {}
    allowed = config.get("query_origins")
    for entry in planned:
        key = entry.value.strip().casefold(), entry.language
        if (key[0] and (allowed is None or entry.origin in allowed)
                and (not config.get("orthography_contextual") or contextual_orthography(entry.origin, key[0]))):
            unique.setdefault(key, entry)
    return tuple(unique.values())[:config.get("max_queries")]


def _params(query, limit):
    return {"action": "wbsearchentities", "search": query.value, "language": query.language,
            "uselang": query.language, "type": "item", "limit": limit, "format": "json",
            "maxlag": 5}


def order_search_hits(hits, queries, fusion="best_position"):
    """Fuse successful searches; the same spelling in two languages gets one vote."""
    if fusion not in {"best_position", "rrf_forms"}:
        raise ValueError("Unsupported Wikidata query fusion")
    best = {qid: min((h["position"], h["query_index"]) for h in group)
            for qid, group in hits.items()}
    if fusion == "best_position":
        return sorted(hits, key=lambda qid: (best[qid], qid)), {}
    scores = {}
    for qid, group in hits.items():
        by_form = {}
        for h in group:
            form = queries[h["query_index"]]["params"]["search"].strip().casefold()
            value = 1 / (20 + h["position"])
            by_form[form] = max(by_form.get(form, 0), value)
        scores[qid] = fsum(by_form.values())
    return sorted(hits, key=lambda qid: (-scores[qid], best[qid], qid)), scores


def _claims(entity, properties=PROPERTIES):
    values = {}
    for property_id in properties:
        statements = []
        for claim in entity.get("claims", {}).get(property_id, []):
            snak = claim.get("mainsnak", {})
            if claim.get("rank") != "deprecated" and snak.get("snaktype") == "value":
                statements.append(snak["datavalue"]["value"])
        if statements:
            values[property_id] = statements
    return values


def _candidate(qid, entity, languages, provenance, *, properties=PROPERTIES):
    strings = {}
    for key in ("labels", "descriptions"):
        strings[key] = {lang: entity[key][lang]["value"] for lang in languages if lang in entity.get(key, {})}
    strings["aliases"] = {lang: [item["value"] for item in entity["aliases"][lang]]
                          for lang in languages if lang in entity.get("aliases", {})}
    claims = _claims(entity, properties)
    chronology = {}
    for key in ("P569", "P570"):
        years = {int(match[1]) for value in claims.get(key, [])
                 if value.get("precision", 0) >= 9 and value.get("calendarmodel", "").endswith("Q1985727")
                 and (match := re.match(r"([+-]\d+)-", value.get("time", "")))}
        chronology[key] = years.pop() if len(years) == 1 else None
    candidate = Candidate(qid, tuple(strings["labels"].values()) or (qid,),
                          tuple(strings["descriptions"].values()),
                          tuple(dict.fromkeys(alias for group in strings["aliases"].values() for alias in group)),
                          tuple(dict.fromkeys(item["id"] for item in claims.get("P31", []) if QID.fullmatch(item.get("id", "")))),
                          provenance, birth_year=chronology["P569"], death_year=chronology["P570"])
    return candidate, {"revision": entity.get("lastrevid"), "missing_entity": "missing" in entity,
                       **strings, "claims": claims}


class WikidataB:
    snapshot_protocol = 2
    batch_enrichment = True

    def __init__(self, config, lexicon, user_agent, *, cache_dir=None, network=False, transport=None,
                 ca_bundle=None):
        if not 1 <= config["per_query"] <= 50 or not config["languages"]:
            raise ValueError("Invalid search limit or languages")
        for form, entries in lexicon.items():
            if form != form.casefold() or not isinstance(entries, list):
                raise ValueError("Lexicon keys must be lowercase surface forms or lemmas")
        if config.get("fusion", "best_position") not in {"best_position", "rrf_forms"}:
            raise ValueError("Unsupported Wikidata query fusion")
        origins = config.get("query_origins")
        if origins is not None and (not isinstance(origins, list) or not origins
                                    or not set(origins) <= GENERATED_ORIGINS):
            raise ValueError("Use recognized generated query origins")
        budget = config.get("max_queries")
        if budget is not None and (type(budget) is not int or not 1 <= budget <= 30):
            raise ValueError("Invalid query budget per mention")
        evidence = config.get("evidence")
        if evidence is not None:
            if (set(evidence) != {"depth", "max_classes", "blocked_roots", "properties"}
                    or type(evidence["depth"]) is not int or not 0 <= evidence["depth"] <= 2
                    or type(evidence["max_classes"]) is not int or not 1 <= evidence["max_classes"] <= 500
                    or any(not QID.fullmatch(qid) for qid in evidence["blocked_roots"])
                    or any(not re.fullmatch(r"P[1-9][0-9]*", pid) or not kind
                           for pid, kind in evidence["properties"].items())):
                raise ValueError("Invalid Wikidata evidence configuration")
            self.snapshot_protocol = 3
        self.config, self.lexicon = config, lexicon
        if network and transport is None:
            pause_path = Path(cache_dir) / "pause.json" if cache_dir is not None else None
            transport = VerifiedTransport(ca_bundle, pause_path=pause_path)
        self.client = WikidataCandidateGenerator(user_agent, transport=transport, allow_network=network,
                                                  timeout=15, retries=0, cache_dir=cache_dir, request_delay=1.0)

    def _entity_batches(self, qids):
        remaining = iter(qids)
        while batch := tuple(islice(remaining, 50)):
            params = {"action": "wbgetentities", "ids": "|".join(batch),
                      "languages": "|".join(self.config["languages"]),
                      "props": "info|labels|descriptions|aliases|claims", "format": "json", "maxlag": 5}
            result = self.client._request(ENDPOINT, params)
            yield batch, result["entities"], {"endpoint": ENDPOINT, "params": params, "response_sha256": digest(result)}

    def _search(self, params):
        trace = {"response_source": "wikidata_api", "params": params}
        if not self.config.get("trace_search"):
            return self.client._request(ENDPOINT, params), trace
        response, timing = self._traced_request(params)
        return response, {**trace, **timing}

    def _traced_request(self, params):
        key = sha256(json.dumps([ENDPOINT, params], sort_keys=True).encode()).hexdigest()
        on_disk = self.client.cache_dir is not None and (Path(self.client.cache_dir) / f"{key}.json").is_file()
        cache_hit = key in self.client._cache or on_disk
        start = perf_counter()
        response = self.client._request(ENDPOINT, params)
        return response, {"request_cache_hit": cache_hit, "latency_ms": round((perf_counter() - start) * 1000, 3)}

    def _enrich(self, mention, ordered, search_results):
        return self.enrich_searches(({"ordered_qids": ordered},))[0]

    def enrich_searches(self, searches):
        if "evidence" in self.config:
            return self._enrich_experimental(searches)
        enriched, source_by_qid = {}, {}
        union = dict.fromkeys(qid for item in searches for qid in item["ordered_qids"][:50])
        traces = []
        for batch, entities, trace in self._entity_batches(union):
            trace_index = len(traces)
            traces.append(trace)
            for qid in batch:
                candidate, details = _candidate(qid, entities.get(qid, {"missing": True}),
                                                self.config["languages"], "wikidata_b")
                enriched[qid] = {"candidate": asdict(candidate), "entity": details}
                source_by_qid[qid] = trace_index
        result = []
        for item in searches:
            ordered = item["ordered_qids"][:50]
            indexes = dict.fromkeys(source_by_qid[qid] for qid in ordered)
            result.append(({qid: enriched[qid] for qid in ordered}, [traces[i] for i in indexes]))
        return result

    def _experimental_batches(self, ids, props, phase):
        remaining = iter(ids)
        while batch := tuple(islice(remaining, 50)):
            params = {"action": "wbgetentities", "ids": "|".join(batch),
                      "languages": "|".join(self.config["languages"]), "props": props,
                      "redirects": "yes", "format": "json", "maxlag": 5}
            response, timing = self._traced_request(params)
            yield batch, response["entities"], {
                "endpoint": ENDPOINT, "params": params, "phase": phase,
                "response_sha256": digest(response), **timing,
            }

    def _enrich_experimental(self, searches):
        settings = self.config["evidence"]
        roots = settings["blocked_roots"]
        properties = {"P31": "wikibase-item", "P279": "wikibase-item", **settings["properties"]}
        schema_traces = []
        for ids, entities, trace in self._experimental_batches((*properties, *roots), "info|labels|datatype", "schema"):
            schema = {}
            for entity_id in ids:
                entity = entities.get(entity_id, {})
                if (not entity or "missing" in entity or entity.get("id") != entity_id
                        or entity_id in properties and entity.get("datatype") != properties[entity_id]):
                    raise ValueError(f"Unverified Wikidata schema identifier: {entity_id}")
                schema[entity_id] = {key: entity.get(key) for key in ("lastrevid", "datatype", "labels")}
            schema_traces.append({**trace, "verified_schema": schema})
        requests, traces_by_qid, enriched = [], {}, {}
        candidates = dict.fromkeys(qid for item in searches for qid in item["ordered_qids"])
        for ids, entities, trace in self._experimental_batches(
            candidates, "info|labels|descriptions|aliases|claims", "candidates"
        ):
            index = len(requests)
            requests.append(trace)
            for qid in ids:
                entity = entities.get(qid, {"missing": True})
                canonical = redirected_qid(qid, entity)
                candidate, details = _candidate(canonical, entity, self.config["languages"], "wikidata_b",
                                                properties=tuple(dict.fromkeys((*PROPERTIES, *properties))))
                enriched[qid] = {"candidate": asdict(candidate), "entity": details}
                traces_by_qid[qid] = index
        direct = {qid: tuple(item["candidate"]["p31"]) for qid, item in enriched.items()}
        graph, class_traces = {}, []
        frontier = {qid for classes in direct.values() for qid in classes}
        used = 0
        for _ in range(settings["depth"]):
            batch_ids = sorted(frontier - graph.keys(), key=lambda qid: int(qid[1:]))[:settings["max_classes"] - used]
            if not batch_ids:
                break
            used += len(batch_ids)
            frontier = set()
            for ids, entities, trace in self._experimental_batches(batch_ids, "info|claims", "class_hierarchy"):
                class_traces.append(trace)
                for qid in ids:
                    entity = entities.get(qid, {"missing": True})
                    if not entity.get("missing") and "missing" not in entity:
                        redirected_qid(qid, entity)
                        graph[qid] = item_values(_claims(entity, ("P279",)), "P279")
                        frontier.update(graph[qid])
        for qid, item in enriched.items():
            item["entity"]["ontology"] = class_evidence(direct[qid], graph, settings["depth"], roots)
        result = []
        for item in searches:
            qids = item["ordered_qids"]
            indexes = dict.fromkeys(traces_by_qid[qid] for qid in qids)
            traces = [*schema_traces, *(requests[i] for i in indexes), *class_traces]
            result.append(({qid: enriched[qid] for qid in qids}, traces))
        return result

    def finish_search(self, item, enriched, requests):
        if "evidence" not in self.config:
            return {**item, "enriched": enriched, "enrichment": requests}
        hits, canonical, redirects = defaultdict(list), {}, {}
        for qid, raw_hits in item["hits"].items():
            value = enriched[qid]
            target = value["candidate"]["qid"]
            canonical.setdefault(target, value)
            hits[target].extend({**hit, "raw_qid": qid} for hit in raw_hits)
            if qid != target:
                redirects[qid] = target
        ordered, scores = order_search_hits(hits, item["queries"], self.config.get("fusion", "best_position"))
        retain = ordered[:50]
        if self.config.get("retain_best_position_top15"):
            alternate, _ = order_search_hits(hits, item["queries"], "best_position")
            retain = dict.fromkeys([*retain, *alternate[:15]])
        return {**item, "raw_ordered_qids": item["ordered_qids"], "redirects": redirects,
                "hits": dict(hits), "ordered_qids": ordered, "fusion_scores": scores,
                "enriched": {qid: canonical[qid] for qid in retain}, "enrichment": requests}

    def collect_search(self, mention):
        traces, hits, search_results = [], defaultdict(list), {}
        for query in query_plan(mention, self.config, self.lexicon):
            params = _params(query, self.config["per_query"])
            response, source = self._search(params)
            trace_id = len(traces)
            returned = response["search"] if response is not None else ()
            for position, item in enumerate(returned, 1):
                if QID.fullmatch(item.get("id", "")):
                    hit = {"query_index": trace_id, "position": position, "match": item.get("match")}
                    if self.config.get("trace_search"):
                        hit["api_score"] = item.get("score")
                    hits[item["id"]].append(hit)
                    search_results.setdefault(item["id"], item)
            traces.append({"endpoint": ENDPOINT, "params": params, "origin": query.origin, **source,
                           "evidence": query.evidence, "response_sha256": digest(response) if response is not None else None,
                           "returned": [item.get("id") for item in returned]})
        ordered, scores = order_search_hits(hits, traces, self.config.get("fusion", "best_position"))
        item = {"mention_id": mention.id, "query_inputs_sha256": digest(query_inputs(mention)),
                "queries": traces, "hits": dict(hits), "ordered_qids": ordered}
        if scores:
            item["fusion_scores"] = scores
        return item, search_results

    def collect(self, mention):
        item, search_results = self.collect_search(mention)
        if "evidence" in self.config:
            enriched, requests = self.enrich_searches((item,))[0]
        else:
            enriched, requests = self._enrich(mention, item["ordered_qids"][:50], search_results)
        return self.finish_search(item, enriched, requests)


class ArchivedWikidataB(WikidataB):
    """Fuse only the search responses available in the FULL690 request cache."""
    snapshot_protocol = 1
    batch_enrichment = False

    def __init__(self, config, lexicon, archive, prepared_path):
        self.archive = Path(archive)
        if not self.archive.is_dir():
            raise ValueError("The FULL690 Wikidata request cache is unavailable")
        if config["per_query"] != 15:
            raise ValueError("Archive replay requires the historical per-query limit of 15")
        if "evidence" in config:
            raise ValueError("Class hierarchy and redirects require a Wikidata evidence snapshot")
        self.config = {**config, "source": "FULL690_QUERY_CACHE",
                       "enrichment_sha256": sha256(Path(prepared_path).read_bytes()).hexdigest()}
        self.lexicon = lexicon
        prepared = read_json(prepared_path)
        self.by_mention = {r["mention"]["id"]: {c["qid"]: c for c in r["candidates"]} for r in prepared}
        self.by_qid = {}
        for pool in self.by_mention.values():
            for qid, candidate in pool.items():
                self.by_qid.setdefault(qid, candidate)

    def _search(self, params):
        legacy = {key: params[key] for key in ("action", "search", "language", "limit", "format")}
        # Recreate the key from the archived JAIIO generator. Save both parameter sets in the trace.
        key = sha256(json.dumps([ENDPOINT, legacy], sort_keys=True).encode()).hexdigest()
        source = self.archive / f"{key}.json"
        response = read_json(source) if source.is_file() else None
        if response is not None and ("error" in response or "search" not in response):
            raise ValueError(f"Invalid archived Wikidata search response: {key}")
        return response, {"response_source": "archive_hit" if response is not None else "archive_miss",
                          "archived_params": legacy, "archive_key": key}

    def _enrich(self, mention, ordered, search_results):
        enriched = {}
        original = self.by_mention.get(mention.id, {})
        for qid in ordered:
            candidate = original.get(qid) or self.by_qid.get(qid)
            if candidate is not None:
                kind = "same_archived_mention" if qid in original else "other_archived_mention"
            else:
                hit = search_results[qid]
                label = hit.get("label") or qid
                descriptions = (hit["description"],) if hit.get("description") else ()
                candidate = asdict(Candidate(qid, (label,), descriptions, provenance="archived_search_only"))
                kind = "archived_search_only"
            enriched[qid] = {"candidate": candidate, "entity": {"response_source": kind}}
        return enriched, []


def query_inputs(mention):
    return {"id": mention.id, "surface": mention.surface, "lemma": mention.lemma, "type": mention.entity_type}


def _checkpoint_item(path, mention):
    saved = read_json(path)
    item = saved["item"]
    if (saved["sha256"] != digest(item) or item["mention_id"] != mention.id
            or item["query_inputs_sha256"] != digest(query_inputs(mention))):
        raise ValueError(f"Invalid resumed retrieval result: {mention.id}")
    return item


def _save_item(path, item):
    write_json(path, {"item": item, "sha256": digest(item)})


def _collect_items(mentions, retriever, run_dir):
    items, searches = [], []
    for mention in mentions:
        path = run_dir / "mentions" / f"{mention.id}.json"
        item = _checkpoint_item(path, mention) if path.exists() else None
        if item is None and not retriever.batch_enrichment:
            item = retriever.collect(mention)
            _save_item(path, item)
        if item is None:
            search_path = run_dir / "searches" / f"{mention.id}.json"
            if search_path.exists():
                search = _checkpoint_item(search_path, mention)
            else:
                search, _ = retriever.collect_search(mention)
                _save_item(search_path, search)
        else:
            search = item
        searches.append(search)
        items.append(item)
    if any(item is None for item in items):
        # Include completed mentions to keep batch cache keys stable after a restart.
        for index, (enriched, traces) in enumerate(retriever.enrich_searches(searches)):
            if items[index] is None:
                item = retriever.finish_search(searches[index], enriched, traces)
                _save_item(run_dir / "mentions" / f"{item['mention_id']}.json", item)
                items[index] = item
    return items


def retrieve_snapshot(mentions, retriever, run_dir, *, tag="wikidata_b"):
    run_dir = Path(run_dir)
    mentions = tuple(mentions)
    if not re.fullmatch(r"[\w.-]+", tag) or tag in {".", ".."}:
        raise ValueError("Invalid snapshot tag")
    if len({m.id for m in mentions}) != len(mentions) or not mentions:
        raise ValueError("Snapshot requires unique, nonempty mention IDs")
    for mention in mentions:
        if not re.fullmatch(r"[\w.-]+", mention.id) or mention.id in {".", ".."}:
            raise ValueError("Invalid mention ID for snapshot storage")
    specification = {"version": retriever.snapshot_protocol, "retriever": tag, "config": retriever.config,
                     "lexicon_sha256": digest(retriever.lexicon),
                     "input_sha256": digest([query_inputs(m) for m in mentions]),
                     "mention_count": len(mentions)}
    manifest_path = run_dir / "manifest.json"
    if manifest_path.exists():
        manifest = read_json(manifest_path)
        if manifest["specification"] != specification:
            raise ValueError("Retrieval input changed; use a new snapshot directory")
    else:
        manifest = {"created_utc": utc_now(), "specification": specification}
        write_json(manifest_path, manifest)
    final_path = run_dir / "snapshot.json"
    if final_path.exists():
        items, saved = read_snapshot(final_path)
        if saved["specification"] != specification:
            raise ValueError("Snapshot specification differs from its manifest")
        return final_path
    items = _collect_items(mentions, retriever, run_dir)
    data = {**manifest, "completed_utc": utc_now(), "items": items}
    if retriever.batch_enrichment:
        data["enrichment_mode"] = "cohort_qid_union"
    write_json(final_path, {"sha256": digest(data), **data})
    return final_path


def read_snapshot(path, limit=50, mentions=None):
    if limit not in (15, 30, 50):
        raise ValueError("Choose a registered retrieval snapshot size: 15, 30 or 50")
    data = read_json(path)
    checksum = data.pop("sha256")
    if digest(data) != checksum:
        raise ValueError("Candidate snapshot was modified")
    items = data.pop("items")
    if mentions is not None:
        inputs = {item["mention_id"]: item["query_inputs_sha256"] for item in items}
        if any(inputs.get(m.id) != digest(query_inputs(m)) for m in mentions):
            raise ValueError("The retrieval snapshot was prepared from other mention inputs")
    result = {item["mention_id"]: tuple(Candidate(**item["enriched"][qid]["candidate"])
                                       for qid in item["ordered_qids"][:limit]) for item in items}
    if len(result) != len(items) or len(items) != data["specification"]["mention_count"]:
        raise ValueError("Duplicate or missing snapshot mentions")
    return result, {"sha256": checksum, **data}
