"""Mastodon and other servers that speak the Mastodon API.

Make an access token in Preferences > Development > New application with read and write.
"""
from __future__ import annotations

import html
import re
import time

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

TAG_RE = re.compile(r"<[^>]+>")


def strip_html(s: str) -> str:
    s = s.replace("<br>", "\n").replace("<br />", "\n").replace("</p><p>", "\n\n")
    return html.unescape(TAG_RE.sub("", s)).strip()


class MastodonProvider(Provider):
    key = "mastodon"
    name = "Mastodon"
    auth = "token"
    max_chars = 500
    max_media = 4
    can_read_comments = True
    can_read_messages = True
    can_reply = True
    can_metrics = True
    docs_url = "https://docs.joinmastodon.org/client/intro/"
    credential_fields = [
        {"name": "instance", "label": "Server address", "type": "text", "help": "For example https://mastodon.social"},
        {"name": "access_token", "label": "Access token", "type": "password"},
    ]

    def is_configured(self) -> bool:
        return True

    def _base(self, creds: dict) -> str:
        inst = creds["instance"].strip().rstrip("/")
        return inst if inst.startswith("http") else f"https://{inst}"

    def _h(self, creds: dict) -> dict:
        return {"Authorization": f"Bearer {creds['access_token']}"}

    def connect(self, fields: dict) -> list[AccountInfo]:
        creds = {"instance": (fields.get("instance") or "").strip(), "access_token": (fields.get("access_token") or "").strip()}
        if not creds["instance"] or not creds["access_token"]:
            raise ProviderError("Server address and token are both needed")
        creds["instance"] = self._base(creds)
        me = self.http("GET", f"{creds['instance']}/api/v1/accounts/verify_credentials", headers=self._h(creds))
        host = creds["instance"].split("//", 1)[-1]
        return [AccountInfo(external_id=str(me["id"]), name=me.get("display_name") or me.get("username", ""),
                            handle=f"@{me.get('username')}@{host}", avatar_url=me.get("avatar", ""), credentials=creds)]

    def _upload(self, creds: dict, m: MediaFile) -> str:
        r = self.http("POST", f"{self._base(creds)}/api/v2/media", headers=self._h(creds),
                      data={"description": m.alt_text}, files={"file": ("file", m.read_bytes(), m.content_type)},
                      timeout=600)
        mid = str(r["id"])
        for _ in range(60):
            if r.get("url"):
                break
            time.sleep(3)
            r = self.http("GET", f"{self._base(creds)}/api/v1/media/{mid}", headers=self._h(creds))
        return mid

    def _status(self, conn: Connection, text: str, media: list[MediaFile], reply_to: str = "",
                visibility: str = "public") -> dict:
        data: list[tuple[str, str]] = [("status", text), ("visibility", visibility)]
        for m in media[:4]:
            data.append(("media_ids[]", self._upload(conn.credentials, m)))
        if reply_to:
            data.append(("in_reply_to_id", reply_to))
        return self.http("POST", f"{self._base(conn.credentials)}/api/v1/statuses",
                         headers=self._h(conn.credentials), data=data)

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        s = self._status(conn, text, media)
        return PublishResult(external_id=str(s["id"]), url=s.get("url", ""))

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return str(self._status(conn, text, [], reply_to=post_external_id)["id"])

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for sid in external_ids:
            try:
                s = self.http("GET", f"{self._base(conn.credentials)}/api/v1/statuses/{sid}",
                              headers=self._h(conn.credentials))
            except ProviderError:
                continue
            out[sid] = metrics(likes=s.get("favourites_count"), shares=s.get("reblogs_count"),
                               comments=s.get("replies_count"))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        me = self.http("GET", f"{self._base(conn.credentials)}/api/v1/accounts/verify_credentials",
                       headers=self._h(conn.credentials))
        return {"followers": me.get("followers_count", 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        params: list[tuple[str, str]] = [("types[]", "mention"), ("limit", "40")]
        if conn.state.get("since_id"):
            params.append(("since_id", conn.state["since_id"]))
        try:
            notes = self.http("GET", f"{self._base(conn.credentials)}/api/v1/notifications",
                              headers=self._h(conn.credentials), params=params)
        except ProviderError:
            return []
        items = []
        for n in notes if isinstance(notes, list) else []:
            s = n.get("status") or {}
            acct = n.get("account", {})
            direct = s.get("visibility") == "direct"
            parent = s.get("in_reply_to_id") or ""
            items.append(IncomingItem(
                kind="message" if direct else ("comment" if parent else "mention"), external_id=str(s.get("id", n["id"])),
                text=strip_html(s.get("content", "")), author_name=acct.get("display_name") or acct.get("username", ""),
                author_handle="@" + acct.get("acct", ""), author_external_id=str(acct.get("id", "")),
                thread_key=(f"dm:{acct.get('id')}" if direct else f"post:{parent or s.get('id')}"),
                parent_external_id=str(parent), post_external_id=str(parent),
                received_at=parse_time(s.get("created_at") or n.get("created_at")),
                raw={"acct": acct.get("acct", ""), "visibility": s.get("visibility", "public")},
            ))
            conn.state["since_id"] = max(str(conn.state.get("since_id", "0")), str(n["id"]), key=lambda v: (len(v), v))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        acct = item.raw.get("acct") or item.author_handle.lstrip("@")
        body = text if acct and f"@{acct}" in text else f"@{acct} {text}".strip()
        vis = item.raw.get("visibility", "public")
        return str(self._status(conn, body, [], reply_to=item.external_id,
                                visibility="direct" if vis == "direct" else "unlisted")["id"])
