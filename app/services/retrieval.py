"""Hybrid search: vectors (Qdrant) + BM25, merged with RRF, then reranked."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document
from app.generation.prompts import page_label
from app.retrieval.bm25 import BM25Index
from app.retrieval.hybrid import reciprocal_rank_fusion
from app.services.model_manager import ModelUnavailableError

if TYPE_CHECKING:
    from app.services.context import AppContext

logger = logging.getLogger(__name__)

RetrievalMode = Literal["hybrid", "dense", "bm25"]


@dataclass
class Passage:
    chunk_id: str
    doc_id: str
    filename: str
    text: str
    page_start: int | None
    page_end: int | None
    section: str | None
    chunk_index: int
    dense_score: float | None = None
    dense_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["page_label"] = page_label(self.page_start, self.page_end)
        for key in ("dense_score", "bm25_score", "rrf_score", "rerank_score"):
            if d[key] is not None:
                d[key] = round(d[key], 4)
        return d


@dataclass
class RetrievalResult:
    query: str
    mode: str
    passages: list[Passage]
    reranked: bool
    authorized_documents: int
    dense_hits: int = 0
    bm25_hits: int = 0
    candidates: int = 0
    warnings: list[str] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)

    def diagnostics(self) -> dict:
        return {
            "query": self.query,
            "mode": self.mode,
            "reranked": self.reranked,
            "authorized_documents": self.authorized_documents,
            "dense_hits": self.dense_hits,
            "bm25_hits": self.bm25_hits,
            "candidates": self.candidates,
            "timings_ms": self.timings_ms,
        }


class RetrievalService:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self._bm25_cache: OrderedDict[tuple, tuple[BM25Index, list[str]]] = OrderedDict()
        self._versions: dict[int, int] = {}
        self._lock = threading.Lock()

    def invalidate(self, owner_id: int) -> None:
        """Called whenever a user's indexed chunks change."""
        with self._lock:
            self._versions[owner_id] = self._versions.get(owner_id, 0) + 1

    def _bm25(self, db: Session, owner_id: int, doc_ids: list[str]) -> tuple[BM25Index, list[str]]:
        key = (owner_id, frozenset(doc_ids), self._versions.get(owner_id, 0))
        with self._lock:
            if key in self._bm25_cache:
                self._bm25_cache.move_to_end(key)
                return self._bm25_cache[key]
        rows = db.execute(
            select(Chunk.id, Chunk.text, Chunk.section).where(
                Chunk.owner_id == owner_id, Chunk.document_id.in_(doc_ids)
            )
        ).all()
        index = BM25Index([f"{r.section or ''} {r.text}" for r in rows], self.ctx.settings.bm25_k1, self.ctx.settings.bm25_b)
        entry = (index, [r.id for r in rows])
        with self._lock:
            self._bm25_cache[key] = entry
            while len(self._bm25_cache) > 32:
                self._bm25_cache.popitem(last=False)
        return entry

    def retrieve(
        self,
        db: Session,
        owner_id: int,
        query: str,
        doc_ids: list[str],
        mode: RetrievalMode = "hybrid",
        rerank: bool = True,
    ) -> RetrievalResult:
        """Rank chunks from doc_ids (already checked as allowed) for the query."""
        s = self.ctx.settings
        result = RetrievalResult(query=query, mode=mode, passages=[], reranked=False, authorized_documents=len(doc_ids))
        if not doc_ids or not query.strip():
            return result

        dense: dict[str, tuple[int, float]] = {}
        sparse: dict[str, tuple[int, float]] = {}

        if mode in ("hybrid", "dense"):
            t = time.perf_counter()
            try:
                qvec = self.ctx.models.embedder().encode_query(query)
                hits = self.ctx.vector_store.search(owner_id, doc_ids, qvec, s.dense_top_k)
                dense = {h.chunk_id: (rank, h.score) for rank, h in enumerate(hits, start=1)}
            except ModelUnavailableError as exc:
                if mode == "dense":
                    raise
                result.warnings.append(f"Dense retrieval unavailable, keyword search only. ({exc})")
            result.timings_ms["dense"] = round((time.perf_counter() - t) * 1000, 1)

        if mode in ("hybrid", "bm25"):
            t = time.perf_counter()
            index, chunk_ids = self._bm25(db, owner_id, doc_ids)
            sparse = {chunk_ids[i]: (rank, score) for rank, (i, score) in enumerate(index.top(query, s.bm25_top_k), start=1)}
            result.timings_ms["bm25"] = round((time.perf_counter() - t) * 1000, 1)

        result.dense_hits, result.bm25_hits = len(dense), len(sparse)
        rankings = [sorted(r, key=lambda c: r[c][0]) for r in (dense, sparse) if r]
        fused = reciprocal_rank_fusion(rankings, k=s.rrf_k)[: s.rerank_candidates]
        result.candidates = len(fused)
        if not fused:
            return result

        # Load the candidate chunks, again limited to this owner, just to be safe.
        ids = [cid for cid, _ in fused]
        rows = db.execute(
            select(Chunk, Document.filename)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_(ids), Chunk.owner_id == owner_id)
        ).all()
        by_id = {chunk.id: (chunk, filename) for chunk, filename in rows}

        passages = []
        for cid, rrf in fused:
            if cid not in by_id:
                continue  # vector exists but row was deleted: skip stale hit
            chunk, filename = by_id[cid]
            p = Passage(cid, chunk.document_id, filename, chunk.text, chunk.page_start, chunk.page_end,
                        chunk.section, chunk.chunk_index, rrf_score=rrf)
            if cid in dense:
                p.dense_rank, p.dense_score = dense[cid]
            if cid in sparse:
                p.bm25_rank, p.bm25_score = sparse[cid]
            passages.append(p)

        if rerank and passages:
            reranker = self.ctx.models.reranker()
            if reranker is None:
                result.warnings.append("Reranker unavailable: passages are ordered by fused rank.")
            else:
                t = time.perf_counter()
                scores = reranker.score(query, [p.text for p in passages])
                for p, score in zip(passages, scores):
                    p.rerank_score = float(score)
                passages.sort(key=lambda p: p.rerank_score, reverse=True)
                result.reranked = True
                result.timings_ms["rerank"] = round((time.perf_counter() - t) * 1000, 1)

        result.passages = passages
        return result

    def select_evidence(self, result: RetrievalResult) -> list[Passage]:
        """Passages strong enough to be shown to the LLM as evidence."""
        s = self.ctx.settings
        if result.reranked:
            keep = [p for p in result.passages if (p.rerank_score or 0) >= s.min_rerank_score]
        else:
            keep = [p for p in result.passages if p.dense_score is not None and p.dense_score >= s.min_dense_score]
        return keep[: s.context_passages]
