import pytest
from catulo_el.cli import main
from catulo_el.contracts import Candidate
from catulo_el.dummy_data import DEFAULT_DIR, STEM, load_dummy, require_publishable_gold, validate_dummy
from catulo_el.kev_adapter import KevDecisionRanker

@pytest.mark.skipif(not (DEFAULT_DIR / (STEM + ".jsonl")).is_file(), reason="Private exploratory dataset")
def test_duplicate_id_and_unvalidated_empty_or_multiple_qids_are_not_gold():
    rows, manifest, _ = load_dummy()
    duplicate = [dict(row) for row in rows]
    duplicate[1] = dict(duplicate[1], record_id=duplicate[0]["record_id"])
    with pytest.raises(ValueError, match="Duplicate"):
        validate_dummy(duplicate, manifest)
    empty = next(row for row in rows if row["qid_status"] == "SIN_QID")
    multiple = next(row for row in rows if row["qid_status"] == "QID_MULTIPLE")
    assert empty["qid_original_list"] == [] and empty["nil_confirmed"] is False
    assert len(multiple["qid_original_list"]) > 1
    with pytest.raises(ValueError, match="human-validated"):
        require_publishable_gold([empty, multiple])

def test_empty_qid_candidate_is_rejected_and_missing_corpus_fails(tmp_path):
    with pytest.raises(ValueError, match="QID"):
        Candidate("", ("empty",), provenance="test")
    with pytest.raises(FileNotFoundError):
        main(["validate-data", "--data-dir", str(tmp_path)])

def test_paid_or_remote_provider_is_not_enabled_by_default():
    kev = KevDecisionRanker()
    assert kev.enabled is False
    with pytest.raises(ValueError, match="local server"):
        KevDecisionRanker(base_url="https://example.invalid")
