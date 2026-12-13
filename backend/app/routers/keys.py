"""Personal access keys. A key works like your sign-in, for scripts and AI assistants."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, via_of
from ..models import ApiKey, Membership, User
from ..services import platform

router = APIRouter(prefix="/api/keys", tags=["access keys"])


def _row(k: ApiKey) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "workspace_id": k.workspace_id,
            "created_at": k.created_at, "expires_at": k.expires_at, "last_used_at": k.last_used_at,
            "last_used_via": k.last_used_via, "revoked": k.revoked}


@router.get("")
def list_keys(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    rows = db.scalars(select(ApiKey).where(ApiKey.user_id == me.id).order_by(ApiKey.created_at.desc())).all()
    return [_row(k) for k in rows]


class NewKey(BaseModel):
    name: str
    scopes: list[str] = ["read"]
    workspace_id: int | None = None
    expires_in_days: int | None = None


@router.post("")
def create_key(data: NewKey, request: Request, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    if getattr(request.state, "api_key", None) is not None:
        raise HTTPException(403, "Create access keys from the web app, not with another key")
    if data.workspace_id and not me.is_superadmin and not db.scalar(
            select(Membership.id).where(Membership.user_id == me.id, Membership.workspace_id == data.workspace_id)):
        raise HTTPException(404, "Workspace not found")
    if "admin" in data.scopes and not me.is_superadmin:
        raise HTTPException(403, "Only platform admins can create keys with the admin scope")
    expires = None
    if data.expires_in_days:
        expires = datetime.now(timezone.utc) + timedelta(days=max(1, min(data.expires_in_days, 3650)))
    key, raw = platform.create_key(db, me, data.name, data.scopes, data.workspace_id, expires)
    platform.audit(db, me, "key.create", f"{key.prefix}… ({key.name})", ",".join(key.scopes), via=via_of(request))
    db.commit()
    base = get_settings().base_url
    return {**_row(key), "key": raw, "mcp_url": f"{base}/mcp/{raw}", "mcp_endpoint": f"{base}/mcp",
            "note": "Copy the key now. It will not be shown again."}


@router.delete("/{key_id}")
def revoke_key(key_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    k = db.get(ApiKey, key_id)
    if not k or k.user_id != me.id:
        raise HTTPException(404, "Key not found")
    k.revoked = True
    platform.audit(db, me, "key.revoke", f"{k.prefix}… ({k.name})", via=via_of(request))
    db.commit()
    return {"ok": True}
