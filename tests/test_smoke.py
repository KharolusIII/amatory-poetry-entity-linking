from catulo_el.cli import main
from catulo_el.offline import FIXTURE, DisabledHybridPolicy, FakeRetrieval, IdentityEnrichment, LexicalRanker
from catulo_el.pipeline import freeze_candidates, run_rankers
from catulo_el.contracts import RunMetadata


def test_offline_smoke_is_deterministic(capsys):
    assert main(["run", "--config", "configs/offline_smoke.yaml"]) == 0
    first = capsys.readouterr().out
    assert main(["run", "--config", "configs/offline_smoke.yaml"]) == 0
    assert capsys.readouterr().out == first
    assert '"qid": "Q1"' in first


def test_validate_synthetic_fixture(capsys):
    assert main(["validate-data", "--dataset", "synthetic"]) == 0
    assert '"valid": true' in capsys.readouterr().out


def test_frozen_candidates_shared_across_rankers():
    frozen = freeze_candidates(FIXTURE, FakeRetrieval(), IdentityEnrichment())
    class OtherRanker(LexicalRanker):
        name = "second"
    result = run_rankers(frozen, (LexicalRanker(), OtherRanker()), DisabledHybridPolicy(),
                         RunMetadata("r", "offline_smoke", "synthetic", "both"))
    assert result["lexical_fake"][0].qid == result["second"][0].qid == "Q1"
