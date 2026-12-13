"""YouTube uploads (including Shorts), comments and channel numbers.

Videos uploaded by an unverified Google Cloud project are locked to private until
Google approves the project, so ask for verification before you go live.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

API = "https://www.googleapis.com/youtube/v3"
SCOPES = " ".join([
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
])


class YouTubeProvider(Provider):
    key = "youtube"
    name = "YouTube"
    auth = "oauth"
    required_settings = ("google_client_id", "google_client_secret")
    max_chars = 5000
    max_media = 1
    supports_images = False
    requires_media = True
    can_read_comments = True
    can_reply = True
    can_metrics = True
    docs_url = "https://developers.google.com/youtube/v3/guides/uploading_a_video"
    notes = "Video only. The first line of the post becomes the title. Add #Shorts for vertical videos under 3 minutes."

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"client_id": self.settings.google_client_id, "redirect_uri": self.redirect_uri,
             "response_type": "code", "scope": SCOPES, "access_type": "offline",
             "prompt": "consent", "state": state, "include_granted_scopes": "true"}
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(q)}"

    def _token(self, data: dict) -> dict:
        data.update(client_id=self.settings.google_client_id, client_secret=self.settings.google_client_secret)
        return self.http("POST", "https://oauth2.googleapis.com/token", data=data)

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        tok = self._token({"code": code, "grant_type": "authorization_code", "redirect_uri": self.redirect_uri})
        exp = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
        creds = {"access_token": tok["access_token"], "refresh_token": tok.get("refresh_token", ""),
                 "expires_at": exp.timestamp()}
        d = self.http("GET", f"{API}/channels", headers={"Authorization": f"Bearer {tok['access_token']}"},
                      params={"part": "snippet", "mine": "true"})
        out = []
        for ch in d.get("items", []):
            sn = ch.get("snippet", {})
            out.append(AccountInfo(external_id=ch["id"], name=sn.get("title", ""), handle=sn.get("customUrl", ""),
                                   avatar_url=sn.get("thumbnails", {}).get("default", {}).get("url", ""),
                                   credentials=dict(creds), token_expires_at=exp))
        if not out:
            raise ProviderError("This Google account has no YouTube channel")
        return out

    def refresh(self, conn: Connection) -> None:
        if float(conn.credentials.get("expires_at", 0)) - time.time() > 300:
            return
        if not conn.credentials.get("refresh_token"):
            raise ProviderError("YouTube sign-in expired. Connect the channel again.", reauth=True)
        tok = self._token({"grant_type": "refresh_token", "refresh_token": conn.credentials["refresh_token"]})
        conn.credentials["access_token"] = tok["access_token"]
        conn.credentials["expires_at"] = time.time() + int(tok.get("expires_in", 3600))
        conn.credentials_changed = True

    def _h(self, conn: Connection) -> dict:
        return {"Authorization": f"Bearer {conn.credentials['access_token']}"}

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        videos = [m for m in media if m.kind == "video"]
        if not videos:
            raise ProviderError("YouTube posts need a video")
        lines = text.strip().splitlines() or ["New video"]
        title = lines[0][:100] or "New video"
        description = "\n".join(lines[1:]).strip() or text
        data = videos[0].read_bytes()
        meta = {"snippet": {"title": title, "description": description[:5000], "categoryId": "22"},
                "status": {"privacyStatus": self.settings.youtube_privacy, "selfDeclaredMadeForKids": False}}
        start = self.http("POST", "https://www.googleapis.com/upload/youtube/v3/videos", expect_json=False,
                          params={"uploadType": "resumable", "part": "snippet,status"},
                          headers={**self._h(conn), "X-Upload-Content-Type": videos[0].content_type,
                                   "X-Upload-Content-Length": str(len(data))}, json=meta)
        location = start.headers.get("location")
        if not location:
            raise ProviderError("YouTube did not return an upload link")
        r = self.http("PUT", location, content=data, headers={"Content-Type": videos[0].content_type}, timeout=1800)
        vid = r["id"]
        return PublishResult(external_id=vid, url=f"https://www.youtube.com/watch?v={vid}")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        r = self.http("POST", f"{API}/commentThreads", headers=self._h(conn), params={"part": "snippet"},
                      json={"snippet": {"videoId": post_external_id,
                                        "topLevelComment": {"snippet": {"textOriginal": text}}}})
        return r.get("id", "")

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for i in range(0, len(external_ids), 50):
            d = self.http("GET", f"{API}/videos", headers=self._h(conn),
                          params={"part": "statistics", "id": ",".join(external_ids[i:i + 50])})
            for v in d.get("items", []):
                st = v.get("statistics", {})
                out[v["id"]] = metrics(views=st.get("viewCount"), impressions=st.get("viewCount"),
                                       likes=st.get("likeCount"), comments=st.get("commentCount"),
                                       saves=st.get("favoriteCount"))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self.http("GET", f"{API}/channels", headers=self._h(conn), params={"part": "statistics", "mine": "true"})
        items = d.get("items") or [{}]
        return {"followers": int(items[0].get("statistics", {}).get("subscriberCount", 0) or 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        items = []
        for vid in post_external_ids[:20]:
            try:
                d = self.http("GET", f"{API}/commentThreads", headers=self._h(conn),
                              params={"part": "snippet,replies", "videoId": vid, "order": "time", "maxResults": 50})
            except ProviderError:
                continue
            for th in d.get("items", []):
                top = th["snippet"]["topLevelComment"]
                nodes = [(top, th["id"])] + [(r, th["id"]) for r in th.get("replies", {}).get("comments", [])]
                for node, thread_id in nodes:
                    sn = node["snippet"]
                    author = sn.get("authorChannelId", {}).get("value", "")
                    items.append(IncomingItem(
                        kind="comment", external_id=node["id"], text=sn.get("textOriginal", ""),
                        author_name=sn.get("authorDisplayName", ""), author_external_id=author,
                        thread_key=f"post:{vid}", parent_external_id=thread_id, post_external_id=vid,
                        received_at=parse_time(sn.get("publishedAt")), is_outgoing=author == conn.external_id,
                        raw={"thread_id": thread_id},
                    ))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        parent = item.raw.get("thread_id") or item.parent_external_id or item.external_id
        r = self.http("POST", f"{API}/comments", headers=self._h(conn), params={"part": "snippet"},
                      json={"snippet": {"parentId": parent, "textOriginal": text}})
        return r.get("id", "")
