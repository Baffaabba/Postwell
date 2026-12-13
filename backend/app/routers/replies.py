from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ..deps import WorkspaceContext, admin, editor, get_ws
from ..models import AutoReplyRule, InboxItem, SavedReply, SocialAccount
from ..playbook import REPLY_STARTERS
from ..schemas import RuleIn, RuleOut, RuleTestIn, SavedReplyIn, SavedReplyOut
from ..services.automation import detect_intent, render, rule_matches

router = APIRouter(prefix="/api", tags=["replies"])


# ------------------------------------------------------------------ saved replies
@router.get("/saved-replies", response_model=list[SavedReplyOut])
def list_saved(ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.db.scalars(select(SavedReply).where(SavedReply.workspace_id == ctx.id)
                          .order_by(SavedReply.use_count.desc(), SavedReply.title)).all()


@router.post("/saved-replies", response_model=SavedReplyOut)
def create_saved(data: SavedReplyIn, ctx: WorkspaceContext = Depends(editor)):
    s = SavedReply(workspace_id=ctx.id, **data.model_dump())
    ctx.db.add(s)
    ctx.db.commit()
    return s


@router.post("/saved-replies/starters", response_model=list[SavedReplyOut])
def add_starters(ctx: WorkspaceContext = Depends(editor)):
    have = set(ctx.db.scalars(select(SavedReply.title).where(SavedReply.workspace_id == ctx.id)).all())
    for s in REPLY_STARTERS:
        if s["title"] not in have:
            ctx.db.add(SavedReply(workspace_id=ctx.id, title=s["title"], body=s["body"], shortcut=s["shortcut"],
                                  tags=[s["title"].lower()]))
    ctx.db.commit()
    return list_saved(ctx)


def _saved(ctx: WorkspaceContext, sid: int) -> SavedReply:
    s = ctx.db.get(SavedReply, sid)
    if not s or s.workspace_id != ctx.id:
        raise HTTPException(404, "Saved reply not found")
    return s


@router.put("/saved-replies/{sid}", response_model=SavedReplyOut)
def update_saved(sid: int, data: SavedReplyIn, ctx: WorkspaceContext = Depends(editor)):
    s = _saved(ctx, sid)
    for k, v in data.model_dump().items():
        setattr(s, k, v)
    ctx.db.commit()
    return s


@router.delete("/saved-replies/{sid}")
def delete_saved(sid: int, ctx: WorkspaceContext = Depends(editor)):
    ctx.db.delete(_saved(ctx, sid))
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ auto reply rules
def _check(ctx: WorkspaceContext, data: RuleIn) -> None:
    if data.action == "saved_reply":
        if not data.saved_reply_id:
            raise HTTPException(400, "Pick a saved reply")
        _saved(ctx, data.saved_reply_id)
    if data.action == "text" and not data.text.strip():
        raise HTTPException(400, "Write the reply text")
    if data.match_type in ("keyword_any", "keyword_all") and not [k for k in data.keywords if k.strip()]:
        raise HTTPException(400, "Add at least one keyword")
    if data.match_type == "regex":
        import re
        try:
            re.compile(data.pattern)
        except re.error as exc:
            raise HTTPException(400, f"The pattern is not valid: {exc}")


@router.get("/rules", response_model=list[RuleOut])
def list_rules(ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.db.scalars(select(AutoReplyRule).where(AutoReplyRule.workspace_id == ctx.id)
                          .order_by(AutoReplyRule.priority, AutoReplyRule.id)).all()


@router.post("/rules", response_model=RuleOut)
def create_rule(data: RuleIn, ctx: WorkspaceContext = Depends(admin)):
    _check(ctx, data)
    r = AutoReplyRule(workspace_id=ctx.id, **data.model_dump())
    ctx.db.add(r)
    ctx.db.commit()
    return r


def _rule(ctx: WorkspaceContext, rid: int) -> AutoReplyRule:
    r = ctx.db.get(AutoReplyRule, rid)
    if not r or r.workspace_id != ctx.id:
        raise HTTPException(404, "Rule not found")
    return r


@router.put("/rules/{rid}", response_model=RuleOut)
def update_rule(rid: int, data: RuleIn, ctx: WorkspaceContext = Depends(admin)):
    _check(ctx, data)
    r = _rule(ctx, rid)
    for k, v in data.model_dump().items():
        setattr(r, k, v)
    ctx.db.commit()
    return r


@router.delete("/rules/{rid}")
def delete_rule(rid: int, ctx: WorkspaceContext = Depends(admin)):
    ctx.db.delete(_rule(ctx, rid))
    ctx.db.commit()
    return {"ok": True}


@router.post("/rules/test")
def test_rules(data: RuleTestIn, ctx: WorkspaceContext = Depends(get_ws)):
    """Show which rule would answer a message, without sending anything."""
    account_id = data.account_id
    if account_id is None:
        account_id = ctx.db.scalar(select(SocialAccount.id).where(SocialAccount.workspace_id == ctx.id).limit(1)) or 0
    fake = InboxItem(id=-1, workspace_id=ctx.id, account_id=account_id, kind=data.kind, external_id="test",
                     text=data.text, author_name=data.author_name, author_external_id="test-author")
    from ..models import utcnow
    fake.received_at = utcnow()
    for r in list_rules(ctx):
        if r.enabled and rule_matches(ctx.db, r, fake, ctx.workspace):
            if r.action == "ai":
                preview = "(AI writes a reply using your business facts)"
            elif r.action == "saved_reply":
                s = ctx.db.get(SavedReply, r.saved_reply_id) if r.saved_reply_id else None
                preview = render(s.body, fake, ctx.workspace) if s else ""
            else:
                preview = render(r.text, fake, ctx.workspace)
            return {"matched": True, "rule_id": r.id, "rule": r.name, "reply": preview,
                    "intent": detect_intent(data.text)}
    return {"matched": False, "intent": detect_intent(data.text)}
