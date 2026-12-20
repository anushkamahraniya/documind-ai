"""Uploads and background processing.

Upload (request):    validate -> dedupe -> save file -> "pending"
Worker (background): parse -> clean -> chunk -> embed -> index -> "indexed"

One worker handles one document at a time, which keeps GPU memory steady on 8 GB.
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Collection, Document, User, utcnow
from app.ingestion.chunking import chunk_document
from app.ingestion.parser import ParseError, parse_document
from app.ingestion.preprocessing import clean_document
from app.ingestion.schemas import FileType
from app.ingestion.validation import FileValidationError, safe_filename, validate_upload
from app.services.activity import log_activity
from app.services.model_manager import ModelUnavailableError

if TYPE_CHECKING:
    from app.services.context import AppContext

logger = logging.getLogger(__name__)
MB = 1024 * 1024
ACTIVE_STATUSES = ("pending", "parsing", "chunking", "embedding")


class IngestionService:
    def __init__(self, ctx: AppContext, synchronous: bool = False):
        self.ctx = ctx
        self.synchronous = synchronous  # tests process inline instead of in the worker thread
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingest")

    # --- paths ---------------------------------------------------------------

    def user_dir(self, owner_id: int) -> Path:
        return Path(self.ctx.settings.raw_dir) / f"user_{owner_id}"

    def raw_path(self, doc: Document) -> Path:
        return self.user_dir(doc.owner_id) / f"{doc.id}.{doc.file_type}"

    # --- upload ----------------------------------------------------------------

    def create_from_upload(
        self,
        db: Session,
        user: User,
        filename: str,
        data: bytes,
        content_type: str | None = None,
        collection: Collection | None = None,
    ) -> tuple[Document, str]:
        """Check and save an upload. Returns (document, outcome).

        outcome is "created", "updated" (same name, new content) or "duplicate"
        (same content already uploaded). Raises FileValidationError if rejected.
        """
        s = self.ctx.settings
        name = safe_filename(filename)
        file_type = validate_upload(
            name, data, max_bytes=int(s.max_upload_mb * MB), declared_mime=content_type,
            max_uncompressed_bytes=int(s.max_docx_uncompressed_mb * MB),
        )
        content_hash = hashlib.sha256(data).hexdigest()

        doc = db.scalar(select(Document).where(Document.owner_id == user.id, Document.content_hash == content_hash))
        if doc is not None:
            outcome = "duplicate"
        else:
            doc = db.scalar(select(Document).where(Document.owner_id == user.id, Document.filename == name))
            if doc is not None:
                self.raw_path(doc).unlink(missing_ok=True)
                doc.file_type, doc.content_hash, doc.size_bytes = file_type.value, content_hash, len(data)
                doc.version += 1
                doc.status, doc.error = "pending", None
                outcome = "updated"
            else:
                doc = Document(owner_id=user.id, filename=name, file_type=file_type.value,
                               content_hash=content_hash, size_bytes=len(data))
                db.add(doc)
                db.flush()  # assigns doc.id
                outcome = "created"
            path = self.raw_path(doc)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            log_activity(db, user.id, "upload", f"{'Updated' if outcome == 'updated' else 'Uploaded'} {name}")

        if collection is not None and doc not in collection.documents:
            collection.documents.append(doc)
        db.commit()
        if outcome != "duplicate":
            self.submit(doc.id)
        return doc, outcome

    # --- processing ------------------------------------------------------------

    def submit(self, doc_id: str) -> None:
        if self.synchronous:
            self.process(doc_id)
        else:
            self._executor.submit(self.process, doc_id)

    def resume_unfinished(self) -> int:
        """Re-queue documents that a restart left half-processed."""
        with self.ctx.session_factory() as db:
            ids = list(db.scalars(select(Document.id).where(Document.status.in_(ACTIVE_STATUSES))))
        for doc_id in ids:
            self.submit(doc_id)
        return len(ids)

    def _set_status(self, db: Session, doc: Document, status: str) -> None:
        doc.status = status
        db.commit()

    def process(self, doc_id: str) -> None:
        s = self.ctx.settings
        with self.ctx.session_factory() as db:
            doc = db.get(Document, doc_id)
            if doc is None:
                return
            owner_id = doc.owner_id
            try:
                data = self.raw_path(doc).read_bytes()
                doc.error = None
                self._set_status(db, doc, "parsing")
                parsed = clean_document(parse_document(data, FileType(doc.file_type)))

                self._set_status(db, doc, "chunking")
                models = self.ctx.models
                chunks = chunk_document(
                    parsed, s.chunk_strategy, s.chunk_size, s.chunk_overlap,
                    embed_fn=(lambda texts: models.embedder().encode_passages(texts))
                    if s.chunk_strategy == "semantic" else None,
                    semantic_min_size=s.semantic_min_chunk_size,
                    semantic_percentile=s.semantic_breakpoint_percentile,
                    semantic_buffer=s.semantic_buffer,
                )
                if not chunks:
                    raise ParseError("No text remained after cleaning.")

                self._set_status(db, doc, "embedding")
                # Add the section heading, so a chunk saying "It lasts one week" under
                # "On-call" is still found when someone asks about on-call.
                texts = [f"{c.section}\n{c.text}" if c.section else c.text for c in chunks]
                vectors = models.embedder().encode_passages(texts)
                chunk_ids = [uuid.uuid4().hex for _ in chunks]

                # Replace any previous version's chunks and vectors.
                self.ctx.vector_store.delete_document(owner_id, doc.id)
                db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
                db.add_all(
                    Chunk(id=cid, document_id=doc.id, owner_id=owner_id, chunk_index=c.chunk_index, text=c.text,
                          page_start=c.page_start, page_end=c.page_end, section=c.section, n_words=c.n_words)
                    for cid, c in zip(chunk_ids, chunks)
                )
                self.ctx.vector_store.upsert(owner_id, doc.id, chunk_ids, vectors)

                doc.title = parsed.title
                doc.num_pages = parsed.num_pages
                doc.num_chunks = len(chunks)
                doc.num_words = sum(c.n_words for c in chunks)
                doc.chunk_strategy = s.chunk_strategy
                doc.indexed_at = utcnow()
                doc.status = "indexed"
                log_activity(db, owner_id, "indexed", f"{doc.filename} is ready")
                db.commit()
            except (FileValidationError, ParseError, ModelUnavailableError, FileNotFoundError) as exc:
                self._fail(db, doc, str(exc) if not isinstance(exc, FileNotFoundError) else "Stored file is missing.")
            except Exception as exc:  # never leave a document stuck in a processing state
                logger.exception("Processing failed for %s", doc_id)
                self._fail(db, doc, f"Unexpected error during processing ({type(exc).__name__}).")
            finally:
                self.ctx.retrieval.invalidate(owner_id)

    def _fail(self, db: Session, doc: Document, message: str) -> None:
        owner_id, doc_id = doc.owner_id, doc.id
        db.rollback()
        doc = db.get(Document, doc_id)
        if doc is None:  # deleted while processing: drop any vectors written meanwhile
            self.ctx.vector_store.delete_document(owner_id, doc_id)
            return
        doc.status, doc.error, doc.num_chunks = "failed", message, 0
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        self.ctx.vector_store.delete_document(doc.owner_id, doc.id)
        log_activity(db, doc.owner_id, "failed", f"Couldn't read {doc.filename}: {message}")
        db.commit()

    # --- deletion ----------------------------------------------------------------

    def delete_document(self, db: Session, doc: Document) -> None:
        """Delete the vectors, file, chunks and database row."""
        self.ctx.vector_store.delete_document(doc.owner_id, doc.id)
        self.raw_path(doc).unlink(missing_ok=True)
        log_activity(db, doc.owner_id, "delete", f"Deleted {doc.filename}")
        db.delete(doc)
        db.commit()
        self.ctx.retrieval.invalidate(doc.owner_id)

    def delete_user_data(self, db: Session, user: User) -> None:
        """Delete everything a user owns."""
        self.ctx.vector_store.delete_owner(user.id)
        shutil.rmtree(self.user_dir(user.id), ignore_errors=True)
        db.delete(user)
        db.commit()
        self.ctx.retrieval.invalidate(user.id)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
