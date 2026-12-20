"""File-based ingestion for the CLI: validate -> dedupe -> store -> parse -> clean -> chunk.

Status is saved at every step, so failures show up instead of being silent.
Chunks go to <processed_dir>/<owner>/<doc_id>.jsonl. The web app uses
app/services/ingestion.py instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from app.config import Settings, get_settings
from app.ingestion.chunking import EmbedFn, chunk_document
from app.ingestion.parser import ParseError, parse_document
from app.ingestion.preprocessing import clean_document
from app.ingestion.registry import DocumentRegistry
from app.ingestion.schemas import ChunkStrategy, DocumentRecord, IngestionStatus
from app.ingestion.validation import (
    FileValidationError,
    safe_filename,
    validate_owner_id,
    validate_upload,
)

logger = logging.getLogger(__name__)

MB = 1024 * 1024


class IngestOutcome(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    DUPLICATE = "duplicate"


@dataclass
class IngestResult:
    record: DocumentRecord
    outcome: IngestOutcome


def _now() -> datetime:
    return datetime.now(UTC)


class IngestionPipeline:
    def __init__(self, settings: Settings | None = None, embed_fn: EmbedFn | None = None):
        self.settings = settings or get_settings()
        self.raw_dir = Path(self.settings.raw_dir)
        self.processed_dir = Path(self.settings.processed_dir)
        self.registry = DocumentRegistry(self.processed_dir / "registry.json")
        self._embed_fn = embed_fn

    # --- public API ----------------------------------------------------------

    def ingest(
        self,
        filename: str,
        data: bytes,
        owner_id: str = "local",
        declared_mime: str | None = None,
        strategy: ChunkStrategy | str | None = None,
    ) -> IngestResult:
        """Validate and process one upload. Raises FileValidationError for rejected files."""
        validate_owner_id(owner_id)
        name = safe_filename(filename)
        file_type = validate_upload(
            name,
            data,
            max_bytes=int(self.settings.max_upload_mb * MB),
            declared_mime=declared_mime,
            max_uncompressed_bytes=int(self.settings.max_docx_uncompressed_mb * MB),
        )
        content_hash = hashlib.sha256(data).hexdigest()

        duplicate = self.registry.find_by_hash(owner_id, content_hash)
        if duplicate is not None:
            return IngestResult(duplicate, IngestOutcome.DUPLICATE)

        existing = self.registry.find_by_filename(owner_id, name)
        if existing is not None:
            self._raw_path(existing).unlink(missing_ok=True)
            record = existing.model_copy(
                update={
                    "file_type": file_type,
                    "content_hash": content_hash,
                    "size_bytes": len(data),
                    "version": existing.version + 1,
                    "status": IngestionStatus.PENDING,
                    "error": None,
                    "updated_at": _now(),
                }
            )
            outcome = IngestOutcome.UPDATED
        else:
            now = _now()
            record = DocumentRecord(
                doc_id=uuid.uuid4().hex,
                owner_id=owner_id,
                filename=name,
                file_type=file_type,
                content_hash=content_hash,
                size_bytes=len(data),
                created_at=now,
                updated_at=now,
            )
            outcome = IngestOutcome.CREATED

        raw_path = self._raw_path(record)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(data)
        self.registry.upsert(record)

        record = self._process(record, data, strategy)
        return IngestResult(record, outcome)

    def reindex(
        self, doc_id: str, owner_id: str, strategy: ChunkStrategy | str | None = None
    ) -> DocumentRecord:
        """Re-parse and re-chunk from the stored raw file (e.g. after changing settings)."""
        record = self._owned(doc_id, owner_id)
        return self._process(record, self._raw_path(record).read_bytes(), strategy)

    def delete(self, doc_id: str, owner_id: str) -> None:
        record = self._owned(doc_id, owner_id)
        self._raw_path(record).unlink(missing_ok=True)
        self._chunks_path(record).unlink(missing_ok=True)
        self.registry.delete(doc_id)
        # The CLI store has no vectors. The web app deletes those in services/ingestion.py.

    def list_documents(self, owner_id: str) -> list[DocumentRecord]:
        return self.registry.list(owner_id)

    def get_document(self, doc_id: str, owner_id: str) -> DocumentRecord:
        return self._owned(doc_id, owner_id)

    def get_chunks(self, doc_id: str, owner_id: str) -> list[dict]:
        path = self._chunks_path(self._owned(doc_id, owner_id))
        if not path.exists():
            return []
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    # --- internals -------------------------------------------------------------

    def _owned(self, doc_id: str, owner_id: str) -> DocumentRecord:
        record = self.registry.get(doc_id)
        # Same error if the document is missing or someone else's,
        # so we never reveal that it exists.
        if record is None or record.owner_id != owner_id:
            raise KeyError(f"Document not found: {doc_id}")
        return record

    def _raw_path(self, record: DocumentRecord) -> Path:
        return self.raw_dir / record.owner_id / f"{record.doc_id}.{record.file_type.value}"

    def _chunks_path(self, record: DocumentRecord) -> Path:
        return self.processed_dir / record.owner_id / f"{record.doc_id}.jsonl"

    def _set_status(self, record: DocumentRecord, status: IngestionStatus, **fields) -> DocumentRecord:
        record = record.model_copy(update={"status": status, "updated_at": _now(), **fields})
        self.registry.upsert(record)
        return record

    def _get_embed_fn(self) -> EmbedFn:
        if self._embed_fn is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self.settings.embedding_model, device=self.settings.device or None)
            batch = self.settings.embedding_batch_size
            self._embed_fn = lambda texts: model.encode(
                texts, batch_size=batch, normalize_embeddings=True, convert_to_numpy=True
            )
        return self._embed_fn

    def _process(
        self, record: DocumentRecord, data: bytes, strategy: ChunkStrategy | str | None
    ) -> DocumentRecord:
        s = self.settings
        strategy = ChunkStrategy(strategy or s.chunk_strategy)
        try:
            record = self._set_status(record, IngestionStatus.PARSING, error=None)
            parsed = clean_document(parse_document(data, record.file_type))

            record = self._set_status(record, IngestionStatus.CHUNKING)
            chunks = chunk_document(
                parsed,
                strategy,
                s.chunk_size,
                s.chunk_overlap,
                embed_fn=self._get_embed_fn() if strategy is ChunkStrategy.SEMANTIC else None,
                semantic_min_size=s.semantic_min_chunk_size,
                semantic_percentile=s.semantic_breakpoint_percentile,
                semantic_buffer=s.semantic_buffer,
            )
            if not chunks:
                raise ParseError("No text remained after cleaning.")

            self._write_chunks(record, chunks)
            return self._set_status(
                record,
                IngestionStatus.CHUNKED,
                title=parsed.title,
                num_pages=parsed.num_pages,
                num_chunks=len(chunks),
                chunk_strategy=strategy,
            )
        except (FileValidationError, ParseError) as exc:
            return self._set_status(record, IngestionStatus.FAILED, error=str(exc), num_chunks=0)
        except Exception as exc:  # record any unexpected failure instead of leaving "parsing" forever
            logger.exception("Ingestion failed for %s", record.doc_id)
            return self._set_status(
                record, IngestionStatus.FAILED, error=f"Unexpected error: {type(exc).__name__}", num_chunks=0
            )

    def _write_chunks(self, record: DocumentRecord, chunks) -> None:
        path = self._chunks_path(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for chunk in chunks:
                row = {
                    "chunk_id": f"{record.doc_id}_{chunk.chunk_index:05d}",
                    "doc_id": record.doc_id,
                    "owner_id": record.owner_id,
                    "filename": record.filename,
                    "file_type": record.file_type.value,
                    "version": record.version,
                    **asdict(chunk),
                }
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
