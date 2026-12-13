"""Bluesky, using an app password (Settings > Privacy and security > App passwords)."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

URL_RE = re.compile(rb"https?://[^\s)\]]+")
TAG_RE = re.compile(rb"(?:^|\s)(#[^\d\s]\S*)")
MENTION_RE = re.compile(rb"(?:^|\s)(@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})")


def build_facets(text: str) -> list[dict]:
    """Bluesky needs byte positions for links and tags."""
    data = text.encode("utf-8")
    facets = []
    for m in URL_RE.finditer(data):
        url = m.group(0).rstrip(b".,!?").decode()
        facets.append({"index": {"byteStart": m.start(), "byteEnd": m.start() + len(url.encode())},
                       "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    for m in TAG_RE.finditer(data):
        tag = m.group(1).rstrip(b".,!?")
        facets.append({"index": {"byteStart": m.start(1), "byteEnd": m.start(1) + len(tag)},
                       "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": tag[1:].decode()}]})
    return facets


class BlueskyProvider(Provider):
    key = "bluesky"
    name = "Bluesky"
    auth = "token"
    max_chars = 300
    max_media = 4
    supports_video = False
    can_read_comments = True
    can_reply = True
    can_metrics = True
    docs_url = "https://docs.bsky.app/"
    notes = "Images up to about 1 MB each. Video is not supported here yet."
    credential_fields = [
        {"name": "handle", "label": "Handle", "type": "text", "help": "For example myshop.bsky.social"},
        {"name": "app_password", "label": "App password", "type": "password",
         "help": "Make one in Bluesky settings. Never use your main password."},
        {"name": "service", "label": "Server (optional)", "type": "text", "help": "Leave empty for bsky.social"},
    ]

    def is_configured(self) -> bool:
        return True

    def _svc(self, creds: dict) -> str:
        return (creds.get("service") or "https://bsky.social").rstrip("/")

    def _login(self, creds: dict) -> dict:
        return self.http("POST", f"{self._svc(creds)}/xrpc/com.atproto.server.createSession",
                         json={"identifier": creds["handle"], "password": creds["app_password"]})

    def connect(self, fields: dict) -> list[AccountInfo]:
        creds = {k: (fields.get(k) or "").strip() for k in ("handle", "app_password", "service")}
        if not creds["handle"] or not creds["app_password"]:
            raise ProviderError("Handle and app password are both needed")
        s = self._login(creds)
        creds.update(access=s["accessJwt"], refresh=s["refreshJwt"], did=s["did"])
        prof = self.http("GET", f"{self._svc(creds)}/xrpc/app.bsky.actor.getProfile",
                         headers={"Authorization": f"Bearer {s['accessJwt']}"}, params={"actor": s["did"]})
        return [AccountInfo(external_id=s["did"], name=prof.get("displayName") or s["handle"],
                            handle="@" + s["handle"], avatar_url=prof.get("avatar", ""), credentials=creds)]

    def refresh(self, conn: Connection) -> None:
        # Sessions are short. Make a fresh one each sync; it is cheap and avoids expiry errors.
        s = self._login(conn.credentials)
        conn.credentials.update(access=s["accessJwt"], refresh=s["refreshJwt"])
        conn.credentials_changed = True

    def _h(self, conn: Connection) -> dict:
        return {"Authorization": f"Bearer {conn.credentials['access']}"}

    def _xrpc(self, conn: Connection, method: str, name: str, **kw):
        return self.http(method, f"{self._svc(conn.credentials)}/xrpc/{name}", headers=self._h(conn), **kw)

    def _create_post(self, conn: Connection, text: str, media: list[MediaFile], reply: dict | None = None) -> dict:
        record: dict = {"$type": "app.bsky.feed.post", "text": text,
                        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
        facets = build_facets(text)
        if facets:
            record["facets"] = facets
        images = [m for m in media if m.kind == "image"][:4]
        if images:
            embeds = []
            for m in images:
                blob = self.http("POST", f"{self._svc(conn.credentials)}/xrpc/com.atproto.repo.uploadBlob",
                                 headers={**self._h(conn), "Content-Type": m.content_type},
                                 content=m.read_bytes())["blob"]
                embeds.append({"alt": m.alt_text, "image": blob})
            record["embed"] = {"$type": "app.bsky.embed.images", "images": embeds}
        if reply:
            record["reply"] = reply
        return self._xrpc(conn, "POST", "com.atproto.repo.createRecord", json={
            "repo": conn.credentials["did"], "collection": "app.bsky.feed.post", "record": record})

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        r = self._create_post(conn, text, media)
        rkey = r["uri"].rsplit("/", 1)[-1]
        return PublishResult(external_id=r["uri"],
                             url=f"https://bsky.app/profile/{conn.handle.lstrip('@')}/post/{rkey}")

    def _ref(self, conn: Connection, uri: str) -> dict:
        d = self._xrpc(conn, "GET", "app.bsky.feed.getPosts", params={"uris": uri})
        posts = d.get("posts") or []
        if not posts:
            raise ProviderError("Bluesky post not found")
        return {"uri": posts[0]["uri"], "cid": posts[0]["cid"], "record": posts[0].get("record", {})}

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        ref = self._ref(conn, post_external_id)
        parent = {"uri": ref["uri"], "cid": ref["cid"]}
        return self._create_post(conn, text, [], reply={"root": parent, "parent": parent})["uri"]

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for i in range(0, len(external_ids), 25):
            try:
                d = self._xrpc(conn, "GET", "app.bsky.feed.getPosts", params=[("uris", u) for u in external_ids[i:i + 25]])
            except ProviderError:
                continue
            for p in d.get("posts", []):
                out[p["uri"]] = metrics(likes=p.get("likeCount"), comments=p.get("replyCount"),
                                        shares=(p.get("repostCount", 0) or 0) + (p.get("quoteCount", 0) or 0))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self._xrpc(conn, "GET", "app.bsky.actor.getProfile", params={"actor": conn.credentials["did"]})
        return {"followers": d.get("followersCount", 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        try:
            d = self._xrpc(conn, "GET", "app.bsky.notification.listNotifications", params={"limit": 50})
        except ProviderError:
            return []
        last = conn.state.get("last_indexed", "")
        newest = last
        items = []
        for n in d.get("notifications", []):
            if n.get("reason") not in ("reply", "mention", "quote"):
                continue
            idx = n.get("indexedAt", "")
            if last and idx <= last:
                continue
            newest = max(newest, idx)
            rec = n.get("record", {})
            reply = rec.get("reply") or {}
            root = reply.get("root", {}).get("uri", "")
            author = n.get("author", {})
            items.append(IncomingItem(
                kind="comment" if n["reason"] == "reply" else "mention", external_id=n["uri"],
                text=rec.get("text", ""), author_name=author.get("displayName") or author.get("handle", ""),
                author_handle="@" + author.get("handle", ""), author_external_id=author.get("did", ""),
                thread_key=f"post:{root or n['uri']}", parent_external_id=reply.get("parent", {}).get("uri", ""),
                post_external_id=root, received_at=parse_time(idx),
                raw={"uri": n["uri"], "cid": n["cid"], "root": reply.get("root") or {"uri": n["uri"], "cid": n["cid"]}},
            ))
        if newest:
            conn.state["last_indexed"] = newest
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        parent = {"uri": item.raw.get("uri") or item.external_id, "cid": item.raw.get("cid", "")}
        if not parent["cid"]:
            ref = self._ref(conn, parent["uri"])
            parent["cid"] = ref["cid"]
        root = item.raw.get("root") or parent
        return self._create_post(conn, text, [], reply={"root": root, "parent": parent})["uri"]
