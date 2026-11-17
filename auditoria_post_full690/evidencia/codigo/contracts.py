"""Stable, dependency-free data contracts for the v2 pipeline."""
from dataclasses import dataclass, field
from enum import Enum


class DecisionStatus(str, Enum):
    LINKED = "LINKED"
    NIL = "NIL"
    NO_CANDIDATE = "NO_CANDIDATE"
    ABSTAIN = "ABSTAIN"


def _qid(value: str) -> None:
    if not value.startswith("Q") or not value[1:].isdigit():
        raise ValueError(f"Invalid Wikidata QID: {value!r}")


@dataclass(frozen=True)
class Mention:
    id: str
    poem_id: str
    surface: str
    entity_type: str
    provenance: str
    start: int | None = None
    end: int | None = None
    context: str | None = None
    lemma: str | None = None
    author: str = "Catulo"

    def __post_init__(self) -> None:
        if not all((self.id, self.poem_id, self.surface, self.entity_type, self.provenance)):
            raise ValueError("Mention identity, surface, type and provenance are required")
        if (self.start is None) != (self.end is None):
            raise ValueError("Offsets must be both present or both absent")
        if self.start is not None and not (0 <= self.start < self.end):
            raise ValueError("Invalid half-open offsets")


@dataclass(frozen=True)
class Candidate:
    qid: str
    labels: tuple[str, ...]
    descriptions: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    p31: tuple[str, ...] = ()
    provenance: str = "unknown"
    fallback: bool = False
    birth_year: int | None = None
    death_year: int | None = None
    fallback_origin_qid: str | None = None
    fallback_relation: str | None = None

    def __post_init__(self) -> None:
        _qid(self.qid)
        for item in self.p31:
            _qid(item)
        if not self.labels or not self.provenance:
            raise ValueError("Candidate labels and provenance are required")
        if self.fallback:
            if self.fallback_origin_qid is None or self.fallback_relation is None:
                raise ValueError("Fallback requires origin QID and relation")
            _qid(self.fallback_origin_qid)


@dataclass(frozen=True)
class RankedCandidate:
    candidate: Candidate
    score: float
    rank: int

    def __post_init__(self) -> None:
        if self.rank < 1 or not -1e100 < self.score < 1e100:
            raise ValueError("Invalid rank or score")


@dataclass(frozen=True)
class LinkingDecision:
    mention_id: str
    status: DecisionStatus
    qid: str | None
    ranked: tuple[RankedCandidate, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status == DecisionStatus.LINKED:
            if self.qid is None:
                raise ValueError("LINKED requires QID")
            _qid(self.qid)
            if self.qid not in {r.candidate.qid for r in self.ranked}:
                raise ValueError("Linked QID must come from frozen candidates")
        elif self.qid is not None:
            raise ValueError("Non-linked decision must not contain QID")


@dataclass(frozen=True)
class RunMetadata:
    run_id: str
    config_name: str
    dataset_id: str
    ranker_name: str
    offline: bool = True
    notes: tuple[str, ...] = field(default_factory=tuple)
