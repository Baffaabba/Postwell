"""Short tracked links: /l/abc123 sends people on with UTM tags and counts the click."""
from __future__ import annotations

import re
import secrets
import string
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import LinkClick, Post, TrackedLink, Workspace

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
ALPHABET = string.ascii_letters + string.digits

REFERRER_SOURCES = {
    "facebook": "facebook", "fb.": "facebook", "instagram": "instagram", "t.co": "x", "twitter": "x", "x.com": "x",
    "linkedin": "linkedin", "lnkd": "linkedin", "tiktok": "tiktok", "youtube": "youtube", "youtu.be": "youtube",
    "t.me": "telegram", "telegram": "telegram", "whatsapp": "whatsapp", "wa.me": "whatsapp", "threads": "threads",
    "bsky": "bluesky", "google": "google",
}


def short_url(link: TrackedLink) -> str:
    return f"{get_settings().base_url}/l/{link.slug}"


def _new_slug(db: Session) -> str:
    while True:
        slug = "".join(secrets.choice(ALPHABET) for _ in range(7))
        if not db.scalar(select(TrackedLink.id).where(TrackedLink.slug == slug)):
            return slug


def create_link(db: Session, workspace_id: int, destination: str, *, title: str = "", post_id: int | None = None,
                product_id: int | None = None, utm_source: str = "", utm_medium: str = "social",
                utm_campaign: str = "", slug: str | None = None) -> TrackedLink:
    if not destination.startswith(("http://", "https://")):
        destination = "https://" + destination
    if slug:
        slug = re.sub(r"[^A-Za-z0-9_-]", "", slug)[:40]
        if not slug or db.scalar(select(TrackedLink.id).where(TrackedLink.slug == slug)):
            raise ValueError("That short name is taken or not valid")
    link = TrackedLink(workspace_id=workspace_id, slug=slug or _new_slug(db), destination=destination, title=title,
                       post_id=post_id, product_id=product_id, utm_source=utm_source, utm_medium=utm_medium,
                       utm_campaign=utm_campaign)
    db.add(link)
    db.flush()
    return link


def destination_with_utm(link: TrackedLink) -> str:
    parts = urlparse(link.destination)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    for key, value in (("utm_source", link.utm_source), ("utm_medium", link.utm_medium),
                       ("utm_campaign", link.utm_campaign)):
        if value and key not in query:
            query[key] = value
    return urlunparse(parts._replace(query=urlencode(query)))


def shorten_in_text(db: Session, ws: Workspace, text: str, post: Post, provider_key: str) -> str:
    """Swap every link in a post for a tracked short link for this platform."""
    base = get_settings().base_url
    cache: dict[str, str] = {}

    def swap(m: re.Match) -> str:
        url = m.group(0).rstrip(".,!?;:")
        tail = m.group(0)[len(url):]
        if url.startswith(f"{base}/l/"):
            return m.group(0)
        if url not in cache:
            existing = db.scalar(select(TrackedLink).where(
                TrackedLink.workspace_id == ws.id, TrackedLink.post_id == post.id,
                TrackedLink.destination == url, TrackedLink.utm_source == provider_key))
            link = existing or create_link(db, ws.id, url, title=f"Post {post.id}", post_id=post.id,
                                           utm_source=provider_key,
                                           utm_campaign=post.campaign or f"post-{post.id}")
            cache[url] = short_url(link)
        return cache[url] + tail

    return URL_RE.sub(swap, text)


def guess_source(referrer: str, query_source: str = "") -> str:
    if query_source:
        return query_source[:40]
    host = urlparse(referrer).netloc.lower() if referrer else ""
    for needle, name in REFERRER_SOURCES.items():
        if needle in host:
            return name
    return "direct" if not host else host[:40]


def guess_device(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if any(w in ua for w in ("bot", "crawler", "spider", "facebookexternalhit", "preview")):
        return "bot"
    if any(w in ua for w in ("mobile", "android", "iphone", "ipad")):
        return "mobile"
    return "desktop"


def record_click(db: Session, link: TrackedLink, referrer: str, user_agent: str) -> None:
    device = guess_device(user_agent)
    if device == "bot":
        return  # link previews from apps are not people
    db.add(LinkClick(link_id=link.id, referrer=(referrer or "")[:255],
                     source=guess_source(referrer, link.utm_source if not referrer else ""), device=device))
    link.clicks += 1
