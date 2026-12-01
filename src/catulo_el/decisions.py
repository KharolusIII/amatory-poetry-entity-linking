"""Choice decisions over a frozen list of candidate QIDs."""
from dataclasses import dataclass, field
from typing import Any, Protocol
from .contracts import Candidate, DecisionStatus, Mention

NO_CANDIDATE = "NO_CANDIDATE"


@dataclass(frozen=True)
class DecisionResult:
    mention_id: str
    status: DecisionStatus
    qid: str | None
    provider: str
    model: str
    raw_response: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


class DecisionRanker(Protocol):
    def decide(self, mention: Mention, candidates: tuple[Candidate, ...]) -> DecisionResult: ...


def choice_question(mention: Mention, candidates: tuple[Candidate, ...], include_nil=False, *, legacy_nil_instruction=False):
    if mention.context is None:
        raise ValueError("Decision model requires text context")
    qids = [candidate.qid for candidate in candidates]
    if len(qids) != len(set(qids)) or NO_CANDIDATE in qids:
        raise ValueError("Candidate QIDs must be unique")
    criteria = {c.qid: f"{c.labels[0]}: {c.descriptions[0] if c.descriptions else ''}" for c in candidates}
    criteria[NO_CANDIDATE] = "No listed Wikidata item refers to this mention in this context."
    instructions = "Choose the Wikidata QID that best refers to the mention in context, or NO_CANDIDATE."
    if include_nil:
        criteria['NIL'] = 'The textual referent has no Wikidata item. Distinguish from a missing candidate in this list.'
        if not legacy_nil_instruction:
            instructions = ("Choose the best listed Wikidata QID for the referent in context. "
                            "Choose NIL if the referent has no Wikidata item. "
                            "Choose NO_CANDIDATE if none of the listed items fits and the referent may have a Wikidata item.")
    state = {"poem_id": mention.poem_id, "mention": mention.surface,
             "entity_type": mention.entity_type, "context": mention.context}
    question = {"type": "choice", "instructions": instructions, "criteria": criteria}
    return state, {"entity_link": question}


def parse_choice(mention, candidates, provider, model, response, include_nil=False):
    if not isinstance(response, dict) or not isinstance(response.get("answers"), dict):
        raise ValueError(f"{provider} response has no answers object")
    answer = response["answers"].get("entity_link")
    if not isinstance(answer, dict) or not isinstance(answer.get("choice"), str):
        raise ValueError(f"{provider} response has no entity_link choice")
    choice = answer["choice"]
    valid = {candidate.qid for candidate in candidates} | {NO_CANDIDATE}
    if include_nil:
        valid.add('NIL')
    if choice not in valid:
        raise ValueError(f"{provider} returned QID outside frozen candidates: {choice}")
    status = DecisionStatus.NIL if choice == 'NIL' else DecisionStatus.NO_CANDIDATE if choice == NO_CANDIDATE else DecisionStatus.LINKED
    return DecisionResult(mention.id, status, choice if status == DecisionStatus.LINKED else None,
                          provider, model, response, {"choice": choice,
                                                     "confidence": answer.get("confidence"),
                                                     "probabilities": answer.get("probabilities"),
                                                     "probabilities_are_calibrated_for_catulo": False})
