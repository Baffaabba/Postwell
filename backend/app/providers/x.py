"""X (Twitter) API v2 with OAuth 2.0 and PKCE.

The free X API tier allows posting only. Reading mentions and metrics needs a paid tier,
so those calls fail quietly on the free tier.
"""
from __future__ import annotations

import base64
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

API = "https://api.x.com/2"
SCOPES = "tweet.read tweet.write users.read offline.access media.write"


class XProvider(Provider):
    key = "x"
    name = "X (Twitter)"
    auth = "oauth"
    required_settings = ("x_client_id",)
    max_chars = 280
    max_media = 4
    can_read_comments = True
    can_reply = True
    can_metrics = True
    docs_url = "https://docs.x.com/x-api"
    notes = "Free X API tier can post but not read mentions or numbers."

    def _basic(self) -> dict:
        if not self.settings.x_client_secret:
            return {}
        raw = f"{self.settings.x_client_id}:{self.settings.x_client_secret}".encode()
        return {"Authorization": "Basic " + base64.b64encode(raw).decode()}

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"response_type": "code", "client_id": self.settings.x_client_id, "redirect_uri": self.redirect_uri,
             "scope": SCOPES, "state": state, "code_challenge": code_challenge, "code_challenge_method": "S256"}
        return f"https://x.com/i/oauth2/authorize?{urlencode(q)}"

    def _save_token(self, creds: dict, tok: dict) -> datetime:
        creds["access_token"] = tok["access_token"]
        if tok.get("refresh_token"):
            creds["refresh_token"] = tok["refresh_token"]
        exp = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 7200)))
        creds["expires_at"] = exp.timestamp()
        return exp

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        tok = self.http("POST", f"{API}/oauth2/token", headers=self._basic(), data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri,
            "code_verifier": code_verifier, "client_id": self.settings.x_client_id,
        })
        creds: dict = {}
        exp = self._save_token(creds, tok)
        me = self.http("GET", f"{API}/users/me", headers={"Authorization": f"Bearer {creds['access_token']}"},
                       params={"user.fields": "profile_image_url,username,name"})["data"]
        return [AccountInfo(external_id=me["id"], name=me.get("name", ""), handle="@" + me.get("username", ""),
                            avatar_url=me.get("profile_image_url", ""), credentials=creds, token_expires_at=exp)]

    def refresh(self, conn: Connection) -> None:
        if float(conn.credentials.get("expires_at", 0)) - time.time() > 300:
            return
        if not conn.credentials.get("refresh_token"):
            raise ProviderError("X sign-in expired. Connect the account again.", reauth=True)
        tok = self.http("POST", f"{API}/oauth2/token", headers=self._basic(), data={
            "grant_type": "refresh_token", "refresh_token": conn.credentials["refresh_token"],
            "client_id": self.settings.x_client_id,
        })
        self._save_token(conn.credentials, tok)
        conn.credentials_changed = True

    def _h(self, conn: Connection) -> dict:
        return {"Authorization": f"Bearer {conn.credentials['access_token']}"}

    def _upload(self, conn: Connection, m: MediaFile) -> str:
        data = m.read_bytes()
        if m.kind == "image":
            r = self.http("POST", f"{API}/media/upload", headers=self._h(conn),
                          data={"media_category": "tweet_image"},
                          files={"media": ("image", data, m.content_type)})
            return str(r.get("data", {}).get("id") or r.get("media_id_string"))
        init = self.http("POST", f"{API}/media/upload/initialize", headers=self._h(conn), json={
            "media_type": m.content_type, "total_bytes": len(data), "media_category": "tweet_video"})
        mid = str(init["data"]["id"])
        chunk = 4 * 1024 * 1024
        for i in range(0, len(data), chunk):
            self.http("POST", f"{API}/media/upload/{mid}/append", headers=self._h(conn),
                      data={"segment_index": str(i // chunk)},
                      files={"media": ("chunk", data[i:i + chunk], "application/octet-stream")}, timeout=300)
        fin = self.http("POST", f"{API}/media/upload/{mid}/finalize", headers=self._h(conn))
        info = fin.get("data", {}).get("processing_info")
        for _ in range(60):
            if not info or info.get("state") in ("succeeded", None):
                break
            if info.get("state") == "failed":
                raise ProviderError("X could not process the video")
            time.sleep(int(info.get("check_after_secs", 5)))
            st = self.http("GET", f"{API}/media/upload", headers=self._h(conn),
                           params={"command": "STATUS", "media_id": mid})
            info = st.get("data", {}).get("processing_info")
        return mid

    def _tweet(self, conn: Connection, text: str, media: list[MediaFile], reply_to: str = "") -> str:
        body: dict = {"text": text}
        if media:
            body["media"] = {"media_ids": [self._upload(conn, m) for m in media[:4]]}
        if reply_to:
            body["reply"] = {"in_reply_to_tweet_id": reply_to}
        return str(self.http("POST", f"{API}/tweets", headers=self._h(conn), json=body)["data"]["id"])

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        tid = self._tweet(conn, text, media)
        handle = conn.handle.lstrip("@") or "i"
        return PublishResult(external_id=tid, url=f"https://x.com/{handle}/status/{tid}")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return self._tweet(conn, text, [], reply_to=post_external_id)

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for i in range(0, len(external_ids), 100):
            try:
                d = self.http("GET", f"{API}/tweets", headers=self._h(conn),
                              params={"ids": ",".join(external_ids[i:i + 100]), "tweet.fields": "public_metrics"})
            except ProviderError:
                return out
            for t in d.get("data", []):
                pm = t.get("public_metrics", {})
                out[t["id"]] = metrics(
                    impressions=pm.get("impression_count"), views=pm.get("impression_count"),
                    likes=pm.get("like_count"), comments=pm.get("reply_count"),
                    shares=(pm.get("retweet_count", 0) or 0) + (pm.get("quote_count", 0) or 0),
                    saves=pm.get("bookmark_count"))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self.http("GET", f"{API}/users/me", headers=self._h(conn), params={"user.fields": "public_metrics"})
        return {"followers": d.get("data", {}).get("public_metrics", {}).get("followers_count", 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        params = {"max_results": 50, "tweet.fields": "created_at,author_id,conversation_id,referenced_tweets",
                  "expansions": "author_id", "user.fields": "username,name"}
        if conn.state.get("since_id"):
            params["since_id"] = conn.state["since_id"]
        try:
            d = self.http("GET", f"{API}/users/{conn.external_id}/mentions", headers=self._h(conn), params=params)
        except ProviderError:
            return []
        users = {u["id"]: u for u in d.get("includes", {}).get("users", [])}
        items = []
        for t in d.get("data", []):
            u = users.get(t.get("author_id"), {})
            parent = next((r["id"] for r in t.get("referenced_tweets", []) if r.get("type") == "replied_to"), "")
            items.append(IncomingItem(
                kind="comment" if parent else "mention", external_id=t["id"], text=t.get("text", ""),
                author_name=u.get("name", ""), author_handle="@" + u.get("username", ""),
                author_external_id=t.get("author_id", ""), thread_key=f"conv:{t.get('conversation_id', t['id'])}",
                parent_external_id=parent, post_external_id=t.get("conversation_id", ""),
                received_at=parse_time(t.get("created_at")),
            ))
        if d.get("meta", {}).get("newest_id"):
            conn.state["since_id"] = d["meta"]["newest_id"]
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return self._tweet(conn, text, [], reply_to=item.external_id)
