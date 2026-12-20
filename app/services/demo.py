"""Demo accounts.

Each "Try demo" click makes a new temporary account with the sample files from
demo_data/. Visitors never see each other's uploads, and demo accounts are
deleted after demo_ttl_hours.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.database.models import Collection, User
from app.services.activity import log_activity

if TYPE_CHECKING:
    from app.services.context import AppContext

logger = logging.getLogger(__name__)


def load_manifest(data_dir: Path) -> dict:
    path = Path(data_dir) / "manifest.json"
    if not path.exists():
        return {"collections": [], "documents": [], "questions": []}
    return json.loads(path.read_text(encoding="utf-8"))


def cleanup_expired_demo_users(ctx: AppContext, db: Session) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=ctx.settings.demo_ttl_hours)
    expired = db.scalars(select(User).where(User.is_demo.is_(True), User.created_at < cutoff)).all()
    for user in expired:
        ctx.ingestion.delete_user_data(db, user)
    return len(expired)


def create_demo_user(ctx: AppContext, db: Session) -> User:
    cleanup_expired_demo_users(ctx, db)
    user = User(
        email=f"demo-{secrets.token_hex(6)}@demo.documind.local",
        name="Demo Visitor",
        password_hash=hash_password(secrets.token_urlsafe(32)),  # unusable: demo login is token-only
        is_demo=True,
    )
    db.add(user)
    db.flush()

    manifest = load_manifest(ctx.settings.demo_data_dir)
    collections: dict[str, Collection] = {}
    for c in manifest["collections"]:
        collections[c["name"]] = Collection(owner_id=user.id, name=c["name"], description=c.get("description", ""))
        db.add(collections[c["name"]])
    log_activity(db, user.id, "demo", "Demo workspace created with sample documents")
    db.commit()

    for entry in manifest["documents"]:
        path = Path(ctx.settings.demo_data_dir) / entry["file"]
        if not path.exists():
            logger.warning("Demo file missing: %s", path)
            continue
        ctx.ingestion.create_from_upload(
            db, user, path.name, path.read_bytes(), mimetypes.guess_type(path.name)[0],
            collections.get(entry.get("collection", "")),
        )
    return user
