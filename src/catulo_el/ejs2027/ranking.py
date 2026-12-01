"""Record independent LaBSE signals and score full candidate rankings."""
from dataclasses import asdict, dataclass
from itertools import product
from math import fsum, isfinite
from pathlib import Path
from time import perf_counter

from ..contracts import RankedCandidate
from ..labse import LaBSERanker, ThresholdPolicy, _dot, _normalize
from .entity_types import project_type
from .metrics import aggregate, evaluate_rows
from .storage import digest, read_json, write_json

SIGNALS = ("embedding", "type", "string", "latin", "history")


@dataclass(frozen=True)
class Signals:
    qid: str
    embedding: float | None
    type: float
    string: float
    latin: float
    historical_overlap: float | None


class LaBSESignals:
    def __init__(self, *, encoder=None, model_path=None, device="cpu", similarity=None, type_view="exact"):
        tick = perf_counter()
        if encoder is None:
            if not model_path or not Path(model_path).is_dir():
                raise ValueError("Provide a local LaBSE checkpoint")
            from sentence_transformers import SentenceTransformer
            encoder = SentenceTransformer(str(model_path), device=device, local_files_only=True)
        self.initialization_seconds = perf_counter() - tick
        self.ranker = LaBSERanker(encoder=encoder, similarity=similarity)
        self.encoder = encoder
        self.type_view = type_view

    @staticmethod
    def _mention_text(mention):
        if mention.context is None:
            raise ValueError("LaBSE requires a context")
        return f"{mention.surface} . {mention.context}"

    @staticmethod
    def _description(candidate):
        return candidate.descriptions[0] if candidate.descriptions else ""

    @classmethod
    def _candidate_text(cls, candidate):
        return f"{candidate.labels[0]} : {cls._description(candidate)}"

    def prime(self, mentions, pools, *, batch_size=32):
        text = dict.fromkeys(self._mention_text(m) for m in mentions if pools[m.id])
        text.update(dict.fromkeys(self._candidate_text(c) for m in mentions for c in pools[m.id]))
        texts = [t for t in text if t not in self.ranker._vectors]
        if texts:
            vectors = self.encoder.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                          show_progress_bar=False)
            self.ranker._vectors.update((t, _normalize(v)) for t, v in zip(texts, vectors, strict=True))
        return len(texts)

    def features(self, mention, candidates):
        if not candidates:
            return ()
        context = self.ranker._encode(self._mention_text(mention))
        features = []
        for c in candidates:
            embedding = self.ranker._encode(self._candidate_text(c))
            if len(context) != len(embedding):
                raise ValueError("Embedding dimensions differ")
            cosine = max(-1.0, min(1.0, _dot(context, embedding)))
            overlap = None
            if (mention.author == "Catulo" and c.birth_year is not None and c.death_year is not None
                    and c.birth_year <= c.death_year):
                overlap = min(-54, c.death_year) - max(-84, c.birth_year)
            features.append(Signals(c.qid, cosine, self.ranker._type_score(project_type(mention.entity_type, self.type_view), c.p31),
                                    self.ranker._string_score(mention, c),
                                    self.ranker._latin_bonus(self._description(c)), overlap))
        return tuple(features)


def score_features(features, weights, history):
    if set(weights) != set(SIGNALS) or any(not isfinite(v) or v < 0 for v in weights.values()):
        raise ValueError("Invalid LaBSE weights")
    if history["mode"] not in {"legacy", "off"} or not all(isfinite(history[k]) for k in ("missing", "out_of_period")):
        raise ValueError("Invalid chronology configuration")
    results = []
    for row in features:
        if (row.embedding is not None and not -1 <= row.embedding <= 1
                or not 0 <= row.type <= 1 or not 0 <= row.string <= 1.05 or not 0 <= row.latin <= 1
                or row.historical_overlap is not None and not isfinite(row.historical_overlap)):
            raise ValueError(f"Invalid score scale for {row.qid}")
        if history["mode"] == "off":
            chronology = 0.0
        elif row.historical_overlap is None:
            chronology = history["missing"]
        elif row.historical_overlap <= 0:
            chronology = history["out_of_period"]
        else:
            chronology = min(row.historical_overlap / 30, 1.0) * 0.3
        numbers = (row.embedding or 0.0, row.type, row.string, row.latin, chronology)
        results.append((row.qid, fsum(weight * x for weight, x in zip((weights[s] for s in SIGNALS), numbers))))
    return tuple(sorted(results, key=lambda pair: -pair[1]))


def materialize(features, candidates, config):
    qids = [c.qid for c in candidates]
    if qids != [row.qid for row in features] or len(qids) != len(set(qids)):
        raise ValueError("Features do not match the retrieved ordered candidates")
    candidates_by_qid = {c.qid: c for c in candidates}
    return tuple(RankedCandidate(candidates_by_qid[qid], score, i)
                 for i, (qid, score) in enumerate(score_features(features, config["weights"], config["history"]), 1))


def rank_outcomes(rows, pools, features, config):
    results = {}
    threshold = ThresholdPolicy(config["threshold"])
    for row in rows:
        m = row.mention
        ranked = materialize(features[m.id], pools[m.id], config)
        decision = threshold.decide(m, ranked)
        qids = [r.candidate.qid for r in ranked]
        results[m.id] = {"retrieved": [c.qid for c in pools[m.id]], "ranked": qids,
                         "offered": qids, "status": decision.status.value, "qid": decision.qid}
    return results


def _grid(config, omitted):
    base = config["ranker"]
    non_temporal = tuple(key for key in SIGNALS if key != "history")
    total = fsum(base["weights"][key] for key in non_temporal)
    histories = config["history_grid"][:1] if omitted == "history" else config["history_grid"]
    for profile, history, threshold in product(config["weight_profiles"], histories, config["threshold_grid"]):
        weights = {k: base["weights"][k] * profile[k] for k in SIGNALS}
        if omitted:
            weights[omitted] = 0
        scale = total / fsum(weights[k] for k in non_temporal)
        for key in non_temporal:
            weights[key] *= scale
        yield {"weights": weights, "history": history, "threshold": threshold}


def calibrate(rows, pools, features, policy, roles, config):
    """Fit on development, pick a finalist on selection, then score it once on held-out poems."""
    groups = {role: [r for r in rows if roles[r.mention.poem_id] == role]
              for role in ("development", "selection", "held_out_evaluation")}
    if any(not group for group in groups.values()):
        raise ValueError("Every split must be represented")

    def score(subset, setting):
        return aggregate(evaluate_rows(subset, rank_outcomes(subset, pools, features, setting), policy))

    def objective(result):
        if result["accuracy"] is None:
            raise ValueError("No evaluable references in calibration split")
        return result["accuracy"], result["mrr"] or 0

    historical, calibrated = {}, {}
    for omitted in (None, *SIGNALS):
        label = omitted or "complete"
        baseline = config["ranker"]
        weights = dict(baseline["weights"])
        if omitted:
            weights[omitted] = 0
        fixed = {**baseline, "weights": weights}
        historical[label] = {"setting": fixed, "selection": score(groups["selection"], fixed)}
        fitted = max(((objective(metrics), setting, metrics) for setting in _grid(config, omitted)
                      for metrics in [score(groups["development"], setting)]), key=lambda result: result[0])
        calibrated[label] = {"setting": fitted[1], "development": fitted[2],
                             "selection": score(groups["selection"], fitted[1])}
    finalist = max(calibrated, key=lambda label: objective(calibrated[label]["selection"]))
    return {"fixed": historical, "recalibrated": calibrated, "finalist": finalist,
            "held_out": score(groups["held_out_evaluation"], calibrated[finalist]["setting"]),
            "scope": ("exploratory_reuse_of_previously_examined_FIRST50"
                      if config.get("reference_version") == "FIRST50_DEV"
                      else "exploratory_reuse_of_previously_examined_FULL690")}


def write_features(path, features, provenance):
    data = {"provenance": provenance, "signals": {k: [asdict(x) for x in v] for k, v in features.items()}}
    write_json(path, {"sha256": digest(data), **data})


def read_features(path, expected_provenance=None):
    data = read_json(path)
    checksum = data.pop("sha256")
    if digest(data) != checksum:
        raise ValueError("Feature artifact hash mismatch")
    if expected_provenance is not None and data["provenance"]["input_sha256"] != expected_provenance:
        raise ValueError("Features were generated from different contexts or candidates")
    return {mid: tuple(Signals(**row) for row in values) for mid, values in data["signals"].items()}, data["provenance"]
