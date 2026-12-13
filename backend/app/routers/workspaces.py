from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import WorkspaceContext, admin, get_current_user, get_ws
from ..models import ActivityLog, Invitation, Membership, User, Workspace
from ..schemas import (
    InviteIn,
    InviteOut,
    MemberOut,
    RoleUpdate,
    WorkspaceBrief,
    WorkspaceIn,
    WorkspaceOut,
    WorkspaceUpdate,
)
from ..security import random_token
from ..services import platform
from ..services.activity import log
from .auth import create_workspace

router = APIRouter(prefix="/api", tags=["workspaces"])


@router.post("/workspaces", response_model=WorkspaceBrief)
def new_workspace(data: WorkspaceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit = platform.get(db, "max_workspaces_per_user")
    owned = db.scalar(select(func.count(Membership.id)).where(Membership.user_id == user.id, Membership.role == "owner"))
    if limit and owned >= limit and not user.is_superadmin:
        raise HTTPException(403, f"You can own up to {limit} workspaces on this server.")
    ws = create_workspace(db, user, data.name, data.timezone, data.currency)
    db.commit()
    return WorkspaceBrief(id=ws.id, name=ws.name, slug=ws.slug, role="owner")


@router.get("/workspace", response_model=WorkspaceOut)
def get_workspace(ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.workspace


@router.patch("/workspace", response_model=WorkspaceOut)
def update_workspace(data: WorkspaceUpdate, ctx: WorkspaceContext = Depends(admin)):
    ws = ctx.workspace
    values = data.model_dump(exclude_unset=True)
    if "timezone" in values:
        try:
            ZoneInfo(values["timezone"])
        except Exception:
            raise HTTPException(400, "Unknown time zone. Use a name like Africa/Lagos.")
    if "business_hours" in values:
        for day, span in values["business_hours"].items():
            if day not in ("mon", "tue", "wed", "thu", "fri", "sat", "sun") or len(span) != 2:
                raise HTTPException(400, "Hours look like {\"mon\": [\"09:00\", \"18:00\"]}")
    for k, v in values.items():
        setattr(ws, k, v)
    log(ctx.db, ws.id, ctx.user.id, "workspace.update", ", ".join(values))
    ctx.db.commit()
    return ws


@router.delete("/workspace")
def delete_workspace(ctx: WorkspaceContext = Depends(get_ws)):
    ctx.require("owner")
    ctx.db.delete(ctx.workspace)
    ctx.db.commit()
    return {"ok": True}


@router.get("/workspace/members", response_model=list[MemberOut])
def members(ctx: WorkspaceContext = Depends(get_ws)):
    rows = ctx.db.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                          .where(Membership.workspace_id == ctx.id)).all()
    return [MemberOut(user_id=u.id, email=u.email, name=u.name, role=m.role) for m, u in rows]


def _owners(db: Session, ws_id: int) -> int:
    return db.scalar(select(func.count(Membership.id)).where(Membership.workspace_id == ws_id,
                                                             Membership.role == "owner")) or 0


@router.patch("/workspace/members/{user_id}", response_model=MemberOut)
def change_role(user_id: int, data: RoleUpdate, ctx: WorkspaceContext = Depends(admin)):
    m = ctx.db.scalar(select(Membership).where(Membership.workspace_id == ctx.id, Membership.user_id == user_id))
    if not m:
        raise HTTPException(404, "Member not found")
    if (data.role == "owner" or m.role == "owner") and ctx.role != "owner":
        raise HTTPException(403, "Only an owner can change owners")
    if m.role == "owner" and data.role != "owner" and _owners(ctx.db, ctx.id) <= 1:
        raise HTTPException(400, "A workspace needs at least one owner")
    m.role = data.role
    ctx.db.commit()
    u = ctx.db.get(User, user_id)
    return MemberOut(user_id=u.id, email=u.email, name=u.name, role=m.role)


@router.delete("/workspace/members/{user_id}")
def remove_member(user_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    if user_id != ctx.user.id:
        ctx.require("admin")
    m = ctx.db.scalar(select(Membership).where(Membership.workspace_id == ctx.id, Membership.user_id == user_id))
    if not m:
        raise HTTPException(404, "Member not found")
    if m.role == "owner" and _owners(ctx.db, ctx.id) <= 1:
        raise HTTPException(400, "A workspace needs at least one owner")
    ctx.db.delete(m)
    ctx.db.commit()
    return {"ok": True}


def _invite_out(inv: Invitation) -> InviteOut:
    out = InviteOut.model_validate(inv)
    out.link = f"{get_settings().app_url}/invite/{inv.token}"
    return out


@router.get("/workspace/invites", response_model=list[InviteOut])
def invites(ctx: WorkspaceContext = Depends(admin)):
    rows = ctx.db.scalars(select(Invitation).where(Invitation.workspace_id == ctx.id)
                          .order_by(Invitation.id.desc())).all()
    return [_invite_out(i) for i in rows]


@router.post("/workspace/invites", response_model=InviteOut)
def invite(data: InviteIn, ctx: WorkspaceContext = Depends(admin)):
    if data.role == "owner" and ctx.role != "owner":
        raise HTTPException(403, "Only an owner can invite another owner")
    inv = Invitation(workspace_id=ctx.id, email=data.email.lower(), role=data.role, token=random_token(24))
    ctx.db.add(inv)
    log(ctx.db, ctx.id, ctx.user.id, "member.invite", data.email)
    ctx.db.commit()
    return _invite_out(inv)


@router.delete("/workspace/invites/{invite_id}")
def cancel_invite(invite_id: int, ctx: WorkspaceContext = Depends(admin)):
    inv = ctx.db.get(Invitation, invite_id)
    if not inv or inv.workspace_id != ctx.id:
        raise HTTPException(404, "Invite not found")
    ctx.db.delete(inv)
    ctx.db.commit()
    return {"ok": True}


@router.get("/workspace/activity")
def activity(limit: int = 100, ctx: WorkspaceContext = Depends(get_ws)):
    rows = ctx.db.scalars(select(ActivityLog).where(ActivityLog.workspace_id == ctx.id)
                          .order_by(ActivityLog.id.desc()).limit(min(limit, 500))).all()
    return [{"id": r.id, "user_id": r.user_id, "action": r.action, "detail": r.detail, "created_at": r.created_at}
            for r in rows]


__all__ = ["router", "Workspace"]
