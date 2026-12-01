"""Dry-run quotation and a transactional paid inference ledger."""
from contextlib import closing
from decimal import Decimal, ROUND_CEILING
import json
from pathlib import Path
import sqlite3

from ..decisions import parse_choice
from ..gpt_adapter import BudgetExceeded, QuotaUnavailable
from ..kev_adapter import CANDIDATE_ONLY, P1, decision_payload, p1_payload
from .hybrid import prompt, prompt_hash
from .storage import digest, utc_now


def _price(value):
    decimal = Decimal(str(value))
    if not decimal.is_finite() or decimal <= 0:
        raise ValueError("USD amounts and rates must be positive and finite")
    return decimal


def _units(value):
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def request(mention, candidates, model, config):
    max_output = config["max_output_tokens"]
    if type(max_output) is not int or max_output <= 0:
        raise ValueError("Output token cap must be a positive integer")
    choices = [c.qid for c in candidates] + ["NO_CANDIDATE"]
    if config.get("choice_prompt") != CANDIDATE_ONLY:
        choices.append("NIL")
    return {"model": model, "input": choice_text(mention, candidates, config), "reasoning": {"effort": "low"},
            "max_output_tokens": max_output, "store": False, "service_tier": "default",
            "text": {"format": {"type": "json_schema", "name": "entity_link_choice", "strict": True,
                                "schema": {"type": "object", "properties": {
                                    "choice": {"type": "string", "enum": choices}},
                                    "required": ["choice"], "additionalProperties": False}}}}


def choice_text(mention, candidates, config):
    if config.get("choice_prompt") == P1:
        return json.dumps(p1_payload(mention, candidates), ensure_ascii=False)
    if config.get("choice_prompt") == CANDIDATE_ONLY:
        return json.dumps(decision_payload(mention, candidates, allow_nil=False), ensure_ascii=False)
    return prompt(mention, candidates)


def _profiles(config):
    return tuple(_price(config[field]) for field in ("usd_per_million_input", "usd_per_million_output"))


def quote(payload, config):
    rates = _profiles(config)
    # Estimate conservatively with the serialized request bytes plus a framing allowance.
    inputs = len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 8192
    outputs = payload["max_output_tokens"]
    return inputs, outputs, _units(inputs * rates[0] + outputs * rates[1])


def precalculate(requests, config):
    unique = {digest(payload): payload for payload in requests}
    quotes = [quote(payload, config) for payload in unique.values()]
    return {"planned_requests": len(requests), "unique_requests": len(unique),
            "identical_requests": len(requests) - len(unique),
            "estimated_input_tokens": sum(q[0] for q in quotes), "max_output_tokens": sum(q[1] for q in quotes),
            "planning_usd": sum(q[2] for q in quotes) / 1_000_000, "exact_tokenization": False,
            "rates_basis": config["rates_basis"], "PAID_EXECUTION_AUTHORIZED": False, "BUDGET_USD": None}


class PaidDecider:
    include_nil = True

    def __init__(self, client, ledger, model, config, *, checkpoint=None):
        if config.get("PAID_EXECUTION_AUTHORIZED") is not True or config.get("BUDGET_USD") is None:
            raise PermissionError("The EJS2027 campaign has no authorized API budget")
        self.limit = int(_price(config["BUDGET_USD"]) * 1_000_000)
        if self.limit <= 0:
            raise ValueError("Budget must authorize at least one microdollar")
        _profiles(config)
        self.config, self.model, self.client = config, model, client
        self.include_nil = config.get("choice_prompt") != CANDIDATE_ONLY
        self.checkpoint = checkpoint
        self.ledger = Path(ledger)
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.ledger)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS calls ("
                       "request TEXT PRIMARY KEY, status TEXT NOT NULL, microusd INTEGER NOT NULL, "
                       "payload_sha256 TEXT NOT NULL, at_utc TEXT NOT NULL, response TEXT)")

    def decide(self, mention, candidates):
        payload = request(mention, candidates, self.model, self.config)
        key = digest(payload)
        _, _, estimate = quote(payload, self.config)
        with closing(sqlite3.connect(self.ledger, timeout=30)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                cached = db.execute("SELECT status, microusd, response FROM calls WHERE request=?", (key,)).fetchone()
                if cached:
                    status, amount, raw = cached
                    if status == "received":
                        return self._parse(mention, candidates, json.loads(raw), key, amount, True)
                    if status != "rejected_quota" or self.config.get("retry_rejected_quota") is not True:
                        raise RuntimeError(f"Existing request is {status}; inspect the ledger before reconciling")
                    db.execute("DELETE FROM calls WHERE request=?", (key,))
                committed = db.execute("SELECT COALESCE(SUM(microusd), 0) FROM calls").fetchone()[0]
                if committed + estimate > self.limit:
                    raise BudgetExceeded("The new campaign budget does not cover this request")
                db.execute("INSERT INTO calls VALUES(?,?,?,?,?,NULL)",
                           (key, "reserved", estimate, prompt_hash(payload["input"]), utc_now()))
            if self.checkpoint is not None:
                self.checkpoint()
            try:
                raw = self.client.responses.create(**payload).model_dump(mode="json")
            except Exception as exc:
                if getattr(exc, "code", None) in ("credit_balance_exhausted", "insufficient_quota"):
                    with db:
                        db.execute("UPDATE calls SET status='rejected_quota',microusd=0 WHERE request=?", (key,))
                    raise QuotaUnavailable("API credit is unavailable") from None
                # Uncertain billing stays reserved and cannot trigger an automatic duplicate.
                raise
            usage = raw.get("usage") or {}
            i_rate, o_rate = _profiles(self.config)
            inputs, outputs = usage.get("input_tokens"), usage.get("output_tokens")
            amount = estimate
            if all(type(t) is int and t >= 0 for t in (inputs, outputs)):
                amount = _units(inputs * i_rate + outputs * o_rate)
            with db:
                db.execute("UPDATE calls SET status='received', microusd=?, response=? WHERE request=?",
                           (amount, json.dumps(raw), key))
            if self.checkpoint is not None:
                self.checkpoint()
        return self._parse(mention, candidates, raw, key, amount, False)

    def choice_payload(self, mention, candidates):
        return json.loads(choice_text(mention, candidates, self.config))

    def _parse(self, mention, candidates, raw, key, amount, cached):
        from dataclasses import replace
        if raw.get("status") != "completed":
            raise ValueError("API response was incomplete; see the ledger")
        content = "".join(c["text"] for item in raw.get("output", []) if item.get("type") == "message"
                          for c in item.get("content", []) if c.get("type") == "output_text")
        choice = json.loads(content)["choice"]
        result = parse_choice(mention, candidates, "openai", self.model,
                              {"answers": {"entity_link": {"choice": choice}}}, include_nil=self.include_nil)
        metadata = {**result.metadata, "cache_hit": cached, "charge_event": key,
                    "cost_usd": 0.0 if cached else amount / 1_000_000}
        return replace(result, raw_response=raw, metadata=metadata)
