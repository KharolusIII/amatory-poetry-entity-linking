"""Open decision hybrids over one frozen candidate set."""
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from .contracts import Candidate, DecisionStatus, LinkingDecision, Mention, RankedCandidate
from .decisions import DecisionResult
from .labse import ThresholdPolicy


def candidate_fingerprint(candidates):
    payload = json.dumps([asdict(c) for c in candidates], sort_keys=True, ensure_ascii=False)
    return sha256(payload.encode("utf-8")).hexdigest()


class GeoFallbackPolicy:
    """Only tag externally reviewed QID relations; never infer from demonyms."""
    def __init__(self, enabled=False, relations=None):
        self.enabled = enabled
        self.relations = relations or {}

    def apply(self, candidates):
        if not self.enabled:
            return tuple(candidates)
        result = []
        for candidate in candidates:
            relation = self.relations.get(candidate.qid)
            if relation is None:
                result.append(candidate)
                continue
            origin_qid, relation_name = relation
            if relation_name != "related_geography":
                raise ValueError("Unsupported fallback relation")
            result.append(replace(candidate, fallback=True,
                                  fallback_origin_qid=origin_qid,
                                  fallback_relation=relation_name))
        return tuple(result)


@dataclass(frozen=True)
class UncertaintyPolicy:
    min_score: float
    min_margin: float

    def needs_second_model(self, ranked):
        if not ranked:
            return False
        margin = ranked[0].score - ranked[1].score if len(ranked) > 1 else float("inf")
        return ranked[0].score < self.min_score or margin < self.min_margin


@dataclass(frozen=True)
class ExperimentRecord:
    mention_id: str
    poem_id: str
    variant: str
    snapshot_sha256: str
    route: str
    qid: str | None
    status: DecisionStatus
    ranked: tuple[RankedCandidate, ...]
    primary_score: float | None
    secondary: DecisionResult | None
    latency_ms: float
    resources: dict
    models: tuple[str, ...]


def _record(mention, variant, candidates, route, primary, secondary, elapsed, resources, models):
    outcome = secondary if secondary is not None else primary
    if outcome.qid is not None and outcome.qid not in {c.qid for c in candidates}:
        raise ValueError("Decision QID is outside frozen candidates")
    return ExperimentRecord(mention.id, mention.poem_id, variant, candidate_fingerprint(candidates),
                            route, outcome.qid, outcome.status, tuple(primary.ranked) if primary else (),
                            primary.ranked[0].score if primary and primary.ranked else None,
                            secondary, elapsed * 1000, dict(resources or {}), tuple(models))


def _checked_second(secondary, mention, shortlist):
    result = secondary.decide(mention, shortlist)
    if result.qid is not None and result.qid not in {c.qid for c in shortlist}:
        raise ValueError("Second model selected outside its shortlist")
    return result


class HybridRerank:
    def __init__(self, primary, secondary, top_k=5, threshold=0.3):
        if top_k < 1:
            raise ValueError("top_k must be positive")
        self.primary, self.secondary, self.top_k = primary, secondary, top_k
        self.policy = ThresholdPolicy(threshold)

    def run(self, mention, candidates, resources=None):
        start = perf_counter()
        candidates = tuple(candidates)
        ranked = tuple(self.primary.rank(mention, candidates))
        primary = self.policy.decide(mention, ranked)
        shortlist = tuple(r.candidate for r in ranked[:self.top_k])
        secondary = _checked_second(self.secondary, mention, shortlist) if shortlist else None
        return _record(mention, "labse_kev_rerank", candidates,
                       "second_model_always" if secondary else "no_candidates", primary, secondary,
                       perf_counter() - start, resources, (self.primary.name, "kev" if secondary else ""))


class HybridCascade:
    def __init__(self, primary, secondary, uncertainty, top_k=5, threshold=0.3):
        if top_k < 1:
            raise ValueError("top_k must be positive")
        self.primary, self.secondary, self.uncertainty, self.top_k = primary, secondary, uncertainty, top_k
        self.policy = ThresholdPolicy(threshold)

    def run(self, mention, candidates, resources=None):
        start = perf_counter()
        candidates = tuple(candidates)
        ranked = tuple(self.primary.rank(mention, candidates))
        primary = self.policy.decide(mention, ranked)
        delegate = self.uncertainty.needs_second_model(ranked)
        secondary = _checked_second(self.secondary, mention, tuple(r.candidate for r in ranked[:self.top_k])) if delegate else None
        route = "second_model_uncertain" if delegate else "primary_only"
        return _record(mention, "labse_kev_cascade", candidates, route, primary, secondary,
                       perf_counter() - start, resources, (self.primary.name,) + (("kev",) if delegate else ()))


def load_variant_matrix(path):
    matrix = json.loads(Path(path).read_text(encoding="utf-8"))
    names = {item["name"] for item in matrix["variants"]}
    if names != {"labse", "kev", "labse_kev_rerank", "labse_kev_cascade"}:
        raise ValueError("Variant matrix is incomplete")
    if matrix.get("commercial_enabled") is not False:
        raise ValueError("Commercial providers must stay disabled")
    return matrix


def run_variant(name, mention, candidates, primary, secondary, config, resources=None,
                geographic_relations=None):
    """Call explicitly with injected models; configs never load a model."""
    candidates = GeoFallbackPolicy(config.get("fallback_geographic", False), geographic_relations).apply(candidates)
    if name == "labse_kev_rerank":
        return HybridRerank(primary, secondary, config["top_k"], config["threshold"]).run(mention, candidates, resources)
    if name == "labse_kev_cascade":
        uncertainty = UncertaintyPolicy(config["min_score"], config["min_margin"])
        return HybridCascade(primary, secondary, uncertainty, config["top_k"], config["threshold"]).run(mention, candidates, resources)
    start = perf_counter()
    if name == "labse":
        ranked = tuple(primary.rank(mention, candidates))
        decision = ThresholdPolicy(config["threshold"]).decide(mention, ranked)
        return _record(mention, name, candidates, "primary_only", decision, None,
                       perf_counter() - start, resources, (primary.name,))
    if name == "kev":
        result = secondary.decide(mention, candidates)
        return _record(mention, name, candidates, "second_model_only", None, result,
                       perf_counter() - start, resources, ("kev",))
    raise ValueError("Unknown variant")


def write_experiment_records(path, records):
    """Persist all scores, routes and raw second-model responses as JSONL."""
    from enum import Enum
    def convert(value):
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, tuple):
            return [convert(item) for item in value]
        if isinstance(value, dict):
            return {key: convert(item) for key, item in value.items()}
        if hasattr(value, "__dataclass_fields__"):
            return convert(asdict(value))
        return value
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(convert(record), ensure_ascii=False, sort_keys=True) + "\n"
                            for record in records), encoding="utf-8")


def candidate_order_sensitivity(name, mention, candidates, primary, secondary, config):
    """Run the same variant in original and reversed order using injected models."""
    original = run_variant(name, mention, tuple(candidates), primary, secondary, config)
    reversed_order = run_variant(name, mention, tuple(reversed(candidates)), primary, secondary, config)
    return {"original_qid": original.qid, "reversed_qid": reversed_order.qid,
            "changed": (original.qid, original.status) != (reversed_order.qid, reversed_order.status)}
