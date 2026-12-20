"""BM25 keyword search.

Unlike the baseline, common words are removed. Otherwise "What is the stock
price?" would match every chunk through "what", "is" and "the".
"""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

STOPWORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before being
    below between both but by can could did do does doing down during each few for from further had
    has have having he her here hers herself him himself his how i if in into is it its itself just
    me more most my myself no nor not of off on once only or other our ours ourselves out over own
    same she should so some such than that the their theirs them themselves then there these they
    this those through to too under until up very was we were what when where which while who whom
    why will with would you your yours yourself yourselves tell give show please explain describe
    list document documents""".split()
)

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


class BM25Index:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        docs = [tokenize(t) for t in texts]
        self.term_freqs = [Counter(d) for d in docs]
        self.doc_len = np.array([len(d) for d in docs], dtype=float)
        self.avgdl = max(float(self.doc_len.mean()) if docs else 0.0, 1e-9)
        n = len(docs)
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        terms = [t for t in set(tokenize(query)) if t in self.idf]
        scores = np.zeros(len(self.term_freqs))
        if not terms:
            return scores
        norm = self.k1 * (1 - self.b + self.b * self.doc_len / self.avgdl)
        for i, tf in enumerate(self.term_freqs):
            for t in terms:
                f = tf.get(t)
                if f:
                    scores[i] += self.idf[t] * f * (self.k1 + 1) / (f + norm[i])
        return scores

    def top(self, query: str, k: int) -> list[tuple[int, float]]:
        """(index, score) pairs with score > 0, best first."""
        s = self.scores(query)
        order = np.argsort(-s, kind="stable")[:k]
        return [(int(i), float(s[i])) for i in order if s[i] > 0]
