"""Inspect existing Laya/Vega response evidence without loading checkpoints."""
from collections import Counter
from math import isfinite


def audit(archive):
    summary = {}
    for family in ("laya_english", "laya_multilingual", "laya_typed", "laya_vega4b"):
        variants = {}
        for mode in ("direct", "rerank", "cascade"):
            records = archive.get((f"{family}_{mode}", "original"), {})
            counts, token_counts = Counter(), []
            for p in records.values():
                counts[p["status"]] += 1
                if p.get("route") == "primary_only":
                    counts["primary_only"] += 1
                    continue
                response = p.get("raw_response") or {}
                usage = response.get("usage") or {}
                counts["reported_truncation"] += bool(response.get("truncated") or usage.get("truncated"))
                counts["truncation_flag_reported"] += "truncated" in response or "truncated" in usage
                if type(usage.get("input_tokens")) is int:
                    token_counts.append(usage["input_tokens"])
                answer = response.get("answers", {}).get("entity_link", {})
                expected = {"NIL": "NIL", "NO_CANDIDATE": "NO_CANDIDATE"}.get(p["status"], p["qid"])
                counts["choice_mismatch"] += answer.get("choice") != expected
                values = (answer.get("probabilities") or {}).values()
                counts["with_probabilities"] += bool(values)
                counts["invalid_probability_values"] += any(
                    not isinstance(v, (float, int)) or not isfinite(v) or not 0 <= v <= 1 for v in values)
                counts["provider_calibrated_flag"] += response.get("calibrated") is True
            variants[mode] = {"records": len(records), **counts,
                              "input_tokens_min": min(token_counts, default=None),
                              "input_tokens_max": max(token_counts, default=None)}
        summary[family] = variants
    return {"source": "archived FULL690 original-order responses for Carmen 61 and 62",
            "status": "inconclusive_for_tokenizer_checkpoint_revision_and_cross_language_effect",
            "variants": summary}
