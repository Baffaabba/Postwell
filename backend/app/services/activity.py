from sqlalchemy.orm import Session

from ..models import ActivityLog


def log(db: Session, workspace_id: int, user_id: int | None, action: str, detail: str = "") -> None:
    db.add(ActivityLog(workspace_id=workspace_id, user_id=user_id, action=action, detail=detail[:2000]))
