"""Summaries, key points, comparisons and field extraction."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import AnalysisOut, CompareIn, ExtractIn, SummarizeIn
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.database.models import User
from app.services import analysis
from app.services.activity import log_activity
from app.services.context import AppContext
from app.services.model_manager import ModelUnavailableError

router = APIRouter(prefix="/analysis", tags=["analysis"])


def _run(fn: Callable[[], dict]) -> dict:
    try:
        return fn()
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except analysis.AnalysisError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"Document analysis needs the language model, which is not available: {exc}",
        ) from exc


@router.post("/summarize", response_model=AnalysisOut)
def summarize(body: SummarizeIn, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
              db: Session = Depends(get_db)):
    result = _run(lambda: analysis.summarize(ctx, db, user.id, body.document_id, key_points=body.kind == "key_points"))
    log_activity(db, user.id, "analysis", "Generated " + ("key points" if body.kind == "key_points" else "a summary"))
    db.commit()
    return result


@router.post("/compare", response_model=AnalysisOut)
def compare(body: CompareIn, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
            db: Session = Depends(get_db)):
    result = _run(lambda: analysis.compare(ctx, db, user.id, body.document_ids, body.focus))
    log_activity(db, user.id, "analysis", f"Compared {len(body.document_ids)} documents")
    db.commit()
    return result


@router.post("/extract", response_model=AnalysisOut)
def extract(body: ExtractIn, user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx),
            db: Session = Depends(get_db)):
    result = _run(lambda: analysis.extract(ctx, db, user.id, body.document_ids, body.fields))
    log_activity(db, user.id, "analysis", f"Extracted {len(body.fields)} field(s)")
    db.commit()
    return result
