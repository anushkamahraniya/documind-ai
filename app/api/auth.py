"""Registration, login, demo accounts and account deletion."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.auth.dependencies import get_ctx, get_current_user, get_db
from app.auth.security import create_access_token, hash_password, verify_password
from app.database.models import User
from app.services.activity import log_activity
from app.services.context import AppContext
from app.services.demo import create_demo_user, load_manifest

router = APIRouter(prefix="/auth", tags=["auth"])


class RateLimiter:
    """Per-IP rate limiter, kept in memory (fine for a single process)."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window = limit, window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, request: Request) -> None:
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please wait a few minutes.")
            hits.append(now)


_login_limiter = RateLimiter(limit=20, window_seconds=300)
_demo_limiter = RateLimiter(limit=10, window_seconds=3600)


def _token(ctx: AppContext, user: User) -> TokenOut:
    token = create_access_token(user.id, ctx.secret_key, ctx.settings.access_token_minutes)
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)):
    _login_limiter.check(request)
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this e-mail already exists.")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    log_activity(db, user.id, "account", "Account created")
    db.commit()
    return _token(ctx, user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)):
    _login_limiter.check(request)
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower(), User.is_demo.is_(False)))
    # Check a password even for unknown emails, so timing doesn't reveal who has an account.
    if not verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect e-mail or password.")
    return _token(ctx, user)


@router.post("/demo", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def demo(request: Request, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)):
    if not ctx.settings.demo_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demo mode is disabled.")
    _demo_limiter.check(request)
    return _token(ctx, create_demo_user(ctx, db))


@router.get("/demo/info")
def demo_info(ctx: AppContext = Depends(get_ctx)):
    manifest = load_manifest(ctx.settings.demo_data_dir)
    return {
        "enabled": ctx.settings.demo_enabled,
        "documents": manifest["documents"],
        "questions": manifest["questions"],
        "ttl_hours": ctx.settings.demo_ttl_hours,
    }


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: User = Depends(get_current_user), ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Delete the account and everything in it: files, vectors and chats."""
    ctx.ingestion.delete_user_data(db, user)
