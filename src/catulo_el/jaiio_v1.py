"""JAIIO v1 compatible adapters; external services require explicit activation."""
from dataclasses import dataclass
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .contracts import Candidate, DecisionStatus, LinkingDecision, Mention, RankedCandidate

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "jaiio_v1_equivalent.yaml"

SUFFIXES = ("ibus", "orum", "arum", "ium", "ius", "ae", "is", "us", "um", "am", "as", "os", "es", "em")
TYPE_MAP = {
    "PERSON": {"Q5", "Q11688446", "Q178885", "Q22989102", "Q9577126", "Q7236901", "Q22988604", "Q8881642", "Q3658341", "Q95074"},
    "LOC": {"Q618123", "Q3024240", "Q182547", "Q82794", "Q27916659", "Q15661340", "Q21598019", "Q28171280", "Q6364769", "Q56061"},
    "NORP": {"Q41710", "Q4204501", "Q49156040", "Q6256"},
}
LATIN_MARKERS = {"in", "et", "de", "est", "nomen", "uxor", "filius", "filia", "rex", "urbs", "via"}


def latin_stem(word):
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) > 2:
            return word[:-len(suffix)]
    return word


def generate_forms(surface, lemma):
    surface, lemma = surface.lower(), lemma.lower()
    stem = latin_stem(lemma)
    ordered = []
    for word in (surface, lemma, stem):
        if len(word) > 3 and word not in ordered:
            ordered.append(word)
    extras = set()
    for word in (surface, lemma, stem):
        variants = set()
        if word.startswith("u"):
            variants.add("v" + word[1:])
        elif word.startswith("v"):
            variants.add("u" + word[1:])
        if "ae" in word:
            variants.add(word.replace("ae", "e"))
        if latin_stem(word) != word:
            variants.add(latin_stem(word))
        extras.update(v for v in variants if len(v) > 3 and v not in ordered)
    return ordered + sorted(extras)


def parse_year(value):
    match = re.match(r"(-?\d{4})", value or "")
    return int(match.group(1)) if match else None


class JsonTransport:
    """Inject a fake for tests; urllib is used only when network is enabled."""
    def get(self, url, params, user_agent, timeout):
        request = Request(url + "?" + urlencode(params), headers={"User-Agent": user_agent, "Accept": "application/sparql-results+json, application/json"})
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)


@dataclass
class WikidataCandidateGenerator:
    user_agent: str
    transport: object | None = None
    allow_network: bool = False
    timeout: float = 10.0
    retries: int = 2
    backoff: float = 0.5
    search_limit: int = 15
    cache_dir: Path | None = None
    request_delay: float = 0.3

    def __post_init__(self):
        if not self.user_agent or "your@email.com" in self.user_agent or "(" not in self.user_agent:
            raise ValueError("Configure a valid contact User-Agent")
        if self.transport is None:
            if not self.allow_network:
                raise ValueError("Network transport disabled; inject a fake or opt in")
            self.transport = JsonTransport()
        self._cache = {}

    def _request(self, endpoint, params):
        key = sha256(json.dumps([endpoint, params], sort_keys=True).encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]
        path = Path(self.cache_dir) / (key + ".json") if self.cache_dir else None
        if path and path.is_file():
            result = json.loads(path.read_text(encoding="utf-8"))
        else:
            if not self.allow_network and isinstance(self.transport, JsonTransport):
                raise ValueError("Live network disabled")
            for attempt in range(self.retries + 1):
                try:
                    if isinstance(self.transport, JsonTransport):
                        time.sleep(self.request_delay)
                    result = self.transport.get(endpoint, params, self.user_agent, self.timeout)
                    if 'error' in result:
                        raise ValueError(f"Wikidata error: {result['error']}")
                    break
                except Exception:
                    if attempt == self.retries:
                        raise
                    time.sleep(self.backoff * 2 ** attempt)
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = None
                try:
                    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
                        temporary = Path(stream.name)
                        json.dump(result, stream, sort_keys=True)
                    temporary.replace(path)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
        self._cache[key] = result
        return result

    def search(self, form):
        qids = []
        for language in ("la", "en"):
            data = self._request("https://www.wikidata.org/w/api.php", {
                "action": "wbsearchentities", "search": form, "language": language,
                "limit": self.search_limit, "format": "json"})
            for item in data.get("search", []):
                qid = item.get("id", "")
                if re.fullmatch(r"Q\d+", qid) and qid not in qids:
                    qids.append(qid)
        return tuple(qids)

    def retrieve(self, mention):
        qids = []
        for form in generate_forms(mention.surface, mention.lemma or mention.surface):
            for qid in self.search(form):
                if qid not in qids:
                    qids.append(qid)
            if len(qids) >= self.search_limit:
                break
        return tuple(Candidate(qid, (qid,), provenance="mediawiki_search") for qid in qids[:self.search_limit])


def sparql_query(qids):
    if not qids or any(not re.fullmatch(r"Q\d+", qid) for qid in qids):
        raise ValueError("SPARQL requires valid QIDs")
    values = " ".join("wd:" + qid for qid in sorted(qids))
    return ("PREFIX wd: <http://www.wikidata.org/entity/> "
            "PREFIX wdt: <http://www.wikidata.org/prop/direct/> "
            "PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
            "PREFIX wikibase: <http://wikiba.se/ontology#> "
            "PREFIX bd: <http://www.bigdata.com/rdf#> "
            "SELECT ?item ?itemLabel ?itemDescription "
            "(GROUP_CONCAT(DISTINCT STR(?instanceOf); separator=\"|\") AS ?instanceOfs) "
            "(GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) ?birth ?death WHERE { "
            f"VALUES ?item {{ {values} }} "
            "OPTIONAL { ?item wdt:P31 ?instanceOf } "
            "OPTIONAL { ?item skos:altLabel ?alias . FILTER(LANG(?alias) IN (\"la\",\"en\",\"it\",\"es\")) } "
            "OPTIONAL { ?item wdt:P569 ?birth } OPTIONAL { ?item wdt:P570 ?death } "
            "SERVICE wikibase:label { bd:serviceParam wikibase:language \"la,en,it,fr,de\" } } "
            "GROUP BY ?item ?itemLabel ?itemDescription ?birth ?death")


class WikidataEnrichment:
    def __init__(self, generator):
        self.generator = generator

    def enrich(self, candidates):
        if not candidates:
            return ()
        data = self.generator._request("https://query.wikidata.org/sparql", {"query": sparql_query([c.qid for c in candidates]), "format": "json"})
        enriched, seen = [], set()
        for row in data.get("results", {}).get("bindings", []):
            qid = row.get("item", {}).get("value", "").rsplit("/", 1)[-1]
            label = row.get("itemLabel", {}).get("value", "")
            if qid in seen or qid not in {c.qid for c in candidates} or not label.strip():
                continue
            seen.add(qid)
            values = lambda field: tuple(x for x in row.get(field, {}).get("value", "").split("|") if x)
            enriched.append(Candidate(qid, (label,), (row.get("itemDescription", {}).get("value", ""),),
                                      values("aliases"), tuple(x.rsplit("/", 1)[-1] for x in values("instanceOfs")),
                                      "wikidata_sparql", False, parse_year(row.get("birth", {}).get("value")),
                                      parse_year(row.get("death", {}).get("value"))))
        by_qid = {c.qid: c for c in enriched}
        return tuple(by_qid[c.qid] for c in candidates if c.qid in by_qid)


def write_candidate_snapshot(path, frozen):
    """Persist the exact candidate set used by all rankers in one run."""
    from dataclasses import asdict
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps([{"mention_id": item.mention.id,
                                      "candidates": [asdict(c) for c in item.candidates]} for item in frozen],
                                     ensure_ascii=False, indent=2), encoding="utf-8")


def load_jaiio_config(path):
    """Read the checked-in JSON-compatible YAML without a YAML dependency."""
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if (config.get("initial_candidates") != 15 or config.get("ranked_candidates") != 10
            or config.get("threshold") != 0.3 or config.get("weights") != {
                "embedding": 0.45, "type": 0.25, "string": 0.15, "latin_description": 0.05}):
        raise ValueError("Not the documented JAIIO v1 equivalent configuration")
    return config


def run_jaiio_v1(mentions, generator, ranker, snapshot_path=None, config_path=DEFAULT_CONFIG):
    """Freeze retrieval/enrichment once, then apply the legacy-compatible ranker."""
    from .pipeline import freeze_candidates
    from .labse import ThresholdPolicy
    config = load_jaiio_config(config_path)
    if generator.search_limit != config["initial_candidates"] or ranker.max_ranked != config["ranked_candidates"]:
        raise ValueError("Adapters must match the historical candidate limits")
    frozen = freeze_candidates(tuple(mentions), generator, WikidataEnrichment(generator))
    if snapshot_path is not None:
        write_candidate_snapshot(snapshot_path, frozen)
    policy = ThresholdPolicy(config["threshold"])
    return tuple(policy.decide(item.mention, ranker.rank(item.mention, item.candidates)) for item in frozen)


def format_legacy_mention(mention, decision):
    """Return the old latin.ipynb mention shape without writing old output files."""
    if decision.mention_id != mention.id:
        raise ValueError("Mention/decision mismatch")
    selected = next((r for r in decision.ranked if r.candidate.qid == decision.qid), None)
    candidate = selected.candidate if selected else None
    return {
        "surface_form": mention.surface, "lemma": mention.lemma or mention.surface,
        "ner_label": mention.entity_type, "start": mention.start, "end": mention.end,
        "qid": decision.qid, "same_as": list(candidate.aliases) if candidate else [],
        "wikidata_label": candidate.labels[0] if candidate else None,
        "wikidata_type": list(candidate.p31) if candidate and candidate.p31 else None,
        "description": candidate.descriptions[0] if candidate and candidate.descriptions else None,
        "score": selected.score if selected else None,
        "wikidata_url": f"https://www.wikidata.org/wiki/{decision.qid}" if candidate else None,
        "candidates": [{"qid": item.candidate.qid, "label": item.candidate.labels[0],
                        "description": item.candidate.descriptions[0] if item.candidate.descriptions else "",
                        "score": item.score, "instance_of": list(item.candidate.p31)} for item in decision.ranked],
    }
