"""Evaluation requires human-validated gold; synthetic fixtures exercise formulas."""
from collections import defaultdict
from dataclasses import dataclass
from .contracts import DecisionStatus


@dataclass(frozen=True)
class GoldRecord:
    mention_id: str
    poem_id: str
    exact_qids: tuple[str, ...]
    validation_status: str
    nil_confirmed: bool = False
    related_geography_qids: tuple[str, ...] = ()

    def __post_init__(self):
        if self.validation_status != "HUMAN_VALIDATED":
            raise ValueError("Quality metrics require human-validated gold")
        if self.nil_confirmed == bool(self.exact_qids):
            raise ValueError("Gold needs exact QID(s) or confirmed NIL")
        if self.nil_confirmed and self.related_geography_qids:
            raise ValueError("Confirmed NIL cannot have geographic alternatives")


def evaluate_ner(gold_records, detected_ids):
    records = tuple(gold_records)
    if not records or any(g.validation_status != "HUMAN_VALIDATED" for g in records):
        raise ValueError("NER quality requires human-validated gold")
    gold, predicted = {g.mention_id for g in records}, set(detected_ids)
    tp = len(gold & predicted)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp,
            "fp": len(predicted - gold), "fn": len(gold - predicted)}


def evaluate_linking(gold, snapshots, outcomes, k=10):
    gold = tuple(gold)
    if not gold or k < 1:
        raise ValueError("Validated nonempty gold and positive k required")
    if len({g.mention_id for g in gold}) != len(gold):
        raise ValueError("Duplicate gold mention IDs")
    for record in gold:
        if record.validation_status != "HUMAN_VALIDATED":
            raise ValueError("Quality metrics require human-validated gold")
    if set(snapshots) != {g.mention_id for g in gold} or set(outcomes) != set(snapshots):
        raise ValueError("Snapshots/outcomes must align exactly with gold")
    by_poem = defaultdict(list)
    for record in gold:
        by_poem[record.poem_id].append(record)

    def calculate(items):
        exact_items = [g for g in items if g.exact_qids]
        found = 0
        strict = related = reciprocal = 0.0
        rank_evaluable = 0
        linked = abstained = nil_tp = nil_fp = nil_fn = 0
        for g in items:
            candidates = tuple(snapshots[g.mention_id])
            output = outcomes[g.mention_id]
            if output.qid is not None and output.qid not in {c.qid for c in candidates}:
                raise ValueError("Prediction QID outside frozen candidate snapshot")
            if output.status == DecisionStatus.LINKED:
                linked += 1
            if output.status in (DecisionStatus.ABSTAIN, DecisionStatus.NO_CANDIDATE):
                abstained += 1
            predicted_nil = output.status == DecisionStatus.NIL
            nil_tp += int(g.nil_confirmed and predicted_nil)
            nil_fp += int(not g.nil_confirmed and predicted_nil)
            nil_fn += int(g.nil_confirmed and not predicted_nil)
            if g.exact_qids:
                top = [c.qid for c in candidates[:k]]
                found += int(bool(set(top) & set(g.exact_qids)))
                ranked = tuple(getattr(output, "ranked", ()))
                if ranked:
                    rank_evaluable += 1
                    rank = next((i for i, r in enumerate(ranked, 1) if r.candidate.qid in g.exact_qids), None)
                    reciprocal += 1 / rank if rank else 0.0
                is_exact = output.qid in g.exact_qids
                strict += int(is_exact)
                selected = next((c for c in candidates if c.qid == output.qid), None)
                geo = (selected is not None and selected.fallback and
                       selected.fallback_relation == "related_geography" and
                       selected.fallback_origin_qid in g.exact_qids and
                       selected.qid in g.related_geography_qids)
                related += int(is_exact or geo)
        n = len(items)
        denom = len(exact_items)
        return {"n_mentions": n, "n_linkable_gold": denom,
                f"candidate_recall_at_{k}": found / denom if denom else 0.0,
                "accuracy_at_1_strict": strict / denom if denom else 0.0,
                "accuracy_at_1_related_geography": related / denom if denom else 0.0,
                "mrr": reciprocal / rank_evaluable if rank_evaluable else None,
                "n_rank_evaluable": rank_evaluable,
                "coverage": linked / n, "abstention_rate": abstained / n,
                "nil_precision": nil_tp / (nil_tp + nil_fp) if nil_tp + nil_fp else 0.0,
                "nil_recall": nil_tp / (nil_tp + nil_fn) if nil_tp + nil_fn else 0.0}

    return {"overall": calculate(gold),
            "by_poem": {poem_id: calculate(items) for poem_id, items in sorted(by_poem.items())}}
