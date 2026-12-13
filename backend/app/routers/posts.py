import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy import select

from ..db import SessionLocal
from ..deps import ROLE_RANK, WorkspaceContext, editor, get_ws
from ..models import Media, Post, PostTarget, SocialAccount, utcnow
from ..providers import get_provider
from ..schemas import PostIn, PostOut, ValidateOut
from ..services.activity import log
from ..services.publisher import publish_post, retry_failed, validate_target

router = APIRouter(prefix="/api/posts", tags=["posts"])


def post_out(ctx: WorkspaceContext, post: Post) -> PostOut:
    out = PostOut.model_validate(post)
    if post.media_ids:
        rows = ctx.db.scalars(select(Media).where(Media.id.in_(post.media_ids), Media.workspace_id == ctx.id)).all()
        by_id = {m.id: m for m in rows}
        out.media = [by_id[i] for i in post.media_ids if i in by_id]
    return out


def _post(ctx: WorkspaceContext, post_id: int) -> Post:
    post = ctx.db.get(Post, post_id)
    if not post or post.workspace_id != ctx.id:
        raise HTTPException(404, "Post not found")
    return post


def _accounts(ctx: WorkspaceContext, ids: list[int]) -> list[SocialAccount]:
    if not ids:
        return []
    rows = ctx.db.scalars(select(SocialAccount).where(SocialAccount.id.in_(ids),
                                                      SocialAccount.workspace_id == ctx.id)).all()
    if len(rows) != len(set(ids)):
        raise HTTPException(400, "One of the chosen channels was not found")
    return list(rows)


def _media_ids(ctx: WorkspaceContext, ids: list[int]) -> list[int]:
    if not ids:
        return []
    found = set(ctx.db.scalars(select(Media.id).where(Media.id.in_(ids), Media.workspace_id == ctx.id)).all())
    return [i for i in ids if i in found]


def _apply(ctx: WorkspaceContext, post: Post, data: PostIn) -> None:
    post.content = data.content
    post.first_comment = data.first_comment
    post.tags = data.tags
    post.campaign = data.campaign
    post.track_links = data.track_links
    post.media_ids = _media_ids(ctx, data.media_ids)
    post.scheduled_at = data.scheduled_at
    accounts = _accounts(ctx, data.account_ids)
    keep = {a.id for a in accounts}
    for t in list(post.targets):
        if t.account_id not in keep and t.status != "published":
            post.targets.remove(t)
    have = {t.account_id: t for t in post.targets}
    for a in accounts:
        t = have.get(a.id)
        if not t:
            t = PostTarget(account_id=a.id)
            t.account = a
            post.targets.append(t)
        custom = data.custom.get(a.id)
        t.custom_content = custom if custom not in (None, "") else None


def _set_status(ctx: WorkspaceContext, post: Post, action: str) -> bool:
    """Returns True when the post should be published right now."""
    if action == "draft":
        post.status = "draft"
        return False
    if not post.targets:
        raise HTTPException(400, "Pick at least one channel")
    needs_ok = ctx.workspace.require_approval and ROLE_RANK.get(ctx.role, 0) < ROLE_RANK["admin"]
    if action == "schedule" and not post.scheduled_at:
        raise HTTPException(400, "Pick a date and time, or choose Post now")
    if action == "schedule" and post.scheduled_at <= utcnow():
        action = "now"
    if action == "now":
        post.scheduled_at = utcnow()
    if needs_ok:
        post.status = "pending_approval"
        return False
    post.status = "scheduled"
    post.approved_by = ctx.user.id
    return action == "now"


def _publish_job(post_id: int) -> None:
    db = SessionLocal()
    try:
        post = db.get(Post, post_id)
        if post and post.status == "scheduled":
            publish_post(db, post)
    finally:
        db.close()


@router.get("", response_model=list[PostOut])
def list_posts(status: str | None = None, start: datetime | None = None, end: datetime | None = None,
               campaign: str | None = None, q: str | None = None, limit: int = 200,
               ctx: WorkspaceContext = Depends(get_ws)):
    stmt = select(Post).where(Post.workspace_id == ctx.id)
    if status:
        stmt = stmt.where(Post.status.in_(status.split(",")))
    if start:
        stmt = stmt.where((Post.scheduled_at >= start) | (Post.published_at >= start))
    if end:
        stmt = stmt.where((Post.scheduled_at <= end) | (Post.published_at <= end))
    if campaign:
        stmt = stmt.where(Post.campaign == campaign)
    if q:
        stmt = stmt.where(Post.content.ilike(f"%{q}%"))
    rows = ctx.db.scalars(stmt.order_by(Post.id.desc()).limit(min(limit, 1000))).all()
    return [post_out(ctx, p) for p in rows]


@router.post("/validate", response_model=list[ValidateOut])
def validate(data: PostIn, ctx: WorkspaceContext = Depends(get_ws)):
    accounts = _accounts(ctx, data.account_ids)
    media = ctx.db.scalars(select(Media).where(Media.id.in_(data.media_ids or [0]),
                                               Media.workspace_id == ctx.id)).all()
    kinds = {m.kind for m in media}
    out = []
    for a in accounts:
        tmp_post = Post(content=data.content)
        t = PostTarget(account_id=a.id, custom_content=data.custom.get(a.id) or None)
        t.account = a
        problem = validate_target(tmp_post, t, len(media), kinds)
        p = get_provider(a.provider)
        text = t.custom_content if t.custom_content is not None else data.content
        out.append(ValidateOut(account_id=a.id, provider=a.provider, ok=not problem, problem=problem,
                               chars=len(text), max_chars=p.max_chars))
    return out


@router.post("", response_model=PostOut)
def create_post(data: PostIn, background: BackgroundTasks, ctx: WorkspaceContext = Depends(editor)):
    post = Post(workspace_id=ctx.id, created_by=ctx.user.id)
    ctx.db.add(post)
    _apply(ctx, post, data)
    now = _set_status(ctx, post, data.action)
    log(ctx.db, ctx.id, ctx.user.id, f"post.{post.status}", (post.content or "")[:80])
    ctx.db.commit()
    if now:
        background.add_task(_publish_job, post.id)
    return post_out(ctx, post)


@router.get("/{post_id}", response_model=PostOut)
def get_post(post_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    return post_out(ctx, _post(ctx, post_id))


@router.put("/{post_id}", response_model=PostOut)
def update_post(post_id: int, data: PostIn, background: BackgroundTasks, ctx: WorkspaceContext = Depends(editor)):
    post = _post(ctx, post_id)
    if post.status in ("publishing", "published"):
        raise HTTPException(400, "This post is already out. Duplicate it to post again.")
    _apply(ctx, post, data)
    now = _set_status(ctx, post, data.action)
    ctx.db.commit()
    if now:
        background.add_task(_publish_job, post.id)
    return post_out(ctx, post)


@router.delete("/{post_id}")
def delete_post(post_id: int, ctx: WorkspaceContext = Depends(editor)):
    post = _post(ctx, post_id)
    if post.status == "publishing":
        raise HTTPException(400, "This post is being published right now")
    ctx.db.delete(post)
    ctx.db.commit()
    return {"ok": True, "detail": "Removed here. Posts already on a platform stay there."}


@router.post("/{post_id}/approve", response_model=PostOut)
def approve(post_id: int, background: BackgroundTasks, ctx: WorkspaceContext = Depends(get_ws)):
    ctx.require("admin")
    post = _post(ctx, post_id)
    if post.status != "pending_approval":
        raise HTTPException(400, "This post is not waiting for approval")
    post.approved_by = ctx.user.id
    post.status = "scheduled"
    if not post.scheduled_at or post.scheduled_at <= utcnow():
        post.scheduled_at = utcnow()
        background.add_task(_publish_job, post.id)
    log(ctx.db, ctx.id, ctx.user.id, "post.approve", str(post.id))
    ctx.db.commit()
    return post_out(ctx, post)


@router.post("/{post_id}/reject", response_model=PostOut)
def reject(post_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    ctx.require("admin")
    post = _post(ctx, post_id)
    post.status = "draft"
    log(ctx.db, ctx.id, ctx.user.id, "post.reject", str(post.id))
    ctx.db.commit()
    return post_out(ctx, post)


@router.post("/{post_id}/publish", response_model=PostOut)
def publish_now(post_id: int, ctx: WorkspaceContext = Depends(editor)):
    post = _post(ctx, post_id)
    if post.status in ("publishing", "published"):
        raise HTTPException(400, "This post is already out")
    if not post.targets:
        raise HTTPException(400, "Pick at least one channel")
    if ctx.workspace.require_approval and ROLE_RANK.get(ctx.role, 0) < ROLE_RANK["admin"]:
        raise HTTPException(403, "An admin needs to approve this post first")
    post.status, post.scheduled_at = "scheduled", utcnow()
    ctx.db.commit()
    publish_post(ctx.db, post)
    return post_out(ctx, post)


@router.post("/{post_id}/retry", response_model=PostOut)
def retry(post_id: int, ctx: WorkspaceContext = Depends(editor)):
    post = _post(ctx, post_id)
    if post.status not in ("failed", "partial"):
        raise HTTPException(400, "Only failed posts can be retried")
    retry_failed(ctx.db, post)
    return post_out(ctx, post)


@router.post("/{post_id}/duplicate", response_model=PostOut)
def duplicate(post_id: int, ctx: WorkspaceContext = Depends(editor)):
    src = _post(ctx, post_id)
    post = Post(workspace_id=ctx.id, created_by=ctx.user.id, content=src.content, first_comment=src.first_comment,
                tags=list(src.tags or []), media_ids=list(src.media_ids or []), campaign=src.campaign,
                track_links=src.track_links, status="draft")
    for t in src.targets:
        post.targets.append(PostTarget(account_id=t.account_id, custom_content=t.custom_content))
    ctx.db.add(post)
    ctx.db.commit()
    return post_out(ctx, post)


@router.post("/import")
async def import_csv(file: UploadFile = File(...), ctx: WorkspaceContext = Depends(editor)):
    """CSV with columns: content, scheduled_at (2026-12-20 18:30, your time zone), channels
    (names or platform keys separated by |), first_comment, campaign."""
    from zoneinfo import ZoneInfo

    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    accounts = ctx.db.scalars(select(SocialAccount).where(SocialAccount.workspace_id == ctx.id,
                                                          SocialAccount.is_active.is_(True))).all()
    tz = ZoneInfo(ctx.workspace.timezone or "UTC")
    created, errors = 0, []
    for n, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        content = row.get("content", "")
        if not content:
            errors.append(f"Row {n}: content is empty")
            continue
        wanted = [w.strip().lower() for w in row.get("channels", "").split("|") if w.strip()]
        chosen = [a for a in accounts if not wanted or a.provider in wanted or a.name.lower() in wanted
                  or a.handle.lower().lstrip("@") in [w.lstrip("@") for w in wanted]]
        when = None
        if row.get("scheduled_at"):
            try:
                when = datetime.fromisoformat(row["scheduled_at"])
                when = (when.replace(tzinfo=tz) if when.tzinfo is None else when).astimezone(timezone.utc)
            except ValueError:
                errors.append(f"Row {n}: could not read the date {row['scheduled_at']!r}")
                continue
        post = Post(workspace_id=ctx.id, created_by=ctx.user.id, content=content,
                    first_comment=row.get("first_comment", ""), campaign=row.get("campaign", ""),
                    scheduled_at=when)
        for a in chosen:
            post.targets.append(PostTarget(account_id=a.id))
        if when and chosen:
            needs_ok = ctx.workspace.require_approval and ROLE_RANK.get(ctx.role, 0) < ROLE_RANK["admin"]
            post.status = "pending_approval" if needs_ok else "scheduled"
        ctx.db.add(post)
        created += 1
    ctx.db.commit()
    return {"created": created, "errors": errors}
