from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select

from ..deps import WorkspaceContext, editor, get_ws
from ..models import Contact, InboxItem, InboxReply, PostTarget, SavedReply, SocialAccount
from ..schemas import ApproveIn, InboxDetail, InboxItemOut, InboxUpdate, ReplyIn, ReplyOut
from ..services import ai
from ..services.automation import detect_intent, render
from ..services.inbox import send_private, send_reply, thread_history

router = APIRouter(prefix="/api/inbox", tags=["inbox"])


def item_out(item: InboxItem, pending: list[InboxReply] | None = None) -> InboxItemOut:
    out = InboxItemOut.model_validate(item)
    out.provider = item.account.provider if item.account else ""
    out.account_name = item.account.name if item.account else ""
    out.pending_replies = [ReplyOut.model_validate(r) for r in (pending or [])]
    return out


def _item(ctx: WorkspaceContext, item_id: int) -> InboxItem:
    item = ctx.db.get(InboxItem, item_id)
    if not item or item.workspace_id != ctx.id:
        raise HTTPException(404, "Message not found")
    return item


@router.get("", response_model=list[InboxItemOut])
def list_items(status: str | None = "open", account_id: int | None = None, kind: str | None = None,
               intent: str | None = None, q: str | None = None, assigned_to_me: bool = False,
               has_pending: bool = False, limit: int = 50, offset: int = 0,
               ctx: WorkspaceContext = Depends(get_ws)):
    stmt = select(InboxItem).where(InboxItem.workspace_id == ctx.id, InboxItem.is_outgoing.is_(False))
    if status and status != "all":
        stmt = stmt.where(InboxItem.status.in_(status.split(",")))
    if account_id:
        stmt = stmt.where(InboxItem.account_id == account_id)
    if kind:
        stmt = stmt.where(InboxItem.kind == kind)
    if intent:
        stmt = stmt.where(InboxItem.intent == intent)
    if q:
        stmt = stmt.where(or_(InboxItem.text.ilike(f"%{q}%"), InboxItem.author_name.ilike(f"%{q}%"),
                              InboxItem.author_handle.ilike(f"%{q}%")))
    if assigned_to_me:
        stmt = stmt.where(InboxItem.assigned_to == ctx.user.id)
    if has_pending:
        stmt = stmt.where(InboxItem.id.in_(select(InboxReply.item_id).where(InboxReply.status == "pending_approval")))
    items = ctx.db.scalars(stmt.order_by(InboxItem.received_at.desc()).offset(offset).limit(min(limit, 200))).all()
    pending: dict[int, list[InboxReply]] = {}
    if items:
        for r in ctx.db.scalars(select(InboxReply).where(InboxReply.item_id.in_([i.id for i in items]),
                                                         InboxReply.status == "pending_approval")):
            pending.setdefault(r.item_id, []).append(r)
    return [item_out(i, pending.get(i.id)) for i in items]


@router.get("/counts")
def counts(ctx: WorkspaceContext = Depends(get_ws)):
    rows = ctx.db.execute(select(InboxItem.status, func.count(InboxItem.id)).where(
        InboxItem.workspace_id == ctx.id, InboxItem.is_outgoing.is_(False)).group_by(InboxItem.status)).all()
    pending = ctx.db.scalar(select(func.count(InboxReply.id)).join(InboxItem, InboxReply.item_id == InboxItem.id)
                            .where(InboxItem.workspace_id == ctx.id, InboxReply.status == "pending_approval")) or 0
    out = {s: n for s, n in rows}
    out["pending_approval"] = pending
    return out


@router.get("/{item_id}", response_model=InboxDetail)
def detail(item_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    item = _item(ctx, item_id)
    thread = thread_history(ctx.db, item, limit=50)
    replies = ctx.db.scalars(select(InboxReply).where(InboxReply.item_id == item.id).order_by(InboxReply.id)).all()
    contact = ctx.db.get(Contact, item.contact_id) if item.contact_id else None
    post = None
    if item.target_id:
        t = ctx.db.get(PostTarget, item.target_id)
        if t:
            post = {"post_id": t.post_id, "url": t.url,
                    "text": (t.custom_content if t.custom_content is not None else t.post.content)[:300]}
    return InboxDetail(
        item=item_out(item, [r for r in replies if r.status == "pending_approval"]),
        thread=[item_out(i) for i in thread],
        replies=[ReplyOut.model_validate(r) for r in replies],
        contact=({"id": contact.id, "name": contact.name, "handle": contact.handle, "stage": contact.stage,
                  "phone": contact.phone, "notes": contact.notes, "tags": contact.tags} if contact else None),
        post=post,
    )


@router.patch("/{item_id}", response_model=InboxItemOut)
def update_item(item_id: int, data: InboxUpdate, ctx: WorkspaceContext = Depends(editor)):
    item = _item(ctx, item_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    ctx.db.commit()
    return item_out(item)


@router.post("/bulk")
def bulk(ids: list[int], status: str, ctx: WorkspaceContext = Depends(editor)):
    if status not in ("open", "replied", "closed", "spam"):
        raise HTTPException(400, "Unknown status")
    n = 0
    for item in ctx.db.scalars(select(InboxItem).where(InboxItem.id.in_(ids), InboxItem.workspace_id == ctx.id)):
        item.status = status
        n += 1
    ctx.db.commit()
    return {"updated": n}


@router.post("/{item_id}/reply", response_model=ReplyOut)
def reply(item_id: int, data: ReplyIn, ctx: WorkspaceContext = Depends(editor)):
    item = _item(ctx, item_id)
    text, source = data.text, "manual"
    if data.saved_reply_id:
        saved = ctx.db.get(SavedReply, data.saved_reply_id)
        if not saved or saved.workspace_id != ctx.id:
            raise HTTPException(404, "Saved reply not found")
        saved.use_count += 1
        text = text or render(saved.body, item, ctx.workspace)
        source = "saved"
    if not text.strip():
        raise HTTPException(400, "The reply is empty")
    r = send_reply(ctx.db, item, text, source=source, user_id=ctx.user.id)
    ctx.db.commit()
    if r.status == "failed":
        raise HTTPException(502, r.error)
    return r


@router.post("/{item_id}/private")
def private(item_id: int, data: ReplyIn, ctx: WorkspaceContext = Depends(editor)):
    item = _item(ctx, item_id)
    if item.kind != "comment":
        raise HTTPException(400, "Private replies are for public comments")
    err = send_private(ctx.db, item, data.text)
    ctx.db.commit()
    if err:
        raise HTTPException(502, err)
    return {"ok": True}


@router.post("/{item_id}/suggest")
def suggest(item_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    """An AI draft when AI is set up, or the saved replies that fit best."""
    item = _item(ctx, item_id)
    try:
        d = ai.draft_reply(ctx.db, ctx.workspace, item, thread_history(ctx.db, item))
        item.intent, item.sentiment = d["intent"] or item.intent, d["sentiment"] or item.sentiment
        ctx.db.commit()
        return {"source": "ai", "suggestions": [d["reply"]], "intent": d["intent"], "confident": d["confident"]}
    except ai.AIError as exc:
        intent = item.intent or detect_intent(item.text)
        saved = ctx.db.scalars(select(SavedReply).where(SavedReply.workspace_id == ctx.id)
                               .order_by(SavedReply.use_count.desc())).all()
        ranked = sorted(saved, key=lambda s: (intent in (s.tags or []) or intent in s.title.lower()), reverse=True)
        return {"source": "saved", "note": str(exc), "intent": intent,
                "suggestions": [render(s.body, item, ctx.workspace) for s in ranked[:3]]}


def _reply(ctx: WorkspaceContext, reply_id: int) -> InboxReply:
    r = ctx.db.get(InboxReply, reply_id)
    if not r or r.item.workspace_id != ctx.id:
        raise HTTPException(404, "Reply not found")
    return r


@router.post("/replies/{reply_id}/approve", response_model=ReplyOut)
def approve_reply(reply_id: int, data: ApproveIn, ctx: WorkspaceContext = Depends(editor)):
    r = _reply(ctx, reply_id)
    if r.status not in ("pending_approval", "failed"):
        raise HTTPException(400, "This reply was already handled")
    send_reply(ctx.db, r.item, data.text or r.text, user_id=ctx.user.id, reply=r)
    ctx.db.commit()
    if r.status == "failed":
        raise HTTPException(502, r.error)
    return r


@router.post("/replies/{reply_id}/discard", response_model=ReplyOut)
def discard_reply(reply_id: int, ctx: WorkspaceContext = Depends(editor)):
    r = _reply(ctx, reply_id)
    r.status = "discarded"
    ctx.db.commit()
    return r


__all__ = ["router", "SocialAccount"]
