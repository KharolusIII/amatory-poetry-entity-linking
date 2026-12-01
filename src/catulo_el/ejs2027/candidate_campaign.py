"""Final replication with candidate selection and separate evidence gathering."""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import sqlite3
from time import perf_counter, process_time

from ..contracts import Mention
from ..kev_adapter import CANDIDATE_ONLY
from . import campaign, final_campaign
from .budget import precalculate, request
from .hybrid import decision_input, simulate_cascade
from .metrics import evaluate_rows
from .ner import LatinCy, _prf, evaluate_end_to_end, evaluate_ner
from .ranking import read_features
from .references import accepted_targets, read_frozen, validate
from .reports import csv_table, write_report
from .retrieval import read_snapshot
from .storage import digest, read_json, read_poems, utc_now, write_json


PROFILES = {"latincy380": ("3.8.9", "3.8.0"), "latincy398": ("3.8.18", "3.9.8")}
ROUTES = {"directo15": ("direct", 15), "rerank5": ("rerank", 5), "rerank10": ("rerank", 10)}


def ner_run(reference, poems, profile, destination):
    rows, metadata = read_frozen(reference)
    texts = read_poems(poems, (r.mention.poem_id for r in rows))
    validate(rows, texts=texts)
    spacy, version = PROFILES[profile]
    model = LatinCy(expected_spacy=spacy, expected_model=version)
    started, cpu = perf_counter(), process_time()
    detection, _ = model.predict(texts, context=150, mark=True)
    found = [asdict(m) for m in detection]
    write_json(destination, {"reference_sha256": metadata["sha256"], "poems_sha256": digest(texts),
                             "runtime": model.metadata, "initialize_seconds": model.initialize_seconds,
                             "wall_seconds": perf_counter() - started, "cpu_seconds": process_time() - cpu,
                             "predicted": found, "predicted_sha256": digest(found),
                             "metrics": evaluate_ner(rows, detection), "created_utc": utc_now()})


def read_ner(path, reference, texts, profile):
    data = read_json(path)
    predicted = tuple(Mention(**m) for m in data["predicted"])
    spacy, model = PROFILES[profile]
    if (data["reference_sha256"] != reference["sha256"] or data["poems_sha256"] != digest(texts)
            or digest(data["predicted"]) != data["predicted_sha256"]
            or (data["runtime"]["spacy"], data["runtime"]["model_version"]) != (spacy, model)
            or len({m.id for m in predicted}) != len(predicted)
            or any(texts[m.poem_id][m.start:m.end] != m.surface for m in predicted)):
        raise ValueError(f"Detecciones NER incompatibles en {profile}")
    return predicted, data


def prepare_el(root, run, snapshot, rows, policy, config, checkpoint, *, historical_ablation=True):
    mapped, pools, rankings, features, meta, info = final_campaign.rank_inputs(
        root, run, snapshot, rows, policy, config, checkpoint=checkpoint, historical_ablation=historical_ablation)
    results = final_campaign.ranker_runs(mapped, pools, features, config["ranker"])
    return mapped, {arm: (tuple(r.mention for r in mapped), pool, rankings[arm], meta, info)
                    for arm, pool in pools.items()}, results


def prepare_c61(mentions, packed_snapshot, run, config, checkpoint, *, checkpoint_save):
    path = packed_snapshot
    try:
        pool, meta = read_snapshot(path, 15, mentions)
        if set(pool) != {m.id for m in mentions}:
            raise ValueError("La detección nueva difiere de la captura C61 de archivo")
    except ValueError:
        settings = {"languages": ["la", "en"], "per_query": 15, "max_queries": 12, "morphology": True,
                    "orthography": ["uv_initial", "ij_initial", "ae_e"],
                    "orthography_contextual": True, "fusion": "rrf_forms", "trace_search": True}
        path = final_campaign.capture(run, mentions, settings, max_wait=900, checkpoint=checkpoint_save)
        if path is None:
            return None
        pool, meta = read_snapshot(path, 15, mentions)
    feature_path = run / "features.json"
    if feature_path.exists():
        features, info = read_features(feature_path, campaign.input_hash(mentions, pool))
    else:
        features, info = campaign.model_signals(mentions, pool, feature_path, checkpoint=checkpoint,
                                                 device=config["device"], type_view=config["compound_ranking_type"])
    if info["model_revision"] != final_campaign.LABSE_REVISION or info["type_view"] != config["compound_ranking_type"]:
        raise ValueError("El ranker C61 usa otras señales")
    ranking = campaign.prepare_rankings(mentions, pool, features, config["ranker"])
    return (mentions, pool, ranking, {**meta, "source": "captura_C61_archivada" if path == packed_snapshot else "captura_C61_nueva"}, info)


def labse_c61(arm, config):
    from ..labse import ThresholdPolicy

    mentions, pools, rankings, _, _ = arm
    policy = ThresholdPolicy(config["ranker"]["threshold"])
    outcomes = {}
    for m in mentions:
        chosen = policy.decide(m, rankings[m.id])
        ranked = [r.candidate.qid for r in rankings[m.id]]
        outcomes[m.id] = {"mention_id": m.id, "status": chosen.status.value, "qid": chosen.qid,
                          "retrieved": [c.qid for c in pools[m.id]], "ranked": ranked, "offered": ranked}
    return outcomes


def route_results(run, label, data, decider, model, config, *, provenance):
    mentions, pools, rankings, meta, info = data
    for route_name, (mode, size) in ROUTES.items():
        key = f"{label}_{route_name}"
        print(f"{key} · {len(mentions)} menciones", flush=True)
        outcomes = campaign.run_linking(run / "decisiones" / key, mentions, pools, rankings, decider,
                                        mode=mode, model=model, settings=config["ranker"], shortlist_size=size,
                                        provenance={**provenance, "snapshot_sha256": meta["sha256"],
                                                    "feature_input_sha256": info["input_sha256"],
                                                    "choice_prompt": CANDIDATE_ONLY})
        yield key, outcomes


def simulated(arm, primary, reranked):
    _, _, rankings, _, _ = arm
    result = {}
    for mid, outcome in reranked.items():
        scores = [r.score for r in rankings[mid]]
        chosen = simulate_cascade(primary[mid], outcome, scores, final_campaign.CASCADE)
        if not outcome["offered"]:
            chosen["route"] = "empty_list"
        result[mid] = chosen
    return result


def quote_luna(arms, model, paid):
    payloads = []
    logical = 0
    for mentions, pools, rankings, _, _ in arms:
        for route in ROUTES.values():
            for mention in mentions:
                candidates = decision_input(pools[mention.id], rankings[mention.id], *route)
                logical += 1
                if candidates:
                    payloads.append(request(mention, candidates, model, paid))
    return {**precalculate(payloads, paid), "logical_decisions": logical,
            "skipped_empty": logical - len(payloads),
            "PAID_EXECUTION_AUTHORIZED": paid["PAID_EXECUTION_AUTHORIZED"], "BUDGET_USD": paid["BUDGET_USD"]}


def review_queue(mentions, results):
    """Select work from abstentions, before looking at reference labels."""
    by_id = {m.id: m for m in mentions}
    pending = {}
    for name, outcomes in results.items():
        if name.endswith(("_LaBSE", "_directo15", "_rerank5", "_rerank10")) and "_sin_" not in name:
            for mid, row in outcomes.items():
                if row["status"] in {"NO_CANDIDATE", "ABSTAIN"}:
                    pending.setdefault(mid, []).append(name)
    return [(by_id[mid], pending[mid]) for mid in sorted(pending)]


def evidence_packets(queue, snapshot, extended_snapshot=None):
    if not queue:
        return []
    mentions = tuple(m for m, _ in queue)
    original, meta = read_snapshot(snapshot, 50, mentions)
    trace = read_json(snapshot)
    primary = {item["mention_id"]: item for item in trace["items"]}
    additional, extra_meta, extra = {}, {}, {}
    if extended_snapshot is not None:
        additional, extra_meta = read_snapshot(extended_snapshot, 15, mentions)
        extra = {item["mention_id"]: item for item in read_json(extended_snapshot)["items"]}

    def descriptors(candidates):
        return [{"qid": c.qid, "label": c.labels[0], "description": next(iter(c.descriptions), ""),
                 "url": f"https://www.wikidata.org/wiki/{c.qid}"} for c in candidates]

    packets = []
    for mention, routes in queue:
        mid = mention.id
        packets.append({"mention_id": mid, "poem_id": mention.poem_id, "surface": mention.surface,
                        "context": mention.context, "routes": routes, "adjudication": "SIN_RESOLVER",
                        "snapshot": meta["sha256"], "candidates_16_to_50": descriptors(original[mid][15:]),
                        "frozen_searches": primary[mid]["queries"], "live_snapshot": extra_meta.get("sha256"),
                        "live_searches": extra.get(mid, {}).get("queries", []),
                        "live_candidates": descriptors(additional.get(mid, ()))})
    return packets


def nil_diagnostics(rows, outcomes, policy):
    result = []
    for name, block in outcomes.items():
        scored = evaluate_rows(rows, block, policy)
        groups = {status: Counter(r["status"] for r in scored if r["scored"] and r["gold"] == status)
                  for status in ("NIL", "LINKED")}
        nil, linked = groups["NIL"], groups["LINKED"]
        result.append({"route": name, "gold_nil": sum(nil.values()), "wrong_link_on_nil": nil["LINKED"],
                       "no_candidate_on_nil": nil["NO_CANDIDATE"], "abstain_on_nil": nil["ABSTAIN"],
                       "nil_emitted": nil["NIL"] + linked["NIL"], "nil_correct": nil["NIL"],
                       "positive_gold": sum(linked.values()), "positive_link_correct":
                       sum(r["correct"] for r in scored if r["scored"] and r["gold"] == "LINKED"),
                       "no_candidate_on_linkable": linked["NO_CANDIDATE"], "abstain_on_linkable": linked["ABSTAIN"]})
    return result


def run_report(run, rows, ref, policy, config, results, arms, ner, c61_rows, c61, status, *, nil_diagnostic=True):
    target = run / "informe"
    pairs = [(f"R0_{model}_{route}", f"R1_{model}_{route}") for model in ("Kev", "Luna") for route in ROUTES]
    pairs += [(f"R1_Kev_{route}", f"R1_Luna_{route}") for route in ROUTES]
    pairs += [("R1_LaBSE", f"R1_{model}_{route}") for model in ("Kev", "Luna") for route in ROUTES]
    pairs += [(f"{arm}_{model}_{a}", f"{arm}_{model}_{b}") for arm in ("R0", "R1") for model in ("Kev", "Luna")
              for a, b in (("directo15", "rerank5"), ("rerank5", "rerank10"), ("rerank5", "cascada5"), ("rerank10", "cascada10"))]
    pairs.insert(0, ("R0_LaBSE", "R1_LaBSE"))
    if results:
        scored = rows if nil_diagnostic else tuple(r for r in rows if r.status == "LINKED")
        write_report(target / "EL", scored, results, ref, {final_campaign.POLICY: policy}, config,
                     retriever=arms["R1"][3]["sha256"], pairs=pairs, metadata=status, immutable=False)
        if nil_diagnostic:
            csv_table(target / "NIL_y_abstenciones.csv", nil_diagnostics(rows, results, policy), immutable=False)
        linkable = sum(accepted_targets(r, policy)[0] == "LINKED" for r in rows)
        csv_table(target / "shortlists.csv", ({"arm": name, "cut": cut, "linkable": linkable,
                  "valid_qid_in_shortlist": sum(bool(set(accepted_targets(r, policy)[1]) &
                      {x.candidate.qid for x in data[2][r.mention.id][:cut]}) for r in rows)}
                  for name, data in arms.items() for cut in (5, 10, 15)), immutable=False)
    if ner:
        write_json(target / "NER.json", ner, immutable=False)
        csv_table(target / "NER.csv", ({"profile": p, "scope": scope, "measure": name, **measure}
                  for p, report in ner.items() for scope, metrics in report["scopes"].items()
                  for name, measure in metrics["metrics"].items()), immutable=False)
    if c61:
        linked = [r for r in c61_rows if accepted_targets(r, policy)[0] == "LINKED"]
        hymen = [r for r in linked if r.mention.surface.casefold() in {"hymen", "hymenaee"}]
        other = [r for r in linked if r not in hymen]
        c61_report = []
        for profile, (data, routes) in c61.items():
            found = data[0]
            for label, outcomes in routes.items():
                positives = sum(outcomes[m.id]["status"] == "LINKED" for m in found)
                qid = evaluate_end_to_end(linked, found, outcomes, policy, complete=True)
                qid["metrics"] = _prf(qid["metrics"]["matches"], len(linked), positives, True)
                entry = {"profile": profile, "route": label, "snapshot": data[3]["sha256"],
                         "snapshot_source": data[3]["source"], "QID_P_R_F1": qid,
                         "hymen": evaluate_end_to_end(hymen, found, outcomes, policy)["metrics"]["matches"],
                         "other": evaluate_end_to_end(other, found, outcomes, policy)["metrics"]["matches"]}
                if nil_diagnostic:
                    entry["prior_strict_protocol"] = evaluate_end_to_end(c61_rows, found, outcomes, policy, complete=True)
                c61_report.append(entry)
        write_json(target / "E2E_C61.json", c61_report, immutable=False)
        csv_table(target / "E2E_C61.csv", ({"profile": x["profile"], "route": x["route"],
                  "snapshot": x["snapshot"], "snapshot_source": x["snapshot_source"],
                  "hymen_correct": x["hymen"], "other_linked_correct": x["other"],
                  **x["QID_P_R_F1"]["metrics"]} for x in c61_report), immutable=False)
    return target


def ledger_summary(path):
    if not path.is_file():
        return {}
    with sqlite3.connect(path) as db:
        return {state: {"count": count, "usd": total / 1_000_000} for state, count, total in
                db.execute("SELECT status, COUNT(*), SUM(microusd) FROM calls GROUP BY status")}


if __name__ == "__main__":
    import sys

    reference, poems, profile, target = sys.argv[1:]
    ner_run(Path(reference), Path(poems), profile, Path(target))
