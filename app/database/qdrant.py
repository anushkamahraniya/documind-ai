"""Qdrant vector store: a local folder by default, or a server if RAG_QDRANT_URL is set.

Every search filters by owner and by allowed document ids, so a bug elsewhere
can't leak another user's vectors.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)


@dataclass(frozen=True)
class VectorHit:
    chunk_id: str
    doc_id: str
    score: float


class VectorStore:
    def __init__(self, collection: str, dim: int = 768, path: str | None = None, url: str | None = None):
        if url:
            self.client = QdrantClient(url=url)
        elif path == ":memory:":
            self.client = QdrantClient(location=":memory:")
        else:
            self.client = QdrantClient(path=path)
        self.collection = collection
        self.dim = dim
        self.is_server = bool(url)
        self._lock = threading.Lock()  # the local client can't handle concurrent writes
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection, vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE)
            )
            if self.is_server:  # payload indexes make filtered search fast on a server
                for field, schema in (("owner_id", PayloadSchemaType.INTEGER), ("doc_id", PayloadSchemaType.KEYWORD)):
                    self.client.create_payload_index(self.collection, field, field_schema=schema)

    @staticmethod
    def _filter(owner_id: int, doc_ids: list[str] | None = None) -> Filter:
        must = [FieldCondition(key="owner_id", match=MatchValue(value=owner_id))]
        if doc_ids is not None:
            must.append(FieldCondition(key="doc_id", match=MatchAny(any=list(doc_ids))))
        return Filter(must=must)

    def upsert(self, owner_id: int, doc_id: str, chunk_ids: list[str], vectors: np.ndarray) -> None:
        points = [
            PointStruct(id=cid, vector=vec.tolist(), payload={"owner_id": owner_id, "doc_id": doc_id})
            for cid, vec in zip(chunk_ids, vectors)
        ]
        with self._lock:
            for start in range(0, len(points), 256):
                self.client.upsert(self.collection, points=points[start : start + 256])

    def search(self, owner_id: int, doc_ids: list[str], query: np.ndarray, limit: int) -> list[VectorHit]:
        if not doc_ids:
            return []
        with self._lock:
            result = self.client.query_points(
                self.collection,
                query=query.tolist(),
                query_filter=self._filter(owner_id, doc_ids),
                limit=limit,
                with_payload=True,
            )
        return [VectorHit(str(p.id).replace("-", ""), p.payload["doc_id"], float(p.score)) for p in result.points]

    def delete_document(self, owner_id: int, doc_id: str) -> None:
        with self._lock:
            self.client.delete(
                self.collection, points_selector=FilterSelector(filter=self._filter(owner_id, [doc_id]))
            )

    def delete_owner(self, owner_id: int) -> None:
        with self._lock:
            self.client.delete(self.collection, points_selector=FilterSelector(filter=self._filter(owner_id)))

    def count(self, owner_id: int, doc_ids: list[str] | None = None) -> int:
        with self._lock:
            return self.client.count(self.collection, count_filter=self._filter(owner_id, doc_ids)).count

    def close(self) -> None:
        self.client.close()
