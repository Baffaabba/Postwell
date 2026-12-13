"""Webhooks: Meta (Facebook, Instagram, WhatsApp) and Paystack payments.

Webhooks make new comments and messages show up in seconds instead of waiting for
the next check. They are optional: polling still works without them.
"""
import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Order, SocialAccount
from ..providers import IncomingItem
from ..providers.base import parse_time
from ..services import automation
from ..services.inbox import ingest
from ..services.orders import set_status

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])
logger = logging.getLogger("postwell.webhooks")


@router.get("/meta")
def meta_verify(request: Request):
    q = request.query_params
    token = get_settings().meta_webhook_verify_token
    if q.get("hub.mode") == "subscribe" and token and hmac.compare_digest(q.get("hub.verify_token", ""), token):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "Verify token does not match")


def parse_meta(payload: dict) -> list[tuple[str, str, IncomingItem]]:
    """Turn a Meta webhook body into (provider, account external id, item) triples."""
    out: list[tuple[str, str, IncomingItem]] = []
    obj = payload.get("object")
    for entry in payload.get("entry", []):
        eid = str(entry.get("id", ""))
        if obj == "whatsapp_business_account":
            for ch in entry.get("changes", []):
                v = ch.get("value", {})
                pid = str(v.get("metadata", {}).get("phone_number_id", ""))
                names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
                for m in v.get("messages", []):
                    text = (m.get("text") or {}).get("body") or (m.get("button") or {}).get("text") or \
                        (m.get("interactive") or {}).get("button_reply", {}).get("title") or f"[{m.get('type')}]"
                    frm = m.get("from", "")
                    out.append(("whatsapp", pid, IncomingItem(
                        kind="message", external_id=m.get("id", ""), text=text, author_name=names.get(frm, ""),
                        author_handle=frm, author_external_id=frm, thread_key=f"wa:{frm}",
                        received_at=parse_time(int(m.get("timestamp", 0)) or None))))
            continue
        provider = "instagram" if obj == "instagram" else "facebook"
        for m in entry.get("messaging", []):
            msg = m.get("message") or {}
            if not msg or msg.get("is_echo"):
                continue
            sender = str(m.get("sender", {}).get("id", ""))
            out.append((provider, eid, IncomingItem(
                kind="message", external_id=msg.get("mid", ""), text=msg.get("text", "") or "[attachment]",
                author_external_id=sender, thread_key=f"psid:{sender}",
                received_at=parse_time((m.get("timestamp") or 0) / 1000 or None))))
        for ch in entry.get("changes", []):
            v = ch.get("value", {})
            field = ch.get("field")
            if provider == "facebook" and field == "feed" and v.get("item") == "comment" and v.get("verb") == "add":
                frm = v.get("from", {})
                post_id = v.get("post_id", "")
                out.append(("facebook", eid, IncomingItem(
                    kind="comment", external_id=v.get("comment_id", ""), text=v.get("message", ""),
                    author_name=frm.get("name", ""), author_external_id=str(frm.get("id", "")),
                    thread_key=f"post:{post_id}", parent_external_id=v.get("parent_id", post_id),
                    post_external_id=post_id, received_at=parse_time(v.get("created_time")),
                    is_outgoing=str(frm.get("id", "")) == eid)))
            elif provider == "instagram" and field in ("comments", "live_comments"):
                frm = v.get("from", {})
                media_id = (v.get("media") or {}).get("id", "")
                out.append(("instagram", eid, IncomingItem(
                    kind="comment", external_id=v.get("id", ""), text=v.get("text", ""),
                    author_name=frm.get("username", ""), author_handle=frm.get("username", ""),
                    author_external_id=str(frm.get("id", "")), thread_key=f"post:{media_id}",
                    parent_external_id=v.get("parent_id", media_id), post_external_id=media_id,
                    is_outgoing=str(frm.get("id", "")) == eid)))
            elif provider == "instagram" and field == "mentions":
                out.append(("instagram", eid, IncomingItem(
                    kind="mention", external_id=str(v.get("comment_id") or v.get("media_id", "")),
                    text="You were mentioned", thread_key=f"mention:{v.get('media_id', '')}",
                    raw={"media_id": v.get("media_id", "")})))
    return [t for t in out if t[2].external_id]


@router.post("/meta")
async def meta_event(request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    secret = get_settings().meta_app_secret
    if secret:
        sig = request.headers.get("X-Hub-Signature-256", "")
        good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            raise HTTPException(401, "Bad signature")
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        raise HTTPException(400, "Not JSON")
    grouped: dict[tuple[str, str], list[IncomingItem]] = {}
    for provider, ext, item in parse_meta(payload):
        grouped.setdefault((provider, ext), []).append(item)
    new_ids: list[int] = []
    for (provider, ext), items in grouped.items():
        for acc in db.scalars(select(SocialAccount).where(SocialAccount.provider == provider,
                                                          SocialAccount.external_id == ext,
                                                          SocialAccount.is_active.is_(True))):
            new_ids += ingest(db, acc, items)
    db.commit()
    automation.process_new(db, new_ids)
    return {"ok": True, "new": len(new_ids)}


@router.post("/paystack")
async def paystack(request: Request, db: Session = Depends(get_db)):
    secret = get_settings().paystack_secret_key
    if not secret:
        raise HTTPException(404, "Paystack is not set up")
    body = await request.body()
    good = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(request.headers.get("x-paystack-signature", ""), good):
        raise HTTPException(401, "Bad signature")
    event = json.loads(body or b"{}")
    if event.get("event") != "charge.success":
        return Response(status_code=200)
    data = event.get("data", {})
    ref = str(data.get("reference", ""))
    meta = data.get("metadata") or {}
    number = meta.get("order_number") if isinstance(meta, dict) else None
    order = db.scalar(select(Order).where(Order.payment_ref == ref)) if ref else None
    if not order and number:
        # Order numbers repeat across workspaces, so only match when it points to one order.
        stmt = select(Order).where(Order.number == str(number))
        ws = meta.get("workspace_id")
        if ws is not None and str(ws).isdigit():
            stmt = stmt.where(Order.workspace_id == int(ws))
        found = db.scalars(stmt.limit(2)).all()
        order = found[0] if len(found) == 1 else None
    if order and order.status == "pending":
        amount = (data.get("amount") or 0) / 100
        if amount + 0.01 >= order.total:
            order.payment_method, order.payment_ref = "paystack", ref
            set_status(db, order, "paid")
            db.commit()
        else:
            logger.warning("Paystack amount %s is less than order %s total %s", amount, order.number, order.total)
    return {"ok": True}
