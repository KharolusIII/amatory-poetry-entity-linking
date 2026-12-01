"""Decision routes, positional controls and offline cascade calibration."""
from dataclasses import dataclass
from itertools import product
import json
from hashlib import sha256
from math import isfinite
import random
from time import perf_counter, process_time

from ..decisions import choice_question
from ..labse import ThresholdPolicy
from .metrics import aggregate, evaluate_rows


@dataclass(frozen=True)
class Cascade:
    min_score: float = 0.3
    min_margin: float = 0.05
    min_ranked: int = 1
    delegate_abstention: bool = True

    def __post_init__(self):
        if not isfinite(self.min_score) or not isfinite(self.min_margin) or self.min_margin < 0 or self.min_ranked < 1:
            raise ValueError("Invalid cascade thresholds")

    def delegates(self, scores, abstained):
        if not scores:
            return True
        margin = scores[0] - scores[1] if len(scores) > 1 else float("inf")
        return (len(scores) < self.min_ranked or scores[0] < self.min_score
                or margin < self.min_margin or self.delegate_abstention and abstained)


def ordered(pool, order, seed=None):
    pool = tuple(pool)
    if order == "original":
        return pool
    if order == "reverse":
        return pool[::-1]
    if order == "shuffle" and seed is not None:
        shuffled = list(pool)
        random.Random(seed).shuffle(shuffled)
        return tuple(shuffled)
    raise ValueError("Supply original, reverse, or shuffle with a seed")


def prompt(mention, candidates, include_nil=True, *, legacy_nil_instruction=False):
    state, questions = choice_question(mention, candidates, include_nil,
                                       legacy_nil_instruction=legacy_nil_instruction)
    return json.dumps({"state": state, "questions": questions}, ensure_ascii=False)


def prompt_hash(text):
    return sha256(text.encode("utf-8")).hexdigest()


def decision_prompt_hash(mention, offered, decider):
    payload = getattr(decider, "choice_payload", None)
    if payload is not None:
        return prompt_hash(json.dumps(payload(mention, offered), ensure_ascii=False))
    return prompt_hash(prompt(mention, offered, getattr(decider, "include_nil", True)))


def decision_input(candidates, ranked, mode, shortlist_size, *, order="original", seed=None):
    if mode not in {"direct", "rerank", "cascade", "ranker"} or shortlist_size not in {5, 10, 15}:
        raise ValueError("Invalid mode or shortlist size")
    selection = tuple(candidates) if mode == "direct" else tuple(r.candidate for r in ranked[:shortlist_size])
    return ordered(selection, order, seed)


def execute(mention, candidates, ranked, decider, *, mode, shortlist_size=5, cascade=None,
            threshold=0.3, order="original", seed=None):
    started, cpu_started = perf_counter(), process_time()
    primary = ThresholdPolicy(threshold).decide(mention, ranked)
    offered = decision_input(candidates, ranked, mode, shortlist_size, order=order, seed=seed)
    delegate = mode in {"direct", "rerank"} or (
        mode == "cascade" and (cascade or Cascade()).delegates(
            [r.score for r in ranked], primary.status.value != "LINKED"))
    payload, metadata, usage, response_id = None, {}, {}, None
    include_nil = getattr(decider, "include_nil", True)
    if delegate and (offered or include_nil):
        payload = decision_prompt_hash(mention, offered, decider)
        if decider is None:
            raise ValueError("A decision adapter is required")
        chosen = decider.decide(mention, offered)
        if chosen.mention_id != mention.id:
            raise ValueError("Decision returned the wrong mention ID")
        if chosen.qid is not None and chosen.qid not in {c.qid for c in offered}:
            raise ValueError("Decision outside the actual shortlist")
        metadata = chosen.metadata
        usage = chosen.raw_response.get("usage") or {}
        response_id = chosen.raw_response.get("id")
        route = "second_model"
    else:
        chosen, route = primary, "primary_only"
        offered = tuple(r.candidate for r in ranked)
    return {"mention_id": mention.id, "qid": chosen.qid, "status": chosen.status.value,
            "retrieved": [c.qid for c in candidates], "ranked": [r.candidate.qid for r in ranked],
            "offered": [c.qid for c in offered], "route": route, "order": order, "seed": seed,
            "payload_group": payload, "latency_ms": (perf_counter() - started) * 1000,
            "cpu_ms": (process_time() - cpu_started) * 1000,
            "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
            "charge_event": response_id or metadata.get("charge_event"), "cost_usd": metadata.get("cost_usd"),
            "cache_hit": metadata.get("cache_hit")}


def position_sensitivity(mention, candidates, ranked, decider, seeds, *, shortlist_size=5):
    orders = [("original", None), ("reverse", None), *(("shuffle", seed) for seed in seeds)]
    results, used = [], {}
    for order, seed in orders:
        offered = decision_input(candidates, ranked, "rerank", shortlist_size, order=order, seed=seed)
        key = decision_prompt_hash(mention, offered, decider)
        cached = key in used
        if not cached:
            used[key] = execute(mention, candidates, ranked, decider, mode="rerank",
                                shortlist_size=shortlist_size, order=order, seed=seed)
        result = dict(used[key], order=order, seed=seed, duplicate_payload=cached)
        if cached:
            result.update(cache_hit=True, latency_ms=None, cpu_ms=None, cost_usd=None,
                          input_tokens=None, output_tokens=None)
        results.append(result)
    return results


def simulate_cascade(primary, reranked, scores, rule):
    delegate = rule.delegates(scores, primary["status"] != "LINKED")
    return dict(reranked if delegate else primary, route="second_model" if delegate else "primary_only")


def calibrate_cascade(rows, primary, rerank, scores, policy, roles, grid, *, seed=20261117, replicates=10_000):
    keys = ("min_score", "min_margin", "min_ranked", "delegate_abstention")
    groups = {role: [r for r in rows if roles[r.mention.poem_id] == role]
              for role in ("development", "selection", "held_out_evaluation")}
    if any(not group for group in groups.values()):
        raise ValueError("Every cascade split must be represented")

    def evaluate(subset, rule):
        outcomes = {r.mention.id: simulate_cascade(primary[r.mention.id], rerank[r.mention.id],
                                                   scores[r.mention.id], rule) for r in subset}
        report = evaluate_rows(subset, outcomes, policy)
        baseline = evaluate_rows(subset, primary, policy)
        pairs = [(a, b) for a, b in zip(baseline, report, strict=True) if a["scored"] and b["scored"]]
        if not pairs:
            raise ValueError("Cascade split has no complete pairs")
        gained = sum(not a["correct"] and b["correct"] for a, b in pairs)
        lost = sum(a["correct"] and not b["correct"] for a, b in pairs)
        delegated = [b for _, b in pairs if b["route"] == "second_model"]
        # This is gross projected computation on the historical inputs, before cache reuse.
        costs = [r["cost_usd"] for r in delegated]
        cost = sum(costs) if all(c is not None for c in costs) else None
        return {**aggregate(report), "delegated": len(delegated),
                "delegation_rate": len(delegated) / len(pairs), "gained": gained, "lost": lost,
                "projected_cost_before_cache_usd": cost,
                "projected_cost_per_net_gain_usd": cost / (gained - lost) if cost is not None and gained > lost else None}

    trial = []
    for values in product(*(grid[key] for key in keys)):
        rule = Cascade(**dict(zip(keys, values)))
        result = evaluate(groups["development"], rule)
        if result["delegation_rate"] <= grid["max_delegation"]:
            trial.append((rule, result))
    if not trial:
        return {"finalist": None, "reason": "No rule meets the development delegation limit"}
    candidates = {}
    for cap in grid["development_delegation_limits"]:
        viable = [item for item in trial if item[1]["delegation_rate"] <= cap]
        if viable:
            rule, result = max(viable, key=lambda item: (item[1]["accuracy"], -item[1]["delegation_rate"]))
            candidates[rule] = result
    selected = [(rule, dev, evaluate(groups["selection"], rule)) for rule, dev in candidates.items()]
    viable = [item for item in selected if item[2]["delegation_rate"] <= grid["max_delegation"]]
    if not viable:
        return {"finalist": None, "reason": "No finalist meets the selection delegation limit"}
    rule, dev, selection = max(viable, key=lambda x: (x[2]["accuracy"], -x[2]["delegation_rate"]))
    held_out = groups["held_out_evaluation"]
    before = evaluate_rows(held_out, rerank, policy)
    simulated = {r.mention.id: simulate_cascade(primary[r.mention.id], rerank[r.mention.id], scores[r.mention.id], rule)
                 for r in held_out}
    after = evaluate_rows(held_out, simulated, policy)
    from .statistics import paired_poems
    comparison = paired_poems(((a["poem_id"], a["correct"], b["correct"]) for a, b in zip(before, after, strict=True)
                               if a["scored"] and b["scored"]), seed=seed, replicates=replicates)
    return {"finalist": vars(rule), "development": dev, "selection": selection,
            "held_out": evaluate(held_out, rule), "held_out_rerank": aggregate(before),
            "paired_rerank_vs_cascade": comparison,
            "scope": "exploratory_reuse_of_previously_examined_FULL690"}
