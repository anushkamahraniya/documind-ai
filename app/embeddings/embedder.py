"""Text embeddings (BAAI/bge-base-en-v1.5 by default)."""

from __future__ import annotations

import threading

import numpy as np


class Embedder:
    def __init__(self, model_name: str, query_instruction: str = "", device: str | None = None, batch_size: int = 32):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name, device=device or None)
        get_dim = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = get_dim()
        self.query_instruction = query_instruction
        self.batch_size = batch_size
        self._lock = threading.Lock()

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        """Unit-length vectors, shape (n, dim). No instruction prefix for passages."""
        with self._lock:
            return self.model.encode(
                texts, batch_size=self.batch_size, normalize_embeddings=True, convert_to_numpy=True
            )

    def encode_query(self, text: str) -> np.ndarray:
        with self._lock:
            return self.model.encode(
                [self.query_instruction + text], normalize_embeddings=True, convert_to_numpy=True
            )[0]
