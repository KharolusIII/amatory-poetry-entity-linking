"""Synthetic adapters with no network, model or GPU dependencies."""
from .contracts import Candidate, DecisionStatus, LinkingDecision, Mention, RankedCandidate

FIXTURE = (Mention("synthetic-1", "Synthetic_Poem_001", "Luna", "PERSON", "synthetic", 0, 4, "Luna lucet"),)


class FakeLoader:
    def load(self):
        return (("Synthetic_Poem_001", "Luna lucet"),)


class FakeNER:
    def detect(self, poem_id, text):
        return FIXTURE if (poem_id, text) == ("Synthetic_Poem_001", "Luna lucet") else ()


class FakeEvaluator:
    def evaluate(self, decisions):
        return {"decision_count": float(len(decisions))}


class FakeRetrieval:
    def retrieve(self, mention):
        return (Candidate("Q1", ("Luna",), provenance="synthetic"),
                Candidate("Q2", ("Sol",), provenance="synthetic"))


class IdentityEnrichment:
    def enrich(self, candidates):
        return candidates


class LexicalRanker:
    name = "lexical_fake"

    def rank(self, mention, candidates):
        ordered = sorted(candidates, key=lambda c: (c.labels[0].lower() != mention.surface.lower(), c.qid))
        return tuple(RankedCandidate(c, 1.0 if c.labels[0].lower() == mention.surface.lower() else 0.0, i)
                     for i, c in enumerate(ordered, 1))


class DisabledHybridPolicy:
    def decide(self, mention, ranked):
        if not ranked:
            return LinkingDecision(mention.id, DecisionStatus.NO_CANDIDATE, None, reason="No retrieved candidates")
        return LinkingDecision(mention.id, DecisionStatus.LINKED, ranked[0].candidate.qid,
                               tuple(ranked), "offline top rank; hybrid disabled")
