"""Store incoming comments and messages, and send replies."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Contact, InboxItem, InboxReply, PostTarget, SocialAccount, utcnow
from ..providers import IncomingItem, ProviderError
from .channels import as_incoming, connection_for, save_connection

logger = logging.getLogger("postwell.inbox")


def upsert_contact(db: Session, account: SocialAccount, inc: IncomingItem) -> Contact | None:
    key = inc.author_external_id or inc.author_handle
    if not key:
        return None
    contact = db.scalar(select(Contact).where(Contact.workspace_id == account.workspace_id,
                                              Contact.provider == account.provider, Contact.external_id == key))
    if not contact:
        contact = Contact(workspace_id=account.workspace_id, provider=account.provider, external_id=key,
                          name=inc.author_name, handle=inc.author_handle)
        if account.provider == "whatsapp":
            contact.phone = key
        db.add(contact)
        db.flush()
    elif inc.author_name and not contact.name:
        contact.name = inc.author_name
    contact.last_seen_at = utcnow()
    return contact


def ingest(db: Session, account: SocialAccount, incoming: list[IncomingItem]) -> list[int]:
    """Save new items. Returns ids of new items from other people (not our own)."""
    new_ids: list[int] = []
    if not incoming:
        return new_ids
    ids = [i.external_id for i in incoming]
    existing = set(db.scalars(select(InboxItem.external_id).where(
        InboxItem.account_id == account.id, InboxItem.external_id.in_(ids))).all())
    target_ids: dict[str, int] = {}
    post_ids = {i.post_external_id for i in incoming if i.post_external_id}
    if post_ids:
        for t in db.scalars(select(PostTarget).where(PostTarget.account_id == account.id,
                                                     PostTarget.external_id.in_(post_ids))):
            target_ids[t.external_id] = t.id
    for inc in incoming:
        if inc.external_id in existing:
            continue
        existing.add(inc.external_id)
        outgoing = inc.is_outgoing or (inc.author_external_id and inc.author_external_id == account.external_id)
        contact = None if outgoing else upsert_contact(db, account, inc)
        raw = dict(inc.raw or {})
        if inc.post_external_id:
            raw["_post_external_id"] = inc.post_external_id
        item = InboxItem(workspace_id=account.workspace_id, account_id=account.id, kind=inc.kind,
                         external_id=inc.external_id, thread_key=inc.thread_key or inc.external_id,
                         parent_external_id=inc.parent_external_id,
                         target_id=target_ids.get(inc.post_external_id), contact_id=contact.id if contact else None,
                         author_name=inc.author_name, author_handle=inc.author_handle,
                         author_external_id=inc.author_external_id, text=inc.text or "", received_at=inc.received_at,
                         status="replied" if outgoing else "open", is_outgoing=bool(outgoing),
                         automation_done=bool(outgoing), raw=raw)
        if contact and contact.stage == "blocked":
            item.status, item.automation_done = "spam", True
        db.add(item)
        db.flush()
        if not outgoing:
            new_ids.append(item.id)
    return new_ids


def thread_history(db: Session, item: InboxItem, limit: int = 12) -> list[InboxItem]:
    rows = db.scalars(select(InboxItem).where(InboxItem.account_id == item.account_id,
                                              InboxItem.thread_key == item.thread_key)
                      .order_by(InboxItem.received_at.desc()).limit(limit)).all()
    return list(reversed(rows))


def send_reply(db: Session, item: InboxItem, text: str, *, source: str = "manual", user_id: int | None = None,
               rule_id: int | None = None, reply: InboxReply | None = None) -> InboxReply:
    """Send a reply now. Saves the result (sent or failed) on an InboxReply."""
    text = text.strip()
    if reply is None:
        reply = InboxReply(item_id=item.id, text=text, source=source, user_id=user_id, rule_id=rule_id)
        db.add(reply)
    else:
        reply.text = text
        if user_id:
            reply.user_id = user_id
    account = item.account
    provider, conn = connection_for(account)
    try:
        provider.refresh(conn)
        reply.external_id = provider.reply(conn, as_incoming(item), text) or ""
        reply.status, reply.error, reply.sent_at = "sent", "", utcnow()
        item.status = "replied"
        # Show our own reply in the conversation right away.
        if reply.external_id:
            exists = db.scalar(select(InboxItem.id).where(InboxItem.account_id == account.id,
                                                          InboxItem.external_id == reply.external_id))
            if not exists:
                db.add(InboxItem(workspace_id=item.workspace_id, account_id=account.id, kind=item.kind,
                                 external_id=reply.external_id, thread_key=item.thread_key,
                                 parent_external_id=item.external_id, target_id=item.target_id,
                                 author_name=account.name, author_handle=account.handle,
                                 author_external_id=account.external_id, text=text, status="replied",
                                 is_outgoing=True, automation_done=True,
                                 raw={"_post_external_id": (item.raw or {}).get("_post_external_id", "")}))
    except ProviderError as exc:
        reply.status, reply.error = "failed", str(exc)
        if exc.reauth:
            account.last_error = "Sign-in expired. Please reconnect this channel."
    finally:
        save_connection(db, account, conn)
    db.flush()
    return reply


def send_private(db: Session, item: InboxItem, text: str) -> str:
    """Private message to the author of a public comment. Returns an error message or ''."""
    provider, conn = connection_for(item.account)
    try:
        provider.send_private(conn, as_incoming(item), text)
        return ""
    except ProviderError as exc:
        return str(exc)
    finally:
        save_connection(db, item.account, conn)


def recently_answered(db: Session, item: InboxItem, rule_id: int, minutes: int) -> bool:
    if minutes <= 0 or not item.author_external_id:
        return False
    since = utcnow() - timedelta(minutes=minutes)
    return bool(db.scalar(
        select(InboxReply.id).join(InboxItem, InboxReply.item_id == InboxItem.id)
        .where(InboxItem.account_id == item.account_id, InboxItem.author_external_id == item.author_external_id,
               InboxReply.rule_id == rule_id, InboxReply.created_at >= since, InboxReply.status != "discarded")
        .limit(1)))
