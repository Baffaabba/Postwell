"""Turn database rows into provider objects and save what providers hand back."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import InboxItem, Media, SocialAccount, utcnow
from ..providers import Connection, IncomingItem, MediaFile, Provider, get_provider
from ..security import decrypt_json, encrypt_json
from . import storage


def connection_for(account: SocialAccount) -> tuple[Provider, Connection]:
    provider = get_provider(account.provider)
    conn = Connection(external_id=account.external_id, handle=account.handle,
                      credentials=decrypt_json(account.credentials_enc), state=dict(account.sync_state or {}))
    return provider, conn


def save_connection(db: Session, account: SocialAccount, conn: Connection) -> None:
    if conn.credentials_changed:
        account.credentials_enc = encrypt_json(conn.credentials)
        exp = conn.credentials.get("expires_at")
        if exp:
            from datetime import datetime, timezone
            account.token_expires_at = datetime.fromtimestamp(float(exp), timezone.utc)
        conn.credentials_changed = False
    account.sync_state = dict(conn.state)


def media_files(db: Session, media_ids: list[int], workspace_id: int) -> list[MediaFile]:
    out = []
    for mid in media_ids or []:
        m = db.get(Media, mid)
        if m and m.workspace_id == workspace_id:
            out.append(MediaFile(url=m.url, content_type=m.content_type, path=storage.local_path(m.storage_key),
                                 alt_text=m.alt_text, size=m.size))
    return out


def as_incoming(item: InboxItem) -> IncomingItem:
    return IncomingItem(kind=item.kind, external_id=item.external_id, text=item.text, author_name=item.author_name,
                        author_handle=item.author_handle, author_external_id=item.author_external_id,
                        thread_key=item.thread_key, parent_external_id=item.parent_external_id,
                        post_external_id=(item.raw or {}).get("_post_external_id", ""),
                        received_at=item.received_at, raw=item.raw or {})


def mark_error(account: SocialAccount, message: str) -> None:
    account.last_error = message[:1000]
    account.last_synced_at = utcnow()
