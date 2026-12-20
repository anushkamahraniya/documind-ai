"""Simple fake versions of the embedding model, reranker and LLM.

They let the API tests run the whole pipeline (upload -> index -> retrieve ->
answer -> cite) in seconds, with no GPU or downloads.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np

from app.generation.prompts import INSUFFICIENT, REWRITE_SYSTEM
from app.retrieval.bm25 import tokenize
from app.services.smalltalk import CHAT_SYSTEM, GENERAL_SYSTEM


class FakeEmbedder:
    """Hashed bag-of-words vectors: texts sharing words have high cosine similarity."""

    dim = 768

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim)
        for tok in tokenize(text):
            v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        return np.array([self._vec(t) for t in texts])

    def encode_query(self, text: str) -> np.ndarray:
        return self._vec(text)


class FakeReranker:
    """Relevance = share of query words present in the passage."""

    def score(self, query: str, passages: list[str]) -> np.ndarray:
        q = set(tokenize(query))
        return np.array([len(q & set(tokenize(p))) / max(len(q), 1) for p in passages])


class FakeLLM:
    """Answers with the first sentence of the best-overlapping source and cites it."""

    def __init__(self):
        self.calls: list[list[dict]] = []

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        self.calls.append(messages)
        system, user = messages[0]["content"], messages[-1]["content"]
        if system == REWRITE_SYSTEM:
            return user.rsplit("Latest question:", 1)[-1].strip()
        if system.startswith(CHAT_SYSTEM):
            return "Hello! Ask me anything about your documents."
        if system == GENERAL_SYSTEM:
            return "From general knowledge: here is an answer."
        sources = re.findall(r"<source id=\"S(\d+)\"[^>]*>\n(.*?)\n</source>", user, flags=re.DOTALL)
        question = user.rsplit("Question:", 1)[-1] if "Question:" in user else user.rsplit("\n", 1)[-1]
        q = set(tokenize(question))
        best = max(sources, key=lambda s: len(q & set(tokenize(s[1]))), default=None)
        if "JSON" in system:
            return '{"revenue": {"value": "4.8 million EUR", "source": "S1"}, "ceo": {"value": null, "source": null}}'
        if best is None or (q and not q & set(tokenize(best[1]))):
            return INSUFFICIENT
        first_sentence = re.split(r"(?<=[.!?])\s", best[1].strip())[0]
        return f"{first_sentence} [S{best[0]}]"
