"""Replay FULL690 exactly from prepared candidates and historical predictions."""
from collections import defaultdict
from pathlib import Path

from ..contracts import Candidate
from ..full_experiment import ordered_candidates
from .hybrid import prompt, prompt_hash
from .storage import digest, read_json, read_jsonl

EXPECTED = {"gpt-6-luna_rerank": 310, "gpt-6-luna_direct": 291, "kev-9b_direct": 281, "labse": 202}
EXPECTED_LUNA_ERRORS = {"retrieval": 238, "shortlist": 18, "decider": 54, "nil": 70}


def historical_pool(path):
    items = read_json(path)
    pools = {item["mention"]["id"]: tuple(Candidate(**c) for c in item["candidates"]) for item in items}
    if len(items) != len(pools):
        raise ValueError("Historical snapshot contains duplicate mention IDs")
    return pools


def archived_form_pools(mentions, prepared, *, limit):
    """Project the frozen candidate archive to detected forms without using target QIDs."""
    index = defaultdict(dict)
    for record in read_json(prepared):
        source = record["mention"]
        candidates = tuple(Candidate(**c) for c in record["candidates"])
        for form in {source["surface"].casefold(), (source["lemma"] or source["surface"]).casefold()}:
            for candidate in candidates:
                index[form].setdefault(candidate.qid, candidate)
    pools = {}
    for m in mentions:
        ordered = dict(index.get(m.surface.casefold(), {}))
        for qid, candidate in index.get((m.lemma or m.surface).casefold(), {}).items():
            ordered.setdefault(qid, candidate)
        pools[m.id] = tuple(ordered.values())[:limit]
    return pools


def load_predictions(path):
    output = defaultdict(dict)
    for record in read_jsonl(path):
        result = record["prediction"]
        key = result["variant"], result["order"]
        if (key[0] != record["variant"] or record["mention_id"] != result["mention_id"]
                or record["mention_id"] in output[key]):
            raise ValueError("Invalid historical prediction identity")
        output[key][record["mention_id"]] = result
    return dict(output)


def load_prediction_directory(path, variant, order):
    path = Path(path) / "outputs" / variant / order
    results = {}
    for file in sorted(path.glob("*.json")):
        result = read_json(file)
        if result["mention_id"] != file.stem or result["variant"] != variant or result["order"] != order:
            raise ValueError(f"Prediction identity mismatch: {file.name}")
        results[file.stem] = result
    if not results:
        raise ValueError(f"No historical predictions in {path}")
    return results


def replay(rows, pools, predictions, variant, order, *, reference_rank=None, historical_mentions=None):
    outcomes = {}
    for row in rows:
        m = row.mention
        if m.id not in predictions:
            continue
        result = predictions[m.id]
        if result["poem_id"] != m.poem_id:
            raise ValueError(f"Prediction poem mismatch: {m.id}")
        pool = ordered_candidates(pools[m.id], order)
        initial = [c.qid for c in pool]
        source = result.get("ranked")
        mode = variant.rsplit("_", 1)[-1]
        baseline_rank = (reference_rank or {}).get(m.id, {}).get("ranked")
        ranked = source if source is not None else baseline_rank if mode in {"rerank", "cascade"} else None
        ranked_qids = [r["qid"] for r in ranked] if ranked is not None else None
        route = result.get("route")
        offered = initial
        if ranked_qids is not None:
            offered = ranked_qids[:5] if mode in {"rerank", "cascade"} and route != "primary_only" else ranked_qids
        elif mode in {"rerank", "cascade"} and (result["status"] == "LINKED" or pool):
            raise ValueError(f"Missing historical shortlist for {m.id}")
        payload = None
        if mode in {"direct", "rerank", "cascade"} and route != "primary_only":
            by_qid = {c.qid: c for c in pool}
            original = historical_mentions[m.id] if historical_mentions is not None else m
            payload = prompt_hash(prompt(original, tuple(by_qid[q] for q in offered), legacy_nil_instruction=True))
        raw = result.get("raw_response") or {}
        usage = raw.get("usage") or {}
        outcome = {"status": result["status"], "qid": result["qid"], "retrieved": initial,
                   "ranked": ranked_qids, "offered": offered, "payload_group": payload,
                   "latency_ms": result.get("latency_ms"), "route": route,
                   "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                   "charge_event": raw.get("id") if variant.startswith("gpt-") else None,
                   "cost_usd": (result.get("metadata") or {}).get("accounted_usd")}
        outcomes[m.id] = outcome
    return outcomes


def compact_input_hash(predictions):
    return digest({f"{variant}/{order}": output for (variant, order), output in predictions.items()})
