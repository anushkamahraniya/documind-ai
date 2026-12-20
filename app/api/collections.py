"""Collections: groups of documents a user puts together."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.documents import owned_document
from app.api.schemas import (
    CollectionDetail,
    CollectionDocumentsIn,
    CollectionIn,
    CollectionOut,
    CollectionUpdate,
    DocumentOut,
)
from app.auth.dependencies import get_current_user, get_db
from app.database.models import Collection, Document, User
from app.services.activity import log_activity

router = APIRouter(prefix="/collections", tags=["collections"])


def owned_collection(db: Session, user: User, collection_id: int) -> Collection:
    c = db.get(Collection, collection_id)
    if c is None or c.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Collection not found.")
    return c


def _summary(c: Collection) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "description": c.description,
        "document_count": len(c.documents),
        "indexed_count": sum(d.status == "indexed" for d in c.documents),
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


def _name_taken(db: Session, user: User, name: str, exclude: int | None = None) -> bool:
    q = select(Collection.id).where(Collection.owner_id == user.id, func.lower(Collection.name) == name.lower())
    if exclude is not None:
        q = q.where(Collection.id != exclude)
    return db.scalar(q) is not None


@router.get("", response_model=list[CollectionOut])
def list_collections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Collection).where(Collection.owner_id == user.id)
        .options(selectinload(Collection.documents)).order_by(Collection.name)
    ).all()
    return [_summary(c) for c in rows]


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
def create_collection(body: CollectionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if _name_taken(db, user, body.name):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a collection with this name.")
    c = Collection(owner_id=user.id, name=body.name, description=body.description.strip())
    db.add(c)
    log_activity(db, user.id, "collection", f"Created collection {body.name}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a collection with this name.") from exc
    return _summary(c)


@router.get("/{collection_id}", response_model=CollectionDetail)
def get_collection(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned_collection(db, user, collection_id)
    docs = sorted(c.documents, key=lambda d: d.created_at, reverse=True)
    return {**_summary(c), "documents": [DocumentOut.model_validate(d) for d in docs]}


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_collection(collection_id: int, body: CollectionUpdate, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    c = owned_collection(db, user, collection_id)
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name is required.")
        if _name_taken(db, user, name, exclude=c.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "You already have a collection with this name.")
        if name != c.name:
            log_activity(db, user.id, "collection", f"Renamed collection {c.name} to {name}")
        c.name = name
    if body.description is not None:
        c.description = body.description.strip()
    db.commit()
    return _summary(c)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete the collection only. Its documents are kept."""
    c = owned_collection(db, user, collection_id)
    log_activity(db, user.id, "collection", f"Deleted collection {c.name}")
    db.delete(c)
    db.commit()


@router.post("/{collection_id}/documents", response_model=CollectionOut)
def add_documents(collection_id: int, body: CollectionDocumentsIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    c = owned_collection(db, user, collection_id)
    docs = [owned_document(db, user, doc_id) for doc_id in dict.fromkeys(body.document_ids)]
    added = [d for d in docs if d not in c.documents]
    c.documents.extend(added)
    if added:
        log_activity(db, user.id, "collection", f"Added {len(added)} document(s) to {c.name}")
    db.commit()
    return _summary(c)


@router.delete("/{collection_id}/documents/{doc_id}", response_model=CollectionOut)
def remove_document(collection_id: int, doc_id: str, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    c = owned_collection(db, user, collection_id)
    doc: Document = owned_document(db, user, doc_id)
    if doc in c.documents:
        c.documents.remove(doc)
        db.commit()
    return _summary(c)
