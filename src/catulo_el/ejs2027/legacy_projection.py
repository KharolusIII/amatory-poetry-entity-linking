"""Projection of the project's own published JAIIO predictions."""
from collections import defaultdict
import json
import re

from ..contracts import Mention
from .master_comparison import status_of
from .references import QID

UV = str.maketrans("vV", "uU")


def ordered_positions(options):
    """Return the intervals forced by all nonoverlapping monotone assignments."""
    earliest, latest = [], []
    end = -1
    for intervals in options:
        next_span = next((x for x in intervals if x[0] >= end), None)
        if next_span is None:
            return None
        earliest.append(next_span)
        end = next_span[1]
    start = float("inf")
    for intervals in reversed(options):
        next_span = next((x for x in reversed(intervals) if x[1] <= start), None)
        if next_span is None:
            return None
        latest.append(next_span)
        start = next_span[0]
    return [lo if lo == hi else None for lo, hi in zip(earliest, reversed(latest), strict=True)]


def bert_intervals(active, options):
    """Reproduce the archived BERT per-surface projection with verified anchors."""
    groups = defaultdict(list)
    result = [None] * len(active)
    for i, (_, _, surface) in enumerate(active):
        groups[surface.translate(UV)].append(i)
    for group in groups.values():
        fixed, displaced = set(), []
        for i in group:
            _, p, surface = active[i]
            start = p["start"] + len(p["surface_form"]) - len(p["surface_form"].lstrip())
            span = start, start + len(surface)
            if span in options[i] and span not in fixed:
                result[i] = span
                fixed.add(span)
            else:
                displaced.append(i)
        available = [x for x in options[group[0]] if x not in fixed]
        if len(available) == len(displaced):
            for i, span in zip(displaced, available, strict=True):
                result[i] = span
    return result


def projected_archive(repo, texts, family):
    """Align unchanged JAIIO archives to the released Unicode coordinates."""
    mentions, outcomes, diagnostics = [], {}, []
    for poem, text in texts.items():
        stem = poem + ("_linked" if family == "bert" else "") + ".json"
        archive = json.loads((repo / "output" / family / "Catulo" / stem).read_text(encoding="utf-8-sig"))
        raw = []
        for index, pred in enumerate(archive["mentions"]):
            if all(isinstance(pred.get(k), int) for k in ("start", "end")) and pred.get("ner_label"):
                raw.append((index, pred))
            else:
                diagnostics.append({"poem": poem, "surface": pred.get("surface_form"),
                                    "reason": "without_offsets_or_type"})
        raw.sort(key=lambda x: (x[1]["start"], x[1]["end"]))
        content = text.translate(UV)
        active, options = [], []
        for index, p in raw:
            surface = p["surface_form"].strip()
            pattern = r"\s+".join(re.escape(word.translate(UV)) for word in surface.split())
            if poem.endswith("_061") and surface == "Aurunculeia":
                pattern = r"A[uU]-\r?\nrunculeia"
            if not surface:
                continue
            intervals = [m.span() for m in re.finditer(pattern, content)]
            lexical = [(a, b) for a, b in intervals if (not a or not content[a-1].isalpha())
                       and (b == len(content) or not content[b].isalpha()
                            or any(content.startswith(s, b) and (
                                b + len(s) == len(content) or not content[b + len(s)].isalpha()
                            ) for s in ("que", "qve", "ue", "ne")))]
            if lexical:
                intervals = lexical
            if not intervals:
                diagnostics.append({"poem": poem, "surface": surface, "reason": "literal_unavailable"})
                continue
            active.append((index, p, surface))
            options.append(intervals)
        aligned = bert_intervals(active, options) if family == "bert" else ordered_positions(options)
        if aligned is None:
            # Unique surface intervals survive a failed sequence alignment.
            aligned = [intervals[0] if len(intervals) == 1 else None for intervals in options]
        for (index, p, surface), interval in zip(active, aligned, strict=True):
            start = p["start"] + len(p["surface_form"]) - len(p["surface_form"].lstrip())
            if interval is None:
                diagnostics.append({"poem": poem, "surface": surface, "reason": "ambiguous_projection"})
                continue
            a, b = interval
            mid = f"{poem}.{family}.{index}"
            mentions.append(Mention(mid, poem, text[a:b], p["ner_label"], "JAIIO tag", a, b))
            linked = p.get("qid") or ""
            outcomes[mid] = status_of(linked if QID.fullmatch(linked) else None)
            if (a, b) != (start, start + len(surface)):
                diagnostics.append({"poem": poem, "surface": surface, "reason": "projected",
                                    "before": [start, start + len(surface)], "after": [a, b]})
    return mentions, outcomes, {d["poem"] for d in diagnostics if d["reason"] == "without_offsets_or_type"}
