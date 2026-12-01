"""Small lexical ranking controls over a fixed candidate pool."""
from collections import Counter
from difflib import SequenceMatcher
from math import fsum, log1p
import re


def _tokens(value):
    return re.findall(r"[^\W\d_]+", value.casefold())


def rank_lexical(query_forms, ordered, enriched):
    forms = [tuple(_tokens(form)) for form in query_forms]
    forms = list(dict.fromkeys(form for form in forms if form))
    terms = {}
    for qid in ordered:
        data = enriched.get(qid, {}).get("candidate", {})
        strings = [*data.get("labels", ()), *data.get("aliases", ())]
        terms[qid] = list(dict.fromkeys(tuple(_tokens(s)) for s in strings if s != qid))
    docs = {qid: Counter(token for name in names for token in name) for qid, names in terms.items()}
    mean = fsum(map(Counter.total, docs.values())) / len(docs) if docs else 0
    df = Counter(token for doc in docs.values() for token in doc)
    features = {}
    for qid, doc in docs.items():
        length_factor = 1.2 * (.25 + .75 * doc.total() / mean) if mean else 0
        bm25 = max((fsum(log1p((len(docs) - df[t] + .5) / (df[t] + .5))
                         * 2.2 * doc[t] / (doc[t] + length_factor)
                         for t in set(form) if doc[t]) for form in forms), default=0.0)
        lexical = max((SequenceMatcher(None, " ".join(form), " ".join(name)).ratio()
                       for form in forms for name in terms[qid]), default=0.0)
        features[qid] = {"bm25": bm25, "string": lexical}
    bm25_order = sorted(ordered, key=lambda qid: -features[qid]["bm25"])
    string_order = sorted(ordered, key=lambda qid: -features[qid]["string"])
    rank_lists = [{qid: i for i, qid in enumerate(order, 1)} for order in (ordered, bm25_order, string_order)]
    hybrid = sorted(ordered, key=lambda qid: -fsum(1 / (20 + ranks[qid]) for ranks in rank_lists))
    return {"bm25": bm25_order, "string": string_order, "rrf_hybrid": hybrid}, features
