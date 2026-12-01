"""Occurrence and context diagnostics for the exact corpus edition in use."""
from collections import Counter
import re

_UV = str.maketrans({"v": "u", "V": "U"})


def occurrences(text, surface):
    pattern = rf"(?<!\w){re.escape(surface)}(?!\w)"
    return [(m.start(), m.end()) for m in re.finditer(pattern, text, re.IGNORECASE)]


def boundary_proposals(text, surface, exact):
    """Find review candidates under length-preserving orthography or boundary normalization."""
    trimmed = surface.strip()
    if not trimmed:
        return []
    literal = set(exact)
    alternatives = []
    for start, end in occurrences(text.translate(_UV), trimmed.translate(_UV)):
        if (start, end) in literal:
            continue
        observed = text[start:end]
        transformations = []
        if trimmed != surface:
            transformations.append("trimmed_boundaries")
        if observed.lower() != trimmed.lower():
            transformations.append("u_v")
        if transformations:
            alternatives.append({"start": start, "end": end, "observed": observed,
                                 "line": text.count("\n", 0, start) + 1, "transformations": transformations})
    return alternatives


def occurrence_audit(rows, texts):
    occupied = Counter((r.mention.poem_id, r.mention.start, r.mention.end) for r in rows
                       if r.mention.start is not None)
    report = []
    for row in rows:
        m = row.mention
        text = texts[m.poem_id]
        possible = occurrences(text, m.surface)
        persisted = m.start, m.end
        duplicated = occupied[(m.poem_id, *persisted)] > 1
        report.append({"mention_id": m.id, "poem_id": m.poem_id, "surface": m.surface,
                       "start": m.start, "end": m.end, "possible_offsets": possible,
                       "boundary_proposals": boundary_proposals(text, m.surface, possible) if m.start is None else [],
                       "unassigned_offsets": [p for p in possible if not occupied[(m.poem_id, *p)]],
                       "repeated": len(possible) > 1, "duplicate_persisted_span": duplicated,
                       "occurrence_reviewed": row.occurrence_reviewed,
                       "needs_review": m.start is None or duplicated or
                       (len(possible) > 1 and not row.occurrence_reviewed),
                       "line": text.count("\n", 0, m.start) + 1 if m.start is not None else None})
    return report


def window(text, mention, mode, *, mark=False):
    """Return text and offsets relative to that text, with markers only on request."""
    if mode not in {150, 300, 500, "line", "stanza", "poem"}:
        raise ValueError("Unknown context mode")
    start, end = mention.start, mention.end
    if start is None:
        if mode != "poem" or mark:
            raise ValueError("This context requires an adjudicated occurrence")
        return text, None, None
    if text[start:end] != mention.surface:
        raise ValueError("Mention does not match the supplied poem")
    left, right = 0, len(text)
    if isinstance(mode, int):
        left, right = max(0, start - mode), min(len(text), end + mode)
    elif mode == "line":
        left = text.rfind("\n", 0, start) + 1
        right = text.find("\n", end)
        if right == -1:
            right = len(text)
    elif mode == "stanza":
        # Stanza units are defined by blank lines in the supplied edition.
        separators = list(re.finditer(r"\n[ \t]*\n", text))
        left = max((s.end() for s in separators if s.end() <= start), default=0)
        right = min((s.start() for s in separators if s.start() >= end), default=len(text))
    a, b = start - left, end - left
    context = text[left:right]
    if mark:
        opening, closing = "<mention>", "</mention>"
        context = f"{context[:a]}{opening}{context[a:b]}{closing}{context[b:]}"
        a, b = a + len(opening), b + len(opening)
    return context, a, b


def dependency_diagnostics(doc, text, offsets):
    """Exploratory parser evidence for dependencies that cross verse boundaries."""
    result = []
    for token in doc:
        if token.is_space or token.is_punct or token == token.head or token.head.is_space:
            continue
        start, head = offsets[token.idx], offsets[token.head.idx]
        start_line = text.count("\n", 0, start) + 1
        head_line = text.count("\n", 0, head) + 1
        if start_line != head_line:
            result.append({"dependent": token.text, "head": token.head.text, "label": token.dep_,
                           "dependent_offset": start, "head_offset": head,
                           "dependent_line": start_line, "head_line": head_line,
                           "distance_characters": abs(start - head),
                           "requires_philological_review": True})
    return result
