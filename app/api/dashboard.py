"""Dashboard stats and model status."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import DashboardOut
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.database.models import Activity, Chunk, Collection, Conversation, Document, Message, User
from app.ingestion.validation import EXTENSION_TYPES
from app.services.context import AppContext

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def count(stmt) -> int:
        return db.scalar(stmt) or 0

    docs_by_status = dict(
        db.execute(select(Document.status, func.count()).where(Document.owner_id == user.id).group_by(Document.status)).all()
    )
    processing = sum(n for s, n in docs_by_status.items() if s in ("pending", "parsing", "chunking", "embedding"))
    stats = {
        "documents": sum(docs_by_status.values()),
        "indexed": docs_by_status.get("indexed", 0),
        "processing": processing,
        "failed": docs_by_status.get("failed", 0),
        "collections": count(select(func.count()).select_from(Collection).where(Collection.owner_id == user.id)),
        "chunks": count(select(func.count()).select_from(Chunk).where(Chunk.owner_id == user.id)),
        "conversations": count(select(func.count()).select_from(Conversation).where(Conversation.owner_id == user.id)),
        "questions": count(
            select(func.count()).select_from(Message).join(Conversation)
            .where(Conversation.owner_id == user.id, Message.role == "user")
        ),
    }
    recent = db.scalars(
        select(Document).where(Document.owner_id == user.id).options(selectinload(Document.collections))
        .order_by(Document.created_at.desc()).limit(6)
    ).all()
    activity = db.scalars(
        select(Activity).where(Activity.owner_id == user.id).order_by(Activity.id.desc()).limit(10)
    ).all()
    return DashboardOut(stats=stats, recent_documents=recent, activity=activity)


@router.get("/system/status")
def system_status(ctx: AppContext = Depends(get_ctx)):
    s = ctx.settings
    return {
        "app_name": s.app_name,
        **ctx.models.status(),
        "upload": {"max_upload_mb": s.max_upload_mb, "extensions": sorted(EXTENSION_TYPES)},
        "retrieval": {
            "chunk_strategy": s.chunk_strategy,
            "chunk_size": s.chunk_size,
            "chunk_overlap": s.chunk_overlap,
            "dense_top_k": s.dense_top_k,
            "bm25_top_k": s.bm25_top_k,
            "rrf_k": s.rrf_k,
            "rerank_candidates": s.rerank_candidates,
            "context_passages": s.context_passages,
            "min_rerank_score": s.min_rerank_score,
        },
        "demo_enabled": s.demo_enabled,
    }


@router.get("/health")
def health():
    return {"status": "ok"}
