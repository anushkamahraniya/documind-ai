from sqlalchemy.orm import Session

from app.database.models import Activity


def log_activity(db: Session, owner_id: int, kind: str, message: str) -> None:
    """Add an activity entry. It's saved when the caller commits."""
    db.add(Activity(owner_id=owner_id, kind=kind, message=message[:500]))
