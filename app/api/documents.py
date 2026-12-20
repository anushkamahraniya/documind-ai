"""Upload, list, preview, re-index and delete documents."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import ChunkOut, DocumentOut, UploadOut
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.database.models import Chunk, Collection, Document, User, collection_documents
from app.ingestion.validation import FileValidationError
from app.services.context import AppContext

router = APIRouter(prefix="/documents", tags=["documents"])


def owned_document(db: Session, user: User, doc_id: str) -> Document:
    doc = db.get(Document, doc_id)
    # 404, not 403, so we never confirm another user's document exists.
    if doc is None or doc.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    q: str | None = Query(None, max_length=200),
    status_filter: str | None = Query(None, alias="status"),
    file_type: str | None = Query(None),
    collection_id: int | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        select(Document)
        .where(Document.owner_id == user.id)
        .options(selectinload(Document.collections))
        .order_by(Document.created_at.desc())
    )
    if q:
        query = query.where(Document.filename.ilike(f"%{q}%"))
    if status_filter == "processing":
        query = query.where(Document.status.in_(("pending", "parsing", "chunking", "embedding")))
    elif status_filter:
        query = query.where(Document.status == status_filter)
    if file_type:
        query = query.where(Document.file_type == file_type)
    if collection_id is not None:
        query = query.join(collection_documents, collection_documents.c.document_id == Document.id).where(
            collection_documents.c.collection_id == collection_id
        )
    return db.scalars(query).all()


@router.post("", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    response: Response,
    file: UploadFile = File(...),
    collection_id: int | None = Form(None),
    user: User = Depends(get_current_user),
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
):
    max_bytes = int(ctx.settings.max_upload_mb * 1024 * 1024)
    data = file.file.read(max_bytes + 1)  # never read more than the limit into memory
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"The file exceeds the {ctx.settings.max_upload_mb:.0f} MB limit.")

    collection = None
    if collection_id is not None:
        collection = db.get(Collection, collection_id)
        if collection is None or collection.owner_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Collection not found.")
    try:
        doc, outcome = ctx.ingestion.create_from_upload(db, user, file.filename or "", data, file.content_type, collection)
    except FileValidationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    if outcome == "duplicate":
        response.status_code = status.HTTP_200_OK
    db.refresh(doc)
    return UploadOut(document=DocumentOut.model_validate(doc), outcome=outcome)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return owned_document(db, user, doc_id)


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
def get_chunks(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_document(db, user, doc_id)
    return db.scalars(select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)).all()


@router.get("/{doc_id}/file")
def download_file(doc_id: str, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
                  db: Session = Depends(get_db)):
    doc = owned_document(db, user, doc_id)
    path = ctx.ingestion.raw_path(doc)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Stored file is missing.")
    media_type = mimetypes.guess_type(doc.filename)[0] or "application/octet-stream"
    if doc.file_type in ("txt", "md"):
        media_type = "text/plain; charset=utf-8"  # never let the browser render uploads as HTML
    return FileResponse(path, media_type=media_type, filename=doc.filename, content_disposition_type="inline")


@router.post("/{doc_id}/reindex", response_model=DocumentOut)
def reindex(doc_id: str, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
            db: Session = Depends(get_db)):
    doc = owned_document(db, user, doc_id)
    if doc.status in ("pending", "parsing", "chunking", "embedding"):
        raise HTTPException(status.HTTP_409_CONFLICT, "The document is already being processed.")
    doc.status, doc.error = "pending", None
    db.commit()
    ctx.ingestion.submit(doc.id)
    db.refresh(doc)
    return doc


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: str, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
                    db: Session = Depends(get_db)):
    ctx.ingestion.delete_document(db, owned_document(db, user, doc_id))
