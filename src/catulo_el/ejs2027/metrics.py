"""Stage-aware EL evaluation across reference policies and slices."""
from collections import Counter, defaultdict
from math import fsum

from .references import QID, accepted_targets

K = (1, 5, 10, 15, 30, 50)


def _ratio(numerator, count):
    return numerator / count if count else None


def evaluate_rows(rows, outcomes, policy, *, slices_by_id=None):
    reports = []
    for row in rows:
        m = row.mention
        gold, targets = accepted_targets(row, policy)
        result = outcomes.get(m.id)
        labels = set(row.groups) | set((slices_by_id or {}).get(m.id, ()))
        if row.status == "NIL":
            labels.add("NIL")
        if len(targets) > 1:
            labels.add("multiple_accepted_qids")
        base = {"mention_id": m.id, "poem_id": m.poem_id, "entity_type": m.entity_type,
                "reference_status": row.status,
                "gold": gold, "targets": list(targets), "groups": sorted(labels),
                "referent_id": (f"reviewed:{row.referent_id}" if row.referent_id else
                                f"singleton_qid:{targets[0]}" if len(targets) == 1 else None)}
        if result is None or gold is None:
            reason = "excluded" if row.status == "EXCLUDED" else "ineligible" if gold is None else "missing_prediction"
            reports.append({**base, "scored": False, "reason": reason})
            continue
        retrieved, ranked, offered = result["retrieved"], result["ranked"], result["offered"]
        status, qid = result["status"], result["qid"]
        if status not in {"LINKED", "NIL", "NO_CANDIDATE", "ABSTAIN"}:
            raise ValueError(f"Invalid prediction status for {m.id}")
        retrieved_set = set(retrieved)
        for sequence in (retrieved, ranked, offered):
            if sequence is not None and (len(sequence) != len(set(sequence)) or not set(sequence) <= retrieved_set
                                         or any(not QID.fullmatch(q) for q in sequence)):
                raise ValueError(f"Invalid candidate ordering for {m.id}")
        if (status == "LINKED" and qid not in offered) or (status != "LINKED" and qid is not None):
            raise ValueError(f"Prediction inconsistent with offered candidates for {m.id}")
        correct = status == gold and (gold == "NIL" or qid in targets)
        retrieved_hit = bool(retrieved_set.intersection(targets))
        offered_hit = bool(set(offered).intersection(targets))
        if correct:
            error = None
        elif gold == "NIL":
            error = "nil"
        elif not retrieved_hit:
            error = "retrieval"
        elif not offered_hit:
            error = "shortlist"
        else:
            error = "decider"
        candidate_rank = next((i for i, item in enumerate(retrieved, 1) if item in targets), None)
        rank = next((i for i, item in enumerate(ranked or (), 1) if item in targets), None)
        reports.append({**base, "scored": True, "correct": correct, "error": error, "status": status,
                        "qid": qid, "retrieved_count": len(retrieved), "offered_target": offered_hit,
                        "candidate_rank": candidate_rank, "rank_evaluable": ranked is not None,
                        "rank": rank, "payload_group": result.get("payload_group"),
                        "route": result.get("route"), "latency_ms": result.get("latency_ms"),
                        "input_tokens": result.get("input_tokens"), "output_tokens": result.get("output_tokens"),
                        "charge_event": result.get("charge_event"), "cost_usd": result.get("cost_usd"),
                        "cache_hit": result.get("cache_hit")})
    return reports


def aggregate(reports):
    rows = [r for r in reports if r["scored"]]
    n = len(rows)
    non_nil = [r for r in rows if r["gold"] == "LINKED"]
    rankable = [r for r in non_nil if r["rank_evaluable"]]
    offered = [r for r in non_nil if r["offered_target"]]
    statuses = Counter(r["status"] for r in rows)
    errors = Counter(r["error"] for r in rows if r["error"] is not None)
    correct = sum(r["correct"] for r in rows)
    linked_correct = sum(r["correct"] for r in non_nil)
    nil_count = n - len(non_nil)
    nil_correct = sum(r["correct"] for r in rows if r["gold"] == "NIL")
    result = {"requested": len(reports), "n": n, "correct": correct, "nil": nil_count,
              "missing_predictions": sum(r.get("reason") == "missing_prediction" for r in reports),
              "ineligible": sum(r.get("reason") == "ineligible" for r in reports),
              "excluded": sum(r.get("reason") == "excluded" for r in reports),
              "accuracy": _ratio(correct, n), "descriptive_small_sample": n < 30,
              "link_precision": _ratio(linked_correct, statuses["LINKED"]),
              "link_recall": _ratio(linked_correct, len(non_nil)),
              "link_f1": _ratio(2 * linked_correct, len(non_nil) + statuses["LINKED"]),
              "coverage": _ratio(statuses["LINKED"], n), "statuses": dict(statuses),
              "errors": {key: errors[key] for key in ("retrieval", "shortlist", "decider", "nil")},
              "conditional_accuracy": _ratio(sum(r["correct"] for r in offered), len(offered)),
              "mean_candidates": _ratio(sum(r["retrieved_count"] for r in rows), n),
              "candidate_coverage": _ratio(sum(r["retrieved_count"] > 0 for r in rows), n),
              "linkable": len(non_nil), "rank_evaluable": len(rankable),
              "nil_precision": _ratio(nil_correct, statuses["NIL"]),
              "nil_recall": _ratio(nil_correct, nil_count),
              "nil_f1": _ratio(2 * nil_correct, nil_count + statuses["NIL"]),
              "mrr": _ratio(fsum(1 / r["rank"] for r in rankable if r["rank"]), len(rankable))}
    for k in K:
        result[f"candidate_recall_at_{k}"] = _ratio(
            sum(r["candidate_rank"] is not None and r["candidate_rank"] <= k for r in non_nil), len(non_nil))
        result[f"ranking_recall_at_{k}"] = _ratio(
            sum(r["rank"] is not None and r["rank"] <= k for r in rankable), len(rankable))
    return result


def shortlist_coverage(reports, sizes):
    """Describe target availability in a full ranking, before a downstream decision."""
    eligible = [r for r in reports if r["scored"] and r["gold"] == "LINKED"]
    if any(not r["rank_evaluable"] for r in eligible):
        raise ValueError("Shortlist coverage requires the candidate rankings")
    n = len(eligible)
    available = sum(r["candidate_rank"] is not None for r in eligible)
    cuts, previous = {}, set()
    for size in sorted(set(sizes)):
        included = {r["mention_id"] for r in eligible if r["rank"] is not None and r["rank"] <= size}
        cuts[str(size)] = {"n": n, "available_in_candidates": available, "in_shortlist": len(included),
                           "recall": _ratio(len(included), n),
                           "lost_from_candidates": available - len(included),
                           "additional_ids": sorted(included - previous) if cuts else None}
        previous = included
    return cuts


def summarize(reports):
    poems, types, groups, payloads, referents = (defaultdict(list) for _ in range(5))
    for row in reports:
        poems[row["poem_id"]].append(row)
        types[row["entity_type"]].append(row)
        for label in row["groups"]:
            groups[label].append(row)
        if row.get("payload_group"):
            payloads[row["payload_group"]].append(row)
        if row.get("referent_id"):
            referents[row["referent_id"]].append(row)
    facets = {name: {label: aggregate(subset) for label, subset in sorted(data.items())}
              for name, data in (("by_poem", poems), ("by_type", types), ("subgroups", groups),
                                 ("by_payload", payloads), ("by_referent", referents))}
    focus = {p: f"Catulo_Carmen_{p}" for p in ("061", "062")}
    repeated = {key for key, records in payloads.items() if len(records) > 1}
    exclusions = {f"without_{p}": [r for r in reports if r["poem_id"] != value] for p, value in focus.items()}
    exclusions["without_061_062"] = [r for r in reports if r["poem_id"] not in focus.values()]
    exclusions["without_repeated_payloads"] = [r for r in reports if r.get("payload_group") not in repeated]
    exclusions["without_formulaic_annotations"] = [r for r in reports if "formulaic" not in r["groups"]]
    if "human:VALIDADA" in groups:
        exclusions["validated_only"] = groups["human:VALIDADA"]
    output = {"all": aggregate(reports), **facets, "sensitivity": {k: aggregate(v) for k, v in exclusions.items()}}
    for name in ("poem", "payload", "referent"):
        scores = [r["accuracy"] for r in facets[f"by_{name}"].values() if r["accuracy"] is not None]
        output[f"macro_{name}"] = {"groups": len(scores), "accuracy": _ratio(fsum(scores), len(scores))}
    return output
