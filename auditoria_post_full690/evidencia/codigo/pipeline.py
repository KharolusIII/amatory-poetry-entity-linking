"""Run multiple rankers over one frozen candidate set per mention."""
from dataclasses import dataclass
from .contracts import Candidate, LinkingDecision, Mention, RunMetadata
from .interfaces import Enrichment, HybridPolicy, Ranker, Retrieval


@dataclass(frozen=True)
class FrozenCandidates:
    mention: Mention
    candidates: tuple[Candidate, ...]


def freeze_candidates(mentions: tuple[Mention, ...], retrieval: Retrieval,
                      enrichment: Enrichment) -> tuple[FrozenCandidates, ...]:
    frozen = []
    for mention in mentions:
        candidates = tuple(enrichment.enrich(tuple(retrieval.retrieve(mention))))
        qids = [candidate.qid for candidate in candidates]
        if len(qids) != len(set(qids)):
            raise ValueError(f"Duplicate candidates for {mention.id}")
        frozen.append(FrozenCandidates(mention, candidates))
    return tuple(frozen)


def run_rankers(frozen: tuple[FrozenCandidates, ...], rankers: tuple[Ranker, ...],
                policy: HybridPolicy, metadata: RunMetadata) -> dict[str, tuple[LinkingDecision, ...]]:
    if not metadata.offline:
        raise ValueError("This scaffold only supports offline runs")
    results = {}
    for ranker in rankers:
        decisions = []
        for item in frozen:
            ranked = tuple(ranker.rank(item.mention, item.candidates)) if item.candidates else ()
            ranked_qids = [r.candidate.qid for r in ranked]
            if (len(ranked_qids) != len(set(ranked_qids)) or
                    not set(ranked_qids).issubset({c.qid for c in item.candidates})):
                raise ValueError("Ranker introduced or duplicated candidates")
            decisions.append(policy.decide(item.mention, ranked))
        results[ranker.name] = tuple(decisions)
    return results
