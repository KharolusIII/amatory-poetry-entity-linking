"""Versioned LatinCy inference and span-based NER and linking evaluation."""
from collections import Counter, defaultdict
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
from time import perf_counter

from ..contracts import Mention
from .context import dependency_diagnostics, window
from .references import accepted_targets
from .entity_types import matches_type


def source_offsets(source, parsed, *, normalize_uv=False):
    """Project the documented LatinCy text normalizations to the supplied edition."""
    if source == parsed:
        return range(len(source))
    original = [(i, c) for i, c in enumerate(source) if not c.isspace()]
    model = [(i, c) for i, c in enumerate(parsed) if not c.isspace()]
    transliteration = {"v": "u", "V": "U"} if normalize_uv else {}
    if ([c for _, c in original] != [c for _, c in model]
            and [transliteration.get(c, c) for _, c in original] != [c for _, c in model]):
        raise ValueError("LatinCy transformed non-whitespace characters")
    return {p: o for (o, _), (p, _) in zip(original, model, strict=True)}


class LatinCy:
    def __init__(self, name="la_core_web_lg", *, expected_spacy=None, expected_model=None, nlp=None):
        self.initialize_seconds = 0
        self.metadata = {"model": name}
        if nlp is None:
            tick = perf_counter()
            import spacy
            if expected_spacy and spacy.__version__ != expected_spacy:
                raise ValueError(f"Expected spaCy {expected_spacy}, got {spacy.__version__}")
            nlp = spacy.load(name)
            self.initialize_seconds = perf_counter() - tick
        self.nlp = nlp
        self.metadata.update(model_version=nlp.meta.get("version"), pipeline=list(nlp.pipe_names))
        if expected_model and self.metadata["model_version"] != expected_model:
            raise ValueError(f"Expected model {expected_model}, got {self.metadata['model_version']}")
        for package in ("spacy", "latincy-preprocess", "la-latincy-lookups", "thinc", "numpy"):
            try:
                self.metadata[package] = version(package)
            except PackageNotFoundError:
                self.metadata[package] = None

    def predict(self, texts, *, context=150, mark=False, dependencies=False):
        mentions, edges = [], {}
        poems = list(texts)
        normalize_uv = "uv_normalizer" in self.nlp.pipe_names
        for poem, doc in zip(poems, self.nlp.pipe(texts[p] for p in poems), strict=True):
            source = texts[poem]
            try:
                offsets = source_offsets(source, doc.text, normalize_uv=normalize_uv)
            except ValueError as exc:
                raise ValueError(f"Incompatible offsets for {poem}: {exc}") from exc
            if dependencies and doc.has_annotation("DEP"):
                edges[poem] = dependency_diagnostics(doc, source, offsets)
            for entity in doc.ents:
                lead = len(entity.text) - len(entity.text.lstrip())
                tail = len(entity.text.rstrip())
                if tail <= lead:
                    continue
                start = offsets[entity.start_char + lead]
                end = offsets[entity.start_char + tail - 1] + 1
                mention = Mention(f"{poem}.{start}.{end}", poem, source[start:end],
                                  entity.label_, "LatinCy", start, end,
                                  lemma=entity.lemma_ or entity.text)
                snippet, _, _ = window(source, mention, context, mark=mark)
                mentions.append(replace(mention, context=snippet))
        return tuple(mentions), edges


def _span(m):
    return m.poem_id, m.start, m.end


def _match(gold, predicted, mode, type_view="exact"):
    """Find one-to-one overlap matches; exact spans have priority as tie breakers."""
    by_poem = defaultdict(list)
    for index, mention in enumerate(predicted):
        by_poem[mention.poem_id].append((index, mention))
    choices = []
    for g in gold:
        eligible = []
        for index, p in by_poem[g.poem_id]:
            overlap = min(g.end, p.end) - max(g.start, p.start)
            exact = _span(g) == _span(p)
            if mode == "partial" and overlap > 0 or exact and (
                mode != "typed" or matches_type(g.entity_type, p.entity_type, type_view)
            ):
                union = max(g.end, p.end) - min(g.start, p.start)
                eligible.append((not exact, -overlap / union, index))
        choices.append([i for _, _, i in sorted(eligible)])
    assigned = {}

    def assign(g, visited):
        for p in choices[g]:
            if p in visited:
                continue
            visited.add(p)
            if p not in assigned or assign(assigned[p], visited):
                assigned[p] = g
                return True
        return False

    for g in sorted(range(len(gold)), key=lambda i: len(choices[i])):
        assign(g, set())
    return sorted((g, p) for p, g in assigned.items())


def _prf(correct, n_gold, n_pred, complete):
    recall = correct / n_gold if n_gold else None
    lower = correct / n_pred if n_pred else None
    return {"matches": correct, "gold": n_gold, "predicted": n_pred,
            "verified_reference_recall": recall, "precision": lower if complete else None,
            "observed_match_fraction": lower,
            "f1": 2 * correct / (n_gold + n_pred) if complete and n_gold + n_pred else None}


def evaluate_ner(rows, predicted, *, complete=False):
    eligible = [r for r in rows if r.status != "EXCLUDED"]
    known = [r.mention for r in eligible if r.mention.start is not None]
    by_span = defaultdict(list)
    for m in known:
        by_span[_span(m)].append(m)
    spans = [group[0] for group in by_span.values()]
    typed = [group[0] for group in by_span.values()
             if len({m.entity_type for m in group}) == 1 and group[0].entity_type != "UNKNOWN"]
    if complete and (len(known) != len(eligible) or len(spans) != len(typed) or len(spans) != len(known)):
        raise ValueError("Complete NER evaluation requires unique, typed and verified references")
    summary = {}
    for mode, gold in (("typed", typed), ("exact", spans), ("partial", spans)):
        pairs = _match(gold, predicted, mode)
        summary[mode] = _prf(len(pairs), len(gold), len(predicted), complete)
    summary["typed_any_of"] = _prf(len(_match(typed, predicted, "typed", "any_of")),
                                  len(typed), len(predicted), complete)
    if any(";" in mention.entity_type for mention in typed):
        for view in ("literal", "contextual"):
            summary[f"typed_{view}"] = _prf(len(_match(typed, predicted, "typed", view)),
                                            len(typed), len(predicted), complete)
    pairs = _match(typed, predicted, "exact")
    confusion = Counter((typed[g].entity_type, predicted[p].entity_type) for g, p in pairs)
    partial = _match(spans, predicted, "partial")
    exact_pred = {p for _, p in _match(spans, predicted, "exact")}
    overlap_pred = {p for _, p in partial}
    return {"metrics": summary, "missing_offsets": len(eligible) - len(known),
            "excluded_reference": len(rows) - len(eligible),
            "duplicate_offsets": len(known) - len(spans), "complete": complete,
            "confusion": [{"reference": g, "prediction": p, "count": n}
                          for (g, p), n in sorted(confusion.items())],
            "by_type": {label: _prf(confusion[label, label], sum(m.entity_type == label for m in typed),
                                    sum(m.entity_type == label for m in predicted), complete)
                        for label in sorted({m.entity_type for m in (*typed, *predicted)})},
            "boundary_review": [{"reference_id": spans[g].id, "prediction_id": predicted[p].id}
                                for g, p in partial if _span(spans[g]) != _span(predicted[p])],
            "unmatched_review": [m.id for p, m in enumerate(predicted) if p not in overlap_pred],
            "nonexact_prediction_ids": [m.id for p, m in enumerate(predicted) if p not in exact_pred]}


def evaluate_end_to_end(rows, predicted, outcomes, policy, *, complete=False, type_view="any_of"):
    # Conflicting or duplicate reference spans remain unadjudicated.
    eligible = [r for r in rows if r.status != "EXCLUDED"]
    span_counts = Counter(_span(r.mention) for r in eligible if r.mention.start is not None)
    scorable = [r for r in eligible if accepted_targets(r, policy)[0]]
    gold = [r for r in scorable if span_counts[_span(r.mention)] == 1]
    if complete and (len(gold) != len(eligible) or any(not r.occurrence_reviewed or r.mention.entity_type == "UNKNOWN"
                                                       for r in eligible)):
        raise ValueError("Complete end-to-end evaluation requires verified, scorable spans")
    pairs = dict(_match([r.mention for r in gold], predicted, "exact"))
    errors = Counter()
    correct = 0
    for g, row in enumerate(gold):
        target_status, targets = accepted_targets(row, policy)
        if g not in pairs:
            errors["detection"] += 1
            continue
        mention = predicted[pairs[g]]
        result = outcomes[mention.id]
        if not matches_type(row.mention.entity_type, mention.entity_type, type_view):
            errors["type"] += 1
        elif result["status"] == target_status and (not targets or result["qid"] in targets):
            correct += 1
        elif target_status == "NIL":
            errors["nil"] += 1
        elif target_status == "LINKED" and not set(targets).intersection(result["retrieved"]):
            errors["retrieval"] += 1
        elif target_status == "LINKED" and not set(targets).intersection(result["offered"]):
            errors["shortlist"] += 1
        else:
            errors["disambiguation"] += 1
    return {"metrics": _prf(correct, len(gold), len(predicted), complete), "errors": dict(errors),
            "type_view": type_view,
            "unverified_reference": len(eligible) - len(gold), "excluded_reference": len(rows) - len(eligible),
            "unscorable_reference": len(eligible) - len(scorable),
            "missing_offsets_with_target": sum(r.mention.start is None for r in scorable),
            "ambiguous_offsets_with_target": sum(span_counts[_span(r.mention)] > 1 for r in scorable),
            "complete": complete}
