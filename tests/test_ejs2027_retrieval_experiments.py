import pytest

from catulo_el.contracts import Mention
from catulo_el.ejs2027.lexical_retrieval import rank_lexical
from catulo_el.ejs2027.retrieval import WikidataB, order_search_hits, query_plan, read_snapshot, retrieve_snapshot
from catulo_el.ejs2027.retrieval_replay import replay_item
from catulo_el.ejs2027.wikidata_evidence import class_evidence


MENTION = Mention("id", "P1", "Rhodum", "LOC", "test", lemma="Rhodos")
SETTINGS = {"per_query": 15, "languages": ["la", "en"], "morphology": True,
            "orthography": [], "include_lexicon": False}


def test_query_arms_use_surface_and_lemma_without_curated_answers():
    lexicon = {"rhodum": [{"form": "curated", "kind": "variant", "evidence": "test"}]}
    config = {**SETTINGS, "query_origins": ["surface", "lemma"]}
    planned = query_plan(MENTION, config, lexicon)
    assert [(p.value, p.language, p.origin) for p in planned] == [
        ("rhodum", "la", "surface"), ("rhodum", "en", "surface"),
        ("rhodos", "la", "lemma"), ("rhodos", "en", "lemma"),
    ]
    only_lemma = query_plan(MENTION, {**config, "query_origins": ["lemma"], "max_queries": 1}, lexicon)
    assert [(p.value, p.language) for p in only_lemma] == [("rhodos", "la")]


def test_rrf_treats_same_form_in_two_languages_as_one_vote():
    queries = [{"params": {"search": form}} for form in ("rhodum", "rhodum", "rhodos")]
    hits = {"Q1": [{"query_index": q, "position": 1} for q in (0, 1)],
            "Q2": [{"query_index": q, "position": 3} for q in (0, 2)]}
    assert order_search_hits(hits, queries)[0] == ["Q1", "Q2"]
    order, scores = order_search_hits(hits, queries, "rrf_forms")
    assert order == ["Q2", "Q1"]
    assert scores["Q1"] == 1/21


def test_consonantal_variants_are_contextual():
    config = {**SETTINGS, "orthography": ["ij_initial"], "orthography_contextual": True}
    italic = Mention("it", "P1", "Italorum", "NORP", "test", lemma="Italus")
    jovian = Mention("iu", "P1", "Iuppiter", "PERSON", "test", lemma="Iuppiter")
    assert all(q.origin != "ij_initial" for q in query_plan(italic, config, {}))
    assert {q.value for q in query_plan(jovian, config, {}) if q.origin == "ij_initial"} == {"juppiter"}


def test_lexical_controls_reorder_but_do_not_replace_candidates():
    order = ["Q1", "Q2"]
    enriched = {"Q2": {"candidate": {"labels": ["Rhodes"], "aliases": ["Rhodos"]}}}
    rankings, features = rank_lexical(["Rhodum", "Rhodos"], order, enriched)
    assert rankings["bm25"] == rankings["string"] == ["Q2", "Q1"]
    assert set(rankings["rrf_hybrid"]) == set(order)
    assert features["Q2"]["string"] == 1


def test_archive_miss_is_not_an_empty_search():
    item = {"hits": {}, "queries": [
        {"origin": "surface", "response_sha256": "available"},
        {"origin": "lemma", "response_sha256": None},
    ]}
    assert replay_item(item, {"surface"}, "best_position")["status"] == "NO_CANDIDATE"
    assert replay_item(item, None, "best_position")["status"] == "INCOMPLETE_SEARCH"


def claim(qid):
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": qid}}}}


class EvidenceAPI:
    def get(self, url, params, agent, timeout):
        if params["action"] == "wbsearchentities":
            return {"search": [{"id": "Q10", "score": 9}, {"id": "Q20"}, {"id": "Q30"}]}
        if "datatype" in params["props"]:
            data = {qid: {"id": qid, "lastrevid": 123} for qid in params["ids"].split("|")}
            for qid in {"P31", "P279"} & data.keys():
                data[qid]["datatype"] = "wikibase-item"
            return {"entities": data}
        if params["ids"] == "Q40":
            return {"entities": {"Q40": {"id": "Q40", "claims": {"P279": [claim("Q16521")]}}}}
        return {"entities": {
            "Q10": {"id": "Q20", "redirects": {"from": "Q10", "to": "Q20"}, "claims": {}},
            "Q20": {"id": "Q20", "claims": {"P460": [claim("Q30")]}},
            "Q30": {"id": "Q30", "claims": {"P31": [claim("Q40")]}},
        }}


def test_evidence_snapshot_redirects_hierarchy_and_resume(tmp_path):
    config = {**SETTINGS, "fusion": "rrf_forms", "trace_search": True,
              "evidence": {"depth": 1, "max_classes": 4, "blocked_roots": ["Q16521"], "properties": {}}}
    retriever = WikidataB(config, {}, "Test (contact)", transport=EvidenceAPI(), cache_dir=tmp_path/"cache")
    path = retrieve_snapshot([MENTION], retriever, tmp_path/"snapshot")
    pools, meta = read_snapshot(path, mentions=[MENTION])
    assert [c.qid for c in pools["id"]] == ["Q20", "Q30"]
    assert meta["specification"]["version"] == 3
    item = retriever.collect(MENTION)
    assert item["redirects"] == {"Q10": "Q20"}
    assert item["enriched"]["Q20"]["entity"]["ontology"]["status"] == "no_p31"
    assert item["enriched"]["Q30"]["entity"]["ontology"]["blocked_roots"] == ["Q16521"]
    assert item["hits"]["Q20"][0]["api_score"] == 9
    assert item["queries"][0]["request_cache_hit"] is True
    assert retrieve_snapshot([MENTION], retriever, tmp_path/"snapshot") == path


def test_type_absence_is_not_incompatibility():
    assert class_evidence([], {}, 2, ["Q16521"])["status"] == "no_p31"
    found = class_evidence(["Q40"], {}, 2, ["Q16521"])
    assert found["status"] == "no_conflict_observed"
    assert found["unresolved_classes"] == ["Q40"]


def test_comparison_snapshot_retains_alternate_top15_metadata():
    config = {**SETTINGS, "fusion": "rrf_forms", "retain_best_position_top15": True,
              "evidence": {"depth": 0, "max_classes": 1, "blocked_roots": [], "properties": {}}}
    queries = [{"params": {"search": f"form{i}"}} for i in range(12)]
    hits = {"Q1": [{"query_index": 0, "position": 1}]}
    for i in range(60):
        first_query = (i // 10) * 2
        hits[f"Q{i + 2}"] = [{"query_index": j, "position": i % 10 + 2} for j in (first_query, first_query + 1)]
    candidates = {qid: {"candidate": {"qid": qid}} for qid in hits}
    retriever = WikidataB(config, {}, "Test (contact)", transport=EvidenceAPI())
    item = retriever.finish_search({"hits": hits, "queries": queries, "ordered_qids": list(hits)}, candidates, [])
    assert "Q1" not in item["ordered_qids"][:50]
    assert item["enriched"]["Q1"] == candidates["Q1"]
