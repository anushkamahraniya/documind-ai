"""Two first-stage retrievers: BM25 (lexical) and dense (BGE embeddings)."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from baseline.chunker import Chunk


@dataclass(frozen=True)
class SearchResult:
    chunk: Chunk
    score: float


def _top_k(chunks: list[Chunk], scores: np.ndarray, top_k: int) -> list[SearchResult]:
    order = np.argsort(-scores, kind="stable")[:top_k]
    return [SearchResult(chunks[i], float(scores[i])) for i in order]


# --- BM25 ---

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lower-case alphanumeric tokens. No stemming or stop-word removal in the baseline."""
    return _TOKEN.findall(text.lower())


class BM25Retriever:
    """Okapi BM25, written straight from the formula in docs/01_foundations.md."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1 = k1
        self.b = b

        docs = [tokenize(c.text) for c in chunks]
        self.term_freqs = [Counter(d) for d in docs]
        self.doc_len = np.array([len(d) for d in docs], dtype=float)
        self.avgdl = max(float(self.doc_len.mean()) if docs else 0.0, 1e-9)

        n_docs = len(docs)
        doc_freq: Counter[str] = Counter()
        for d in docs:
            doc_freq.update(set(d))
        # "+1" inside the log keeps IDF positive even for very common terms.
        self.idf = {
            term: math.log(1 + (n_docs - df + 0.5) / (df + 0.5)) for term, df in doc_freq.items()
        }

    def score(self, query: str) -> np.ndarray:
        terms = [t for t in tokenize(query) if t in self.idf]
        scores = np.zeros(len(self.chunks))
        for i, tf in enumerate(self.term_freqs):
            length_norm = self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl)
            for term in terms:
                f = tf.get(term, 0)
                if f:
                    scores[i] += self.idf[term] * f * (self.k1 + 1) / (f + length_norm)
        return scores

    def search(self, query: str, top_k: int) -> list[SearchResult]:
        scores = self.score(query)
        # A chunk with no query words scores 0 and is never used as evidence.
        return [r for r in _top_k(self.chunks, scores, top_k) if r.score > 0]


# --- Dense ---


class DenseRetriever:
    """Exact cosine-similarity search over L2-normalised BGE embeddings."""

    def __init__(
        self,
        chunks: list[Chunk],
        model_name: str,
        query_instruction: str = "",
        device: str | None = None,
        batch_size: int = 32,
    ):
        from sentence_transformers import SentenceTransformer  # heavy import, loaded on demand

        self.chunks = chunks
        self.query_instruction = query_instruction
        self.model = SentenceTransformer(model_name, device=device)
        # Shape (N, d). Rows have unit length, so a dot product equals cosine similarity.
        self.matrix = self.model.encode(
            [c.text for c in chunks],
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=len(chunks) > 64,
        )

    def search(self, query: str, top_k: int) -> list[SearchResult]:
        query_vec = self.model.encode(
            [self.query_instruction + query], normalize_embeddings=True, convert_to_numpy=True
        )[0]
        scores = self.matrix @ query_vec  # (N, d) @ (d,) -> (N,)
        return _top_k(self.chunks, scores, top_k)
