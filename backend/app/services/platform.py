"""Platform wide settings, admin audit trail and personal access keys."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AdminAudit, ApiKey, PlatformSetting, User

KEY_PREFIX = "pw_"
SCOPES = ("read", "write", "admin")


def defaults() -> dict:
    s = get_settings()
    return {
        "allow_signup": s.allow_signup,
        # Only these email domains may sign up (empty means any).
        "signup_domains": [],
        "maintenance_mode": False,
        "maintenance_message": "Postwell is being updated. Please try again in a few minutes.",
        "announcement": "",
        "max_workspaces_per_user": 5,
        "max_channels_per_workspace": 25,
        "default_plan": "free",
        "plans": ["free", "pro", "business"],
        "support_email": "",
    }


def get_all(db: Session) -> dict:
    out = defaults()
    for row in db.scalars(select(PlatformSetting)):
        if row.key in out:
            out[row.key] = row.value.get("v", out[row.key])
    return out


def get(db: Session, key: str):
    return get_all(db)[key]


def update(db: Session, values: dict) -> dict:
    known = defaults()
    for key, value in values.items():
        if key not in known:
            continue
        row = db.get(PlatformSetting, key)
        if row is None:
            row = PlatformSetting(key=key, value={"v": value})
            db.add(row)
        else:
            row.value = {"v": value}
    db.flush()
    return get_all(db)


def audit(db: Session, actor: User | None, action: str, target: str = "", detail: str = "", via: str = "web") -> None:
    db.add(AdminAudit(actor_id=actor.id if actor else None, actor_email=actor.email if actor else "",
                      via=via, action=action, target=target, detail=detail[:2000]))


# ------------------------------------------------------------- access keys


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_key(db: Session, user: User, name: str, scopes: list[str], workspace_id: int | None = None,
               expires_at: datetime | None = None) -> tuple[ApiKey, str]:
    scopes = [sc for sc in SCOPES if sc in set(scopes)] or ["read"]
    if "admin" in scopes and not user.is_superadmin:
        scopes.remove("admin")
    # admin includes write, and write includes read.
    if "admin" in scopes:
        scopes = list(SCOPES)
    elif "write" in scopes:
        scopes = ["read", "write"]
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    key = ApiKey(user_id=user.id, name=name.strip()[:120] or "Key", prefix=raw[:10], key_hash=hash_key(raw),
                 scopes=scopes, workspace_id=workspace_id, expires_at=expires_at)
    db.add(key)
    db.flush()
    return key, raw


def find_key(db: Session, raw: str) -> ApiKey | None:
    if not raw or not raw.startswith(KEY_PREFIX):
        return None
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(raw)))
    if not key or key.revoked:
        return None
    if key.expires_at and key.expires_at < datetime.now(timezone.utc):
        return None
    return key
