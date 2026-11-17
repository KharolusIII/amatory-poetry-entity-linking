from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from catulo_el.contracts import Candidate, DecisionStatus, Mention, RankedCandidate
from catulo_el.decisions import DecisionResult
from catulo_el.ejs2027.budget import PaidDecider, precalculate, request
from catulo_el.ejs2027.campaign import run_linking
from catulo_el.ejs2027.historical import (
    EXPECTED, EXPECTED_LUNA_ERRORS, historical_pool, load_predictions, replay,
)
from catulo_el.ejs2027.hybrid import Cascade, execute, position_sensitivity
from catulo_el.ejs2027.metrics import aggregate, evaluate_rows
from catulo_el.ejs2027.ranking import Signals, materialize
from catulo_el.ejs2027.references import load_policies, operational_rows
from catulo_el.ejs2027.retrieval import WikidataB, read_snapshot, retrieve_snapshot
from catulo_el.ejs2027.statistics import exact_mcnemar, group_split, holm, paired_poems
from catulo_el.ejs2027.storage import read_json
from catulo_el.gpt_adapter import BudgetExceeded

ROOT = Path(__file__).resolve().parents[1]
CONFIG = read_json(ROOT / "configs/ejs2027/campaign.json")
POLICY = load_policies(ROOT / "configs/ejs2027/policies.json")["FULL690_FALLBACK_ON"]


class FakeWiki:
    def __init__(self):
        self.calls = []

    def get(self, endpoint, params, user_agent, timeout):
        self.calls.append(params.copy())
        if params["action"] == "wbsearchentities":
            start = 1 + 15 * (len(self.calls) - 1)
            return {"search": [{"id": f"Q{i}", "match": {"type": "alias"}}
                               for i in range(start, start + 15)] + [{"id": "Q1"}]}
        return {"entities": {q: {"lastrevid": 1, "labels": {"la": {"value": "Roma"}},
                                 "aliases": {"en": [{"value": "Rome"}]}, "claims": {}}
                             for q in params["ids"].split("|")}}


def test_retrieval_expands_all_queries_and_resumes(tmp_path):
    mention = Mention("m", "p", "Hymenaee", "PERSON", "test", context="O Hymenaee!", lemma="Hymenaeus")
    api = FakeWiki()
    lexicon = {"hymenaee": [{"form": "Hymen", "kind": "alias", "evidence": "Synthetic fixture"}]}
    config = read_json(ROOT / "configs/ejs2027/wikidata_b.json")
    retriever = WikidataB(config, lexicon, "Test (contact)", transport=api)
    path = retrieve_snapshot((mention,), retriever, tmp_path)
    before = len(api.calls)
    assert before > 4
    assert len(read_snapshot(path, 15)[0]["m"]) == 15
    assert len(read_snapshot(path, 30)[0]["m"]) == 30
    assert len(read_snapshot(path, 50)[0]["m"]) == 50
    assert set(read_snapshot(path)[0]["m"][0].aliases) == {"Rome"}
    trace = read_json(path)["items"][0]
    assert len(trace["hits"]["Q1"]) > 1
    assert len(trace["ordered_qids"]) > 50
    assert retrieve_snapshot((mention,), retriever, tmp_path) == path
    assert len(api.calls) == before
    with pytest.raises(ValueError, match="changed"):
        retrieve_snapshot((replace(mention, lemma="Hymen"),), retriever, tmp_path)


class First:
    include_nil = True

    def __init__(self):
        self.calls = 0

    def decide(self, mention, candidates):
        self.calls += 1
        if not candidates:
            return DecisionResult(mention.id, DecisionStatus.NIL, None, "test", "first")
        return DecisionResult(mention.id, DecisionStatus.LINKED, candidates[0].qid, "test", "first")


def test_full_ranking_shortlists_cascade_position_and_checkpoints(tmp_path):
    m = Mention("m", "a", "Roma", "LOC", "source", context="Roma.")
    candidates = tuple(Candidate(f"Q{i}", (f"Item {i}",)) for i in range(1, 18))
    features = tuple(Signals(c.qid, i / 20, 0.5, 0.3, 0, None) for i, c in enumerate(candidates))
    ranks = materialize(features, candidates, CONFIG["ranker"])
    assert len(ranks) == 17
    first = First()
    result = execute(m, candidates, ranks, first, mode="rerank", shortlist_size=15)
    assert len(result["offered"]) == 15 and result["qid"] == "Q17"
    assert execute(m, candidates, ranks, first, mode="direct")["qid"] == "Q1"
    assert execute(m, candidates, ranks, first, mode="cascade",
                   cascade=Cascade(0, 0))["route"] == "primary_only"
    assert execute(m, candidates, ranks, first, mode="cascade",
                   cascade=Cascade(1, 0))["route"] == "second_model"
    positional = position_sensitivity(m, candidates, ranks, first, [3, 3])
    assert positional[0]["payload_group"] != positional[1]["payload_group"]
    assert all(set(positional[0]["offered"]) == set(r["offered"]) for r in positional)
    assert positional[3]["duplicate_payload"]
    args = dict(mode="rerank", model="first", settings=CONFIG["ranker"])
    calls = first.calls
    a = run_linking(tmp_path, (m,), {"m": candidates}, {"m": ranks}, first, **args)
    b = run_linking(tmp_path, (m,), {"m": candidates}, {"m": ranks}, first, **args)
    assert a == b and first.calls == calls + 1
    with pytest.raises(ValueError, match="configuration changed"):
        run_linking(tmp_path, (m,), {"m": candidates}, {"m": ranks}, first, **args, shortlist_size=10)


def test_budget_authorization_cache_charges_and_uncertain_resume(tmp_path):
    m = Mention("m", "P", "Roma", "LOC", "test", context="Roma")
    pool = (Candidate("Q1", ("Rome",)),)
    raw = {"id": "response1", "status": "completed", "usage": {"input_tokens": 60, "output_tokens": 8},
           "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"choice":"Q1"}'}]}]}
    sent = []

    def response(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(model_dump=lambda mode: raw)

    client = SimpleNamespace(responses=SimpleNamespace(create=response))
    budget = CONFIG["paid"]
    payload = request(m, pool, "mock", budget)
    assert precalculate([payload, payload], budget)["unique_requests"] == 1
    with pytest.raises(PermissionError):
        PaidDecider(client, tmp_path / "ledger", "mock", budget)
    authorized = dict(budget, PAID_EXECUTION_AUTHORIZED=True, BUDGET_USD=0.1)
    ledger = tmp_path / "ledger"
    decision = PaidDecider(client, ledger, "mock", authorized).decide(m, pool)
    assert decision.qid == "Q1" and not decision.metadata["cache_hit"]
    assert PaidDecider(client, ledger, "mock", authorized).decide(m, pool).metadata["cache_hit"]
    assert len(sent) == 1
    with pytest.raises(BudgetExceeded):
        PaidDecider(client, ledger, "mock", dict(authorized, BUDGET_USD=0.0001)).decide(replace(m, context="A"), pool)

    def fail(**kwargs):
        raise TimeoutError

    client.responses.create = fail
    changed = replace(m, context="B")
    with pytest.raises(TimeoutError):
        PaidDecider(client, ledger, "mock", authorized).decide(changed, pool)
    with pytest.raises(RuntimeError, match="reserved"):
        PaidDecider(client, ledger, "mock", authorized).decide(changed, pool)


def test_statistics_and_historical_full690_regression():
    evidence = ROOT / "auditoria_post_full690/evidencia"
    rows = operational_rows(ROOT / "data/full", evidence / "prepared.json")
    pools = historical_pool(evidence / "prepared.json")
    predictions = load_predictions(evidence / "predicciones_original.jsonl")
    rank = predictions["labse", "original"]
    assert len(rows) == 690
    assert len(group_split(rows, seed=1)) == 108
    assert sum(row.status == "NIL" for row in rows) == 111
    for name, correct in EXPECTED.items():
        outcomes = replay(rows, pools, predictions[name, "original"], name, "original", reference_rank=rank)
        result = aggregate(evaluate_rows(rows, outcomes, POLICY))
        assert result["correct"] == correct
        assert result["candidate_recall_at_15"] == pytest.approx(341 / 579)
        if name == "gpt-6-luna_rerank":
            assert result["errors"] == EXPECTED_LUNA_ERRORS
    assert exact_mcnemar(0, 5) == .0625
    assert holm({"a": .01, "b": .025, "c": .03}) == {"a": .03, "b": .05, "c": .05}
    trials = [("a", False, True)] * 9 + [("b", True, False)]
    comparison = paired_poems(trials, seed=19, replicates=500)
    assert comparison["delta_micro"] == .8 and comparison["delta_macro_poem"] == 0
    assert comparison == paired_poems(trials, seed=19, replicates=500)
