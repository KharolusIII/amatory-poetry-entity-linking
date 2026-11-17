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
                 enabled=False, transport=None, timeout=20.0, api_key=None, include_nil=False):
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

    def decide(self, mention, candidates):
        if not candidates and not self.include_nil:
            return DecisionResult(mention.id, DecisionStatus.NO_CANDIDATE, None, "kev", self.checkpoint,
                                  metadata={"reason": "retrieval_returned_no_candidates"})
        state, questions = choice_question(mention, tuple(candidates), self.include_nil)
        response = self._call("POST", "/v1/systemone", {
            "state": state, "model": "kev-latest", "questions": questions})
        result = parse_choice(mention, candidates, "kev", self.checkpoint, response, self.include_nil)
        result.metadata["server_model"] = response.get("model")
        return result
