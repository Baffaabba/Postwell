"""Auto replies: match rules, fill templates, and use AI when a rule asks for it."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AutoReplyRule, Contact, InboxItem, InboxReply, SavedReply, Workspace, utcnow
from . import ai
from .inbox import recently_answered, send_private, send_reply, thread_history

logger = logging.getLogger("postwell.automation")

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Simple word lists so intent works without AI, in English, Pidgin and Hausa.
INTENT_WORDS = {
    "refund": ["refund", "money back", "return my money", "a dawo min da kudi"],
    "complaint": ["not happy", "disappointed", "scam", "fraud", "bad service", "never came", "has not arrived",
                  "hasn't arrived", "not arrived", "nothing has come", "wrong item", "angry", "ban ji dadi", "yaudara"],
    "price": ["price", "how much", "hm", "cost", "nawa", "farashi", "kudin", "amount", "rate"],
    "order": ["order", "buy", "i want", "i need", "purchase", "ina so", "ina son", "zan saya", "account number", "send account"],
    "delivery": ["deliver", "delivery", "shipping", "location", "where are you", "address", "send to", "isar da"],
    "availability": ["available", "in stock", "still have", "do you have", "akwai", "sizes", "colour", "color"],
    "praise": ["love", "nice", "beautiful", "well done", "amazing", "great", "fine", "mashallah", "masha allah",
               "kyau", "weldone"],
    "greeting": ["hello", "hi", "good morning", "good evening", "assalamu", "sannu", "salam"],
}
NEGATIVE = ("complaint", "refund")
POSITIVE = ("praise",)


def detect_intent(text: str) -> str:
    t = f" {text.lower()} "
    for intent, words in INTENT_WORDS.items():
        for w in words:
            if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", t):
                return intent
    return "question" if "?" in t else "other"


def sentiment_for(intent: str) -> str:
    return "negative" if intent in NEGATIVE else "positive" if intent in POSITIVE else "neutral"


def render(template: str, item: InboxItem, ws: Workspace) -> str:
    name = (item.author_name or item.author_handle or "").strip()
    first = name.split()[0] if name else ""
    values = {"name": name or "there", "first_name": first or "there", "handle": item.author_handle or name,
              "business": ws.name}
    out = re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values.get(m.group(1), m.group(0)), template)
    return re.sub(r"\s+([,.!?])", r"\1", out).strip()


def is_open(ws: Workspace, at: datetime | None = None) -> bool:
    hours = ws.business_hours or {}
    if not hours:
        return True
    try:
        tz = ZoneInfo(ws.timezone or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    now = (at or utcnow()).astimezone(tz)
    span = hours.get(DAYS[now.weekday()])
    if not span or len(span) != 2:
        return False
    hm = now.strftime("%H:%M")
    start, end = span
    return start <= hm < end if start <= end else (hm >= start or hm < end)


def rule_matches(db: Session, rule: AutoReplyRule, item: InboxItem, ws: Workspace) -> bool:
    if rule.account_ids and item.account_id not in rule.account_ids:
        return False
    if rule.kinds and item.kind not in rule.kinds:
        return False
    if rule.when == "open_hours" and not is_open(ws, item.received_at):
        return False
    if rule.when == "closed_hours" and is_open(ws, item.received_at):
        return False
    text = (item.text or "").lower()
    words = [k.lower().strip() for k in (rule.keywords or []) if k.strip()]
    if rule.match_type == "any":
        return True
    if rule.match_type == "keyword_any":
        return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words)
    if rule.match_type == "keyword_all":
        return bool(words) and all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words)
    if rule.match_type == "regex":
        try:
            return bool(re.search(rule.pattern, item.text or "", flags=re.I))
        except re.error:
            return False
    if rule.match_type == "first_message":
        earlier = db.scalar(select(InboxItem.id).where(
            InboxItem.account_id == item.account_id, InboxItem.author_external_id == item.author_external_id,
            InboxItem.id != item.id, InboxItem.is_outgoing.is_(False)).limit(1))
        return not earlier
    return False


def run_rule(db: Session, rule: AutoReplyRule, item: InboxItem, ws: Workspace) -> InboxReply | None:
    if rule.action == "ai":
        try:
            draft = ai.draft_reply(db, ws, item, thread_history(db, item))
        except ai.AIError as exc:
            logger.info("AI reply skipped for item %s: %s", item.id, exc)
            return None
        item.intent = draft["intent"] or item.intent
        item.sentiment = draft["sentiment"] or item.sentiment
        escalate = item.intent in draft["escalate_intents"]
        if rule.ai_mode == "auto" and draft["confident"] and not escalate:
            reply = send_reply(db, item, draft["reply"], source="ai", rule_id=rule.id)
        else:
            reply = InboxReply(item_id=item.id, text=draft["reply"], source="ai", status="pending_approval",
                               rule_id=rule.id)
            db.add(reply)
            db.flush()
        return reply
    if rule.action == "saved_reply":
        saved = db.get(SavedReply, rule.saved_reply_id) if rule.saved_reply_id else None
        if not saved:
            return None
        saved.use_count += 1
        body = saved.body
    else:
        body = rule.text
    if not body.strip():
        return None
    text = render(body, item, ws)
    if ws.require_approval:
        reply = InboxReply(item_id=item.id, text=text, source="rule", status="pending_approval", rule_id=rule.id)
        db.add(reply)
        db.flush()
        return reply
    return send_reply(db, item, text, source="rule", rule_id=rule.id)


def process_item(db: Session, item: InboxItem) -> InboxReply | None:
    if item.automation_done or item.is_outgoing:
        return None
    item.automation_done = True
    if not item.intent:
        item.intent = detect_intent(item.text)
        item.sentiment = sentiment_for(item.intent)
    if item.contact_id:
        contact = db.get(Contact, item.contact_id)
        if contact and contact.stage == "blocked":
            item.status = "spam"
            return None
    ws = db.get(Workspace, item.workspace_id)
    rules = db.scalars(select(AutoReplyRule).where(AutoReplyRule.workspace_id == ws.id, AutoReplyRule.enabled.is_(True))
                       .order_by(AutoReplyRule.priority, AutoReplyRule.id)).all()
    for rule in rules:
        if not rule_matches(db, rule, item, ws):
            continue
        if recently_answered(db, item, rule.id, rule.cooldown_minutes):
            return None
        reply = run_rule(db, rule, item, ws)
        if reply is None:
            continue
        rule.hits += 1
        if reply.status == "sent" and rule.also_dm and item.kind == "comment" and rule.dm_text.strip():
            err = send_private(db, item, render(rule.dm_text, item, ws))
            if err:
                reply.error = f"Reply sent, private message failed: {err}"
        return reply
    return None


def process_new(db: Session, item_ids: list[int]) -> int:
    done = 0
    for iid in item_ids:
        item = db.get(InboxItem, iid)
        if not item:
            continue
        try:
            if process_item(db, item):
                done += 1
            db.commit()
        except Exception:
            logger.exception("automation failed for item %s", iid)
            db.rollback()
    return done
