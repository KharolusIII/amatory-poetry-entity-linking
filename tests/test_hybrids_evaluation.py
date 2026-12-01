import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from catulo_el.contracts import Candidate, DecisionStatus, Mention, RankedCandidate
from catulo_el.decisions import DecisionResult
from catulo_el.dummy_data import DEFAULT_DIR, STEM, load_dummy
from catulo_el.evaluation import GoldRecord, evaluate_linking, evaluate_ner
from catulo_el.hybrids import (GeoFallbackPolicy, HybridCascade, HybridRerank,
                               UncertaintyPolicy, candidate_order_sensitivity, load_variant_matrix,
                               run_variant, write_experiment_records)


MENTION = Mention("SYN-1", "Synthetic_Poem_001", "Luna", "PERSON", "synthetic", context="Luna lucet")
CANDIDATES = (Candidate("Q1", ("Luna",), provenance="synthetic"),
              Candidate("Q2", ("Sol",), provenance="synthetic"))


class FakePrimary:
    name = "fake_labse"
    def __init__(self, scores=(0.8, 0.3)):
        self.scores = scores
    def rank(self, mention, candidates):
        return tuple(RankedCandidate(candidate, self.scores[i], i + 1)
                     for i, candidate in enumerate(candidates))


class FakeSecondary:
    def __init__(self, choice="Q2"):
        self.calls = []
        self.choice = choice
    def decide(self, mention, candidates):
        self.calls.append(tuple(c.qid for c in candidates))
        return DecisionResult(mention.id, DecisionStatus.LINKED, self.choice, "fake_kev", "synthetic",
                              {"answers": {"entity_link": {"choice": self.choice}}})


def test_rerank_always_calls_second_on_top_k():
    second = FakeSecondary("Q1")
    result = HybridRerank(FakePrimary(), second, top_k=1).run(MENTION, CANDIDATES,
                                                               resources={"device": "mock"})
    assert second.calls == [("Q1",)]
    assert result.route == "second_model_always"
    assert result.qid == "Q1" and result.ranked[0].candidate.qid == "Q1"
    assert result.latency_ms >= 0 and result.resources == {"device": "mock"}


def test_cascade_only_delegates_when_uncertain():
    second = FakeSecondary()
    confident = HybridCascade(FakePrimary(), second, UncertaintyPolicy(0.3, 0.05)).run(MENTION, CANDIDATES)
    assert confident.route == "primary_only" and confident.qid == "Q1" and not second.calls
    uncertain = HybridCascade(FakePrimary((0.31, 0.30)), second,
                              UncertaintyPolicy(0.3, 0.05)).run(MENTION, CANDIDATES)
    assert uncertain.route == "second_model_uncertain" and uncertain.qid == "Q2"
    assert second.calls == [("Q1", "Q2")]


def test_fallback_requires_reviewed_relation_and_is_separate():
    off = GeoFallbackPolicy().apply(CANDIDATES)
    assert off == CANDIDATES and not off[0].fallback
    on = GeoFallbackPolicy(True, {"Q2": ("Q3", "related_geography")}).apply(CANDIDATES)
    assert on[1].fallback and on[1].fallback_origin_qid == "Q3"
    assert on[1].fallback_relation == "related_geography"
    with pytest.raises(ValueError):
        GeoFallbackPolicy(True, {"Q2": ("Q3", "same_as")}).apply(CANDIDATES)


def test_matrix_switches_variants_without_changing_code():
    matrix = load_variant_matrix("configs/variants.yaml")
    assert all(not variant["enabled"] for variant in matrix["variants"])
    second = FakeSecondary()
    records = [run_variant(v["name"], MENTION, CANDIDATES, FakePrimary(), second, v)
               for v in matrix["variants"]]
    assert {record.variant for record in records} == {v["name"] for v in matrix["variants"]}
    assert len({record.snapshot_sha256 for record in records}) == 1


def test_order_sensitivity_and_record_export(tmp_path):
    config = {"threshold": 0.3}
    report = candidate_order_sensitivity("labse", MENTION, CANDIDATES,
                                         FakePrimary(), FakeSecondary(), config)
    assert report == {"original_qid": "Q1", "reversed_qid": "Q2", "changed": True}
    record = run_variant("labse", MENTION, CANDIDATES, FakePrimary(), FakeSecondary(), config)
    path = tmp_path / "runs.jsonl"
    write_experiment_records(path, (record,))
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["poem_id"] == MENTION.poem_id
    assert saved["ranked"][0]["score"] == 0.8
    assert saved["status"] == "LINKED"


def test_synthetic_evaluation_separates_ner_el_and_geography():
    fixture = json.loads((Path(__file__).parent / "fixtures" / "synthetic_eval.json").read_text(encoding="utf-8"))
    gold = tuple(GoldRecord(**{**row, "exact_qids": tuple(row["exact_qids"]),
                               "related_geography_qids": tuple(row["related_geography_qids"])})
                 for row in fixture["gold"])
    assert evaluate_ner(gold, ("SYN-1", "SYN-3", "SYN-4"))["f1"] == pytest.approx(2 / 3)
    snapshots = {
        "SYN-1": (Candidate("Q1", ("Luna",), provenance="synthetic"),),
        "SYN-2": (),
        "SYN-3": (Candidate("Q4", ("Italia",), provenance="synthetic", fallback=True,
                            fallback_origin_qid="Q3", fallback_relation="related_geography"),),
    }
    outcomes = {
        "SYN-1": SimpleNamespace(status=DecisionStatus.LINKED, qid="Q1",
                                 ranked=(RankedCandidate(snapshots["SYN-1"][0], 0.9, 1),)),
        "SYN-2": SimpleNamespace(status=DecisionStatus.NIL, qid=None, ranked=()),
        "SYN-3": SimpleNamespace(status=DecisionStatus.LINKED, qid="Q4",
                                 ranked=(RankedCandidate(snapshots["SYN-3"][0], 0.8, 1),)),
    }
    report = evaluate_linking(gold, snapshots, outcomes, k=1)
    assert report["overall"]["candidate_recall_at_1"] == 0.5
    assert report["overall"]["accuracy_at_1_strict"] == 0.5
    assert report["overall"]["accuracy_at_1_related_geography"] == 1.0
    assert report["overall"]["mrr"] == 0.5
    assert report["overall"]["nil_recall"] == 1.0
    assert set(report["by_poem"]) == {"Synthetic_Poem_001", "Synthetic_Poem_002"}


@pytest.mark.skipif(not (DEFAULT_DIR / (STEM + ".jsonl")).is_file(), reason="Private exploratory dataset")
def test_dummy_cannot_be_used_as_quality_gold():
    rows, _, _ = load_dummy()
    with pytest.raises(ValueError, match="human-validated"):
        GoldRecord(rows[0]["record_id"], rows[0]["poem_id"], tuple(rows[0]["gold_exact_qids"]),
                   rows[0]["gold_validation_status"], rows[0]["nil_confirmed"])


def test_evaluation_rejects_qid_injected_outside_snapshot():
    gold = (GoldRecord("SYN-1", "Synthetic_Poem_001", ("Q1",), "HUMAN_VALIDATED"),)
    outcome = SimpleNamespace(status=DecisionStatus.LINKED, qid="Q1", ranked=())
    with pytest.raises(ValueError, match="outside frozen"):
        evaluate_linking(gold, {"SYN-1": (CANDIDATES[1],)}, {"SYN-1": outcome})
