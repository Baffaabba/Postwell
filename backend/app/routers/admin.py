"""Platform admin console. Everything here needs a platform admin (and the admin scope for access keys)."""
from __future__ import annotations

import csv
import io
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import __version__
from ..config import get_settings
from ..db import SessionLocal, engine, get_db
from ..deps import superadmin, via_of
from ..models import (
    ActivityLog, AdminAudit, AISettings, ApiKey, Contact, InboxItem, InboxReply, Media, Membership, Order,
    Post, PostTarget, SocialAccount, User, Workspace,
)
from ..security import hash_password
from ..services import platform
from ..services.publisher import retry_failed
from ..services.sync import sync_account

router = APIRouter(prefix="/api/admin", tags=["admin"])
ROLES = ("viewer", "editor", "admin", "owner")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db: Session, request: Request, actor: User, action: str, target: str = "", detail: str = "") -> None:
    platform.audit(db, actor, action, target, detail, via=via_of(request))


def _page(page: int, size: int) -> tuple[int, int]:
    size = max(1, min(size, 200))
    return (max(page, 1) - 1) * size, size


# ------------------------------------------------------------------ overview


def _daily(db: Session, column, days: int = 30) -> list[dict]:
    since = _now() - timedelta(days=days)
    rows = db.scalars(select(column).where(column >= since)).all()
    counts: dict[str, int] = {}
    for dt in rows:
        if dt:
            counts[dt.date().isoformat()] = counts.get(dt.date().isoformat(), 0) + 1
    out = []
    for i in range(days, -1, -1):
        d = (_now() - timedelta(days=i)).date().isoformat()
        out.append({"date": d, "count": counts.get(d, 0)})
    return out


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(superadmin)):
    week = _now() - timedelta(days=7)
    day = _now() - timedelta(days=1)

    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    posts_by_status = dict(db.execute(select(Post.status, func.count()).group_by(Post.status)).all())
    channels_by_provider = dict(db.execute(select(SocialAccount.provider, func.count())
                                           .group_by(SocialAccount.provider)).all())
    revenue = [{"currency": c, "total": round(t or 0, 2), "orders": n} for c, t, n in db.execute(
        select(Order.currency, func.sum(Order.total), func.count()).where(Order.status.in_(("paid", "shipped", "delivered")))
        .group_by(Order.currency)).all()]
    return {
        "users": {"total": count(User), "active": count(User, User.is_active.is_(True)),
                  "admins": count(User, User.is_superadmin.is_(True)),
                  "new_7d": count(User, User.created_at >= week),
                  "signed_in_7d": count(User, User.last_login_at >= week)},
        "workspaces": {"total": count(Workspace), "suspended": count(Workspace, Workspace.is_suspended.is_(True)),
                       "new_7d": count(Workspace, Workspace.created_at >= week)},
        "channels": {"total": count(SocialAccount), "with_errors": count(SocialAccount, SocialAccount.last_error != ""),
                     "by_provider": channels_by_provider},
        "posts": {"total": count(Post), "by_status": posts_by_status,
                  "failed_24h": count(PostTarget, PostTarget.status == "failed", PostTarget.created_at >= day)},
        "inbox": {"open": count(InboxItem, InboxItem.status == "open", InboxItem.is_outgoing.is_(False)),
                  "pending_approval": count(InboxReply, InboxReply.status == "pending_approval"),
                  "received_24h": count(InboxItem, InboxItem.received_at >= day, InboxItem.is_outgoing.is_(False))},
        "sales": {"orders": count(Order), "revenue": revenue, "contacts": count(Contact)},
        "media": {"files": count(Media), "bytes": db.scalar(select(func.coalesce(func.sum(Media.size), 0))) or 0},
        "keys": {"active": count(ApiKey, ApiKey.revoked.is_(False))},
        "signups_30d": _daily(db, User.created_at),
        "posts_30d": _daily(db, Post.created_at),
    }


@router.get("/system")
def system(db: Session = Depends(get_db), _: User = Depends(superadmin)):
    from .. import scheduler

    s = get_settings()
    db_ok = True
    try:
        db.execute(select(1))
    except Exception:  # pragma: no cover
        db_ok = False
    providers_ready = {
        "facebook_instagram": bool(s.meta_app_id and s.meta_app_secret),
        "threads": bool(s.threads_app_id and s.threads_app_secret),
        "x": bool(s.x_client_id), "linkedin": bool(s.linkedin_client_id),
        "tiktok": bool(s.tiktok_client_key), "youtube": bool(s.google_client_id),
        "paystack_webhook": bool(s.paystack_secret_key),
    }
    return {
        "version": __version__,
        "environment": s.environment,
        "public_url": s.base_url,
        "database": {"kind": engine.dialect.name, "ok": db_ok},
        "storage": s.storage_backend,
        "host": "vercel" if s.on_vercel else "server",
        "scheduler": {"enabled": s.run_scheduler and not s.on_vercel, "interval_seconds": s.scheduler_interval_seconds,
                      "cron": bool(s.cron_secret), **scheduler.saved_status()},
        "default_ai": bool(s.ai_base_url and s.ai_model),
        "workspaces_with_ai": db.scalar(select(func.count()).select_from(AISettings).where(AISettings.enabled.is_(True))),
        "neuro_scorer": bool(s.neuro_scorer_url),
        "secret_key_is_default": s.secret_key.startswith("change-me"),
        "admin_emails_set": bool(s.admin_email_list),
        "platform_keys": providers_ready,
    }


@router.post("/system/run-jobs")
def run_jobs(request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    from .. import scheduler

    _audit(db, request, me, "system.run_jobs")
    db.commit()
    result = scheduler.run_locked("admin")
    return {"ok": True, **result}


# ------------------------------------------------------------------ settings


@router.get("/settings")
def get_settings_(db: Session = Depends(get_db), _: User = Depends(superadmin)):
    return platform.get_all(db)


@router.put("/settings")
def put_settings(data: dict, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    known = platform.defaults()
    clean = {}
    for k, v in data.items():
        if k not in known:
            continue
        default = known[k]
        if isinstance(default, bool):
            v = bool(v)
        elif isinstance(default, int):
            try:
                v = max(0, int(v))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be a number")
        elif isinstance(default, list):
            if isinstance(v, str):
                v = [x.strip() for x in v.split(",") if x.strip()]
            v = [str(x) for x in (v or [])]
        else:
            v = str(v or "")
        clean[k] = v
    result = platform.update(db, clean)
    _audit(db, request, me, "settings.update", "", ", ".join(f"{k}={clean[k]}" for k in clean))
    db.commit()
    return result


# ------------------------------------------------------------------ users


def _user_row(db: Session, u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "is_active": u.is_active,
            "is_superadmin": u.is_superadmin, "created_at": u.created_at, "last_login_at": u.last_login_at,
            "workspaces": db.scalar(select(func.count(Membership.id)).where(Membership.user_id == u.id))}


@router.get("/users")
def list_users(q: str = "", status: str = "", page: int = 1, size: int = 50,
               db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(User)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(User.name).like(like)))
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "disabled":
        stmt = stmt.where(User.is_active.is_(False))
    elif status == "admins":
        stmt = stmt.where(User.is_superadmin.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, lim = _page(page, size)
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset(off).limit(lim)).all()
    return {"total": total, "items": [_user_row(db, u) for u in rows]}


@router.get("/users/{user_id}")
def user_detail(user_id: int, db: Session = Depends(get_db), _: User = Depends(superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    ws = db.execute(select(Workspace, Membership.role).join(Membership, Membership.workspace_id == Workspace.id)
                    .where(Membership.user_id == u.id)).all()
    keys = db.scalars(select(ApiKey).where(ApiKey.user_id == u.id).order_by(ApiKey.created_at.desc())).all()
    return {**_user_row(db, u),
            "memberships": [{"workspace_id": w.id, "name": w.name, "role": r, "is_suspended": w.is_suspended} for w, r in ws],
            "keys": [_key_row(k) for k in keys],
            "posts": db.scalar(select(func.count(Post.id)).where(Post.created_by == u.id))}


class NewUser(BaseModel):
    email: EmailStr
    name: str = ""
    password: str = ""
    is_superadmin: bool = False
    workspace_name: str = ""


@router.post("/users")
def create_user(data: NewUser, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    from .auth import create_workspace

    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(400, "An account with this email already exists")
    password = data.password or secrets.token_urlsafe(9)
    if len(password) < 8:
        raise HTTPException(400, "Password needs at least 8 characters")
    u = User(email=email, name=data.name.strip(), password_hash=hash_password(password),
             is_superadmin=data.is_superadmin)
    db.add(u)
    db.flush()
    if data.workspace_name.strip():
        create_workspace(db, u, data.workspace_name)
    _audit(db, request, me, "user.create", email)
    db.commit()
    return {**_user_row(db, u), "temporary_password": None if data.password else password}


class UserPatch(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    is_active: bool | None = None
    is_superadmin: bool | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: int, data: UserPatch, request: Request, db: Session = Depends(get_db),
                me: User = Depends(superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == me.id and (data.is_active is False or data.is_superadmin is False):
        raise HTTPException(400, "You can't disable yourself or remove your own admin rights")
    changes = []
    if data.name is not None:
        u.name = data.name.strip()
        changes.append("name")
    if data.email is not None and data.email.lower() != u.email:
        if db.scalar(select(User.id).where(User.email == data.email.lower())):
            raise HTTPException(400, "Another account uses this email")
        u.email = data.email.lower()
        changes.append("email")
    if data.is_active is not None:
        u.is_active = data.is_active
        changes.append("active" if data.is_active else "disabled")
    if data.is_superadmin is not None:
        u.is_superadmin = data.is_superadmin
        changes.append("made admin" if data.is_superadmin else "admin removed")
    _audit(db, request, me, "user.update", u.email, ", ".join(changes))
    db.commit()
    return _user_row(db, u)


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    temp = secrets.token_urlsafe(9)
    u.password_hash = hash_password(temp)
    _audit(db, request, me, "user.reset_password", u.email)
    db.commit()
    return {"ok": True, "temporary_password": temp,
            "note": "Share this with the person privately and ask them to change it in Settings > My account."}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == me.id:
        raise HTTPException(400, "You can't delete your own account here")
    email = u.email
    db.delete(u)
    _audit(db, request, me, "user.delete", email)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ workspaces


def _ws_row(db: Session, w: Workspace) -> dict:
    def count(model, col):
        return db.scalar(select(func.count()).select_from(model).where(col == w.id)) or 0

    owner = db.scalar(select(User.email).join(Membership, Membership.user_id == User.id)
                      .where(Membership.workspace_id == w.id, Membership.role == "owner").limit(1))
    return {"id": w.id, "name": w.name, "slug": w.slug, "plan": w.plan, "is_suspended": w.is_suspended,
            "admin_notes": w.admin_notes, "timezone": w.timezone, "currency": w.currency,
            "require_approval": w.require_approval, "created_at": w.created_at, "owner": owner or "",
            "members": count(Membership, Membership.workspace_id), "channels": count(SocialAccount, SocialAccount.workspace_id),
            "posts": count(Post, Post.workspace_id), "orders": count(Order, Order.workspace_id)}


@router.get("/workspaces")
def list_workspaces(q: str = "", status: str = "", plan: str = "", page: int = 1, size: int = 50,
                    db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(Workspace)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Workspace.name).like(like), func.lower(Workspace.slug).like(like)))
    if status == "suspended":
        stmt = stmt.where(Workspace.is_suspended.is_(True))
    elif status == "active":
        stmt = stmt.where(Workspace.is_suspended.is_(False))
    if plan:
        stmt = stmt.where(Workspace.plan == plan)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, lim = _page(page, size)
    rows = db.scalars(stmt.order_by(Workspace.created_at.desc()).offset(off).limit(lim)).all()
    return {"total": total, "items": [_ws_row(db, w) for w in rows]}


@router.get("/workspaces/{ws_id}")
def workspace_detail(ws_id: int, db: Session = Depends(get_db), _: User = Depends(superadmin)):
    w = db.get(Workspace, ws_id)
    if not w:
        raise HTTPException(404, "Workspace not found")
    members = db.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                         .where(Membership.workspace_id == w.id)).all()
    channels = db.scalars(select(SocialAccount).where(SocialAccount.workspace_id == w.id)).all()
    activity = db.scalars(select(ActivityLog).where(ActivityLog.workspace_id == w.id)
                          .order_by(ActivityLog.created_at.desc()).limit(30)).all()
    return {**_ws_row(db, w),
            "member_list": [{"user_id": u.id, "email": u.email, "name": u.name, "role": m.role} for m, u in members],
            "channel_list": [_channel_row(a, w.name) for a in channels],
            "activity": [{"action": a.action, "detail": a.detail, "created_at": a.created_at} for a in activity]}


class WorkspacePatch(BaseModel):
    name: str | None = None
    plan: str | None = None
    is_suspended: bool | None = None
    admin_notes: str | None = None
    require_approval: bool | None = None


@router.patch("/workspaces/{ws_id}")
def update_workspace(ws_id: int, data: WorkspacePatch, request: Request, db: Session = Depends(get_db),
                     me: User = Depends(superadmin)):
    w = db.get(Workspace, ws_id)
    if not w:
        raise HTTPException(404, "Workspace not found")
    changes = []
    for field in ("name", "plan", "is_suspended", "admin_notes", "require_approval"):
        value = getattr(data, field)
        if value is not None:
            setattr(w, field, value.strip() if isinstance(value, str) else value)
            changes.append(f"{field}={value}" if field != "admin_notes" else "notes")
    _audit(db, request, me, "workspace.update", w.name, ", ".join(changes))
    db.commit()
    return _ws_row(db, w)


@router.delete("/workspaces/{ws_id}")
def delete_workspace(ws_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    w = db.get(Workspace, ws_id)
    if not w:
        raise HTTPException(404, "Workspace not found")
    name = w.name
    db.delete(w)
    _audit(db, request, me, "workspace.delete", name)
    db.commit()
    return {"ok": True}


class MemberIn(BaseModel):
    email: EmailStr
    role: str = "editor"


@router.post("/workspaces/{ws_id}/members")
def add_member(ws_id: int, data: MemberIn, request: Request, db: Session = Depends(get_db),
               me: User = Depends(superadmin)):
    w = db.get(Workspace, ws_id)
    u = db.scalar(select(User).where(User.email == data.email.lower()))
    if not w or not u:
        raise HTTPException(404, "Workspace or user not found. The person needs an account first.")
    if data.role not in ROLES:
        raise HTTPException(400, "Unknown role")
    m = db.scalar(select(Membership).where(Membership.workspace_id == ws_id, Membership.user_id == u.id))
    if m:
        m.role = data.role
    else:
        db.add(Membership(workspace_id=ws_id, user_id=u.id, role=data.role))
    _audit(db, request, me, "workspace.member_set", w.name, f"{u.email} as {data.role}")
    db.commit()
    return {"ok": True}


@router.delete("/workspaces/{ws_id}/members/{user_id}")
def remove_member(ws_id: int, user_id: int, request: Request, db: Session = Depends(get_db),
                  me: User = Depends(superadmin)):
    m = db.scalar(select(Membership).where(Membership.workspace_id == ws_id, Membership.user_id == user_id))
    if not m:
        raise HTTPException(404, "Member not found")
    db.delete(m)
    _audit(db, request, me, "workspace.member_remove", str(ws_id), str(user_id))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ channels


def _channel_row(a: SocialAccount, ws_name: str = "") -> dict:
    return {"id": a.id, "workspace_id": a.workspace_id, "workspace": ws_name, "provider": a.provider, "name": a.name,
            "handle": a.handle, "is_active": a.is_active, "last_synced_at": a.last_synced_at,
            "last_error": a.last_error, "token_expires_at": a.token_expires_at, "created_at": a.created_at}


@router.get("/channels")
def list_channels(provider: str = "", problems: bool = False, page: int = 1, size: int = 100,
                  db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(SocialAccount, Workspace.name).join(Workspace, Workspace.id == SocialAccount.workspace_id)
    if provider:
        stmt = stmt.where(SocialAccount.provider == provider)
    if problems:
        soon = _now() + timedelta(days=7)
        stmt = stmt.where(or_(SocialAccount.last_error != "", SocialAccount.is_active.is_(False),
                              SocialAccount.token_expires_at <= soon))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, lim = _page(page, size)
    rows = db.execute(stmt.order_by(SocialAccount.created_at.desc()).offset(off).limit(lim)).all()
    return {"total": total, "items": [_channel_row(a, n) for a, n in rows]}


class ChannelPatch(BaseModel):
    is_active: bool


@router.patch("/channels/{account_id}")
def update_channel(account_id: int, data: ChannelPatch, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(superadmin)):
    a = db.get(SocialAccount, account_id)
    if not a:
        raise HTTPException(404, "Channel not found")
    a.is_active = data.is_active
    _audit(db, request, me, "channel.update", f"{a.provider}:{a.name}", "on" if data.is_active else "off")
    db.commit()
    return _channel_row(a)


@router.post("/channels/{account_id}/sync")
def sync_channel(account_id: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                 me: User = Depends(superadmin)):
    if not db.get(SocialAccount, account_id):
        raise HTTPException(404, "Channel not found")

    def job(aid: int) -> None:
        s = SessionLocal()
        try:
            acc = s.get(SocialAccount, aid)
            if acc:
                from ..services import automation
                automation.process_new(s, sync_account(s, acc))
        finally:
            s.close()

    background.add_task(job, account_id)
    _audit(db, request, me, "channel.sync", str(account_id))
    db.commit()
    return {"ok": True}


@router.delete("/channels/{account_id}")
def delete_channel(account_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    a = db.get(SocialAccount, account_id)
    if not a:
        raise HTTPException(404, "Channel not found")
    label = f"{a.provider}:{a.name}"
    db.delete(a)
    _audit(db, request, me, "channel.delete", label)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ posts and problems


def _post_row(p: Post, ws_name: str) -> dict:
    return {"id": p.id, "workspace_id": p.workspace_id, "workspace": ws_name, "status": p.status,
            "content": p.content[:280], "scheduled_at": p.scheduled_at, "published_at": p.published_at,
            "created_at": p.created_at, "campaign": p.campaign}


@router.get("/posts")
def list_posts(status: str = "", workspace_id: int | None = None, q: str = "", page: int = 1, size: int = 50,
               db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(Post, Workspace.name).join(Workspace, Workspace.id == Post.workspace_id)
    if status:
        stmt = stmt.where(Post.status == status)
    if workspace_id:
        stmt = stmt.where(Post.workspace_id == workspace_id)
    if q:
        stmt = stmt.where(func.lower(Post.content).like(f"%{q.lower()}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, lim = _page(page, size)
    rows = db.execute(stmt.order_by(Post.created_at.desc()).offset(off).limit(lim)).all()
    return {"total": total, "items": [_post_row(p, n) for p, n in rows]}


@router.post("/posts/{post_id}/retry")
def retry_post(post_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    if p.status not in ("failed", "partial"):
        raise HTTPException(400, "Only failed posts can be retried")
    retry_failed(db, p)
    _audit(db, request, me, "post.retry", str(post_id))
    db.commit()
    return {"ok": True, "status": p.status}


@router.post("/posts/{post_id}/cancel")
def cancel_post(post_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    if p.status not in ("scheduled", "pending_approval"):
        raise HTTPException(400, "Only scheduled posts or posts waiting for approval can be stopped")
    p.status = "draft"
    _audit(db, request, me, "post.cancel", str(post_id), "moved back to draft")
    db.commit()
    return {"ok": True}


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    db.delete(p)
    _audit(db, request, me, "post.delete", str(post_id))
    db.commit()
    return {"ok": True}


@router.get("/problems")
def problems(db: Session = Depends(get_db), _: User = Depends(superadmin)):
    """Everything that needs a look: failed posts, failed replies and channels with errors."""
    targets = db.execute(select(PostTarget, SocialAccount, Workspace.name)
                         .join(SocialAccount, SocialAccount.id == PostTarget.account_id)
                         .join(Workspace, Workspace.id == SocialAccount.workspace_id)
                         .where(PostTarget.status == "failed").order_by(PostTarget.created_at.desc()).limit(50)).all()
    replies = db.execute(select(InboxReply, InboxItem, Workspace.name)
                         .join(InboxItem, InboxItem.id == InboxReply.item_id)
                         .join(Workspace, Workspace.id == InboxItem.workspace_id)
                         .where(InboxReply.status == "failed").order_by(InboxReply.created_at.desc()).limit(50)).all()
    soon = _now() + timedelta(days=7)
    channels = db.execute(select(SocialAccount, Workspace.name).join(Workspace, Workspace.id == SocialAccount.workspace_id)
                          .where(or_(SocialAccount.last_error != "", SocialAccount.token_expires_at <= soon))
                          .limit(50)).all()
    return {
        "failed_posts": [{"post_id": t.post_id, "target_id": t.id, "workspace": n, "channel": f"{a.provider}:{a.name}",
                          "error": t.error, "attempts": t.attempts, "at": t.created_at} for t, a, n in targets],
        "failed_replies": [{"reply_id": r.id, "item_id": i.id, "workspace": n, "text": r.text[:200], "error": r.error,
                            "at": r.created_at} for r, i, n in replies],
        "channels": [_channel_row(a, n) for a, n in channels],
    }


# ------------------------------------------------------------------ sales across the platform


@router.get("/orders")
def list_orders(status: str = "", workspace_id: int | None = None, page: int = 1, size: int = 50,
                db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(Order, Workspace.name).join(Workspace, Workspace.id == Order.workspace_id)
    if status:
        stmt = stmt.where(Order.status == status)
    if workspace_id:
        stmt = stmt.where(Order.workspace_id == workspace_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, lim = _page(page, size)
    rows = db.execute(stmt.order_by(Order.created_at.desc()).offset(off).limit(lim)).all()
    return {"total": total, "items": [
        {"id": o.id, "workspace_id": o.workspace_id, "workspace": n, "number": o.number, "status": o.status,
         "customer_name": o.customer_name, "total": o.total, "currency": o.currency,
         "source_provider": o.source_provider, "created_at": o.created_at} for o, n in rows]}


# ------------------------------------------------------------------ access keys and audit


def _key_row(k: ApiKey) -> dict:
    return {"id": k.id, "user_id": k.user_id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes,
            "workspace_id": k.workspace_id, "created_at": k.created_at, "expires_at": k.expires_at,
            "last_used_at": k.last_used_at, "last_used_via": k.last_used_via, "revoked": k.revoked}


@router.get("/keys")
def list_keys(db: Session = Depends(get_db), _: User = Depends(superadmin)):
    rows = db.execute(select(ApiKey, User.email).join(User, User.id == ApiKey.user_id)
                      .order_by(ApiKey.created_at.desc()).limit(500)).all()
    return [{**_key_row(k), "user_email": e} for k, e in rows]


@router.post("/keys/{key_id}/revoke")
def revoke_key(key_id: int, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    k = db.get(ApiKey, key_id)
    if not k:
        raise HTTPException(404, "Key not found")
    k.revoked = True
    _audit(db, request, me, "key.revoke", f"{k.prefix}… ({k.name})")
    db.commit()
    return {"ok": True}


@router.get("/audit")
def audit_log(q: str = "", page: int = 1, size: int = 100, db: Session = Depends(get_db), _: User = Depends(superadmin)):
    stmt = select(AdminAudit)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(AdminAudit.action).like(like), func.lower(AdminAudit.target).like(like),
                              func.lower(AdminAudit.actor_email).like(like)))
    off, lim = _page(page, size)
    rows = db.scalars(stmt.order_by(AdminAudit.created_at.desc()).offset(off).limit(lim)).all()
    return [{"id": a.id, "actor": a.actor_email, "via": a.via, "action": a.action, "target": a.target,
             "detail": a.detail, "created_at": a.created_at} for a in rows]


@router.get("/activity")
def workspace_activity(page: int = 1, size: int = 100, db: Session = Depends(get_db), _: User = Depends(superadmin)):
    off, lim = _page(page, size)
    rows = db.execute(select(ActivityLog, Workspace.name).join(Workspace, Workspace.id == ActivityLog.workspace_id)
                      .order_by(ActivityLog.created_at.desc()).offset(off).limit(lim)).all()
    return [{"workspace": n, "action": a.action, "detail": a.detail, "created_at": a.created_at} for a, n in rows]


# ------------------------------------------------------------------ exports

EXPORTS = {
    "users": (User, ["id", "email", "name", "is_active", "is_superadmin", "created_at", "last_login_at"]),
    "workspaces": (Workspace, ["id", "name", "slug", "plan", "is_suspended", "currency", "timezone", "created_at"]),
    "channels": (SocialAccount, ["id", "workspace_id", "provider", "name", "handle", "is_active", "last_error",
                                 "last_synced_at", "created_at"]),
    "posts": (Post, ["id", "workspace_id", "status", "content", "campaign", "scheduled_at", "published_at", "created_at"]),
    "orders": (Order, ["id", "workspace_id", "number", "status", "customer_name", "customer_phone", "total", "currency",
                       "source_provider", "payment_method", "created_at", "paid_at"]),
    "contacts": (Contact, ["id", "workspace_id", "name", "handle", "provider", "phone", "email", "stage", "created_at"]),
}


@router.get("/export/{name}.csv")
def export_csv(name: str, request: Request, db: Session = Depends(get_db), me: User = Depends(superadmin)):
    if name not in EXPORTS:
        raise HTTPException(404, "Unknown export")
    model, cols = EXPORTS[name]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for row in db.scalars(select(model).order_by(model.id)):
        w.writerow([getattr(row, c) if getattr(row, c) is not None else "" for c in cols])
    _audit(db, request, me, "export", name)
    db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="postwell-{name}.csv"'})
