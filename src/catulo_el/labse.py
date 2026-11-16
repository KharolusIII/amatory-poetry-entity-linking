"""Legacy scoring with injectable encoder and optional lazy LaBSE model."""
from .contracts import DecisionStatus, LinkingDecision, RankedCandidate
from .jaiio_v1 import LATIN_MARKERS, TYPE_MAP


def _dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def _normalize(vector):
    vector = tuple(float(x) for x in vector)
    norm = _dot(vector, vector) ** 0.5
    if not norm:
        raise ValueError("Zero embedding")
    return tuple(x / norm for x in vector)


class LaBSERanker:
    name = "labse_jaiio_v1"

    def __init__(self, encoder=None, *, device="auto", model_name="LaBSE", allow_model_load=False,
                 similarity=None, max_ranked=10, signals=None):
        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("device must be auto, cpu or cuda")
        if encoder is None and not allow_model_load:
            raise ValueError("Model loading requires explicit allow_model_load")
        if similarity is None:
            try:
                from rapidfuzz import fuzz
            except ImportError as exc:
                raise ImportError("Install catulo-el[labse] for RapidFuzz") from exc
            similarity = lambda a, b: fuzz.token_sort_ratio(a, b) / 100
        self.similarity = similarity
        self.encoder = encoder
        self.device = device
        self.model_name = model_name
        self.allow_model_load = allow_model_load
        self.max_ranked = max_ranked
        self._vectors = {}
        self.signals = {k: True for k in ('embedding', 'type', 'string', 'latin', 'history')}
        if signals:
            if set(signals) - set(self.signals):
                raise ValueError('Unknown ablation signal')
            self.signals.update(signals)

    def _model(self):
        if self.encoder is None:
            from sentence_transformers import SentenceTransformer
            device = None if self.device == "auto" else self.device
            self.encoder = SentenceTransformer(self.model_name, device=device)
        return self.encoder

    def _encode(self, text):
        if text not in self._vectors:
            vector = self._model().encode(text, normalize_embeddings=True)
            self._vectors[text] = _normalize(vector)
        return self._vectors[text]

    @staticmethod
    def _type_score(label, p31):
        expected = TYPE_MAP.get(label, set())
        if not expected:
            return 0.5
        if not p31:
            return 0.3
        return 1.0 if expected.intersection(p31) else 0.2

    @staticmethod
    def _latin_bonus(description):
        return min(len(set(description.lower().split()) & LATIN_MARKERS) / 3, 1.0)

    @staticmethod
    def _historical(candidate, author):
        if author != "Catulo" or candidate.birth_year is None or candidate.death_year is None:
            return 0.0
        overlap = min(-54, candidate.death_year) - max(-84, candidate.birth_year)
        return -0.2 if overlap <= 0 else min(overlap / 30, 1.0) * 0.3

    def _string_score(self, mention, candidate):
        surface = mention.surface.lower()
        lemma = (mention.lemma or mention.surface).lower()
        label = candidate.labels[0].lower()
        alias = max((self.similarity(query, item.lower()) for query in (surface, lemma)
                     for item in candidate.aliases), default=0.0)
        return max(self.similarity(lemma, label), self.similarity(surface, label), alias * 1.05)

    def rank(self, mention, candidates):
        if not candidates:
            return ()
        if mention.context is None:
            raise ValueError("LaBSE ranking requires text context")
        context = self._encode(f"{mention.surface} . {mention.context}") if self.signals['embedding'] else None
        scored = []
        for candidate in candidates:
            description = candidate.descriptions[0] if candidate.descriptions else ""
            embedding = _dot(context, self._encode(f"{candidate.labels[0]} : {description}")) if context is not None else 0
            score = (0.45 * embedding + (0.25 * self._type_score(mention.entity_type, candidate.p31) if self.signals['type'] else 0)
                     + (0.15 * self._string_score(mention, candidate) if self.signals['string'] else 0)
                     + (0.05 * self._latin_bonus(description) if self.signals['latin'] else 0)
                     + (self._historical(candidate, mention.author) if self.signals['history'] else 0))
            scored.append((candidate, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return tuple(RankedCandidate(candidate, score, index)
                     for index, (candidate, score) in enumerate(scored[:self.max_ranked], 1))


class ThresholdPolicy:
    def __init__(self, threshold=0.3):
        self.threshold = threshold

    def decide(self, mention, ranked):
        if not ranked:
            return LinkingDecision(mention.id, DecisionStatus.NO_CANDIDATE, None, reason="No ranked candidate")
        ranked = tuple(ranked)
        if ranked[0].score < self.threshold:
            return LinkingDecision(mention.id, DecisionStatus.ABSTAIN, None, ranked, "Below JAIIO threshold")
        return LinkingDecision(mention.id, DecisionStatus.LINKED, ranked[0].candidate.qid, ranked, "JAIIO threshold")
