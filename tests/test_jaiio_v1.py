import json
from pathlib import Path
import pytest

from catulo_el.contracts import Candidate, DecisionStatus, Mention
from catulo_el.jaiio_v1 import (WikidataCandidateGenerator, WikidataEnrichment, generate_forms,
                               format_legacy_mention, load_jaiio_config, parse_year, run_jaiio_v1, sparql_query)
from catulo_el.labse import LaBSERanker, ThresholdPolicy
from catulo_el.readers import GoldMentionReader, LatinCyNER


class FakeTransport:
    def __init__(self):
        self.calls = []

    def get(self, url, params, user_agent, timeout):
        self.calls.append((url, params, user_agent, timeout))
        if "sparql" in url:
            return {"results": {"bindings": [{
                "item": {"value": "http://www.wikidata.org/entity/Q1"},
                "itemLabel": {"value": "Venus"}, "itemDescription": {"value": "dea in Roma"},
                "instanceOfs": {"value": "http://www.wikidata.org/entity/Q11688446"},
                "aliases": {"value": "Venere|Aphrodite"},
                "birth": {"value": "-0084-01-01T00:00:00Z"},
                "death": {"value": "-0054-01-01T00:00:00Z"}}]}}
        return {"search": [{"id": "Q1"}, {"id": "bad"}]}


def test_forms_and_config():
    forms = generate_forms("Veneribus", "Venus")
    assert forms[:2] == ["veneribus", "venus"]
    assert "vener" in forms
    assert "vera" in generate_forms("Uera", "Uera")
    assert "caesar" in generate_forms("Caesaris", "Caesar")
    assert parse_year("-0084-01-01T00:00:00Z") == -84
    assert load_jaiio_config("configs/jaiio_v1_equivalent.yaml")["weights"]["embedding"] == 0.45


def test_simulated_mediawiki_sparql_cache_and_snapshot(tmp_path):
    fake = FakeTransport()
    generator = WikidataCandidateGenerator("CatuloEL/2.0 (research@example.org)", fake, cache_dir=tmp_path / "cache")
    mention = Mention("m1", "p1", "Venere", "PERSON", "test", context="Venere", lemma="Venus")
    initial = generator.retrieve(mention)
    assert [c.qid for c in initial] == ["Q1"]
    enriched = WikidataEnrichment(generator).enrich(initial)
    assert enriched[0].labels == ("Venus",)
    assert enriched[0].p31 == ("Q11688446",)
    assert enriched[0].aliases == ("Venere", "Aphrodite")
    assert enriched[0].birth_year == -84
    calls = len(fake.calls)
    assert generator.retrieve(mention) == initial
    assert WikidataEnrichment(generator).enrich(initial) == enriched
    assert len(fake.calls) == calls
    assert len(list((tmp_path / "cache").glob("*.json"))) == calls
    assert "wd:Q1" in sparql_query(["Q1"])
    with pytest.raises(ValueError):
        sparql_query(["Q1;DROP"])


class FakeEncoder:
    def encode(self, text, normalize_embeddings=True):
        return (1.0, 0.0) if "Venus" in text else (0.0, 1.0)


def test_ranker_legacy_weights_threshold_and_no_context():
    mention = Mention("m1", "p1", "Venus", "PERSON", "test", context="Venus dea", lemma="Venus")
    candidate = Candidate("Q1", ("Venus",), ("dea in Roma",), ("Venere",), ("Q11688446",),
                          "synthetic", False, -84, -54)
    ranker = LaBSERanker(FakeEncoder(), similarity=lambda a, b: 1.0 if a == b else 0.0)
    ranked = ranker.rank(mention, (candidate,))
    # 0.45 + 0.25 + 0.15 + 0.05/3 + 0.3
    assert ranked[0].score == pytest.approx(1.1666666667)
    assert ThresholdPolicy().decide(mention, ranked).status == DecisionStatus.LINKED
    assert ThresholdPolicy(2).decide(mention, ranked).status == DecisionStatus.ABSTAIN
    with pytest.raises(ValueError, match="context"):
        ranker.rank(Mention("m2", "p1", "Venus", "PERSON", "test"), (candidate,))
    with pytest.raises(ValueError, match="explicit"):
        LaBSERanker(similarity=lambda a, b: 0.0)


def test_ranking_is_capped_at_ten():
    mention = Mention("m", "p", "Venus", "PERSON", "test", context="Venus")
    candidates = tuple(Candidate(f"Q{i}", ("Venus",), provenance="test") for i in range(1, 13))
    ranker = LaBSERanker(FakeEncoder(), similarity=lambda a, b: 1.0 if a == b else 0.0)
    assert len(ranker.rank(mention, candidates)) == 10


def test_end_to_end_fake_pipeline_with_snapshot(tmp_path):
    fake = FakeTransport()
    generator = WikidataCandidateGenerator("CatuloEL/2.0 (research@example.org)", fake)
    ranker = LaBSERanker(FakeEncoder(), similarity=lambda a, b: 1.0 if a == b else 0.0)
    mention = Mention("m1", "p1", "Venus", "PERSON", "test", context="Venus", lemma="Venus")
    decisions = run_jaiio_v1((mention,), generator, ranker, tmp_path / "snapshot.json")
    assert decisions[0].qid == "Q1"
    snapshot = json.loads((tmp_path / "snapshot.json").read_text(encoding="utf-8"))
    assert snapshot[0]["candidates"][0]["qid"] == "Q1"
    legacy = format_legacy_mention(mention, decisions[0])
    assert legacy["surface_form"] == "Venus"
    assert legacy["qid"] == "Q1"
    assert legacy["candidates"][0]["instance_of"] == ["Q11688446"]


def test_optional_ner_and_legacy_gold_reader(tmp_path):
    with pytest.raises(ValueError, match="explicit"):
        LatinCyNER()
    path = tmp_path / "gold.csv"
    path.write_text("poem_id,mention,type,qid,char_start,char_end\np1,Venus,PERSON,Q1,0,5\n", encoding="utf-8")
    mention, qid = next(GoldMentionReader(path).read())
    assert (mention.surface, mention.start, mention.end, qid) == ("Venus", 0, 5, "Q1")
