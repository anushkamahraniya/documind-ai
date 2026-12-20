"""Loads the embedding model, reranker and LLM on demand, thread-safely.

Each one reports a status (not_loaded, loading, ready, disabled, error) that the
UI shows, so the app never pretends a model works when it doesn't.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)


class ModelUnavailableError(RuntimeError):
    pass


class _Component:
    def __init__(self, name: str, model_name: str, enabled: bool, factory: Callable[[], Any], instance: Any = None):
        self.name = name
        self.model_name = model_name
        self.enabled = enabled
        self.factory = factory
        self.instance = instance
        self.status = "ready" if instance is not None else ("not_loaded" if enabled else "disabled")
        self.error: str | None = None
        self.load_seconds: float | None = None
        self._lock = threading.Lock()

    def get(self) -> Any:
        if self.instance is not None:
            return self.instance
        if not self.enabled:
            raise ModelUnavailableError(f"{self.name} is disabled in the configuration.")
        with self._lock:
            if self.instance is None:
                if self.status == "error":
                    raise ModelUnavailableError(f"{self.name} failed to load: {self.error}")
                self.status = "loading"
                start = time.perf_counter()
                try:
                    self.instance = self.factory()
                except Exception as exc:  # report any loading failure (OOM, missing package, no download)
                    logger.exception("Failed to load %s", self.name)
                    self.status, self.error = "error", f"{type(exc).__name__}: {exc}"[:500]
                    raise ModelUnavailableError(f"{self.name} failed to load: {self.error}") from exc
                self.load_seconds = round(time.perf_counter() - start, 1)
                self.status = "ready"
                logger.info("%s loaded in %.1fs", self.name, self.load_seconds)
        return self.instance

    def describe(self) -> dict:
        return {
            "name": self.name,
            "model": self.model_name,
            "status": self.status,
            "error": self.error,
            "load_seconds": self.load_seconds,
        }


class ModelManager:
    def __init__(self, settings: Settings, embedder: Any = None, reranker: Any = None, llm: Any = None):
        s = settings

        def make_embedder():
            from app.embeddings.embedder import Embedder

            return Embedder(s.embedding_model, s.embedding_query_instruction, s.device, s.embedding_batch_size)

        def make_reranker():
            from app.retrieval.reranker import Reranker

            return Reranker(s.reranker_model, s.device)

        def make_llm():
            if s.llm_provider == "api":
                from app.generation.api_llm import ApiChatLLM

                return ApiChatLLM(s.llm_api_base, s.llm_api_key.get_secret_value(), s.llm_api_model,
                                  s.llm_max_new_tokens, s.llm_api_timeout)
            from app.generation.llm import ChatLLM

            return ChatLLM(s.llm_model, s.llm_load_in_4bit, s.llm_max_new_tokens)

        self.embedder_c = _Component("Embedding model", s.embedding_model, True, make_embedder, embedder)
        self.reranker_c = _Component("Reranker", s.reranker_model, s.reranker_enabled, make_reranker, reranker)
        self.llm_c = _Component("Language model", s.llm_name, s.llm_enabled, make_llm, llm)

    def embedder(self):
        return self.embedder_c.get()

    def reranker(self):
        """The reranker, or None if it's off or failed (results then keep RRF order)."""
        try:
            return self.reranker_c.get()
        except ModelUnavailableError:
            return None

    def llm(self):
        """The LLM, or None if it's off or failed (answers then quote passages instead)."""
        try:
            return self.llm_c.get()
        except ModelUnavailableError:
            return None

    def require_llm(self):
        return self.llm_c.get()

    def warmup(self) -> None:
        for component in (self.embedder_c, self.reranker_c, self.llm_c):
            if component.enabled:
                try:
                    component.get()
                except ModelUnavailableError:
                    pass

    def status(self) -> dict:
        info = {}
        try:
            import torch

            if torch.cuda.is_available():
                free, total = torch.cuda.mem_get_info()
                info = {
                    "device": torch.cuda.get_device_name(0),
                    "gpu_memory_used_gb": round((total - free) / 1e9, 2),
                    "gpu_memory_total_gb": round(total / 1e9, 2),
                }
            else:
                info = {"device": "cpu"}
        except ImportError:
            info = {"device": "unknown (PyTorch not installed)"}
        return {
            "components": [c.describe() for c in (self.embedder_c, self.reranker_c, self.llm_c)],
            **info,
        }
