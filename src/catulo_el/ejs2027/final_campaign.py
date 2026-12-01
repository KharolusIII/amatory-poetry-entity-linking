"""Run the fixed SADIO campaign against the assets in its private Colab kit."""
from collections import defaultdict
from dataclasses import asdict, replace
from hashlib import sha256
import json
from ssl import SSLCertVerificationError
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError

from ..contracts import Candidate, Mention
from ..decisions import parse_choice
from ..kev_adapter import P1, KevDecisionRanker
from . import campaign
from .budget import precalculate, request
from .historical import historical_pool, load_predictions, replay
from .hybrid import Cascade, decision_input, decision_prompt_hash, simulate_cascade
from .metrics import aggregate, evaluate_rows, shortlist_coverage, summarize
from .ner import evaluate_ner
from .ranking import rank_outcomes, read_features
from .references import accepted_targets, load_policies, read_frozen, validate
from .reports import csv_table, resource_summary, write_report
from .retrieval import (ENDPOINT, USER_AGENT, VerifiedTransport, WikidataB, WikidataPaused, _params,
                        order_search_hits, query_plan, read_snapshot, retrieve_snapshot)
from .retrieval_replay import run as replay_retrieval
from .storage import digest, read_json, read_poems, utc_now, write_bytes, write_json


POLICY = "HUMAN_ANY_OF"
LABSE_REVISION = "836121a0533e5664b21c7aacc5d22951f2b8b25b"
KEV_REVISION = "65b1e763943ace53fd3a4aae00d8d08dbd849772"
CASCADE = Cascade()
RERANK = ("rerank", 5)
DIRECT = ("direct", 15)


class CampaignKev(KevDecisionRanker):
    """Reuse an identical ordered prompt across arms and resumed sessions."""

    def __init__(self, checkpoint, cache, *, prompt=P1):
        super().__init__(checkpoint, enabled=True, include_nil=prompt == P1, prompt=prompt, timeout=90)
        self.cache = cache
        self.processed = 0

    def decide(self, mention, candidates):
        key = digest([KEV_REVISION, self.checkpoint, decision_prompt_hash(mention, candidates, self)])
        path = self.cache / f"{key}.json"
        cached = path.exists()
        if cached:
            body = read_json(path)
            if body["sha256"] != digest(body["response"]):
                raise ValueError("La caché de predicciones Kev perdió integridad.")
            result = parse_choice(mention, candidates, "kev", self.checkpoint, body["response"], include_nil=self.include_nil)
        else:
            result = super().decide(mention, candidates)
            write_json(path, {"response": result.raw_response, "sha256": digest(result.raw_response)})
        self.processed += 1
        if self.processed % 25 == 0:
            print(f"Kev · {self.processed} decisiones procesadas en esta sesión", flush=True)
        return replace(result, metadata={**result.metadata, "cache_hit": cached})


def verify_assets(root):
    data = root / "final"
    clean, reference = read_frozen(data / "GT690_jaiio_limpio_aprobado.json")
    raw, raw_reference = read_frozen(data / "GT690_jaiio_aprobado.json")
    policies = load_policies(root / "configs/ejs2027/policies.json")
    policy = policies[POLICY]
    eligible = tuple(r for r in clean if accepted_targets(r, policy)[0])
    if (len(clean), len(raw), len(eligible), sum(r.status == "LINKED" for r in eligible)) != (690, 690, 685, 601):
        raise ValueError("El GT del kit difiere de las 690 filas aprobadas.")
    if (any(m["REFERENCE_STATUS"] != "HUMAN_VALIDATED" for m in (reference, raw_reference))
            or [(r.mention.id, accepted_targets(r, policy)) for r in clean]
            != [(r.mention.id, accepted_targets(r, policy)) for r in raw]):
        raise ValueError("Las dos vistas del GT deben conservar las decisiones aprobadas.")
    approval = read_json(data / "alcance_aprobado.json")["referencias"]
    for view, rows in (("jaiio", raw), ("jaiio_limpio", clean)):
        filename = f"GT690_{view}_aprobado.json"
        checks = approval[filename]
        directory = data / "poemas" / view
        if (sha256((data / filename).read_bytes()).hexdigest() != checks["sha256"]
                or any(sha256((directory / f"{p}.txt").read_bytes()).hexdigest() != h
                       for p, h in checks["poemas_sha256"].items())):
            raise ValueError(f"La edición {view} difiere de la versión aprobada.")
        validate(rows, texts=read_poems(directory, checks["poemas_sha256"]))
    return eligible, reference, raw, raw_reference, policies


def archived_stage(root, run, rows, reference, raw, raw_reference, policy):
    path = run / "archivos"
    data = root / "final"
    historical = read_json(data / "EL_archivado.json")
    if historical["reference_sha256"] != reference["sha256"] or historical["n"] != len(rows):
        raise ValueError("La reevaluación de Kev y Luna usa otra referencia.")
    prepared = data / "pool_historico.json"
    pools = historical_pool(prepared)
    originals = {row["mention"]["id"]: Mention(**row["mention"]) for row in read_json(prepared)}
    decisions = load_predictions(data / "predicciones_original.jsonl")
    historical_table, resources = [], []
    for label, prior in historical["full_original"].items():
        outcomes = replay(rows, pools, decisions[label, "original"], label, "original",
                          reference_rank=decisions["labse", "original"], historical_mentions=originals)
        score = summarize(evaluate_rows(rows, outcomes, policy))
        if score["all"]["n"] != len(rows) or score["all"]["correct"] != prior["approved_gt"]["correct"]:
            raise ValueError(f"El recálculo del archivo difiere para {label}.")
        historical_table.append({"system": label, "group": "all", "label": "all", **score["all"]})
        historical_table.extend({"system": label, "group": group, "label": name, **value}
                                for group in ("by_type", "by_poem", "sensitivity") for name, value in score[group].items())
        resources.append({"system": label, "scope": "historical_archive", **resource_summary(outcomes)})
    write_json(path / "EL_archivado.json", historical, immutable=False)
    csv_table(path / "EL_archivado.csv", historical_table, immutable=False)
    csv_table(path / "recursos_EL_archivado.csv", resources, immutable=False)
    write_json(path / "exclusiones_y_denominadores.json", read_json(data / "alcance_aprobado.json"), immutable=False)
    groups = defaultdict(list)
    for r in raw:
        groups[r.mention.poem_id].append(r)
    texts = read_poems(data / "poemas/jaiio", groups)
    ner, ner_table, all_predictions = {}, [], {}
    for label in ("LatinCy_380", "LatinCy_398", "JAIIO_BERT", "JAIIO_GPT"):
        artifact = read_json(data / f"NER_{label}.json")
        poems = artifact["poem_ids"]
        if (digest({p: texts[p] for p in poems}) != artifact["poems_sha256"]
                or digest(artifact["predicted"]) != artifact["predicted_sha256"]):
            raise ValueError(f"Entradas de NER incompatibles con el texto histórico en {label}.")
        found = [Mention(**m) for m in artifact["predicted"]]
        all_predictions[label] = found
        predictions = defaultdict(list)
        for m in found:
            predictions[m.poem_id].append(m)
        result = evaluate_ner([r for p in poems for r in groups[p]], found)
        result["by_poem"] = {p: evaluate_ner(groups[p], predictions[p])["metrics"] for p in poems}
        ner[label] = {**result, "poems": poems, "provenance": {k: v for k, v in artifact.items()
                                                              if k != "predicted"}}
        for domain, metrics in [("corpus_proyectable", result["metrics"]), *result["by_poem"].items()]:
            ner_table.extend({"system": label, "poem_or_scope": domain, "match": k, **metric}
                             for k, metric in metrics.items())
    shared = sorted(set.intersection(*(set(result["poems"]) for result in ner.values())))
    for name, found in all_predictions.items():
        result = evaluate_ner([r for p in shared for r in groups[p]], [m for m in found if m.poem_id in shared])
        ner[name]["shared"] = result
        ner_table.extend({"system": name, "poem_or_scope": "interseccion_ner", "match": k, **metric}
                         for k, metric in result["metrics"].items())
    write_json(path / "NER_inventario.json", {"reference_sha256": raw_reference["sha256"],
                                              "exhaustive": False, "shared_poems": shared, "systems": ner}, immutable=False)
    csv_table(path / "NER.csv", ner_table, immutable=False)
    e2e = read_json(data / "E2E_C61.json")
    coverage = read_json(data / "cobertura_C61.json")
    _, c61 = read_frozen(data / "GT_C61_e2e.json")
    if (e2e["objetivos"] != 85 or e2e["kev_completas"] != 4
            or e2e["referencia_sha256"] != coverage["referencia_sha256"] or e2e["referencia_sha256"] != c61["sha256"]
            or coverage["gt690_sha256"] != raw_reference["sha256"]):
        raise ValueError("La ejecución end-to-end archivada de C61 está incompleta o usa otro GT.")
    write_json(path / "E2E_C61.json", {**e2e, "coverage": coverage}, immutable=False)
    csv_table(path / "E2E_C61.csv", (
        {"latincy": block["version"], "route": route, **group["metrics"], "errors": group["errors"]}
        for block in e2e["perfiles"].values() for route, group in block["rutas"].items()), immutable=False)
    write_bytes(path / "E2E_C61_por_mencion.csv", (data / "E2E_C61_por_mencion.csv").read_bytes(), immutable=False)
    return historical, ner, e2e


def capture_plan(mentions, settings, cache):
    params = [_params(q, settings["per_query"]) for m in mentions for q in query_plan(m, settings, {})]
    keys = {sha256(json.dumps([ENDPOINT, p], sort_keys=True).encode()).hexdigest() for p in params}
    available = sum((cache / f"{key}.json").exists() for key in keys)
    return {"mentions": len(mentions), "planned_searches": len(params), "unique_searches": len(keys),
            "previously_cached": available, "remaining_searches_before_enrichment": len(keys) - available}


def capture(run, mentions, settings, *, max_wait, checkpoint):
    cache = run / "request-cache"
    paused = cache / "pause.json"
    transport = VerifiedTransport(pause_path=paused)
    retriever = WikidataB(settings, {}, USER_AGENT, cache_dir=cache, network=True, transport=transport)
    start = monotonic()
    # Persist counts per session so a resumed session can distinguish cache hits from new requests.
    telemetry = run / "captura" / "sesiones.json"
    sessions = read_json(telemetry) if telemetry.exists() else []
    if (run / "captura/snapshot.json").exists():
        return retrieve_snapshot(mentions, retriever, run / "captura", tag="sadio_ejs2027")
    try:
        attempts = 0
        while True:
            try:
                return retrieve_snapshot(mentions, retriever, run / "captura", tag="sadio_ejs2027")
            except (WikidataPaused, URLError, TimeoutError) as exc:
                if isinstance(exc, HTTPError) or isinstance(getattr(exc, "reason", exc), SSLCertVerificationError):
                    raise
                attempts += 1
                print(exc, flush=True)
                resume = read_json(paused).get("resume_after", 0) if paused.exists() else 0
                wait = max(min(900, 15 * 2 ** min(attempts, 6)), resume - time())
                if monotonic() - start + wait > max_wait:
                    return None
                checkpoint()
                sleep(wait)
    finally:
        sessions.append({"utc": utc_now(), "network_attempts": transport.network_calls,
                         "elapsed_seconds": monotonic() - start})
        write_json(telemetry, sessions, immutable=False)
        checkpoint()


def candidate_pools(path, mentions):
    r1, meta = read_snapshot(path, 15, mentions)
    r0, redirects = {}, {}
    items = read_json(path)["items"]
    if r1.keys() != {m.id for m in mentions}:
        raise ValueError("La captura difiere de la cohorte EL.")
    for item in items:
        if any(q["response_sha256"] is None for q in item["queries"]):
            raise ValueError("Hay consultas incompletas en la captura de Wikidata.")
        for source, target in item["redirects"].items():
            if redirects.setdefault(source, target) != target:
                raise ValueError(f"Redirección contradictoria para {source}.")
        ordered, _ = order_search_hits(item["hits"], item["queries"], "best_position")
        r0[item["mention_id"]] = tuple(Candidate(**item["enriched"][qid]["candidate"]) for qid in ordered[:15])
    for source in redirects:
        seen = {source}
        target = redirects[source]
        while target in redirects:
            if target in seen:
                raise ValueError("Redirecciones de Wikidata cíclicas.")
            seen.add(target)
            target = redirects[target]
        redirects[source] = target
    for pool in (r0, r1):
        if any(c.qid in redirects for values in pool.values() for c in values):
            raise ValueError("La captura contiene candidatos con una redirección posterior.")
    return {"R0": r0, "R1": r1}, meta, redirects


def rank_inputs(root, run, snapshot, rows, policy, config, *, checkpoint=None, historical_ablation=True):
    mentions = tuple(r.mention for r in rows)
    pools, meta, redirects = candidate_pools(snapshot, mentions)
    mapped = tuple(replace(r, exact=tuple(redirects.get(q, q) for q in r.exact),
                           accepted=tuple(redirects.get(q, q) for q in r.accepted)) for r in rows)
    retrieval = run / "captura/ablaciones.json"
    if historical_ablation and not retrieval.exists():
        targets = {r.mention.id: {"poema": r.mention.poem_id, "forma_original": r.mention.surface,
                                 "tipo_ner": r.mention.entity_type, "estado_el": r.status,
                                 "qid_aceptados": accepted_targets(r, policy)[1]} for r in rows}
        historical = {r["mention"]["id"]: [c["qid"] for c in r["candidates"]]
                      for r in read_json(root / "final/pool_historico.json")}
        result = replay_retrieval(read_json(snapshot), historical, targets, meta["specification"]["config"])
        write_json(retrieval, result, immutable=False)
        csv_table(retrieval.with_suffix(".csv"), ({"variant": name, "group": key, **metric}
                  for name, result in result["scores"].items()
                  for key, metric in [("all", result["all"]), *result["by_type"].items()]), immutable=False)
    union = {}
    for m in mentions:
        values = {c.qid: c for c in (*pools["R0"][m.id], *pools["R1"][m.id])}
        union[m.id] = tuple(values.values())
    path = run / "LaBSE/features.json"
    if path.exists():
        features, info = read_features(path, campaign.input_hash(mentions, union))
    else:
        features, info = campaign.model_signals(mentions, union, path, checkpoint=checkpoint,
                                                 device=config["device"], type_view=config["compound_ranking_type"])
    if info["model_revision"] != LABSE_REVISION or info["type_view"] != config["compound_ranking_type"]:
        raise ValueError("Las señales LaBSE difieren de la configuración congelada.")
    ordered_features = {m.id: {f.qid: f for f in features[m.id]} for m in mentions}
    by_arm = {a: {mid: [ordered_features[mid][c.qid] for c in candidates] for mid, candidates in pool.items()}
              for a, pool in pools.items()}
    ranks = {a: campaign.prepare_rankings(mentions, pool, by_arm[a], config["ranker"]) for a, pool in pools.items()}
    return mapped, pools, ranks, by_arm, meta, info


def ranker_runs(rows, pools, by_arm, settings):
    results = {f"{a}_LaBSE": rank_outcomes(rows, pool, by_arm[a], settings) for a, pool in pools.items()}
    for signal in ("type", "string", "latin", "history", "embedding"):
        settings_minus_signal = {**settings, "weights": {**settings["weights"], signal: 0.0}}
        results[f"R1_LaBSE_sin_{signal}"] = rank_outcomes(rows, pools["R1"], by_arm["R1"], settings_minus_signal)
    return results


def link_route(run, name, rows, pool, ranks, model, route, decider, config, provenance):
    mode, size = route
    directory = run / "decisiones" / name
    return campaign.run_linking(directory, tuple(r.mention for r in rows), pool, ranks, decider, mode=mode,
                                model=model, settings=config["ranker"], shortlist_size=size, provenance=provenance)


def luna_quote(rows, pool, ranks, model, settings):
    payloads = {name: [request(r.mention, decision_input(pool[r.mention.id], ranks[r.mention.id], *mode),
                               model, settings) for r in rows]
                for name, mode in (("directo15", DIRECT), ("rerank5", RERANK))}
    return {**{name: precalculate(items, settings) for name, items in payloads.items()},
            "total": precalculate([*payloads["directo15"], *payloads["rerank5"]], settings)}


def final_report(run, rows, reference, results, policy, config, meta, feature_info, *, template, environment):
    """Evaluate shared mentions, write error attribution and bound single-QID scoring."""
    for name, rerank in tuple(results.items()):
        if name.startswith("R1_") and name.endswith("_rerank5"):
            primary = results["R1_LaBSE"]
            results[name.replace("rerank5", "cascada5")] = {
                mid: simulate_cascade(primary[mid], outcome, template[mid], CASCADE) for mid, outcome in rerank.items()}
    primary = "R1_LaBSE"
    pairs = [(primary, "R1_Kev_rerank5"), ("R0_LaBSE", "R0_Kev_rerank5"), ("R0_LaBSE", primary),
             ("R0_Kev_rerank5", "R1_Kev_rerank5"), ("R1_Kev_directo15", "R1_Kev_rerank5"),
             ("R1_Kev_rerank5", "R1_Kev_cascada5"), (primary, "R1_Luna_rerank5"),
             ("R1_Kev_rerank5", "R1_Luna_rerank5"), ("R1_Kev_directo15", "R1_Luna_directo15"),
             ("R1_Luna_directo15", "R1_Luna_rerank5"), ("R1_Luna_rerank5", "R1_Luna_cascada5")]
    run_meta = {"snapshot": meta, "LaBSE": feature_info, **environment}
    identity = digest({"reference": reference["sha256"], "config": config, "snapshot": meta["sha256"],
                       "outcomes": results})[:16]
    report = run / "informe" / identity
    if not (report / "completo.json").exists():
        write_report(report, rows, results, reference, {POLICY: policy}, config, retriever=meta["sha256"],
                     pairs=pairs, figures=True, metadata=run_meta, immutable=False)
        detail, sensitivity, shortlists = [], [], {}
        retrieval = read_json(run / "captura/ablaciones.json")["mentions"]
        loss = {arm: {r["id"]: r["loss_stage"] for r in retrieval[profile]}
                for arm, profile in (("R0", "B_generated"), ("R1", "B_generated_rrf"))}
        for name, outputs in results.items():
            evaluated = evaluate_rows(rows, outputs, policy)
            if any(not r["scored"] for r in evaluated):
                raise ValueError(f"Faltan predicciones puntuables para {name}.")
            singleton = [r for r in evaluated if len(r["targets"]) <= 1]
            multiple = [r for r in evaluated if len(r["targets"]) > 1]
            # For an unspecified unique gold QID, correct multi-target links can move either way.
            sensitivity.append({"variant": name, "n": len(evaluated), "single_qid_or_nil_n": len(singleton),
                                "single_qid_or_nil_accuracy": aggregate(singleton)["accuracy"],
                                "multiple_qid_n": len(multiple), "multiple_qid_hits": sum(r["correct"] for r in multiple),
                                "single_canonical_lower_bound": sum(r["correct"] for r in singleton) / len(evaluated),
                                "any_of_upper_bound": aggregate(evaluated)["accuracy"]})
            arm = name.split("_", 1)[0]
            detail.extend({"variant": name, "offered": outputs[r["mention_id"]]["offered"], **r,
                           "retrieval_loss": loss[arm].get(r["mention_id"]) if r["error"] == "retrieval" else None}
                          for r in evaluated)
            if name.endswith("LaBSE"):
                shortlists[name] = shortlist_coverage(evaluated, (5, 10, 15))
        csv_table(report / "por_mencion.csv", detail, immutable=False)
        csv_table(report / "sensibilidad_qid.csv", sensitivity, immutable=False)
        write_json(report / "shortlists.json", shortlists, immutable=False)
        write_json(report / "completo.json", {"id": identity, "created_utc": utc_now(),
                                               "systems": list(results), "snapshot_sha256": meta["sha256"],
                                               "cascade": {"rule": asdict(CASCADE), "method": "replay_of_same_reranking",
                                                           "resources_are_projection": True},
                                               "joined_resources": resource_summary({(name, mid): outcome
                                                   for name, block in results.items() if "cascada" not in name
                                                   for mid, outcome in block.items()})}, immutable=False)
    return report
