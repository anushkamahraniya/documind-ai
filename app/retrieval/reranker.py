"""Cross-encoder reranking (BAAI/bge-reranker-base by default)."""

from __future__ import annotations

import threading

import numpy as np


class Reranker:
    """Score each (query, passage) pair together. Returns relevance from 0 to 1."""

    def __init__(self, model_name: str, device: str | None = None, max_length: int = 512):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name, device=device or None, max_length=max_length)
        self._lock = threading.Lock()

    def score(self, query: str, passages: list[str]) -> np.ndarray:
        if not passages:
            return np.zeros(0)
        with self._lock:
            # CrossEncoder already applies a sigmoid here, so these are probabilities.
            # (A second sigmoid would squash every score into 0.5-0.73.)
            scores = self.model.predict(
                [(query, p) for p in passages], convert_to_numpy=True, show_progress_bar=False
            )
        return np.clip(np.asarray(scores, dtype=float).reshape(-1), 0.0, 1.0)
