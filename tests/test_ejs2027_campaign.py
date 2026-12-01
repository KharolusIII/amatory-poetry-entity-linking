from dataclasses import replace
from email.utils import formatdate
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from catulo_el.contracts import Candidate, DecisionStatus, Mention, RankedCandidate
from catulo_el.decisions import DecisionResult
from catulo_el.ejs2027 import retrieval
from catulo_el.ejs2027.budget import PaidDecider, precalculate, request
from catulo_el.ejs2027.campaign import run_linking
from catulo_el.ejs2027.historical import (
    EXPECTED, EXPECTED_LUNA_ERRORS, historical_pool, load_predictions, replay,
)
from catulo_el.ejs2027.hybrid import Cascade, execute, position_sensitivity, prompt
from catulo_el.ejs2027.metrics import aggregate, evaluate_rows
from catulo_el.ejs2027.ranking import Signals, materialize
from catulo_el.ejs2027.references import load_policies, operational_rows
from catulo_el.ejs2027.retrieval import VerifiedTransport, WikidataB, WikidataPaused, read_snapshot, retrieve_snapshot
from catulo_el.ejs2027.statistics import exact_mcnemar, group_split, holm, paired_poems
from catulo_el.ejs2027.storage import read_json, write_json
from catulo_el.ejs2027.wikidata_wait import TEMPORARY_FAILURE, wait_for_snapshot
from catulo_el.gpt_adapter import BudgetExceeded

ROOT = Path(__file__).resolve().parents[1]
CONFIG = read_json(ROOT / "configs/ejs2027/campaign.json")
POLICY = load_policies(ROOT / "configs/ejs2027/policies.json")["FULL690_FALLBACK_ON"]


def test_documented_enclitic_queries_preserve_the_mention_and_the_offsets():
    config = read_json(ROOT / 'configs/ejs2027/wikidata_b.json')
    lexicon = {'arabasve': [{'form': 'Arabas', 'kind': 'documented_enclitic_segmentation',
                            'evidence': 'Test example: Arabas plus the enclitic -ve'},
                           {'form': 'Arabs', 'kind': 'documented_inflection', 'evidence': 'Test example: lemma'}]}
    mention = Mention('m','Catulo_Carmen_011','Arabasve','LOC','test',129,137,lemma='Arabasue')
    plan = retrieval.query_plan(mention, config, lexicon)
    assert {(q.value, q.language) for q in plan if q.origin == 'documented_enclitic_segmentation'} == {
        ('Arabas','la'), ('Arabas','en')}
    assert {(q.value, q.language) for q in plan if q.origin == 'documented_inflection'} == {
        ('Arabs','la'), ('Arabs','en')}
    assert (mention.surface, mention.lemma, mention.start, mention.end) == ('Arabasve','Arabasue',129,137)
    other = replace(mention, surface='Neque', lemma='neque', start=0, end=5)
    assert not any(q.origin == 'documented_enclitic_segmentation' for q in retrieval.query_plan(other, config, lexicon))


def test_nil_instructions_preserve_historical_payloads():
    mention = Mention("m", "p", "Roma", "LOC", "test", context="Roma.")
    current = json.loads(prompt(mention, ()))["questions"]["entity_link"]
    historical = json.loads(prompt(mention, (), legacy_nil_instruction=True))["questions"]["entity_link"]
    assert current["criteria"] == historical["criteria"]
    assert "Choose NIL if the referent has no Wikidata item" in current["instructions"]
    assert "NIL" not in historical["instructions"]
    without_nil = json.loads(prompt(mention, (), include_nil=False))["questions"]["entity_link"]
    assert "NIL" not in without_nil["criteria"]
    assert without_nil["instructions"] == historical["instructions"]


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


def test_wikidata_pauses_resume_then_reuse_successful_request(monkeypatch, tmp_path):
    class Response(BytesIO):
        status = 200

    now = 1800000000
    responses = iter(((b'{"error":{"code":"maxlag","lag":6.2}}', {"Retry-After": "5"}),
                      (b'{"error":{"code":"cirrussearch-too-busy-error"}}', {
                          "Retry-After": formatdate(now + 127, usegmt=True)}),
                      (b'{"search":[]}', {})))

    def reply(*args, **kwargs):
        body, headers = next(responses)
        response = Response(body)
        response.headers = headers
        return response

    monkeypatch.setattr(retrieval, "urlopen", reply)
    monkeypatch.setattr(retrieval, "time", lambda: now)
    pause_path = tmp_path / "pause.json"
    config = read_json(ROOT / "configs/ejs2027/wikidata_b.json")

    def probe():
        transport = VerifiedTransport(pause_path=pause_path)
        retriever = WikidataB(config, {}, "Test (contact)", cache_dir=tmp_path, transport=transport, network=True)
        retriever.client.request_delay = 0
        return transport, retriever

    params = {"action": "wbsearchentities", "search": "veneres", "maxlag": 5}
    for reason, seconds in (("maxlag", 7), ("cirrussearch-too-busy-error", 120)):
        transport, retriever = probe()
        with pytest.raises(WikidataPaused, match=f"{reason}.+{seconds} seconds"):
            retriever._search(params)
        with pytest.raises(WikidataPaused, match=reason):
            retriever._search(params)
        assert transport.network_calls == 1
        now += seconds
    transport, retriever = probe()
    assert retriever._search(params)[0] == {"search": []}
    assert transport.network_calls == 1
    transport, retriever = probe()
    assert retriever._search(params)[0] == {"search": []}
    assert transport.network_calls == 0
    state = read_json(pause_path)
    assert state["streak"] == 0
    assert [r["error_code"] for r in state["events"]] == ["maxlag", "cirrussearch-too-busy-error"]
    key, = tmp_path.glob(f"{state['events'][0]['cache_key']}.json")
    assert read_json(key) == {"search": []}


def test_wikidata_retry_after_date_survives_new_transport(monkeypatch, tmp_path):
    now = 1800000000
    calls = []
    cache = tmp_path / "pause.json"
    monkeypatch.setattr(retrieval, "time", lambda: now)

    def throttled(request, **kwargs):
        calls.append(request)
        raise HTTPError(request.full_url, 429, "Too Many Requests",
                        {"Retry-After": formatdate(now + 121, usegmt=True)}, None)

    monkeypatch.setattr(retrieval, "urlopen", throttled)
    for remaining in (121, 101):
        with pytest.raises(WikidataPaused, match=f"HTTP 429.+{remaining} seconds"):
            VerifiedTransport(pause_path=cache).get(retrieval.ENDPOINT, {"maxlag": 5}, "Test (contact)", 15)
        now += 20
    assert len(calls) == 1


def test_wikidata_cirrus_search_overload_defers_without_an_immediate_retry(monkeypatch, tmp_path):
    class Response(BytesIO):
        status = 200
        headers = {}

    calls = []

    def overloaded(request, **kwargs):
        calls.append(request)
        return Response(b'{"error":{"code":"cirrussearch-too-busy-error"}}')

    monkeypatch.setattr(retrieval, "urlopen", overloaded)
    monkeypatch.setattr(retrieval, "time", lambda: 1800000000)
    pause = tmp_path / "pause.json"
    for _ in range(2):
        with pytest.raises(WikidataPaused, match="cirrussearch-too-busy-error.+30 seconds"):
            VerifiedTransport(pause_path=pause).get(retrieval.ENDPOINT, {"maxlag": 5}, "Test (contact)", 15)
    assert len(calls) == 1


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


def test_wikidata_b_batches_enrichment_without_reordering_mentions(tmp_path):
    class BatchAPI:
        def __init__(self):
            self.actions = []
            self.busy = True

        def get(self, endpoint, params, user_agent, timeout):
            self.actions.append(params["action"])
            if params["action"] == "wbsearchentities":
                qids = {"veneres": ("Q2", "Q1"), "sarapim": ("Q1", "Q3")}[params["search"]]
                return {"search": [{"id": qid} for qid in qids]}
            assert params["ids"] == "Q2|Q1|Q3"
            if self.busy:
                raise WikidataPaused("test pause")
            return {"entities": {qid: {"lastrevid": 5} for qid in ("Q1", "Q2", "Q3")}}

    mentions = tuple(Mention(form.lower(), "p", form, "PERSON", "test") for form in ("Veneres", "Sarapim"))
    config = {"languages": ["la"], "per_query": 15, "morphology": False, "orthography": []}
    api = BatchAPI()
    retriever = WikidataB(config, {}, "Test (contact)", transport=api)
    with pytest.raises(WikidataPaused, match="test pause"):
        retrieve_snapshot(mentions, retriever, tmp_path)
    assert len(list((tmp_path / "searches").glob("*.json"))) == 2
    assert not (tmp_path / "snapshot.json").exists()
    api.busy = False
    path = retrieve_snapshot(mentions, WikidataB(config, {}, "Test (contact)", transport=api), tmp_path)
    pools, _ = read_snapshot(path, 15)
    assert [c.qid for c in pools["veneres"]] == ["Q2", "Q1"]
    assert [c.qid for c in pools["sarapim"]] == ["Q1", "Q3"]
    assert api.actions == ["wbsearchentities"] * 2 + ["wbgetentities"] * 2


def test_wikidata_retry_window_respects_server_pause_and_restores_snapshot(tmp_path):
    start = 1800000000
    now = start
    store = tmp_path / "drive"
    snapshot = tmp_path / "runtime" / "snapshot.json"
    starts = []
    config = read_json(ROOT / "configs/ejs2027/wikidata_b.json")

    def sleep_for(seconds):
        nonlocal now
        now += seconds

    def attempt(timeout):
        starts.append(now)
        assert timeout == start + 705 * 60 - now
        if len(starts) == 1:
            write_json(store / "request-cache/pause.json", {"resume_after": now + 185})
            return TEMPORARY_FAILURE
        mention = Mention("m", "p", "Roma", "LOC", "test")
        retrieve_snapshot((mention,), WikidataB(config, {}, "Test (contact)", transport=FakeWiki()),
                          snapshot.parent)
        return 0

    assert wait_for_snapshot(attempt, snapshot, store, minutes=705, clock=lambda: now,
                             sleeper=sleep_for) == snapshot
    assert starts == [start, start + 185]
    status = read_json(store / "estado.json")
    assert status["status"] == "complete"
    assert status["deadline"] == start + 42300
    snapshot.unlink()
    assert wait_for_snapshot(lambda _: pytest.fail("unexpected request"), snapshot, store,
                             minutes=705, clock=lambda: now) == snapshot
    assert snapshot.read_bytes() == (store / "snapshot.json").read_bytes()


def test_wikidata_retry_window_preserves_deadline_after_interruption(tmp_path):
    start = 1800000000
    store = tmp_path / "drive"
    snapshot = tmp_path / "runtime" / "snapshot.json"

    def disconnected(_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        wait_for_snapshot(lambda _: TEMPORARY_FAILURE, snapshot, store, minutes=705,
                          clock=lambda: start, sleeper=disconnected)
    before = read_json(store / "estado.json")
    assert before["attempts"] == 1 and before["status"] == "waiting"
    assert wait_for_snapshot(lambda _: pytest.fail("request after deadline"), snapshot, store,
                             minutes=705, clock=lambda: start + 42300) is None
    after = read_json(store / "estado.json")
    assert after["deadline"] == before["deadline"]
    assert after["status"] == "expired"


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


@pytest.mark.skipif(not (ROOT / "auditoria_post_full690/evidencia/prepared.json").is_file(),
                    reason="Private historical campaign")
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
