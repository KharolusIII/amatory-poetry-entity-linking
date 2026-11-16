import json
from pathlib import Path
import pytest
from catulo_el.contracts import Candidate, DecisionStatus, Mention
from catulo_el.decisions import choice_question
from catulo_el.kev_adapter import KevDecisionRanker
from catulo_el.laya_adapter import LayaMultilingualDecisionRanker


MENTION = Mention("m1", "p1", "Venus", "PERSON", "synthetic", context="Venus dea", lemma="Venus")
CANDIDATES = (Candidate("Q1", ("Venus",), ("Roman deity",), provenance="synthetic"),
              Candidate("Q2", ("Venus",), ("planet",), provenance="synthetic"))


class FakeKevTransport:
    def __init__(self, choice="Q1"):
        self.calls = []
        self.choice = choice

    def get(self, url, timeout):
        self.calls.append(("GET", url, timeout))
        return {"data": [{"name": "kev-latest"}]}

    def post(self, url, payload, timeout):
        self.calls.append(("POST", url, payload, timeout))
        return {"model": "kev-latest", "answers": {"entity_link": {"type": "choice",
                "choice": self.choice, "confidence": 0.7,
                "probabilities": {"Q1": 0.8, "Q2": 0.1, "NO_CANDIDATE": 0.1}}},
                "usage": {"input_tokens": 40}, "latency_ms": 3}


def test_kev_official_payload_health_and_full_response():
    fake = FakeKevTransport()
    ranker = KevDecisionRanker("kev-4b", enabled=True, transport=fake)
    assert ranker.health()["data"][0]["name"] == "kev-latest"
    result = ranker.decide(MENTION, CANDIDATES)
    payload = fake.calls[1][2]
    assert fake.calls[1][1].endswith("/v1/systemone")
    assert payload["model"] == "kev-latest"
    assert payload["questions"]["entity_link"]["type"] == "choice"
    assert list(payload["questions"]["entity_link"]["criteria"]) == ["Q1", "Q2", "NO_CANDIDATE"]
    assert "Roman deity" in payload["questions"]["entity_link"]["criteria"]["Q1"]
    assert result.qid == "Q1" and result.status == DecisionStatus.LINKED
    assert result.raw_response["usage"] == {"input_tokens": 40}
    assert result.metadata["probabilities_are_calibrated_for_catulo"] is False


def test_kev_disabled_no_candidate_and_invalid_response():
    disabled = KevDecisionRanker()
    with pytest.raises(RuntimeError, match="disabled"):
        disabled.health()
    assert disabled.decide(MENTION, ()).status == DecisionStatus.NO_CANDIDATE
    fake = FakeKevTransport("NO_CANDIDATE")
    assert KevDecisionRanker(enabled=True, transport=fake).decide(MENTION, CANDIDATES).qid is None
    fake.choice = "Q999"
    with pytest.raises(ValueError, match="outside frozen"):
        KevDecisionRanker(enabled=True, transport=fake).decide(MENTION, CANDIDATES)


def test_kev_server_error_is_useful():
    class Down:
        def get(self, url, timeout):
            raise OSError("connection refused")
    with pytest.raises(ConnectionError, match="server unavailable"):
        KevDecisionRanker(enabled=True, transport=Down()).health()


def test_laya_multilingual_mock_is_independent():
    class FakeAgent:
        def __init__(self):
            self.request = None
        def predict(self, state, questions):
            self.request = (state, questions)
            return {"answers": {"entity_link": {"choice": "Q2", "probabilities": {"Q1": 0.1, "Q2": 0.8,
                    "NO_CANDIDATE": 0.1}}}, "routing": {"model": "multilingual"}}
    agent = FakeAgent()
    result = LayaMultilingualDecisionRanker(agent).decide(MENTION, CANDIDATES)
    assert result.qid == "Q2" and result.raw_response["routing"]["model"] == "multilingual"
    assert agent.request[1]["entity_link"]["criteria"]["NO_CANDIDATE"]
    with pytest.raises(ValueError, match="explicit"):
        LayaMultilingualDecisionRanker()


def test_context_and_configs_are_disabled():
    no_context = Mention("m2", "p1", "Venus", "PERSON", "synthetic")
    with pytest.raises(ValueError, match="context"):
        choice_question(no_context, CANDIDATES)
    for filename in ("open_kev08.yaml", "open_kev4b.yaml", "open_laya.yaml"):
        config = json.loads((Path("configs") / filename).read_text(encoding="utf-8"))
        assert config.get("enabled", config.get("allow_model_load")) is False
    assert KevDecisionRanker.from_config("configs/open_kev08.yaml").enabled is False
    assert KevDecisionRanker.from_config("configs/open_kev4b.yaml").checkpoint == "kev-4b"
    with pytest.raises(ValueError, match="explicit"):
        LayaMultilingualDecisionRanker.from_config("configs/open_laya.yaml")
