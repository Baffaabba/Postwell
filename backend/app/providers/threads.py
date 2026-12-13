"""Threads (Meta). Uses its own app id and secret from the Threads use case in your Meta app."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

API = "https://graph.threads.net/v1.0"
SCOPES = "threads_basic,threads_content_publish,threads_manage_replies,threads_read_replies,threads_manage_insights"


class ThreadsProvider(Provider):
    key = "threads"
    name = "Threads"
    auth = "oauth"
    required_settings = ("threads_app_id", "threads_app_secret")
    max_chars = 500
    max_media = 10
    can_read_comments = True
    can_reply = True
    can_metrics = True
    docs_url = "https://developers.facebook.com/docs/threads"
    notes = "Media must be at a public https link."

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"client_id": self.settings.threads_app_id, "redirect_uri": self.redirect_uri,
             "scope": SCOPES, "response_type": "code", "state": state}
        return f"https://threads.net/oauth/authorize?{urlencode(q)}"

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        short = self.http("POST", "https://graph.threads.net/oauth/access_token", data={
            "client_id": self.settings.threads_app_id, "client_secret": self.settings.threads_app_secret,
            "grant_type": "authorization_code", "redirect_uri": self.redirect_uri, "code": code,
        })
        long = self.http("GET", "https://graph.threads.net/access_token", params={
            "grant_type": "th_exchange_token", "client_secret": self.settings.threads_app_secret,
            "access_token": short["access_token"],
        })
        token = long.get("access_token", short["access_token"])
        me = self.http("GET", f"{API}/me", params={"access_token": token,
                                                    "fields": "id,username,name,threads_profile_picture_url"})
        expires = datetime.now(timezone.utc) + timedelta(seconds=int(long.get("expires_in", 5_184_000)))
        return [AccountInfo(external_id=str(me["id"]), name=me.get("name") or me.get("username", ""),
                            handle="@" + me.get("username", ""), avatar_url=me.get("threads_profile_picture_url", ""),
                            credentials={"access_token": token, "expires_at": expires.timestamp()},
                            token_expires_at=expires)]

    def refresh(self, conn: Connection) -> None:
        exp = float(conn.credentials.get("expires_at", 0))
        if exp and exp - time.time() > 7 * 86400:
            return
        r = self.http("GET", "https://graph.threads.net/refresh_access_token",
                      params={"grant_type": "th_refresh_token", "access_token": conn.credentials["access_token"]})
        conn.credentials["access_token"] = r["access_token"]
        conn.credentials["expires_at"] = time.time() + int(r.get("expires_in", 5_184_000))
        conn.credentials_changed = True

    def _p(self, conn: Connection) -> dict:
        return {"access_token": conn.credentials["access_token"]}

    def _wait(self, conn: Connection, cid: str) -> None:
        for _ in range(60):
            st = self.http("GET", f"{API}/{cid}", params={**self._p(conn), "fields": "status,error_message"})
            if st.get("status") == "FINISHED":
                return
            if st.get("status") in ("ERROR", "EXPIRED"):
                raise ProviderError(f"Threads could not process the media: {st.get('error_message', '')}")
            time.sleep(5)
        raise ProviderError("Threads took too long to process the media", retry=True)

    def _item(self, conn: Connection, m: MediaFile, **extra) -> str:
        if not m.url.startswith("https://"):
            raise ProviderError("Threads needs media at a public https link")
        data = {**extra}
        if m.kind == "video":
            data.update(media_type="VIDEO", video_url=m.url)
        else:
            data.update(media_type="IMAGE", image_url=m.url)
        cid = self.http("POST", f"{API}/{conn.external_id}/threads", params=self._p(conn), data=data)["id"]
        self._wait(conn, cid)
        return cid

    def _create(self, conn: Connection, text: str, media: list[MediaFile], reply_to: str = "") -> str:
        extra = {"reply_to_id": reply_to} if reply_to else {}
        if not media:
            cid = self.http("POST", f"{API}/{conn.external_id}/threads", params=self._p(conn),
                            data={"media_type": "TEXT", "text": text, **extra})["id"]
        elif len(media) == 1:
            cid = self._item(conn, media[0], text=text, **extra)
        else:
            kids = [self._item(conn, m, is_carousel_item="true") for m in media[:10]]
            cid = self.http("POST", f"{API}/{conn.external_id}/threads", params=self._p(conn),
                            data={"media_type": "CAROUSEL", "children": ",".join(kids), "text": text, **extra})["id"]
        self._wait(conn, cid)
        return self.http("POST", f"{API}/{conn.external_id}/threads_publish", params=self._p(conn),
                         data={"creation_id": cid})["id"]

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        mid = self._create(conn, text, media)
        try:
            link = self.http("GET", f"{API}/{mid}", params={**self._p(conn), "fields": "permalink"}).get("permalink", "")
        except ProviderError:
            link = ""
        return PublishResult(external_id=str(mid), url=link)

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return str(self._create(conn, text, [], reply_to=post_external_id))

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for mid in external_ids:
            try:
                d = self.http("GET", f"{API}/{mid}/insights",
                              params={**self._p(conn), "metric": "views,likes,replies,reposts,quotes,shares"})
            except ProviderError:
                continue
            vals = {}
            for row in d.get("data", []):
                v = row.get("values", [{}])[0].get("value") if row.get("values") else row.get("total_value", {}).get("value")
                vals[row.get("name")] = v or 0
            out[mid] = metrics(views=vals.get("views"), impressions=vals.get("views"), likes=vals.get("likes"),
                               comments=vals.get("replies"),
                               shares=(vals.get("reposts", 0) or 0) + (vals.get("quotes", 0) or 0) + (vals.get("shares", 0) or 0))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self.http("GET", f"{API}/{conn.external_id}/threads_insights",
                      params={**self._p(conn), "metric": "followers_count"})
        for row in d.get("data", []):
            if row.get("name") == "followers_count":
                return {"followers": row.get("total_value", {}).get("value", 0)}
        return {}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        items = []
        for mid in post_external_ids[:25]:
            try:
                d = self.http("GET", f"{API}/{mid}/replies",
                              params={**self._p(conn), "fields": "id,text,username,timestamp,is_reply_owned_by_me"})
            except ProviderError:
                continue
            for r in d.get("data", []):
                items.append(IncomingItem(
                    kind="comment", external_id=r["id"], text=r.get("text", ""),
                    author_name=r.get("username", ""), author_handle="@" + r.get("username", ""),
                    author_external_id=r.get("username", ""), thread_key=f"post:{mid}",
                    parent_external_id=mid, post_external_id=mid, received_at=parse_time(r.get("timestamp")),
                    is_outgoing=bool(r.get("is_reply_owned_by_me")),
                ))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return str(self._create(conn, text, [], reply_to=item.external_id))
