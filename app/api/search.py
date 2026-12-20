"""Search without the LLM: returns passages and their scores."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import SearchIn, SearchOut
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.database.models import User
from app.retrieval.filters import authorized_document_ids
from app.services.context import AppContext
from app.services.model_manager import ModelUnavailableError

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=SearchOut)
def search(body: SearchIn, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
           db: Session = Depends(get_db)):
    allowed = authorized_document_ids(db, user.id, body.document_ids, body.collection_ids)
    try:
        result = ctx.retrieval.retrieve(db, user.id, body.query, allowed, mode=body.mode, rerank=body.rerank)
    except ModelUnavailableError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    return SearchOut(
        results=[{"n": i, "cited": False, "support": None, **p.to_dict()}
                 for i, p in enumerate(result.passages[: body.limit], start=1)],
        diagnostics=result.diagnostics(),
        warnings=result.warnings,
    )
