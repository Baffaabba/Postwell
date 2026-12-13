"""Pull stats, comments and messages from each channel on a timer."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AccountMetric, PostMetric, PostTarget, SocialAccount, Workspace, utcnow
from ..providers import ProviderError
from . import automation
from .channels import connection_for, mark_error, save_connection
from .inbox import ingest

logger = logging.getLogger("postwell.sync")


def sync_account(db: Session, account: SocialAccount) -> list[int]:
    provider, conn = connection_for(account)
    new_ids: list[int] = []
    try:
        provider.refresh(conn)
        recent = utcnow() - timedelta(days=30)
        targets = db.scalars(select(PostTarget).where(
            PostTarget.account_id == account.id, PostTarget.status == "published", PostTarget.external_id != "",
            PostTarget.published_at >= recent)).all()
        by_ext = {t.external_id: t for t in targets}
        if provider.can_metrics and by_ext:
            for ext, m in (provider.post_metrics(conn, list(by_ext)) or {}).items():
                t = by_ext.get(ext)
                if t and m:
                    t.metrics = m
                    db.add(PostMetric(target_id=t.id, **{k: int(m.get(k, 0) or 0) for k in (
                        "impressions", "reach", "views", "likes", "comments", "shares", "saves", "clicks")}))
        if provider.can_metrics:
            am = provider.account_metrics(conn) or {}
            if am.get("followers") is not None:
                db.add(AccountMetric(account_id=account.id, followers=int(am["followers"])))
        if provider.can_read_comments or provider.can_read_messages:
            fresh = [t.external_id for t in targets if t.published_at and t.published_at >= utcnow() - timedelta(days=14)]
            new_ids = ingest(db, account, provider.fetch_inbox(conn, fresh))
        account.last_error = ""
        account.last_synced_at = utcnow()
    except ProviderError as exc:
        mark_error(account, "Sign-in expired. Please reconnect this channel." if exc.reauth else str(exc))
    except Exception as exc:
        logger.exception("sync failed for account %s", account.id)
        mark_error(account, f"Unexpected error: {exc}")
    finally:
        save_connection(db, account, conn)
    db.commit()
    return new_ids


def sync_due(db: Session) -> int:
    s = get_settings()
    cutoff = utcnow() - timedelta(minutes=s.sync_interval_minutes)
    demo_cutoff = utcnow() - timedelta(minutes=1)
    accounts = db.scalars(select(SocialAccount).join(Workspace, Workspace.id == SocialAccount.workspace_id).where(
        SocialAccount.is_active.is_(True), Workspace.is_suspended.is_(False),
        or_(SocialAccount.last_synced_at.is_(None), SocialAccount.last_synced_at <= cutoff,
            (SocialAccount.provider == "demo") & (SocialAccount.last_synced_at <= demo_cutoff)))
        .limit(25)).all()
    total = 0
    for account in accounts:
        new_ids = sync_account(db, account)
        total += automation.process_new(db, new_ids)
    return total
