"""One helper to record admin actions that are not tied to a single document."""
from sqlalchemy.orm import Session

from app.models import AdminActivity, User


def log_activity(db: Session, actor: User | None, action: str, target: str, note: str = "") -> None:
    db.add(AdminActivity(actor_id=actor.id if actor else None, actor_email=actor.email if actor else "system",
                         action=action[:64], target=target[:128], note=(note or "")[:2000] or None,
                         is_system=actor is None))
