"""Official Kev SystemOne HTTP adapter; disabled until explicitly enabled."""
import json
import os
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
from .contracts import DecisionStatus
from .decisions import DecisionResult, choice_question, parse_choice

CHECKPOINTS = {
    "kev-0.8b": "jaredpalmer/kev-0.8b@v1.0",
    "kev-4b": "jaredpalmer/kev-4b@v1.0",
    "kev-9b": "jaredpalmer/kev-9b@v1.0",
    "kev-27b": "jaredpalmer/kev-27b@v1.0",
}

P1 = "P1_generic_v1"
CANDIDATE_ONLY = "P2_candidate_only_v1"
LIST_INSTRUCTIONS = (
    "Choose the listed Wikidata item that refers to the marked mention in context. "
    "Return NO_CANDIDATE if none of these items fits or the list does not allow an identification. "
    "Decide only whether a listed item fits the mention."
)
P1_INSTRUCTIONS = (
    "Choose the listed Wikidata item that refers to the marked mention in context. "
    "Use NO_CANDIDATE when no listed item fits or the list does not allow an identification. "
    "Use NIL only if there is independent evidence that the referent has no suitable item "
    "under the linking policy. Absence from this list alone is not evidence for NIL."
)


def p1_payload(mention, candidates):
    return decision_payload(mention, candidates, allow_nil=True)


def decision_payload(mention, candidates, *, allow_nil):
    context = mention.context.replace("<mention>", "⟦").replace("</mention>", "⟧")
    state = {"poem_id": mention.poem_id, "mention": mention.surface, "lemma": mention.lemma,
             "entity_type": mention.entity_type, "context": context}
    criteria = {
        **{c.qid: f"{c.labels[0]}: {c.descriptions[0] if c.descriptions else ''}" for c in candidates},
        "NO_CANDIDATE": "None of these items fits the mention or the available list is insufficient.",
    }
    if allow_nil:
        criteria["NIL"] = "Independent evidence supports no suitable Wikidata item under the linking policy."
    question = {"type": "choice", "instructions": P1_INSTRUCTIONS if allow_nil else LIST_INSTRUCTIONS,
                "criteria": criteria}
    return {"state": state, "questions": {"entity_link": question}}


class KevHttpTransport:
    def __init__(self, api_key=None):
        self.api_key = api_key

    def _headers(self):
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def get(self, url, timeout):
        with urlopen(Request(url, headers=self._headers()), timeout=timeout) as response:
            return json.load(response)

    def post(self, url, payload, timeout):
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", **self._headers()}
        with urlopen(Request(url, data=data, headers=headers), timeout=timeout) as response:
            return json.load(response)


class KevDecisionRanker:
    @classmethod
    def from_config(cls, path, *, enabled=False, transport=None):
        config = json.loads(Path(path).read_text(encoding="utf-8"))
        checkpoint = config["checkpoint"]
        if (config.get("provider") != "kev" or config.get("question_type") != "choice"
                or config.get("server_run") != CHECKPOINTS.get(checkpoint)):
            raise ValueError("Invalid Kev configuration")
        return cls(checkpoint, config["base_url"], enabled=enabled, transport=transport)

    def __init__(self, checkpoint="kev-0.8b", base_url="http://127.0.0.1:8009", *,
                 enabled=False, transport=None, timeout=20.0, api_key=None, include_nil=False, prompt=None):
        if checkpoint not in CHECKPOINTS:
            raise ValueError(f"Unknown Kev checkpoint: {checkpoint}")
        if not base_url.startswith(("http://127.0.0.1:", "http://localhost:")):
            raise ValueError("Kev adapter accepts only a local server URL")
        self.checkpoint = checkpoint
        self.base_url = base_url.rstrip("/")
        self.enabled = enabled
        self.transport = transport or KevHttpTransport(api_key or os.environ.get("KEV_API_KEY"))
        self.timeout = timeout
        self.include_nil = include_nil
        if prompt is not None and (prompt, include_nil) not in {(P1, True), (CANDIDATE_ONLY, False)}:
            raise ValueError("Decision prompt and NIL policy are incompatible")
        self.prompt = prompt

    def _call(self, method, path, payload=None):
        if not self.enabled:
            raise RuntimeError("Kev is disabled; explicitly enable a running local server")
        try:
            if method == "GET":
                return self.transport.get(self.base_url + path, self.timeout)
            return self.transport.post(self.base_url + path, payload, self.timeout)
        except (OSError, URLError) as exc:
            raise ConnectionError("Kev server unavailable. Start the official kev.serve with a supported device, then retry.") from exc

    def health(self):
        return self._call("GET", "/v1/models")

    def choice_payload(self, mention, candidates):
        if self.prompt == P1:
            return p1_payload(mention, candidates)
        if self.prompt == CANDIDATE_ONLY:
            return decision_payload(mention, candidates, allow_nil=False)
        state, questions = choice_question(mention, tuple(candidates), self.include_nil)
        return {"state": state, "questions": questions}

    def decide(self, mention, candidates):
        if not candidates and not self.include_nil:
            return DecisionResult(mention.id, DecisionStatus.NO_CANDIDATE, None, "kev", self.checkpoint,
                                  metadata={"reason": "retrieval_returned_no_candidates"})
        payload = self.choice_payload(mention, candidates)
        response = self._call("POST", "/v1/systemone", {
            "state": payload["state"], "model": "kev-latest", "questions": payload["questions"]})
        if self.prompt is not None and isinstance(response, dict) and response.get("truncated"):
            raise ValueError("Kev truncated the marked context")
        result = parse_choice(mention, candidates, "kev", self.checkpoint, response, self.include_nil)
        result.metadata["server_model"] = response.get("model")
        return result
