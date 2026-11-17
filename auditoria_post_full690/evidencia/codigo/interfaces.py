"""Independent stage protocols; engines are supplied by adapters."""
from typing import Protocol, Sequence
from .contracts import Candidate, LinkingDecision, Mention, RankedCandidate


class Loader(Protocol):
    def load(self) -> Sequence[tuple[str, str]]: ...


class NER(Protocol):
    def detect(self, poem_id: str, text: str) -> Sequence[Mention]: ...


class Retrieval(Protocol):
    def retrieve(self, mention: Mention) -> Sequence[Candidate]: ...


class Enrichment(Protocol):
    def enrich(self, candidates: Sequence[Candidate]) -> Sequence[Candidate]: ...


class Ranker(Protocol):
    name: str
    def rank(self, mention: Mention, candidates: tuple[Candidate, ...]) -> Sequence[RankedCandidate]: ...


class HybridPolicy(Protocol):
    def decide(self, mention: Mention, ranked: Sequence[RankedCandidate]) -> LinkingDecision: ...


class Evaluator(Protocol):
    def evaluate(self, decisions: Sequence[LinkingDecision]) -> dict[str, float]: ...
