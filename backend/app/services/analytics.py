"""Numbers for the stats pages: totals, trends, best times, top posts, sales by channel."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    AccountMetric,
    InboxItem,
    InboxReply,
    LinkClick,
    Order,
    Post,
    PostTarget,
    SocialAccount,
    TrackedLink,
    Workspace,
    utcnow,
)

ENGAGE = ("likes", "comments", "shares", "saves")
PAID = ("paid", "shipped", "delivered")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Good starting times when there is not enough data yet (local time). Many small
# businesses see activity at lunch and in the evening after work.
DEFAULT_SLOTS = [(1, 12), (2, 19), (3, 13), (4, 20), (5, 12), (6, 11)]


def _tz(ws: Workspace) -> ZoneInfo:
    try:
        return ZoneInfo(ws.timezone or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def engagement(m: dict) -> int:
    return sum(int(m.get(k, 0) or 0) for k in ENGAGE)


def exposure(m: dict) -> int:
    return max(int(m.get("impressions", 0) or 0), int(m.get("views", 0) or 0), int(m.get("reach", 0) or 0))


def _targets(db: Session, ws_id: int, since: datetime) -> list[PostTarget]:
    return list(db.scalars(select(PostTarget).join(Post, PostTarget.post_id == Post.id).where(
        Post.workspace_id == ws_id, PostTarget.status == "published", PostTarget.published_at >= since)))


def overview(db: Session, ws: Workspace, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    targets = _targets(db, ws.id, since)
    totals = defaultdict(int)
    for t in targets:
        for k, v in (t.metrics or {}).items():
            if isinstance(v, (int, float)):
                totals[k] += int(v)
    eng = sum(totals[k] for k in ENGAGE)
    exp = max(totals["impressions"], totals["views"], totals["reach"])

    accounts = db.scalars(select(SocialAccount).where(SocialAccount.workspace_id == ws.id)).all()
    followers = growth = 0
    for a in accounts:
        latest = db.scalar(select(AccountMetric).where(AccountMetric.account_id == a.id)
                           .order_by(AccountMetric.captured_at.desc()).limit(1))
        first = db.scalar(select(AccountMetric).where(AccountMetric.account_id == a.id,
                                                      AccountMetric.captured_at >= since)
                          .order_by(AccountMetric.captured_at).limit(1))
        if latest:
            followers += latest.followers
            if first:
                growth += latest.followers - first.followers

    received = db.scalar(select(func.count(InboxItem.id)).where(
        InboxItem.workspace_id == ws.id, InboxItem.is_outgoing.is_(False), InboxItem.received_at >= since)) or 0
    open_items = db.scalar(select(func.count(InboxItem.id)).where(
        InboxItem.workspace_id == ws.id, InboxItem.status == "open", InboxItem.is_outgoing.is_(False))) or 0
    pending = db.scalar(select(func.count(InboxReply.id)).join(InboxItem, InboxReply.item_id == InboxItem.id).where(
        InboxItem.workspace_id == ws.id, InboxReply.status == "pending_approval")) or 0
    replies = db.execute(select(InboxReply.sent_at, InboxItem.received_at, InboxReply.source)
                         .join(InboxItem, InboxReply.item_id == InboxItem.id)
                         .where(InboxItem.workspace_id == ws.id, InboxReply.status == "sent",
                                InboxReply.sent_at >= since)).all()
    waits = [(s - r).total_seconds() / 60 for s, r, _ in replies if s and r and s >= r]
    auto = sum(1 for *_, src in replies if src in ("rule", "ai"))

    orders = db.scalars(select(Order).where(Order.workspace_id == ws.id, Order.created_at >= since)).all()
    paid = [o for o in orders if o.status in PAID]
    clicks = db.scalar(select(func.count(LinkClick.id)).join(TrackedLink, LinkClick.link_id == TrackedLink.id).where(
        TrackedLink.workspace_id == ws.id, LinkClick.clicked_at >= since)) or 0

    return {
        "days": days,
        "posts_published": len({t.post_id for t in targets}),
        "deliveries": len(targets),
        "metrics": dict(totals),
        "engagement": eng,
        "reach": exp,
        "engagement_rate": round(100 * eng / exp, 2) if exp else 0,
        "followers": followers,
        "follower_growth": growth,
        "inbox": {"received": received, "open": open_items, "pending_approval": pending, "replied": len(replies),
                  "auto_replied": auto, "avg_reply_minutes": round(sum(waits) / len(waits), 1) if waits else None},
        "sales": {"orders": len(orders), "paid_orders": len(paid),
                  "revenue": round(sum(o.total for o in paid), 2), "currency": ws.currency,
                  "conversion_from_clicks": round(100 * len(paid) / clicks, 2) if clicks else None},
        "link_clicks": clicks,
    }


def timeseries(db: Session, ws: Workspace, days: int = 30) -> list[dict]:
    tz = _tz(ws)
    since = utcnow() - timedelta(days=days)
    rows: dict[str, dict] = {}
    for i in range(days + 1):
        d = (since + timedelta(days=i)).astimezone(tz).date().isoformat()
        rows[d] = {"date": d, "posts": 0, "engagement": 0, "reach": 0, "messages": 0, "revenue": 0.0, "clicks": 0}

    def bucket(dt: datetime | None) -> dict | None:
        return rows.get(dt.astimezone(tz).date().isoformat()) if dt else None

    for t in _targets(db, ws.id, since):
        if (b := bucket(t.published_at)):
            b["posts"] += 1
            b["engagement"] += engagement(t.metrics or {})
            b["reach"] += exposure(t.metrics or {})
    for (dt,) in db.execute(select(InboxItem.received_at).where(
            InboxItem.workspace_id == ws.id, InboxItem.is_outgoing.is_(False), InboxItem.received_at >= since)):
        if (b := bucket(dt)):
            b["messages"] += 1
    for o in db.scalars(select(Order).where(Order.workspace_id == ws.id, Order.status.in_(PAID),
                                            Order.created_at >= since)):
        if (b := bucket(o.paid_at or o.created_at)):
            b["revenue"] = round(b["revenue"] + o.total, 2)
    for (dt,) in db.execute(select(LinkClick.clicked_at).join(TrackedLink, LinkClick.link_id == TrackedLink.id)
                            .where(TrackedLink.workspace_id == ws.id, LinkClick.clicked_at >= since)):
        if (b := bucket(dt)):
            b["clicks"] += 1
    return list(rows.values())


def best_times(db: Session, ws: Workspace, days: int = 90) -> dict:
    tz = _tz(ws)
    grid = [[{"posts": 0, "score": 0.0} for _ in range(24)] for _ in range(7)]
    for t in _targets(db, ws.id, utcnow() - timedelta(days=days)):
        local = t.published_at.astimezone(tz)
        m = t.metrics or {}
        exp = exposure(m)
        rate = engagement(m) / exp if exp else engagement(m) / 100
        cell = grid[local.weekday()][local.hour]
        cell["posts"] += 1
        cell["score"] += rate
    slots = []
    for d in range(7):
        for h in range(24):
            c = grid[d][h]
            if c["posts"]:
                c["score"] = round(c["score"] / c["posts"], 4)
                slots.append((c["score"], d, h, c["posts"]))
    slots.sort(reverse=True)
    enough = sum(s[3] for s in slots) >= 10
    if enough:
        top = [{"day": DAYS[d], "hour": h, "score": s, "posts": n} for s, d, h, n in slots[:5]]
    else:
        top = [{"day": DAYS[d], "hour": h, "score": None, "posts": 0} for d, h in DEFAULT_SLOTS]
    return {"grid": grid, "top": top, "based_on_your_data": enough, "timezone": ws.timezone}


def top_posts(db: Session, ws: Workspace, days: int = 30, limit: int = 10) -> list[dict]:
    targets = _targets(db, ws.id, utcnow() - timedelta(days=days))
    revenue = defaultdict(float)
    for o in db.scalars(select(Order).where(Order.workspace_id == ws.id, Order.status.in_(PAID),
                                            Order.source_post_id.is_not(None))):
        revenue[o.source_post_id] += o.total
    out = []
    for t in targets:
        m = t.metrics or {}
        out.append({"target_id": t.id, "post_id": t.post_id, "provider": t.account.provider,
                    "account": t.account.name, "url": t.url, "published_at": t.published_at,
                    "text": ((t.custom_content if t.custom_content is not None else t.post.content) or "")[:200],
                    "engagement": engagement(m), "reach": exposure(m), "metrics": m,
                    "revenue": round(revenue.get(t.post_id, 0.0), 2)})
    out.sort(key=lambda r: (r["engagement"], r["reach"]), reverse=True)
    return out[:limit]


def by_channel(db: Session, ws: Workspace, days: int = 30) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    stats: dict[int, dict] = {}
    for a in db.scalars(select(SocialAccount).where(SocialAccount.workspace_id == ws.id)):
        latest = db.scalar(select(AccountMetric.followers).where(AccountMetric.account_id == a.id)
                           .order_by(AccountMetric.captured_at.desc()).limit(1))
        stats[a.id] = {"account_id": a.id, "provider": a.provider, "name": a.name, "followers": latest,
                       "posts": 0, "engagement": 0, "reach": 0, "messages": 0, "orders": 0, "revenue": 0.0}
    for t in _targets(db, ws.id, since):
        s = stats.get(t.account_id)
        if s:
            s["posts"] += 1
            s["engagement"] += engagement(t.metrics or {})
            s["reach"] += exposure(t.metrics or {})
    for aid, n in db.execute(select(InboxItem.account_id, func.count(InboxItem.id)).where(
            InboxItem.workspace_id == ws.id, InboxItem.is_outgoing.is_(False), InboxItem.received_at >= since)
            .group_by(InboxItem.account_id)):
        if aid in stats:
            stats[aid]["messages"] = n
    for o in db.scalars(select(Order).where(Order.workspace_id == ws.id, Order.status.in_(PAID),
                                            Order.created_at >= since)):
        if o.source_account_id in stats:
            stats[o.source_account_id]["orders"] += 1
            stats[o.source_account_id]["revenue"] = round(stats[o.source_account_id]["revenue"] + o.total, 2)
    return sorted(stats.values(), key=lambda s: (s["revenue"], s["engagement"]), reverse=True)


def sales_by_source(db: Session, ws: Workspace, days: int = 30) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    agg: dict[str, dict] = defaultdict(lambda: {"orders": 0, "revenue": 0.0})
    for o in db.scalars(select(Order).where(Order.workspace_id == ws.id, Order.status.in_(PAID),
                                            Order.created_at >= since)):
        key = o.source_provider or "other"
        agg[key]["orders"] += 1
        agg[key]["revenue"] = round(agg[key]["revenue"] + o.total, 2)
    return sorted(({"source": k, **v} for k, v in agg.items()), key=lambda r: r["revenue"], reverse=True)
