"""Replay retrieval ablations on the same responses before loading evaluation targets."""
import argparse
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path

from .metrics import K
from .lexical_retrieval import rank_lexical
from .references import QID
from .retrieval import GENERATED_ORIGINS, contextual_orthography, order_search_hits
from .statistics import paired_poems
from .storage import digest, read_json, read_jsonl, write_json


PROFILES = {
    "B_surface": ({"surface"}, "best_position"),
    "B_surface_lemma": ({"surface", "lemma"}, "best_position"),
    "B_generated": (GENERATED_ORIGINS, "best_position"),
    "B_generated_rrf": (GENERATED_ORIGINS, "rrf_forms"),
    "B_archived_full": (None, "best_position"),
}


def replay_item(item, origins, fusion, *, max_queries=None, contextual=False):
    selected = [i for i, q in enumerate(item["queries"]) if (origins is None or q["origin"] in origins)
                and (not contextual or contextual_orthography(q["origin"], q["params"]["search"]))]
    selected = set(selected[:max_queries])
    queries = [(i, item["queries"][i]) for i in sorted(selected)]
    missing = [i for i, q in queries if q.get("response_sha256") is None]
    if missing:
        # A missing response is an unscorable profile, not an empty search.
        return {"status": "INCOMPLETE_SEARCH", "missing_queries": missing,
                "successful_queries": len(queries) - len(missing)}
    hits = {qid: [h for h in group if h["query_index"] in selected]
            for qid, group in item["hits"].items()}
    hits = {qid: group for qid, group in hits.items() if group}
    ordered, scores = order_search_hits(hits, item["queries"], fusion)
    return {
        "status": "CANDIDATES" if ordered else "NO_CANDIDATE", "ordered_qids": ordered,
        "queries": [i for i, _ in queries], "successful_queries": len(queries),
        "fusion_scores": scores,
    }


def _quotient(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate_replay(ids, reference, pools):
    details, by_type = [], defaultdict(list)
    for mid in ids:
        row, pool = reference[mid], pools[mid]
        target = set(row["qid_aceptados"])
        ordered = pool.get("ordered_qids")
        rank = next((i for i, qid in enumerate(ordered or (), 1) if qid in target), None)
        result = {"id": mid, "poem": row["poema"], "surface": row["forma_original"],
                  "type": row["tipo_ner"], "gold": row["estado_el"], "status": pool["status"],
                  "rank": rank, "raw_pool_size": len(ordered) if ordered is not None else None,
                  "loss_stage": None, "removed": pool.get("removed", [])}
        if target:
            result["loss_stage"] = ("api_or_cache_missing" if ordered is None
                                    else "filtering" if rank is None and target.intersection(result["removed"])
                                    else "retrieval" if rank is None
                                    else "candidate_limit" if rank > 15
                                    else None)
        details.append(result)
        by_type[row["tipo_ner"]].append(result)
    return {"all": summarize(details), "by_type": {k: summarize(v) for k, v in by_type.items()}}, details


def summarize(details):
    linkable = [r for r in details if r["gold"] == "LINKED" and r["status"] != "INCOMPLETE_SEARCH"]
    n = len(linkable)
    return {
        "linkable": n, "requested": len(details),
        "nil_reference": sum(r["gold"] == "NIL" for r in details),
        "statuses": dict(Counter(r["status"] for r in details)),
        "losses_by_stage": dict(Counter(r["loss_stage"] for r in details if r["loss_stage"])),
        "available_any_rank": sum(r["rank"] is not None for r in linkable),
        "lost_from_union_at_15": sum((r["rank"] or 0) > 15 for r in linkable),
        "mrr_at_50": _quotient(fsum(1 / r["rank"] for r in linkable if r["rank"] and r["rank"] <= 50), n),
        "recall": {str(k): {"hits": sum(bool(r["rank"]) and r["rank"] <= k for r in linkable),
                            "rate": _quotient(sum(bool(r["rank"]) and r["rank"] <= k for r in linkable), n)}
                   for k in K},
    }


def run(snapshot, prepared, reference, config):
    checksum = snapshot.pop("sha256")
    if digest(snapshot) != checksum:
        raise ValueError("Invalid frozen response snapshot")
    items = {item["mention_id"]: item for item in snapshot["items"]}
    if len(items) != len(snapshot["items"]) or len(items) != snapshot["specification"]["mention_count"]:
        raise ValueError("Invalid mention coverage in the snapshot")
    if not items.keys() <= prepared.keys() or not items.keys() <= reference.keys():
        raise ValueError("Comparison requires matching stable mention IDs")
    profiles = {"FULL690_A15": {mid: {"status": "CANDIDATES" if prepared[mid] else "NO_CANDIDATE",
                                      "ordered_qids": prepared[mid][:15]} for mid in items}}
    for name, (origins, fusion) in PROFILES.items():
        cap = config.get("max_queries") if name.startswith("B_generated") else None
        profiles[name] = {mid: replay_item(item, origins, fusion, max_queries=cap,
                                          contextual=bool(config.get("orthography_contextual")
                                                          and name.startswith("B_generated")))
                          for mid, item in items.items()}
    lexical_features = {}
    for mid, item in items.items():
        pool = profiles["B_generated_rrf"][mid]
        if "ordered_qids" not in pool:
            continue
        top = pool["ordered_qids"][:15]
        queries = [q["params"]["search"] for q in item["queries"] if q["origin"] in {"surface", "lemma"}
                   and q["response_sha256"] is not None]
        rankings, features = rank_lexical(queries, top, item["enriched"])
        lexical_features[mid] = features
        for name, ordered in {"api_order": top, **rankings}.items():
            profiles.setdefault(f"fixed15_{name}", {})[mid] = {**pool, "ordered_qids": ordered}
        if "evidence" in snapshot["specification"]["config"]:
            rejected = [qid for qid in top if item["enriched"].get(qid, {}).get("entity", {}).get(
                "ontology", {}).get("status") == "incompatible"]
            kept = [qid for qid in top if qid not in rejected]
            profiles.setdefault("fixed15_explicit_ontology_filter", {})[mid] = {
                **pool, "ordered_qids": kept, "removed": rejected,
                "status": "CANDIDATES" if kept else "NO_CANDIDATE",
            }
    for name in (n for n in profiles if n.startswith("fixed15_")):
        for mid in items.keys() - profiles[name].keys():
            profiles[name][mid] = profiles["B_generated_rrf"][mid]
    redirects = {}
    for item in items.values():
        for source, target in item.get("redirects", {}).items():
            if source in redirects and redirects[source] != target:
                raise ValueError(f"Inconsistent snapshot redirect for {source}")
            redirects[source] = target
    if redirects:
        reference = {mid: {**row, "qid_aceptados": [redirects.get(qid, qid) for qid in row["qid_aceptados"]]}
                     for mid, row in reference.items()}
        for pool in profiles["FULL690_A15"].values():
            pool["ordered_qids"] = list(dict.fromkeys(redirects.get(qid, qid) for qid in pool["ordered_qids"]))
    # Every contrast between B variants uses the same eligible linkable IDs by pair.
    selected = [mid for mid in items if reference[mid]["estado_el"] in {"LINKED", "NIL"}]
    summaries, rows = {}, {}
    for name, pools in profiles.items():
        summaries[name], rows[name] = evaluate_replay(selected, reference, pools)
        traced = [pool for pool in pools.values() if "successful_queries" in pool]
        summaries[name]["query_observations"] = sum(p["successful_queries"] for p in traced) if traced else None
    paired = {}
    contrasts = (("B_surface", "B_surface_lemma"), ("B_surface_lemma", "B_generated"),
                 ("B_generated", "B_generated_rrf"), ("FULL690_A15", "B_generated_rrf"),
                 ("fixed15_api_order", "fixed15_explicit_ontology_filter"))
    for old, new in contrasts:
        if new not in profiles:
            continue
        pair = [(a["poem"], bool(a["rank"] and a["rank"] <= 15), bool(b["rank"] and b["rank"] <= 15))
                for a, b in zip(rows[old], rows[new], strict=True)
                if a["gold"] == "LINKED" and a["status"] != "INCOMPLETE_SEARCH" and b["status"] != "INCOMPLETE_SEARCH"]
        if pair:
            paired[f"{old} -> {new}"] = paired_poems(pair, seed=20261117, replicates=10000)
    return {"scope": "exploratory_frozen_replay", "snapshot_sha256": checksum,
            "snapshot_specification": snapshot["specification"], "mention_count": len(items),
            "scores": summaries, "paired": paired, "mentions": rows, "lexical_features": lexical_features,
            "observed_redirects": redirects}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    prepared = {r["mention"]["id"]: [c["qid"] for c in r["candidates"]] for r in read_json(args.prepared)}
    reference = {r["id"]: r for r in read_jsonl(args.reference)}
    if any(not QID.fullmatch(qid) for r in reference.values() for qid in r["qid_aceptados"]):
        raise ValueError("Malformed evaluation QID")
    config = read_json(args.config)
    report = run(read_json(args.snapshot), prepared, reference, config)
    report.update(reference_sha256=digest(list(reference.values())), config_sha256=digest(config))
    write_json(args.out, report)
    for name, values in report["scores"].items():
        metric = values["all"]
        print(name, f"@15 {metric['recall']['15']['hits']}/{metric['linkable']}",
              f"anywhere {metric['available_any_rank']}/{metric['linkable']}")


if __name__ == "__main__":
    main()
