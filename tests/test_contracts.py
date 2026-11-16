import pytest
from catulo_el.contracts import Candidate, DecisionStatus, LinkingDecision, Mention, RankedCandidate


def test_offsets_are_half_open_and_paired():
    with pytest.raises(ValueError):
        Mention("m", "p", "x", "PERSON", "synthetic", 3, None)
    with pytest.raises(ValueError):
        Mention("m", "p", "x", "PERSON", "synthetic", 3, 3)


def test_link_must_use_ranked_candidate():
    ranked = (RankedCandidate(Candidate("Q1", ("x",), provenance="synthetic"), 1.0, 1),)
    with pytest.raises(ValueError):
        LinkingDecision("m", DecisionStatus.LINKED, "Q2", ranked)
    assert LinkingDecision("m", DecisionStatus.LINKED, "Q1", ranked).qid == "Q1"


def test_no_candidate_has_no_qid():
    assert LinkingDecision("m", DecisionStatus.NO_CANDIDATE, None).qid is None
