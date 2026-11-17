"""Independent candidate retrieval with a query trace and immutable snapshots."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from itertools import islice
import json
from pathlib import Path
import re
import ssl
from time import sleep
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..contracts import Candidate
from ..jaiio_v1 import JsonTransport, WikidataCandidateGenerator, latin_stem
from .references import QID
from .storage import digest, read_json, utc_now, write_json

ENDPOINT = "https://www.wikidata.org/w/api.php"
PROPERTIES = ("P31", "P17", "P131", "P361", "P460", "P138", "P1566", "P569", "P570", "P571", "P576", "P580", "P582", "P585")


@dataclass(frozen=True)
class Query:
    value: str
    language: str
    origin: str
    evidence: str | None = None


class VerifiedTransport(JsonTransport):
    def __init__(self, ca_bundle=None):
        self.context = ssl.create_default_context(cafile=ca_bundle)

    def get(self, url, params, user_agent, timeout):
        request = Request(f"{url}?{urlencode(params)}",
                          headers={"User-Agent": user_agent, "Accept": "application/json",
                                   "Cache-Control": "no-cache"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=timeout, context=self.context) as response:
                    retry_after = response.headers.get("Retry-After")
                    data = json.load(response)
            except HTTPError as exc:
                if exc.code not in (429, 503) or attempt == 2:
                    raise
                retry_after = exc.headers.get("Retry-After")
            else:
                if data.get("error", {}).get("code") != "maxlag" or attempt == 2:
                    return data
            delay = int(retry_after) if retry_after and retry_after.isdigit() else 5 * (attempt + 1)
            if delay > 60:
                raise RuntimeError(f"Wikidata requested a {delay}-second pause; resume the snapshot later")
            sleep(max(5, delay))


def query_plan(mention, config, lexicon):
    surface, lemma = mention.surface.casefold(), (mention.lemma or mention.surface).casefold()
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
    additions = [entry for word in dict.fromkeys((surface, lemma)) for entry in lexicon.get(word, [])
                 if not entry.get("types") or mention.entity_type in entry["types"]]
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
    for entry in planned:
        key = entry.value.strip().casefold(), entry.language
        if key[0]:
            unique.setdefault(key, entry)
    return tuple(unique.values())


def _params(query, limit):
    return {"action": "wbsearchentities", "search": query.value, "language": query.language,
            "uselang": query.language, "type": "item", "limit": limit, "format": "json",
            "maxlag": 5}


def _claims(entity):
    values = {}
    for property_id in PROPERTIES:
        statements = []
        for claim in entity.get("claims", {}).get(property_id, []):
            snak = claim.get("mainsnak", {})
            if claim.get("rank") != "deprecated" and snak.get("snaktype") == "value":
                statements.append(snak["datavalue"]["value"])
        if statements:
            values[property_id] = statements
    return values


def _candidate(qid, entity, languages, provenance):
    strings = {}
    for key in ("labels", "descriptions"):
        strings[key] = {lang: entity[key][lang]["value"] for lang in languages if lang in entity.get(key, {})}
    strings["aliases"] = {lang: [item["value"] for item in entity["aliases"][lang]]
                          for lang in languages if lang in entity.get("aliases", {})}
    claims = _claims(entity)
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
    def __init__(self, config, lexicon, user_agent, *, cache_dir=None, network=False, transport=None,
                 ca_bundle=None):
        if not 1 <= config["per_query"] <= 50 or not config["languages"]:
            raise ValueError("Invalid search limit or languages")
        for form, entries in lexicon.items():
            if form != form.casefold() or not isinstance(entries, list):
                raise ValueError("Lexicon keys must be lowercase surface forms or lemmas")
        self.config, self.lexicon = config, lexicon
        if network and transport is None:
            transport = VerifiedTransport(ca_bundle)
        self.client = WikidataCandidateGenerator(user_agent, transport=transport, allow_network=network,
                                                  timeout=15, retries=2, cache_dir=cache_dir, request_delay=0.4)

    def _entities(self, qids):
        data = {}
        requests = []
        remaining = iter(qids)
        while batch := tuple(islice(remaining, 50)):
            params = {"action": "wbgetentities", "ids": "|".join(batch),
                      "languages": "|".join(self.config["languages"]),
                      "props": "info|labels|descriptions|aliases|claims", "format": "json", "maxlag": 5}
            result = self.client._request(ENDPOINT, params)
            data.update(result["entities"])
            requests.append({"endpoint": ENDPOINT, "params": params, "response_sha256": digest(result)})
        return data, requests

    def collect(self, mention):
        traces, hits = [], defaultdict(list)
        for query in query_plan(mention, self.config, self.lexicon):
            params = _params(query, self.config["per_query"])
            response = self.client._request(ENDPOINT, params)
            trace_id = len(traces)
            returned = response["search"]
            for position, item in enumerate(returned, 1):
                if QID.fullmatch(item.get("id", "")):
                    hits[item["id"]].append({"query_index": trace_id, "position": position,
                                             "match": item.get("match")})
            traces.append({"endpoint": ENDPOINT, "params": params, "origin": query.origin,
                           "evidence": query.evidence, "response_sha256": digest(response),
                           "returned": [item.get("id") for item in returned]})
        # Rank by best individual search position, then query priority and QID.
        ordered = sorted(hits, key=lambda q: (min((h["position"], h["query_index"]) for h in hits[q]), q))
        entities, requests = self._entities(ordered[:50])
        enriched = {}
        for qid in ordered[:50]:
            candidate, details = _candidate(qid, entities.get(qid, {"missing": True}),
                                            self.config["languages"], "wikidata_b")
            enriched[qid] = {"candidate": asdict(candidate), "entity": details}
        return {"mention_id": mention.id, "query_inputs_sha256": digest(query_inputs(mention)),
                "queries": traces, "enrichment": requests, "hits": dict(hits), "ordered_qids": ordered,
                "enriched": enriched}


def query_inputs(mention):
    return {"id": mention.id, "surface": mention.surface, "lemma": mention.lemma, "type": mention.entity_type}


def retrieve_snapshot(mentions, retriever, run_dir, *, tag="wikidata_b"):
    run_dir = Path(run_dir)
    if not re.fullmatch(r"[\w.-]+", tag) or tag in {".", ".."}:
        raise ValueError("Invalid snapshot tag")
    if len({m.id for m in mentions}) != len(mentions) or not mentions:
        raise ValueError("Snapshot requires unique, nonempty mention IDs")
    specification = {"version": 1, "retriever": tag, "config": retriever.config,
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
    items = []
    for mention in mentions:
        if not re.fullmatch(r"[\w.-]+", mention.id) or mention.id in {".", ".."}:
            raise ValueError("Invalid mention ID for snapshot storage")
        path = run_dir / "mentions" / f"{mention.id}.json"
        if path.exists():
            saved = read_json(path)
            item = saved["item"]
            if (saved["sha256"] != digest(item) or item["mention_id"] != mention.id
                    or item["query_inputs_sha256"] != digest(query_inputs(mention))):
                raise ValueError(f"Invalid resumed retrieval result: {mention.id}")
        else:
            item = retriever.collect(mention)
            write_json(path, {"item": item, "sha256": digest(item)})
        items.append(item)
    data = {**manifest, "completed_utc": utc_now(), "items": items}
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
