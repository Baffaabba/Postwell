"""Publish posts to every chosen channel, with retries and a first comment."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Post, PostTarget, Workspace, utcnow
from ..providers import ProviderError
from . import links
from .activity import log
from .channels import connection_for, media_files, save_connection

logger = logging.getLogger("postwell.publisher")

MAX_ATTEMPTS = 3


def validate_target(post: Post, target: PostTarget, media_count: int, kinds: set[str]) -> str:
    """Return an error message, or an empty string when the post fits the platform."""
    from ..providers import get_provider

    p = get_provider(target.account.provider)
    text = target.custom_content if target.custom_content is not None else post.content
    if not p.can_publish:
        return f"{p.name} does not support posting from apps"
    if p.max_chars and len(text) > p.max_chars:
        return f"Too long for {p.name}: {len(text)} of {p.max_chars} characters"
    if p.requires_media and not media_count:
        return f"{p.name} needs a photo or video"
    if media_count > p.max_media:
        return f"{p.name} takes at most {p.max_media} files"
    if "video" in kinds and not p.supports_video:
        return f"{p.name} does not take video here"
    if "image" in kinds and not p.supports_images:
        return f"{p.name} does not take photos here"
    if not text.strip() and not media_count:
        return "The post is empty"
    return ""


def publish_post(db: Session, post: Post) -> Post:
    ws = db.get(Workspace, post.workspace_id)
    post.status = "publishing"
    db.commit()
    media = media_files(db, post.media_ids, post.workspace_id)
    kinds = {m.kind for m in media}
    retry_later = False

    for target in post.targets:
        if target.status == "published":
            continue
        account = target.account
        if not account or not account.is_active:
            target.status, target.error = "failed", "This channel is turned off or removed"
            continue
        problem = validate_target(post, target, len(media), kinds)
        if problem:
            target.status, target.error = "failed", problem
            continue
        provider, conn = connection_for(account)
        text = target.custom_content if target.custom_content is not None else post.content
        if post.track_links:
            text = links.shorten_in_text(db, ws, text, post, provider.key)
        target.status = "publishing"
        target.attempts += 1
        try:
            provider.refresh(conn)
            result = provider.publish(conn, text, media)
            target.status = "published"
            target.external_id = result.external_id
            target.url = result.url
            target.error = ""
            target.published_at = utcnow()
            if post.first_comment.strip():
                try:
                    provider.comment(conn, result.external_id, post.first_comment)
                except ProviderError as exc:
                    target.error = f"Posted, but the first comment failed: {exc}"
        except ProviderError as exc:
            target.error = str(exc)
            if exc.reauth:
                account.last_error = "Sign-in expired. Please reconnect this channel."
            if exc.retry and target.attempts < MAX_ATTEMPTS:
                target.status = "pending"
                retry_later = True
            else:
                target.status = "failed"
        except Exception as exc:  # a bug or an odd file should not stop the other channels
            logger.exception("publish failed for target %s", target.id)
            target.status, target.error = "failed", f"Unexpected error: {exc}"
        finally:
            save_connection(db, account, conn)
        db.commit()

    statuses = [t.status for t in post.targets]
    if retry_later:
        post.status = "scheduled"
        post.scheduled_at = utcnow() + timedelta(minutes=2 * max(t.attempts for t in post.targets))
    elif statuses and all(s == "published" for s in statuses):
        post.status = "published"
    elif any(s == "published" for s in statuses):
        post.status = "partial"
    else:
        post.status = "failed"
    if post.status in ("published", "partial"):
        post.published_at = post.published_at or utcnow()
    log(db, post.workspace_id, None, f"post.{post.status}", f"Post {post.id}")
    db.commit()
    return post


def publish_due(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    ids = db.scalars(select(Post.id).join(Workspace, Workspace.id == Post.workspace_id)
                     .where(Post.status == "scheduled", Post.scheduled_at <= now, Workspace.is_suspended.is_(False))
                     .order_by(Post.scheduled_at).limit(20)).all()
    for pid in ids:
        post = db.get(Post, pid)
        # Another worker may have taken it.
        if post and post.status == "scheduled":
            try:
                publish_post(db, post)
            except Exception:
                logger.exception("publishing post %s crashed", pid)
                db.rollback()
    return len(ids)


def retry_failed(db: Session, post: Post) -> Post:
    for t in post.targets:
        if t.status == "failed":
            t.status, t.error, t.attempts = "pending", "", 0
    return publish_post(db, post)
