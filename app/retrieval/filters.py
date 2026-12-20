"""Decides which documents a search may use.

The client can ask for any ids, but only the user's own, fully indexed
documents get through.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import Collection, Document, collection_documents


def authorized_document_ids(
    db: Session,
    owner_id: int,
    document_ids: list[str] | None = None,
    collection_ids: list[int] | None = None,
) -> list[str]:
    query = select(Document.id).where(Document.owner_id == owner_id, Document.status == "indexed")
    conditions = []
    if document_ids:
        conditions.append(Document.id.in_(document_ids))
    if collection_ids:
        owned_members = (
            select(collection_documents.c.document_id)
            .join(Collection, Collection.id == collection_documents.c.collection_id)
            .where(Collection.id.in_(collection_ids), Collection.owner_id == owner_id)
        )
        conditions.append(Document.id.in_(owned_members))
    if conditions:
        query = query.where(or_(*conditions))
    return list(db.scalars(query))
