"""Optional Laya multilingual Agent adapter; no implicit checkpoint download."""
import json
from pathlib import Path
from .contracts import DecisionStatus
from .decisions import DecisionResult, choice_question, parse_choice

CHECKPOINT = "convaiinnovations/laya-multilingual"


class LayaMultilingualDecisionRanker:
    @classmethod
    def from_config(cls, path, *, agent=None, allow_model_load=False):
        config = json.loads(Path(path).read_text(encoding="utf-8"))
        if (config.get("provider") != "laya" or config.get("question_type") != "choice"
                or config.get("checkpoint") != CHECKPOINT):
            raise ValueError("Invalid Laya configuration")
        return cls(agent, allow_model_load=allow_model_load, checkpoint=CHECKPOINT)

    def __init__(self, agent=None, *, allow_model_load=False, checkpoint=CHECKPOINT, include_nil=False):
        if agent is None and not allow_model_load:
            raise ValueError("Laya checkpoint loading requires explicit allow_model_load")
        self.agent = agent
        self.allow_model_load = allow_model_load
        self.checkpoint = checkpoint
        self.include_nil = include_nil

    def _agent(self):
        if self.agent is None:
            try:
                import laya
            except ImportError as exc:
                raise ImportError("Install the optional laya extra in an isolated environment") from exc
            self.agent = laya.Agent(self.checkpoint)
        return self.agent

    def decide(self, mention, candidates):
        if not candidates and not self.include_nil:
            return DecisionResult(mention.id, DecisionStatus.NO_CANDIDATE, None, "laya", self.checkpoint,
                                  metadata={"reason": "retrieval_returned_no_candidates"})
        state, questions = choice_question(mention, tuple(candidates), self.include_nil)
        response = self._agent().predict(state, questions)
        return parse_choice(mention, candidates, "laya", self.checkpoint, response, self.include_nil)
