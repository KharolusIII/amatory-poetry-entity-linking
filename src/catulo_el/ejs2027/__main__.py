"""Command-line entry point for the staged EJS-SADIO pipeline."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import os
from pathlib import Path
from ssl import SSLCertVerificationError
import subprocess
from time import perf_counter, process_time
from urllib.error import HTTPError, URLError

from ..contracts import Mention, RankedCandidate
from . import campaign, historical
from .budget import PaidDecider
from .context import occurrence_audit
from .hybrid import Cascade, calibrate_cascade
from .laya_audit import audit as audit_laya
from .metrics import K, evaluate_rows, shortlist_coverage, summarize
from .ner import LatinCy, evaluate_end_to_end, evaluate_ner
from .ranking import calibrate, rank_outcomes, read_features
from .references import accepted_targets, freeze, load_policies, operational_rows, read_frozen, read_rows, validate
from .reports import PAIRS, csv_table, position_summary, resource_summary, write_report
from .retrieval import USER_AGENT, ArchivedWikidataB, WikidataB, WikidataPaused, read_snapshot, retrieve_snapshot
from .statistics import group_split, paired_poems
from .storage import digest, read_json, read_poems, utc_now, write_json
from .wikidata_wait import TEMPORARY_FAILURE

EVIDENCE = Path("auditoria_post_full690/evidencia")
CONFIGS = Path("configs/ejs2027")
DATASET = Path("data/full")


def _reference(args):
    if args.ground_truth:
        if args.reference:
            raise ValueError("Choose either --ground-truth or --reference")
        from .first50 import VALIDATED_POLICY, load
        return load(args.ground_truth, validated_r=args.reference_policy == VALIDATED_POLICY)
    if args.reference:
        return read_frozen(args.reference)
    rows = operational_rows(DATASET, EVIDENCE / "prepared.json")
    return rows, {"version": "SADIO_OPERATIONAL_V1", "REFERENCE_STATUS": "PROVISIONAL",
                  "sha256": digest([asdict(row) for row in rows])}


def _inputs(args, config):
    if args.ner_output:
        data = read_json(args.ner_output)
        mentions = tuple(Mention(**m) for m in data["predicted"])
        if digest(data["predicted"]) != data["predicted_sha256"]:
            raise ValueError("NER prediction artifact hash mismatch")
    else:
        rows, _ = _reference(args)
        mentions = tuple(row.mention for row in rows)
        if getattr(args, "context", None):
            texts = read_poems(args.poems, (m.poem_id for m in mentions))
            mode = int(args.context) if args.context.isdecimal() else args.context
            mentions = campaign.context_mentions(rows, texts, mode=mode, mark=args.mark,
                                                 verified_only=args.verified_only)
    return campaign.selection(mentions, sample=getattr(args, "sample", None), seed=config["seed"])


def _pools(args, mentions):
    if args.snapshot:
        all_pools, manifest = read_snapshot(args.snapshot, args.candidate_size, mentions)
        retriever = manifest["specification"]["retriever"]
        source = manifest["sha256"]
    elif getattr(args, "archived_forms", False):
        all_pools = historical.archived_form_pools(mentions, EVIDENCE / "prepared.json", limit=args.candidate_size)
        retriever = "FULL690_ARCHIVED_FORM_LOOKUP"
        source = digest({mid: [asdict(c) for c in candidates] for mid, candidates in all_pools.items()})
    else:
        all_pools = historical.historical_pool(EVIDENCE / "prepared.json")
        retriever = "FULL690_A"
        source = digest({mid: [asdict(c) for c in candidates] for mid, candidates in all_pools.items()})
    pools = {m.id: all_pools[m.id] for m in mentions}
    limit = args.candidate_size if retriever != "FULL690_A" else 15
    return pools, {"retriever": retriever, "snapshot_sha256": source, "candidate_size": limit}


def _rankings(args, mentions, pools, config):
    if args.historical_ranks:
        if args.ner_output or args.snapshot or args.archived_forms or getattr(args, "context", None):
            raise ValueError("Historical rankings require unchanged known mentions and the FULL690 snapshot")
        if args.reference or args.ground_truth:
            raise ValueError("Use the built-in operational mentions to reconstruct historical payloads")
        archive = historical.load_predictions(EVIDENCE / "predicciones_original.jsonl")[("labse", "original")]
        results = {}
        for m in mentions:
            by_qid = {c.qid: c for c in pools[m.id]}
            results[m.id] = tuple(RankedCandidate(by_qid[x["qid"]], x["score"], i)
                                  for i, x in enumerate(archive[m.id]["ranked"], 1))
        return results
    if not args.features:
        raise ValueError("Supply --features or --historical-ranks")
    features, provenance = read_features(args.features)
    if provenance.get("type_view", "exact") != config.get("compound_ranking_type", "exact"):
        raise ValueError("Feature artifact uses a different compound type policy")
    if provenance["input_sha256"] != campaign.input_hash(mentions, pools):
        larger_sizes = [k for k in (30, 50) if args.snapshot and k > args.candidate_size]
        for size in larger_sizes:
            expanded, _ = read_snapshot(args.snapshot, size, mentions)
            if provenance["input_sha256"] == campaign.input_hash(mentions, expanded):
                features = {mid: features[mid][:len(pool)] for mid, pool in pools.items()}
                break
        else:
            raise ValueError("Features were generated from different contexts or candidates")
    return campaign.prepare_rankings(mentions, pools, features, config["ranker"])


def _baseline(args, rows, reference, policies, config):
    archive = historical.load_predictions(EVIDENCE / "predicciones_original.jsonl")
    pools = historical.historical_pool(EVIDENCE / "prepared.json")
    variants = [name for name, order in archive if order == "original" and len(archive[name, order]) == len(pools)]
    if args.full690_run:
        variants += ["gpt-6-luna_cascade", "kev-9b_cascade", "jaiio_legacy", *(
            f"labse_without_{x}" for x in ("embedding", "type", "string", "latin", "history"))]
        for name in variants:
            if len(archive.get((name, "original"), {})) < len(pools):
                archive[name, "original"] = historical.load_prediction_directory(args.full690_run, name, "original")
    primary = archive["labse", "original"]
    mentions = {r.mention.id: r.mention for r in operational_rows(DATASET, EVIDENCE / "prepared.json")}
    predictions = {name: historical.replay(rows, pools, archive[name, "original"], name, "original",
                                           reference_rank=primary, historical_mentions=mentions)
                   for name in variants}
    report = write_report(args.out, rows, predictions, reference, policies, config, retriever="FULL690_A",
                          pairs=(*PAIRS, ("gpt-6-luna_rerank", "gpt-6-luna_cascade")), figures=args.figures,
                          metadata={"archive_sha256": historical.compact_input_hash(
                              {(name, "original"): archive[name, "original"] for name in variants})})
    if not (args.reference or args.ground_truth):
        original = report["groups"]
        actual = {v: original[f"FULL690_FALLBACK_ON/{v}"]["all"]["correct"] for v in historical.EXPECTED}
        errors = original["FULL690_FALLBACK_ON/gpt-6-luna_rerank"]["all"]["errors"]
        checks = {"accuracy_expected": historical.EXPECTED, "accuracy_actual": actual,
                  "errors_expected": historical.EXPECTED_LUNA_ERRORS, "errors_actual": errors,
                  "mentions": len(rows), "passed": len(rows) == 690 and
                  actual == historical.EXPECTED and errors == historical.EXPECTED_LUNA_ERRORS}
        write_json(Path(args.out) / "regression.json", checks)
        if not checks["passed"]:
            raise ValueError("FULL690 regression failed; see regression.json")
        roles = group_split(rows, seed=config["seed"])
        by_referent = defaultdict(set)
        for r in evaluate_rows(rows, predictions["labse"], policies["FULL690_FALLBACK_ON"]):
            if r["referent_id"]:
                by_referent[r["referent_id"]].add(r["poem_id"])
        overlap = {name: sorted(poems) for name, poems in by_referent.items() if len({roles[p] for p in poems}) > 1}
        write_json(Path(args.out) / "split.json", {"seed": config["seed"], "poem_roles": roles,
                   "referent_groups_across_roles": overlap,
                   "scope": "exploratory_reuse_of_previously_examined_FULL690"})
        scores = {mid: [r["score"] for r in record["ranked"]] for mid, record in primary.items()}
        policy = policies["FULL690_FALLBACK_ON"]
        cascades = {model: calibrate_cascade(rows, predictions["labse"], predictions[f"{model}_rerank"],
                                           scores, policy, roles, config["cascade_grid"], seed=config["seed"],
                                           replicates=config["bootstrap_replicates"])
                    for model in ("gpt-6-luna", "kev-9b")}
        write_json(Path(args.out) / "cascade_replay.json", cascades)
        write_json(Path(args.out) / "laya_response_audit.json", audit_laya(archive))
    if reference["version"] == "FIRST50_DEV":
        rows_by_id = {r.mention.id: r for r in rows}
        diagnostic = []
        for model, outcomes in predictions.items():
            for row in evaluate_rows(rows, outcomes, policies[config["reference_policy"]]):
                record = rows_by_id[row["mention_id"]]
                diagnostic.append({"model": model, "reference_sha256": reference["sha256"],
                                   "scope": config["evaluation_scope"], "surface": record.mention.surface,
                                   "human_status": next(g.split(":", 1)[1] for g in record.groups if g.startswith("human:")),
                                   **row})
        csv_table(Path(args.out) / "first50_by_mention.csv", diagnostic)
    print(f"Report written to {args.out}", flush=True)


def _ner(args, rows, reference, config):
    if args.poem:
        rows = tuple(r for r in rows if r.mention.poem_id in args.poem)
        if {r.mention.poem_id for r in rows} != set(args.poem):
            raise ValueError("Unknown poem in the reference cohort")
    texts = read_poems(args.poems, (r.mention.poem_id for r in rows))
    validate(rows, texts=texts)
    if args.profile == "reference_380":
        versions = read_json(CONFIGS / "latincy_380.json")
    else:
        versions = config["latincy"][args.profile] if args.profile else {}
    model = LatinCy(expected_spacy=versions.get("spacy"), expected_model=versions.get("model"))
    complete = args.complete and reference["REFERENCE_STATUS"] == "HUMAN_VALIDATED"
    if args.complete and not complete:
        raise ValueError("Complete NER evaluation requires the approved reference")
    if complete and not all(row.occurrence_reviewed for row in rows if row.status != "EXCLUDED"):
        raise ValueError("Complete NER evaluation requires individually reviewed occurrences")
    start, cpu = perf_counter(), process_time()
    predictions, edges = model.predict(texts, mark=args.mark, dependencies=args.dependencies)
    predicted = [asdict(p) for p in predictions]
    write_json(args.out, {"reference": reference, "created_utc": utc_now(), "poems_sha256": digest(texts),
                          "poem_ids": list(texts),
                          "predicted_sha256": digest(predicted), "runtime": model.metadata,
                          "initialize_seconds": model.initialize_seconds, "wall_seconds": perf_counter() - start,
                          "cpu_seconds": process_time() - cpu, "predicted": predicted,
                          "metrics": evaluate_ner(rows, predictions, complete=complete),
                          "cross_verse_dependencies": edges})


def _retrieval_report(args, rows, reference, policy, config):
    a_pool = historical.historical_pool(EVIDENCE / "prepared.json")
    b_pool, b_meta = read_snapshot(args.snapshot)
    cohort = [r for r in rows if r.mention.id in b_pool and r.mention.id in a_pool]
    if not cohort or len(cohort) != len(b_pool):
        raise ValueError("Comparative recall requires the same stable mention IDs for both retrievers")
    if bool(args.features_a) != bool(args.features_b):
        raise ValueError("Supply both feature artifacts for a controlled ranking comparison")
    ranking_features = {}
    if args.features_a:
        mentions = tuple(r.mention for r in cohort)
        a_cohort = {m.id: a_pool[m.id] for m in mentions}
        for side, path, pool in (("A", args.features_a, a_cohort), ("B", args.features_b, b_pool)):
            features, provenance = read_features(path, campaign.input_hash(mentions, pool))
            if provenance.get("type_view", "exact") != config.get("compound_ranking_type", "exact"):
                raise ValueError("Ranking features must use the campaign compound type policy")
            ranking_features[side] = (features, provenance)
    results, details = {}, {}
    tag = b_meta["specification"]["retriever"]
    for name, pools, limit in [("FULL690_A", a_pool, 15), *[(f"{tag}@{k}", b_pool, k) for k in config["candidate_sizes"]]]:
        outcomes = {}
        for r in cohort:
            keys = [c.qid for c in pools[r.mention.id][:limit]]
            outcomes[r.mention.id] = {"status": "NO_CANDIDATE", "qid": None, "retrieved": keys,
                                      "offered": keys, "ranked": None}
        details[name] = [dict(row, scored=True) for row in evaluate_rows(cohort, outcomes, policy) if row["scored"]]
        grouped = summarize(details[name])
        fields = {"n", "linkable", "mean_candidates", "candidate_coverage", *[f"candidate_recall_at_{k}" for k in K]}
        results[name] = {key: {f: v for f, v in grouped["all"].items() if f in fields}
                         for key in ("all",)}
        results[name].update({facet: {label: {f: v for f, v in metrics.items() if f in fields}
                                      for label, metrics in grouped[facet].items()} for facet in ("by_type", "subgroups")})
    paired = {}
    for name in results:
        if name == "FULL690_A":
            continue
        trials = [(x["poem_id"], bool(x["candidate_rank"]), bool(y["candidate_rank"]))
                  for x, y in zip(details["FULL690_A"], details[name], strict=True) if x["gold"] == "LINKED"]
        if trials:
            paired[name] = paired_poems(trials, seed=config["seed"], replicates=config["bootstrap_replicates"])
    trace = read_json(args.snapshot)["items"]
    sources = Counter(q.get("response_source", "wikidata_api") for item in trace for q in item["queries"])
    enrichment = Counter(candidate["entity"].get("response_source", "wikidata_api")
                         for item in trace for candidate in item["enriched"].values())
    ranking = {}
    if ranking_features:
        for side, pool, sizes in (("A", a_pool, (15,)), ("B", b_pool, config["candidate_sizes"])):
            features, provenance = ranking_features[side]
            for k in sizes:
                limited = {r.mention.id: pool[r.mention.id][:k] for r in cohort}
                truncated = {mid: features[mid][:len(candidate_list)] for mid, candidate_list in limited.items()}
                predictions = rank_outcomes(cohort, limited, truncated, config["ranker"])
                report = evaluate_rows(cohort, predictions, policy)
                ranking[f"{side}@{k}"] = {"model_provenance": provenance,
                                           "shortlists": shortlist_coverage(report, config["shortlist_sizes"]),
                                           **summarize(report)}
    write_json(args.out, {"reference": reference, "retrieval_b": b_meta, "variants": results, "paired": paired,
                          "ranking": ranking, "policy": config["reference_policy"],
                          "scope": config["evaluation_scope"],
                          "coverage": {"query_responses": dict(sources), "enrichment": dict(enrichment),
                                       "mentions_with_archive_misses": sum(any(
                                           q.get("response_source") == "archive_miss" for q in item["queries"])
                                           for item in trace)}})


def _decider(args, config, model):
    if model == "LaBSE":
        return None
    if model == config["models"]["api"]:
        paid = config["paid"]
        if not args.paid_ledger or paid.get("PAID_EXECUTION_AUTHORIZED") is not True or not paid.get("BUDGET_USD"):
            raise PermissionError("Explicit campaign authorization, a positive budget and --paid-ledger are required")
        from openai import OpenAI
        return PaidDecider(OpenAI(max_retries=0), args.paid_ledger, model, paid)
    from ..full_hardware import LAYA_MODELS, load_laya_decider
    if model in LAYA_MODELS:
        return load_laya_decider(model)
    from ..kev_adapter import KevDecisionRanker
    adapter = KevDecisionRanker(model, args.kev_url, enabled=True, include_nil=True, timeout=120,
                                prompt=args.kev_prompt)
    advertised = adapter.health()
    if model not in str(advertised):
        raise ValueError("Local Kev server did not advertise the chosen checkpoint")
    return adapter


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, default=CONFIGS / "campaign.json")
    cli.add_argument("--policy", help="Override the reference policy for this run")
    cli.add_argument("--ground-truth", type=Path, help="Integrated XLSX-derived JSONL and its manifest")
    sub = cli.add_subparsers(dest="command", required=True)
    for name, filename in (("extract-first50", "first50_gt_development"), ("extract-integrated", "sadio_690_working")):
        extract_stage = sub.add_parser(name)
        extract_stage.add_argument("--source", type=Path, required=True)
        extract_stage.add_argument("--out", type=Path, default=Path(f"data/ground_truth/{filename}.jsonl"))
        extract_stage.add_argument("--prepared", type=Path, default=EVIDENCE / "prepared.json")
        extract_stage.add_argument("--poems", type=Path, default=EVIDENCE / "poemas")
        extract_stage.add_argument("--csv", action="store_true")
        extract_stage.add_argument("--replace", action="store_true")
    recover_stage = sub.add_parser("recover-reviewed-spans")
    recover_stage.add_argument("--reference", type=Path, required=True)
    recover_stage.add_argument("--adjudications", type=Path, required=True)
    recover_stage.add_argument("--out", type=Path, required=True)
    recover_stage.add_argument("--poems", type=Path, default=EVIDENCE / "poemas")
    recover_stage.add_argument("--csv", action="store_true")
    for command in ("freeze", "baseline", "occurrences", "ner", "retrieve", "retrieval-report",
                    "features", "calibrate", "dry-run", "link", "evaluate", "compare-ner", "archive-replay"):
        stage = sub.add_parser(command)
        stage.add_argument("--out", type=Path, required=True)
        stage.add_argument("--reference", type=Path)
        if command in ("freeze", "occurrences", "ner", "retrieve", "features", "calibrate", "dry-run", "link"):
            stage.add_argument("--poems", type=Path, default=EVIDENCE / "poemas")
        if command in ("retrieve", "features", "dry-run", "link"):
            stage.add_argument("--ner-output", type=Path)
            stage.add_argument("--sample", type=int)
            stage.add_argument("--context", choices=("150", "300", "500", "line", "stanza", "poem"))
            stage.add_argument("--mark", action="store_true")
            stage.add_argument("--verified-only", action="store_true")
        if command in ("features", "calibrate", "dry-run", "link", "retrieval-report"):
            candidate_source = stage.add_mutually_exclusive_group(required=command == "retrieval-report")
            candidate_source.add_argument("--snapshot", type=Path)
            if command in ("features", "dry-run", "link"):
                candidate_source.add_argument("--archived-forms", action="store_true")
            stage.add_argument("--candidate-size", type=int, choices=(15, 30, 50), default=50)
        if command == "retrieval-report":
            stage.add_argument("--features-a", type=Path)
            stage.add_argument("--features-b", type=Path)
        if command in ("calibrate", "dry-run", "link"):
            stage.add_argument("--features", type=Path)
        if command in ("dry-run", "link"):
            stage.add_argument("--historical-ranks", action="store_true")
        if command == "freeze":
            stage.add_argument("--source", type=Path)
            stage.add_argument("--sheet")
            stage.add_argument("--version", required=True)
            stage.add_argument("--approval")
        if command == "baseline":
            stage.add_argument("--full690-run", type=Path)
            stage.add_argument("--figures", action="store_true")
        if command == "archive-replay":
            stage.add_argument("--full690-run", type=Path, required=True)
            stage.add_argument("--orders", choices=("original", "reverse", "shuffle"), nargs="+",
                               default=["original", "reverse", "shuffle"])
        if command in {"dry-run", "link"}:
            stage.add_argument("--eligible-only", action="store_true",
                               help="Use only known mentions scorable under the selected policy")
        if command == "ner":
            stage.add_argument("--profile", choices=("full690", "documented_historical", "reference_380"))
            stage.add_argument("--dependencies", action="store_true")
            stage.add_argument("--mark", action="store_true")
            stage.add_argument("--complete", action="store_true")
            stage.add_argument("--poem", action="append")
        if command == "retrieve":
            stage.add_argument("--wikidata-config", type=Path, default=CONFIGS / "wikidata_b.json")
            stage.add_argument("--lexicon", type=Path, default=CONFIGS / "query_lexicon.json")
            stage.add_argument("--ca-bundle", type=Path)
            stage.add_argument("--request-cache", type=Path,
                               help="Share live responses and server pauses between retrieval runs")
            retrieval_mode = stage.add_mutually_exclusive_group(required=True)
            retrieval_mode.add_argument("--online", action="store_true")
            retrieval_mode.add_argument("--archive-cache", type=Path)
        if command == "features":
            stage.add_argument("--checkpoint", type=Path, required=True)
            stage.add_argument("--threads", type=int)
            stage.add_argument("--batch-size", type=int, default=16)
        if command == "link":
            stage.add_argument("--model", default="LaBSE")
            stage.add_argument("--mode", choices=("direct", "rerank", "cascade", "ranker"), default="ranker")
            stage.add_argument("--shortlist", type=int, choices=(5, 10, 15), default=5)
            stage.add_argument("--cascade", type=Path, help="JSON object containing cascade thresholds")
            stage.add_argument("--positional", action="store_true")
            stage.add_argument("--kev-url", default="http://127.0.0.1:8009")
            stage.add_argument("--kev-prompt", choices=("P1_generic_v1",))
            stage.add_argument("--paid-ledger", type=Path)
            stage.add_argument("--complete", action="store_true")
        if command == "evaluate":
            stage.add_argument("--results", type=Path, required=True)
            stage.add_argument("--ner-output", type=Path)
            stage.add_argument("--complete", action="store_true")
        if command == "compare-ner":
            stage.add_argument("--inputs", type=Path, nargs="+", required=True)
    return cli


def main():
    args = parser().parse_args()
    if args.command in {"extract-first50", "extract-integrated", "recover-reviewed-spans"}:
        from .first50 import INTEGRATED_VERSION, VERSION, export, extract, recover_reviewed_spans
        span_recovery = None
        if args.command == "recover-reviewed-spans":
            rows, parent, span_recovery = recover_reviewed_spans(args.reference, args.adjudications, args.poems)
            dataset, source_name, source_sha = parent["version"], parent["source_name"], parent["source_sha256"]
        else:
            integrated = args.command == "extract-integrated"
            dataset = INTEGRATED_VERSION if integrated else VERSION
            rows, source_sha = extract(args.source, args.prepared, args.poems, integrated=integrated)
            source_name = args.source.name
        code_version = os.environ.get("SADIO_SOURCE_REVISION")
        if not code_version:
            try:
                version = subprocess.run(("git", "rev-parse", "HEAD"), capture_output=True, text=True, check=False)
                code_version = version.stdout.strip() if version.returncode == 0 else None
            except FileNotFoundError:
                pass
        if not code_version:
            from importlib.metadata import PackageNotFoundError, version as package_version
            try:
                code_version = package_version("catulo-el")
            except PackageNotFoundError:
                code_version = "source:" + digest(Path(__file__).read_text(encoding="utf-8"))
        export(args.out, rows, source_sha, code_version=code_version, source_name=source_name,
               csv_export=args.csv, replace=getattr(args, "replace", False), dataset=dataset,
               span_recovery=span_recovery)
        print(f"{dataset}: {len(rows)} records written to {args.out}")
        return
    config = read_json(args.config)
    if parent := config.pop("extends", None):
        config = {**read_json(args.config.parent / parent), **config}
    if config.get("ground_truth") and not (args.ground_truth or args.reference):
        args.ground_truth = Path(config["ground_truth"])
    if args.ground_truth:
        from .first50 import INTEGRATED_POLICY, INTEGRATED_VERSION, SMOKE_POLICY, VALIDATED_POLICY
        config["reference_version"] = read_json(args.ground_truth.with_suffix(".manifest.json"))["version"]
        integrated = config["reference_version"] == INTEGRATED_VERSION
        default_policy = INTEGRATED_POLICY if integrated else VALIDATED_POLICY
        allowed = {default_policy} if integrated else {default_policy, SMOKE_POLICY}
        config["reference_policy"] = args.policy or default_policy
        if config["reference_policy"] not in allowed:
            raise ValueError("The selected policy does not match the reference dataset")
        config["evaluation_scope"] = ("provisional_development" if config["reference_policy"] == SMOKE_POLICY
                                      else "provisional_validated_rows")
        config.setdefault("compound_ranking_type", "literal")
    if args.policy:
        config["reference_policy"] = args.policy
    policies = load_policies(CONFIGS / "policies.json")
    args.reference_policy = config["reference_policy"]
    rows, reference = _reference(args)
    policy = policies[config["reference_policy"]]
    command = args.command
    if command == "freeze":
        baseline = rows
        sources = [DATASET / "dummy_full.jsonl", EVIDENCE / "prepared.json"]
        if args.source:
            rows = read_rows(args.source, sheet=args.sheet)
            sources = [args.source]
        elif args.version == "JAIIO_ORIGINAL":
            rows = operational_rows(DATASET, EVIDENCE / "prepared.json", original=True)
        elif (args.ground_truth and reference.get("version") == "SADIO_690_WORKING"
              and args.version == "SADIO_HUMAN_REVIEWED_V2"):
            baseline = operational_rows(DATASET, EVIDENCE / "prepared.json")
            sources = [args.ground_truth, args.ground_truth.with_suffix(".manifest.json")]
        elif args.version not in {"SADIO_OPERATIONAL_V1", "SADIO_SENSITIVITY"}:
            raise ValueError("The reviewed version requires a canonical human reference export")
        texts = read_poems(args.poems, (r.mention.poem_id for r in rows))
        print(freeze(args.out, rows, args.version, sources=sources, approval=args.approval, texts=texts, baseline=baseline))
        return
    if command == "baseline":
        selected = {config["reference_policy"]: policy} if args.ground_truth else policies
        _baseline(args, rows, reference, selected, config)
        return
    if command == "archive-replay":
        from .archive_replay import compare_references
        if not (args.ground_truth or args.reference):
            raise ValueError("Supply FIRST50 or a frozen reference to compare")
        original = operational_rows(DATASET, EVIDENCE / "prepared.json")
        result = compare_references(args.out, evidence=EVIDENCE, archive=args.full690_run, baseline=original,
                                    reviewed=rows, reference=reference, policy=policy, orders=args.orders,
                                    pools=historical.historical_pool(EVIDENCE / "prepared.json"))
        print(f"{result['prediction_records']} archived predictions scored against both references")
        return
    if command == "occurrences":
        texts = read_poems(args.poems, (r.mention.poem_id for r in rows))
        records = occurrence_audit(rows, texts)
        poems_hash = digest(texts)
        csv_table(args.out, ({"reference_version": reference["version"], "REFERENCE_STATUS": reference["REFERENCE_STATUS"],
                              "reference_sha256": reference["sha256"], "poems_sha256": poems_hash, **r} for r in records))
        return
    if command == "ner":
        _ner(args, rows, reference, config)
        return
    if command == "retrieval-report":
        _retrieval_report(args, rows, reference, policy, config)
        return
    if command == "compare-ner":
        inputs = [read_json(p) for p in args.inputs]
        if len(inputs) < 2 or len({(r["reference"]["sha256"], r["reference"].get("reference_view"),
                                    r["poems_sha256"]) for r in inputs}) != 1:
            raise ValueError("Compare at least two NER runs on the same reference and poem texts")
        fields = [dict(runtime=r["runtime"], **r["metrics"], predicted_sha256=r["predicted_sha256"]) for r in inputs]
        created = utc_now()
        write_json(args.out, {"reference": inputs[0]["reference"], "poems_sha256": inputs[0]["poems_sha256"],
                              "created_utc": created, "comparison": fields})
        csv_table(args.out.with_suffix(".csv"), (
            {"reference_version": inputs[0]["reference"]["version"],
             "REFERENCE_STATUS": inputs[0]["reference"]["REFERENCE_STATUS"],
             "reference_sha256": inputs[0]["reference"]["sha256"], "poems_sha256": inputs[0]["poems_sha256"],
             "run_sha256": block["predicted_sha256"], "created_utc": created,
             "model": block["runtime"]["model"], "model_version": block["runtime"]["model_version"],
             "spacy_version": block["runtime"]["spacy"], "match": label, **metrics}
            for block in fields for label, metrics in block["metrics"].items()
        ))
        return
    if command == "evaluate":
        archive = read_json(args.results)
        outcomes = archive["outcomes"]
        if digest(outcomes) != archive["payload_sha256"]:
            raise ValueError("Prediction artifact hash mismatch")
        if args.complete and (not args.ner_output or reference["REFERENCE_STATUS"] != "HUMAN_VALIDATED"):
            raise ValueError("Complete end-to-end evaluation requires approved NER coverage")
        if args.ner_output:
            ner = read_json(args.ner_output)
            if digest(ner["predicted"]) != ner["predicted_sha256"]:
                raise ValueError("NER prediction artifact hash mismatch")
            if {m["id"] for m in ner["predicted"]} != outcomes.keys():
                raise ValueError("Predictions must cover the complete declared NER cohort")
            predicted = tuple(Mention(**m) for m in ner["predicted"])
            cohort = [r for r in rows if r.mention.poem_id in ner["poem_ids"]]
            metrics = evaluate_end_to_end(cohort, predicted, outcomes, policy, complete=args.complete)
        elif outcomes and isinstance(next(iter(outcomes.values())), list):
            metrics = position_summary(outcomes, rows, policy)
        else:
            metrics = summarize(evaluate_rows(rows, outcomes, policy))
        write_json(args.out, {"reference": reference, "policy": config["reference_policy"],
                              "created_utc": utc_now(), "results_sha256": archive["payload_sha256"],
                              "run_sha256": archive["run_sha256"], "evaluation": metrics})
        return
    if command == "calibrate":
        mentions = tuple(r.mention for r in rows)
        pools, provenance = _pools(args, mentions)
        features, model_info = read_features(args.features, campaign.input_hash(mentions, pools))
        if model_info.get("type_view", "exact") != config.get("compound_ranking_type", "exact"):
            raise ValueError("Feature artifact uses a different compound type policy")
        roles = group_split(rows, seed=config["seed"])
        result = calibrate(rows, pools, features, policy, roles, config)
        created = utc_now()
        write_json(args.out, {"reference": reference, "provenance": {**provenance, **model_info}, "roles": roles,
                              "created_utc": created, "config_sha256": digest(config), **result})
        tag = {"reference_version": reference["version"], "REFERENCE_STATUS": reference["REFERENCE_STATUS"],
               "reference_sha256": reference["sha256"], "created_utc": created, "config_sha256": digest(config),
               "run_sha256": digest(result), "model": "LaBSE", "retriever": provenance["retriever"],
               "order": "original", "policy": config["reference_policy"],
               "fallback": config["reference_policy"] in ("FULL690_FALLBACK_ON", "RELATIONAL_FALLBACK")}
        csv_table(args.out.with_suffix(".csv"), ({**tag, "protocol": protocol, "ablation": name,
                                                 "split": split, "settings": variant["setting"], **metrics}
                                                for protocol in ("fixed", "recalibrated")
                                                for name, variant in result[protocol].items()
                                                for split, metrics in variant.items() if split != "setting"))
        return
    mentions = _inputs(args, config)
    if command == "retrieve":
        settings, lexicon = read_json(args.wikidata_config), read_json(args.lexicon)
        if args.archive_cache:
            retriever = ArchivedWikidataB(settings, lexicon, args.archive_cache, EVIDENCE / "prepared.json")
            tag = "wikidata_b_archive_replay"
        else:
            retriever = WikidataB(settings, lexicon, USER_AGENT, network=True,
                                  ca_bundle=args.ca_bundle, cache_dir=args.request_cache or args.out / "request-cache")
            tag = ("wikidata_b_evidence" if "evidence" in settings else
                   "wikidata_b_diverse" if settings.get("fusion") == "rrf_forms" else "wikidata_b")
        try:
            print(retrieve_snapshot(mentions, retriever, args.out, tag=tag))
        except WikidataPaused as exc:
            searches = sum(1 for _ in (args.out / "searches").glob("*.json"))
            print(f"{exc}\nSearch checkpoints: {searches}/{len(mentions)}. Resume with the same --out.", flush=True)
            raise SystemExit(TEMPORARY_FAILURE) from None
        except (URLError, TimeoutError) as exc:
            if isinstance(exc, HTTPError) or isinstance(getattr(exc, "reason", exc), SSLCertVerificationError):
                raise
            print(f"Wikidata transport interrupted: {exc}", flush=True)
            raise SystemExit(TEMPORARY_FAILURE) from None
        return
    pools, provenance = _pools(args, mentions)
    if command == "features":
        if args.threads:
            import torch
            torch.set_num_threads(args.threads)
        campaign.model_signals(mentions, pools, args.out, checkpoint=args.checkpoint, device=config["device"],
                               batch_size=args.batch_size, type_view=config.get("compound_ranking_type", "exact"))
        return
    ranks = _rankings(args, mentions, pools, config)
    if args.eligible_only:
        if args.ner_output:
            raise ValueError("--eligible-only requires known mentions")
        eligible = {row.mention.id for row in rows if accepted_targets(row, policy)[0] is not None}
        mentions = tuple(m for m in mentions if m.id in eligible)
        if not mentions:
            raise ValueError("No planned mentions are scorable under the selected policy")
        ranks = {m.id: ranks[m.id] for m in mentions}
    if command == "dry-run":
        plan = campaign.dry_plan(mentions, pools, ranks, config)
        write_json(args.out, {**plan, "source": provenance, "historical_top10_cap": args.historical_ranks,
                              "eligible_only": args.eligible_only, "policy": config["reference_policy"],
                              "created_utc": utc_now(), "config_sha256": digest(config)})
        return
    if args.positional and (args.mode != "rerank" or args.model == "LaBSE"):
        raise ValueError("Positional experiments require a reranking decider")
    if (args.mode == "ranker") != (args.model == "LaBSE"):
        raise ValueError("Select a secondary model for direct/rerank/cascade")
    if args.complete and (not args.ner_output or reference["REFERENCE_STATUS"] != "HUMAN_VALIDATED"):
        raise ValueError("Complete end-to-end evaluation requires approved NER coverage")
    if args.ner_output:
        ner = read_json(args.ner_output)
        if args.sample:
            raise ValueError("Select the end-to-end cohort by poem in the NER stage")
        if args.positional:
            raise ValueError("Use the known-mention cohort for positional evaluation")
        if args.complete and not ner["metrics"]["complete"]:
            raise ValueError("The NER run did not certify complete coverage")
        texts = read_poems(args.poems, ner["poem_ids"])
        if digest(texts) != ner["poems_sha256"]:
            raise ValueError("NER and linking evaluation must use the same poems")
    decider = _decider(args, config, args.model)
    cascade = Cascade(**read_json(args.cascade)) if args.cascade else None
    run_provenance = {**provenance, "config_sha256": digest(config),
                      "reference_sha256": reference["sha256"], "reference_policy": config["reference_policy"],
                      "code_sha256": os.environ.get("SADIO_SOURCE_SHA256"),
                      "ner_prediction_sha256": ner["predicted_sha256"] if args.ner_output else None}
    if decider is not None and getattr(decider, "include_nil", True):
        run_provenance["choice_prompt"] = getattr(decider, "prompt", None) or "explicit_nil"
    outcomes = campaign.run_linking(args.out, mentions, pools, ranks, decider, mode=args.mode,
                                    model=args.model, settings=config["ranker"], shortlist_size=args.shortlist,
                                    cascade=cascade, seeds=config["position_seeds"], positional=args.positional,
                                    provenance=run_provenance)
    mids = {m.id for m in mentions}
    cohort = [r for r in rows if r.mention.id in mids]
    if args.positional:
        evaluation = position_summary(outcomes, cohort, policy)
    elif args.ner_output:
        cohort = [r for r in rows if r.mention.poem_id in ner["poem_ids"]]
        evaluation = evaluate_end_to_end(cohort, mentions, outcomes, policy, complete=args.complete)
    else:
        evaluation = summarize(evaluate_rows(cohort, outcomes, policy))
    output = args.out / "evaluation.json"
    data = {"reference": reference, "source": provenance, "policy": config["reference_policy"],
            "config_sha256": digest(config), "outcomes_sha256": digest(outcomes), "evaluation": evaluation,
            "run_sha256": read_json(args.out / "results.json")["run_sha256"],
            "resources": None if args.positional else resource_summary(outcomes)}
    if not output.exists():
        write_json(output, data)
    elif read_json(output) != data:
        raise ValueError("Evaluation changed; save it in a new output directory")


if __name__ == "__main__":
    main()
