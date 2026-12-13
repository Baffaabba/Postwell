"""Shared types for social platform connectors.

Each platform lives in its own module and subclasses Provider. A provider never
touches the database. It gets a Connection (tokens plus a small state dict) and
returns plain data. The services layer stores the results.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from ..config import Settings, get_settings


class ProviderError(Exception):
    """Something went wrong talking to a platform. The message is shown to users."""

    def __init__(self, message: str, *, retry: bool = False, reauth: bool = False):
        super().__init__(message)
        self.retry = retry
        self.reauth = reauth


@dataclass
class AccountInfo:
    external_id: str
    name: str
    handle: str = ""
    avatar_url: str = ""
    credentials: dict = field(default_factory=dict)
    token_expires_at: datetime | None = None


@dataclass
class Connection:
    """What a provider gets when it acts for a connected account."""

    external_id: str
    handle: str
    credentials: dict
    state: dict = field(default_factory=dict)
    # Set to True by a provider when it refreshed tokens, so the caller saves them.
    credentials_changed: bool = False


@dataclass
class MediaFile:
    url: str
    content_type: str
    path: str | None = None
    alt_text: str = ""
    size: int = 0

    @property
    def kind(self) -> str:
        if self.content_type.startswith("video/"):
            return "video"
        if self.content_type.startswith("image/"):
            return "image"
        return "file"

    def read_bytes(self) -> bytes:
        if self.path:
            with open(self.path, "rb") as fh:
                return fh.read()
        r = httpx.get(self.url, timeout=120, follow_redirects=True)
        r.raise_for_status()
        return r.content


@dataclass
class PublishResult:
    external_id: str
    url: str = ""


@dataclass
class IncomingItem:
    kind: str  # comment, message, mention
    external_id: str
    text: str
    author_name: str = ""
    author_handle: str = ""
    author_external_id: str = ""
    thread_key: str = ""
    parent_external_id: str = ""
    post_external_id: str = ""
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_outgoing: bool = False
    raw: dict = field(default_factory=dict)


METRIC_KEYS = ("impressions", "reach", "views", "likes", "comments", "shares", "saves", "clicks")


def metrics(**kw: Any) -> dict:
    out = {k: 0 for k in METRIC_KEYS}
    for k, v in kw.items():
        if k in out and v is not None:
            try:
                out[k] = int(v)
            except (TypeError, ValueError):
                pass
    return out


class Provider:
    key = "base"
    name = "Base"
    # "token": the user pastes keys in a form. "oauth": the user signs in with the platform.
    auth = "token"
    credential_fields: list[dict] = []
    max_chars: int | None = None
    max_media = 4
    supports_images = True
    supports_video = True
    requires_media = False
    can_publish = True
    can_read_comments = False
    can_read_messages = False
    can_reply = False
    can_metrics = False
    docs_url = ""
    notes = ""
    # Settings fields that must be filled for OAuth to work.
    required_settings: tuple[str, ...] = ()

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    # --------------------------------------------------------- meta
    def is_configured(self) -> bool:
        return all(getattr(self.settings, f, "") for f in self.required_settings)

    def describe(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "auth": self.auth,
            "configured": self.is_configured(),
            "required_settings": [f.upper() for f in self.required_settings],
            "credential_fields": self.credential_fields,
            "max_chars": self.max_chars,
            "max_media": self.max_media,
            "supports_images": self.supports_images,
            "supports_video": self.supports_video,
            "requires_media": self.requires_media,
            "can_publish": self.can_publish,
            "can_read_comments": self.can_read_comments,
            "can_read_messages": self.can_read_messages,
            "can_reply": self.can_reply,
            "can_metrics": self.can_metrics,
            "docs_url": self.docs_url,
            "notes": self.notes,
        }

    @property
    def redirect_uri(self) -> str:
        return f"{self.settings.base_url}/api/oauth/{self.key}/callback"

    # --------------------------------------------------------- connect
    def connect(self, fields: dict) -> list[AccountInfo]:
        raise ProviderError(f"{self.name} connects by signing in, not with a form")

    def authorize_url(self, state: str, code_challenge: str) -> str:
        raise ProviderError(f"{self.name} does not use sign-in links")

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        raise ProviderError(f"{self.name} does not use sign-in links")

    def refresh(self, conn: Connection) -> None:
        """Refresh tokens if needed. Set conn.credentials_changed when done."""

    # --------------------------------------------------------- actions
    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        raise ProviderError(f"Posting is not supported on {self.name}")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        raise ProviderError(f"Comments are not supported on {self.name}")

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        return {}

    def account_metrics(self, conn: Connection) -> dict:
        return {}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        return []

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        raise ProviderError(f"Replies are not supported on {self.name}")

    def send_private(self, conn: Connection, item: IncomingItem, text: str) -> str:
        raise ProviderError(f"Private replies to comments are not supported on {self.name}")

    # --------------------------------------------------------- http helper
    def http(self, method: str, url: str, *, expect_json: bool = True, **kw: Any) -> Any:
        kw.setdefault("timeout", 60)
        try:
            r = httpx.request(method, url, **kw)
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} could not be reached: {exc}", retry=True) from exc
        if r.status_code >= 400:
            raise ProviderError(
                f"{self.name} said: {_error_text(r)}",
                retry=r.status_code >= 500 or r.status_code == 429,
                reauth=r.status_code == 401,
            )
        if not expect_json:
            return r
        if not r.content:
            return {}
        try:
            return r.json()
        except ValueError:
            return {"_text": r.text}


def _error_text(r: httpx.Response) -> str:
    try:
        data = r.json()
    except ValueError:
        return f"HTTP {r.status_code} {r.text[:300]}"
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("error_user_msg") or err)[:300]
        for key in ("error_description", "message", "detail", "description", "title", "error"):
            if data.get(key):
                return str(data[key])[:300]
        if data.get("errors"):
            return str(data["errors"])[:300]
    return f"HTTP {r.status_code} {str(data)[:300]}"


def parse_time(value: Any) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc)
    s = str(value).replace("Z", "+00:00")
    if len(s) > 5 and (s[-5] in "+-") and s[-3] != ":":
        s = s[:-2] + ":" + s[-2:]
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
