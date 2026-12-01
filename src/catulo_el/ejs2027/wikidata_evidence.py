"""Bounded, explicit Wikidata evidence for retrieval experiments."""
from collections import deque

from .references import QID


def item_values(claims, property_id):
    return tuple(dict.fromkeys(x["id"] for x in claims.get(property_id, ())
                               if isinstance(x, dict) and QID.fullmatch(x.get("id", ""))))


def redirected_qid(requested, entity):
    """Resolve an explicit Wikibase redirect, never a relation like P460."""
    redirect = entity.get("redirects")
    if redirect is None:
        if entity.get("id", requested) != requested:
            raise ValueError(f"Unexpected entity identifier for {requested}")
        return requested
    target = redirect.get("to", "")
    if redirect.get("from") != requested or not QID.fullmatch(target) or entity.get("id") != target:
        raise ValueError(f"Invalid Wikidata redirect for {requested}")
    return target


def class_evidence(direct, graph, depth, blocked_roots):
    """Measure demonstrated paths, including positive evidence of incompatibility."""
    queue = deque((qid, 0) for qid in direct)
    seen, unresolved = {}, set()
    while queue:
        qid, level = queue.popleft()
        if qid in seen:
            continue
        seen[qid] = level
        if level == depth:
            continue
        parents = graph.get(qid)
        if parents is None:
            unresolved.add(qid)
        else:
            queue.extend((parent, level + 1) for parent in parents)
    blocked = sorted(seen.keys() & set(blocked_roots))
    return {"direct_classes": list(direct), "class_depths": seen, "blocked_roots": blocked,
            "unresolved_classes": sorted(unresolved),
            "status": "incompatible" if blocked else "no_p31" if not direct else "no_conflict_observed"}
