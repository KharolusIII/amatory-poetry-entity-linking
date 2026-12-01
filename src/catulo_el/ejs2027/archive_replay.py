"""Compare references on an identical cohort of archived FULL690 decisions."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .historical import load_predictions, replay
from .metrics import aggregate, evaluate_rows
from .references import accepted_targets
from .reports import csv_table
from .storage import digest, read_json, utc_now, write_json


def position_replay(original, alternative):
    """Separate actual order changes from candidate changes and repeated payloads."""
    counts = Counter()
    for mid, before in original.items():
        after = alternative[mid]
        if not (before["payload_group"] and after["payload_group"]):
            counts["without_two_decider_payloads"] += 1
            continue
        first, second = before["offered"], after["offered"]
        changed = (before["status"], before["qid"]) != (after["status"], after["qid"])
        if set(first) != set(second):
            counts["different_candidate_sets"] += 1
        elif first != second:
            counts["effective_permutations"] += 1
            counts["decision_changes_on_permutations"] += changed
        elif before["payload_group"] == after["payload_group"]:
            counts["identical_payloads"] += 1
            counts["decision_changes_on_identical_payloads"] += changed
        else:
            counts["same_order_different_payloads"] += 1
    return dict(counts)


def _load_order(path, *, archive, original, variants, order, poems):
    expected = {(model, mid) for model in variants for mid in poems}
    if path.exists():
        payload = read_json(path)
        saved = payload["records"]
        if payload["sha256"] != digest(saved):
            raise ValueError(f"Archived checkpoint hash mismatch: {order}")
    elif (portable := archive / f"packed_{order}.json").is_file():
        payload = read_json(portable)
        if payload["sha256"] != digest(payload["records"]):
            raise ValueError(f"Portable prediction archive hash mismatch: {order}")
        saved = [row for row in payload["records"]
                 if (row["prediction"]["variant"], row["prediction"]["mention_id"]) in expected]
    else:
        def read(key):
            model, mid = key
            record = original.get((model, order), {}).get(mid)
            source = "bundled"
            if record is None:
                record = read_json(archive / "outputs" / model / order / f"{mid}.json")
                source = "full690"
            keep = ("variant", "order", "mention_id", "poem_id", "qid", "status", "ranked", "route")
            return {"source": source, "sha256": digest(record),
                    "prediction": {k: record[k] for k in keep if k in record}}

        with ThreadPoolExecutor(max_workers=24) as executor:
            saved = list(executor.map(read, sorted(expected)))
    by_model = {model: {} for model in variants}
    for row in saved:
        data = row["prediction"]
        model, mid = data["variant"], data["mention_id"]
        if ((model, mid) not in expected or mid in by_model[model]
                or data["order"] != order or data["poem_id"] != poems[mid]):
            raise ValueError(f"Archived prediction mismatch for {model}/{order}/{mid}")
        by_model[model][mid] = data
    if any(pool.keys() != poems.keys() for pool in by_model.values()):
        raise ValueError(f"Incomplete archived predictions for {order}")
    checksum = digest(saved)
    if not path.exists():
        write_json(path, {"records": saved, "sha256": checksum})
    return by_model, checksum


def compare_references(destination, *, evidence, archive, baseline, reviewed, reference, policy, pools, orders):
    """Only the reference changes. Require matched, complete historic predictions."""
    from .metrics import K

    destination, evidence, archive = map(Path, (destination, evidence, archive))
    baseline_policy = {"require_human": False, "fields": ["accepted"]}
    baseline_by_id = {row.mention.id: row for row in baseline}
    cohort = [r for r in reviewed if accepted_targets(r, policy)[0] is not None]
    if not cohort:
        raise ValueError("The selected policy has no scorable references")
    before = [baseline_by_id[r.mention.id] for r in cohort]
    mentions = {r.mention.id: r.mention for r in before}
    poems = {mid: m.poem_id for mid, m in mentions.items()}
    if any(row.mention.poem_id != poems[row.mention.id] for row in cohort):
        raise ValueError("Reference poem and frozen mention disagree")
    plan = read_json(evidence / "campaign_plan.json")
    variants = list(plan["primary"]) + [
        f"{model}_{mode}" for family in ("kev", "laya", "gpt")
        for model in plan[family] for mode in plan["decision_modes"]
    ]
    if not set(orders) <= set(plan["orders"]) or len(orders) != len(set(orders)):
        raise ValueError("Choose unique orders from the archived campaign")
    specification = {"schema": 1, "archive": str(archive.resolve()), "variants": variants,
                     "orders": list(orders), "poems": poems, "reference_sha256": reference["sha256"],
                     "reference_view": reference.get("reference_view"), "policy": policy}
    manifest_path = destination / "archive_manifest.json"
    if manifest_path.exists():
        if read_json(manifest_path) != specification:
            raise ValueError("Archive cohort or source changed. Choose a new output directory")
    else:
        write_json(manifest_path, specification)

    report_path = destination / "report.json"
    if report_path.exists() and all((destination / name).exists() for name in ("metrics.csv", "by_mention.csv")):
        return read_json(report_path)

    existing = load_predictions(evidence / "predicciones_original.jsonl")
    summary, detail, snapshots = [], [], {}
    original_outcomes, positional = {}, {}
    for order in sorted(orders, key=lambda v: plan["orders"].index(v)):
        print(f"Replaying {len(variants)} archived variants, {order}", flush=True)
        programs, snapshots[order] = _load_order(destination / f"archive_{order}.json",
                                                  archive=archive, original=existing,
                                                  variants=variants, order=order, poems=poems)
        for model in variants:
            outcomes = replay(cohort, pools, programs[model], model, order,
                              reference_rank=programs["labse"], historical_mentions=mentions)
            if order == "original":
                original_outcomes[model] = outcomes
            elif model in original_outcomes:
                positional[f"{model}/{order}"] = position_replay(original_outcomes[model], outcomes)
            old = evaluate_rows(before, outcomes, baseline_policy)
            new = evaluate_rows(cohort, outcomes, policy)
            a, b = aggregate(old), aggregate(new)
            if a["n"] != len(cohort) or b["n"] != len(cohort):
                raise ValueError(f"Incomplete paired comparison for {model}/{order}")
            identity = {"variant": model, "order": order}
            metrics = ("accuracy", "correct", "mrr", "nil_recall", "errors", "conditional_accuracy",
                       *(f"{stage}_recall_at_{k}" for stage in ("candidate", "ranking") for k in K))
            summary.append({**identity, "n": len(cohort),
                            **{f"old_{m}": a[m] for m in metrics}, **{f"human_{m}": b[m] for m in metrics},
                            "delta_correct": b["correct"] - a["correct"],
                            "gained": sum(not x["correct"] and y["correct"] for x, y in zip(old, new, strict=True)),
                            "lost": sum(x["correct"] and not y["correct"] for x, y in zip(old, new, strict=True))})
            for x, y in zip(old, new, strict=True):
                detail.append({**identity, "mention_id": y["mention_id"], "poem_id": y["poem_id"],
                               "prediction_status": y["status"], "prediction_qid": y["qid"],
                               "old_status": x["gold"], "old_qids": x["targets"], "old_correct": x["correct"],
                               "human_status": y["gold"], "human_qids": y["targets"], "human_correct": y["correct"]})
    result = {"reference": reference, "baseline": "SADIO_OPERATIONAL_V1/FULL690_FALLBACK_ON",
              "created_utc": utc_now(), "scope": "paired_archived_predictions", "orders": snapshots,
              "requested": len(reviewed), "scored": len(cohort), "variants": len(variants),
              "prediction_records": len(detail), "metrics": summary, "positional": positional}
    csv_table(destination / "metrics.csv", summary, immutable=False)
    csv_table(destination / "by_mention.csv", detail, immutable=False)
    write_json(report_path, result, immutable=False)
    return result
