"""Resumable known-mention EL and end-to-end experiment inputs."""
from dataclasses import asdict, replace
from importlib.metadata import version
from pathlib import Path
import platform
from random import Random
import re
from time import perf_counter, process_time

from .budget import precalculate, request
from .context import window
from .hybrid import Cascade, decision_input, execute, position_sensitivity
from .ranking import LaBSESignals, materialize, write_features
from .storage import digest, read_json, utc_now, write_json


def selection(mentions, *, sample=None, seed):
    if sample is None:
        return tuple(mentions)
    by_poem = {}
    for mention in mentions:
        by_poem.setdefault(mention.poem_id, []).append(mention)
    if not 1 <= sample <= len(by_poem):
        raise ValueError("The pilot must select at most one mention per poem")
    rng = Random(seed)
    return tuple(rng.choice(by_poem[poem]) for poem in rng.sample(sorted(by_poem), sample))


def context_mentions(rows, texts, *, mode, mark, verified_only=False):
    mentions = []
    for row in rows:
        mention = row.mention
        if verified_only and not row.occurrence_reviewed:
            continue
        if mark and not row.occurrence_reviewed:
            raise ValueError("Mention markers require human-verified offsets; use --verified-only")
        text, _, _ = window(texts[mention.poem_id], mention, mode, mark=mark)
        mentions.append(replace(mention, context=text))
    return tuple(mentions)


def input_hash(mentions, pools):
    return digest({"mentions": [asdict(m) for m in mentions],
                   "pools": {m.id: [asdict(c) for c in pools[m.id]] for m in mentions}})


def model_signals(mentions, pools, destination, *, checkpoint, device, batch_size=16, batch_mentions=30, type_view="exact"):
    import torch
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    ranker = LaBSESignals(model_path=checkpoint, device=device, type_view=type_view)
    started, cpu_started = perf_counter(), process_time()
    features, embedded = {}, 0
    for index in range(0, len(mentions), batch_mentions):
        subset = mentions[index:index + batch_mentions]
        embedded += ranker.prime(subset, pools, batch_size=batch_size)
        for mention in subset:
            features[mention.id] = ranker.features(mention, pools[mention.id])
        print(f"LaBSE {len(features)}/{len(mentions)}", flush=True)
    if device == "cuda":
        torch.cuda.synchronize()
    metadata = {"input_sha256": input_hash(mentions, pools), "model_revision": Path(checkpoint).name,
                "device": device, "wall_seconds": perf_counter() - started,
                "cpu_seconds": process_time() - cpu_started, "initialize_seconds": ranker.initialization_seconds,
                "vram_peak_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else None,
                "gpu": torch.cuda.get_device_name() if device == "cuda" else None,
                "platform": platform.platform(), "torch": version("torch"),
                "sentence-transformers": version("sentence-transformers"), "rapidfuzz": version("rapidfuzz"),
                "unique_embeddings": embedded, "type_view": type_view}
    write_features(destination, features, metadata)
    return features, metadata


def prepare_rankings(mentions, pools, features, settings):
    if {m.id for m in mentions} != features.keys():
        raise ValueError("Ranking features and mentions have different IDs")
    return {m.id: materialize(features[m.id], pools[m.id], settings) for m in mentions}


def dry_plan(mentions, pools, ranks, config):
    model, budget = config["models"]["api"], config["paid"]
    requests = {"direct": [], "positional@5": []}
    for m in mentions:
        candidates, ranked = pools[m.id], ranks[m.id]
        requests["direct"].append(request(m, candidates, model, budget))
        for size in config["shortlist_sizes"]:
            selected = decision_input(candidates, ranked, "rerank", size)
            payload = request(m, selected, model, budget)
            requests.setdefault(f"rerank@{size}", []).append(payload)
            score = ranked[0].score if ranked else None
            if Cascade().delegates([r.score for r in ranked], score is None or score < config["ranker"]["threshold"]):
                requests.setdefault(f"cascade@{size}", []).append(payload)
        for order, seed in [("original", None), ("reverse", None), *(("shuffle", s) for s in config["position_seeds"])]:
            selected = decision_input(candidates, ranked, "rerank", 5, order=order, seed=seed)
            requests["positional@5"].append(request(m, selected, model, budget))
    return {"model": model, "mentions": len(mentions),
            "by_experiment": {name: precalculate(values, budget) for name, values in requests.items()},
            "joint": precalculate([p for values in requests.values() for p in values], budget)}


def run_linking(directory, mentions, pools, ranks, decider, *, mode, model, settings, shortlist_size=5,
                cascade=None, seeds=(), positional=False, provenance=None):
    if len({m.id for m in mentions}) != len(mentions) or any(not re.fullmatch(r"[\w.-]+", m.id) for m in mentions):
        raise ValueError("Linking requires unique file-safe mention IDs")
    directory = Path(directory)
    rule = cascade or Cascade()
    run = {"input_sha256": input_hash(mentions, pools), "model": model, "mode": mode,
           "settings": settings, "shortlist_size": shortlist_size, "cascade": asdict(rule),
           "position_seeds": list(seeds) if positional else [], "positional": positional,
           "rank_sha256": digest({mid: [(r.candidate.qid, r.score) for r in ranked] for mid, ranked in ranks.items()}),
           "provenance": provenance}
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        write_json(manifest_path, {"run": run, "sha256": digest(run), "created_utc": utc_now()})
    manifest = read_json(manifest_path)
    if manifest["sha256"] != digest(run):
        raise ValueError("Run configuration changed; choose a new output directory")
    results = {}
    for mention in mentions:
        output = directory / "mentions" / f"{mention.id}.json"
        if output.exists():
            record = read_json(output)
            result = record["result"]
            if record["sha256"] != digest(result) or record["run_sha256"] != manifest["sha256"]:
                raise ValueError(f"Invalid resumed result: {mention.id}")
        else:
            if positional:
                result = position_sensitivity(mention, pools[mention.id], ranks[mention.id], decider, seeds,
                                              shortlist_size=shortlist_size)
            else:
                result = execute(mention, pools[mention.id], ranks[mention.id], decider, mode=mode,
                                 threshold=settings["threshold"], shortlist_size=shortlist_size, cascade=rule)
            write_json(output, {"result": result, "sha256": digest(result), "run_sha256": manifest["sha256"]})
        outcomes = result if positional else [result]
        if any(r["mention_id"] != mention.id for r in outcomes):
            raise ValueError(f"Wrong checkpoint mention ID: {mention.id}")
        results[mention.id] = result
    path = directory / "results.json"
    saved = {"run_sha256": manifest["sha256"], "payload_sha256": digest(results), "outcomes": results}
    if path.exists():
        if read_json(path) != saved:
            raise ValueError("Final predictions differ from checkpoints")
    else:
        write_json(path, saved)
    return results
