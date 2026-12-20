"""Document list for the CLI, stored as a JSON file.

Kept simple on purpose (one process only). The web app uses the database instead.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from app.ingestion.schemas import DocumentRecord


class DocumentRegistry:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._docs: dict[str, DocumentRecord] = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._docs = {k: DocumentRecord.model_validate(v) for k, v in raw.items()}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        payload = {k: v.model_dump(mode="json") for k, v in self._docs.items()}
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: readers never see a half-written file

    def get(self, doc_id: str) -> DocumentRecord | None:
        return self._docs.get(doc_id)

    def list(self, owner_id: str) -> list[DocumentRecord]:
        docs = [d for d in self._docs.values() if d.owner_id == owner_id]
        return sorted(docs, key=lambda d: d.created_at)

    def find_by_hash(self, owner_id: str, content_hash: str) -> DocumentRecord | None:
        return next(
            (d for d in self._docs.values() if d.owner_id == owner_id and d.content_hash == content_hash),
            None,
        )

    def find_by_filename(self, owner_id: str, filename: str) -> DocumentRecord | None:
        return next(
            (d for d in self._docs.values() if d.owner_id == owner_id and d.filename == filename),
            None,
        )

    def upsert(self, record: DocumentRecord) -> None:
        with self._lock:
            self._docs[record.doc_id] = record
            self._save()

    def delete(self, doc_id: str) -> None:
        with self._lock:
            self._docs.pop(doc_id, None)
            self._save()
