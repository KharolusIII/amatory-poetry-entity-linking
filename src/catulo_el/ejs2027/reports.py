"""Provisional tables and figures backed by mention-level decisions."""
from collections import Counter, defaultdict
import csv
import io
from math import fsum
from pathlib import Path
import platform
from statistics import median

from .metrics import K, evaluate_rows, summarize
from .statistics import holm, paired_poems
from .storage import digest, utc_now, write_bytes, write_json

PAIRS = (
    ("labse", "gpt-6-luna_rerank"),
    ("labse", "kev-9b_direct"),
    ("gpt-6-luna_direct", "gpt-6-luna_rerank"),
    ("kev-9b_direct", "kev-9b_rerank"),
    ("gpt-6-luna_rerank", "kev-9b_direct"),
)


def csv_table(path, rows, *, immutable=True):
    rows = list(rows)
    if not rows:
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fields, lineterminator="\n")
    writer.writeheader()
    from .storage import json_bytes
    writer.writerows({k: json_bytes(v).decode().strip() if isinstance(v, (dict, list)) else v
                      for k, v in row.items()} for row in rows)
    write_bytes(path, buffer.getvalue().encode("utf-8-sig"), immutable=immutable)


def resource_summary(outcomes):
    records = list(outcomes.values())
    latencies = [r["latency_ms"] for r in records if r.get("latency_ms") is not None]
    uncached = [r["latency_ms"] for r in records if r.get("latency_ms") is not None and r.get("cache_hit") is False]
    statuses = Counter(str(r.get("cache_hit")) for r in records)
    payloads = [r["payload_group"] for r in records if r.get("payload_group")]
    events = {}
    for r in records:
        if r.get("charge_event") and (r["charge_event"] not in events or r.get("cache_hit") is False):
            events[r["charge_event"]] = r
    costs = [r.get("cost_usd") for r in events.values()]
    known_cost = fsum(costs) if costs and all(c is not None for c in costs) else None
    return {"n": len(records), "recorded_latencies": len(latencies),
            "median_latency_ms": median(latencies) if latencies else None,
            "median_uncached_latency_ms": median(uncached) if uncached else None,
            "recorded_uncached_latencies": len(uncached),
            "sum_recorded_latency_ms": fsum(latencies) if latencies else None,
            "process_cpu_ms": fsum(r["cpu_ms"] for r in records if r.get("cpu_ms") is not None)
            if any(r.get("cpu_ms") is not None for r in records) else None,
            "decision_payloads": len(payloads), "unique_payloads": len(set(payloads)),
            "duplicate_payloads": len(payloads) - len(set(payloads)),
            "cache_true": statuses["True"], "cache_false": statuses["False"], "cache_unknown": statuses["None"],
            "unique_response_events": len(events),
            "known_input_tokens": sum(r.get("input_tokens") or 0 for r in events.values()) if events else None,
            "known_output_tokens": sum(r.get("output_tokens") or 0 for r in events.values()) if events else None,
            "accounted_usd": known_cost, "usd_per_mention": known_cost / len(records) if known_cost is not None else None,
            "delegation_rate": sum(r.get("route") == "second_model" for r in records) / len(records) if records else None}


def position_summary(mention_results, rows, policy):
    by_order = defaultdict(dict)
    for mid, results in mention_results.items():
        for result in results:
            label = result["order"] if result["seed"] is None else f"shuffle_{result['seed']}"
            by_order[label][mid] = result
    original = by_order.get("original", {})
    summary = {}
    for label, group in by_order.items():
        changes, effective, duplicates, statuses = Counter(), Counter(), Counter(), Counter()
        for row in rows:
            mid = row.mention.id
            if mid not in original or mid not in group:
                continue
            before, after = original[mid], group[mid]
            kind = row.mention.entity_type
            effective[kind] += before["offered"] != after["offered"]
            duplicates[kind] += bool(after.get("duplicate_payload"))
            changes[kind] += (before["status"], before["qid"]) != (after["status"], after["qid"])
            statuses[f"{before['status']}→{after['status']}"] += 1
        summary[label] = {"effective_permutations": dict(effective), "decisions_changed": dict(changes),
                          "reused_identical_payload": dict(duplicates), "status_transitions": dict(statuses),
                          "evaluation": summarize(evaluate_rows(rows, group, policy))}
    return summary


def _meta(reference, config, retriever, run_hash, created):
    return {"reference_version": reference["version"], "reference_sha256": reference["sha256"],
            "REFERENCE_STATUS": reference["REFERENCE_STATUS"], "config_sha256": digest(config),
            "retriever": retriever, "created_utc": created, "run_sha256": run_hash,
            "scope": config["evaluation_scope"]}


def write_report(destination, rows, outcomes, reference, policies, config, *, retriever, order="original",
                 pairs=PAIRS, figures=False, metadata=None, immutable=True):
    path = Path(destination)
    config_name = config["reference_policy"]
    comparison = {}
    for policy_name, policy in policies.items():
        for system, results in outcomes.items():
            metrics = evaluate_rows(rows, results, policy)
            comparison[(policy_name, system)] = metrics
    data = {"reference_sha256": reference["sha256"], "config": config, "retriever": retriever,
            "groups": {f"{policy}/{system}": summarize(values)
                       for (policy, system), values in comparison.items()},
            "resources": {model: resource_summary(values) for model, values in outcomes.items()},
            "environment": metadata or {"platform": platform.platform(), "python": platform.python_version()}}
    paired = {}
    for a, b in pairs:
        first = comparison.get((config_name, a))
        second = comparison.get((config_name, b))
        if not first or not second:
            continue
        trials = [(x["poem_id"], x["correct"], y["correct"]) for x, y in zip(first, second, strict=True)
                  if x["scored"] and y["scored"]]
        if trials:
            paired[f"{a} → {b}"] = paired_poems(trials, seed=config["seed"], replicates=config["bootstrap_replicates"])
    for field in ("cluster_permutation_micro_p", "cluster_permutation_macro_p", "mcnemar_exact_descriptive_p"):
        corrected = holm({label: pair[field] for label, pair in paired.items()})
        for label, value in corrected.items():
            paired[label][f"{field}_holm"] = value
    data["paired"] = paired
    data["bootstrap_accuracy"] = {}
    for system in outcomes:
        values = comparison[(config_name, system)]
        trials = [(r["poem_id"], r["correct"], r["correct"]) for r in values if r["scored"]]
        if trials:
            summary = paired_poems(trials, seed=config["seed"], replicates=config["bootstrap_replicates"])
            data["bootstrap_accuracy"][system] = summary["cluster_bootstrap_ci95"]["before_micro"]
    run_hash = digest({"outcomes": outcomes, "reference": reference["sha256"], "config": config,
                       "retriever": retriever, "order": order})
    info = _meta(reference, config, retriever, run_hash, utc_now())
    data["metadata"] = info
    write_json(path / "report.json", data, immutable=immutable)
    tables = defaultdict(list)
    for (policy, model), _ in comparison.items():
        result = data["groups"][f"{policy}/{model}"]
        stamped = {**info, "variant": model, "order": order, "policy": policy,
                   "fallback": policy in ("FULL690_FALLBACK_ON", "RELATIONAL_FALLBACK")}
        tables["global"].append({**stamped, **result["all"],
                                 **{f"macro_{g}": result[f"macro_{g}"]["accuracy"]
                                    for g in ("poem", "payload", "referent")}})
        for name in ("by_type", "by_poem", "by_payload", "by_referent", "subgroups", "sensitivity"):
            tables[name].extend({**stamped, "group": group, **metrics} for group, metrics in result[name].items())
    tables["paired"] = [{**info, "variant": label, "order": order, "policy": config_name,
                         "fallback": config_name in ("FULL690_FALLBACK_ON", "RELATIONAL_FALLBACK"), **metrics}
                        for label, metrics in paired.items()]
    tables["resources"] = [{**info, "variant": model, "order": order, "policy": config_name,
                             "fallback": config_name in ("FULL690_FALLBACK_ON", "RELATIONAL_FALLBACK"), **resource}
                            for model, resource in data["resources"].items()]
    for name, table in tables.items():
        csv_table(path / f"{name}.csv", table, immutable=immutable)
    if figures:
        plot_report(path, {k: data["groups"][f"{config_name}/{k}"] for k in outcomes}, info, immutable=immutable)
    return data


def plot_report(path, grouped, metadata, *, immutable=True):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels, rows = list(grouped), [r["all"] for r in grouped.values()]
    suffix = f"{metadata['REFERENCE_STATUS']} · {metadata['reference_version']}"
    figures = []
    fig, ax = plt.subplots(figsize=(9, max(3, 0.42 * len(labels) + 1.4)), layout="constrained")
    ax.barh(labels, [m["accuracy"] or 0 for m in rows], color="#356ca1")
    ax.invert_yaxis()
    ax.set(xlabel="Exactitud por mención", xlim=(0, 1), title=f"Exactitud · {suffix}")
    figures.append(("accuracy", fig))
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    for kind, label in (("candidate", "Recuperación"), ("ranking", "Ranking")):
        series = next((m for m in rows if m[f"{kind}_recall_at_1"] is not None), None)
        if series:
            ax.plot(K, [series[f"{kind}_recall_at_{k}"] for k in K], "o-", label=label)
    ax.set(xticks=K, xlabel="k", ylabel="Recall en menciones no NIL", ylim=(0, 1), title=f"Recall@k · {suffix}")
    if ax.lines:
        ax.legend(frameon=False)
    figures.append(("recall", fig))
    fig, ax = plt.subplots(figsize=(9, max(3, 0.42 * len(labels) + 1.4)), layout="constrained")
    left = [0] * len(rows)
    for key, color in zip(("retrieval", "shortlist", "decider", "nil"), ("#355c7d", "#5b91a5", "#d68a3d", "#a54657")):
        counts = [m["errors"][key] for m in rows]
        ax.barh(labels, counts, left=left, label=key, color=color)
        left = [a + b for a, b in zip(left, counts)]
    ax.invert_yaxis()
    ax.set(xlabel="Errores por mención", title=f"Etapa del error · {suffix}")
    ax.legend(frameon=False)
    figures.append(("errors", fig))
    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    poem_scores = [[r["accuracy"] for r in group["by_poem"].values() if r["accuracy"] is not None]
                   for group in grouped.values()]
    ax.boxplot(poem_scores, vert=False)
    ax.set_yticks(range(1, len(labels) + 1), labels)
    ax.set(xlim=(0, 1), xlabel="Exactitud por poema", title=f"Distribución por poema · {suffix}")
    figures.append(("poems", fig))
    entity_types = [kind for kind in ("PERSON", "LOC", "NORP", "UNKNOWN")
                    if any(kind in group["by_type"] for group in grouped.values())]
    if entity_types:
        fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
        for label, group in grouped.items():
            ax.plot(entity_types, [group["by_type"].get(k, {}).get("accuracy") for k in entity_types], "o-", label=label)
        ax.set(ylim=(0, 1), ylabel="Exactitud", title=f"Comparación por tipo · {suffix}")
        ax.legend(frameon=False, fontsize="small", ncol=2)
        figures.append(("types", fig))
    fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
    slices = ("without_061", "without_062", "without_061_062", "without_repeated_payloads")
    xlabels = ("Todas", "Sin 61", "Sin 62", "Sin 61 y 62", "Sin payload repetido")
    for label, group in grouped.items():
        series = [group["all"]["accuracy"], *(group["sensitivity"][k]["accuracy"] for k in slices)]
        if group["macro_payload"]["groups"] == 0:
            series[-1] = None
        ax.plot(xlabels, series, "o-", label=label)
    ax.set(ylim=(0, 1), ylabel="Exactitud", title=f"Sensibilidad por poema y repetición · {suffix}")
    ax.legend(frameon=False, fontsize="small", ncol=2)
    figures.append(("repetition", fig))
    for name, figure in figures:
        buffer = io.BytesIO()
        with matplotlib.rc_context({"svg.hashsalt": metadata["run_sha256"]}):
            figure.savefig(buffer, format="svg", metadata={"Date": metadata["created_utc"]})
        svg = b"\n".join(line.rstrip() for line in buffer.getvalue().splitlines()) + b"\n"
        write_bytes(path / f"{name}.svg", svg, immutable=immutable)
        plt.close(figure)
