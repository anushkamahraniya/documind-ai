"""Load a document's chunks as passages, and trim them to a word budget."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document
from app.services.retrieval import Passage

WORD_BUDGET = 2400  # words of source text per LLM call (~3,200 tokens), fits easily in 8 GB


class AnalysisError(ValueError):
    """A request we can't do as asked. The message is shown to the user."""


def document_passages(db: Session, owner_id: int, doc_id: str) -> tuple[Document, list[Passage]]:
    doc = db.get(Document, doc_id)
    if doc is None or doc.owner_id != owner_id:
        raise LookupError("Document not found.")
    if doc.status != "indexed":
        raise AnalysisError(f"{doc.filename} is not indexed yet (status: {doc.status}).")
    chunks = db.scalars(select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)).all()
    return doc, [
        Passage(c.id, doc.id, doc.filename, c.text, c.page_start, c.page_end, c.section, c.chunk_index)
        for c in chunks
    ]


def fit_budget(passages: list[Passage], budget: int) -> list[Passage]:
    """Keep passages in order. If there are too many, pick evenly across the document."""
    if not passages:
        return []
    total = sum(len(p.text.split()) for p in passages)
    if total <= budget:
        return passages
    keep = max(1, int(budget / (total / len(passages))))
    step = len(passages) / keep
    return [passages[int(i * step)] for i in range(keep)]
