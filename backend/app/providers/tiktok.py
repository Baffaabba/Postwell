"""TikTok Content Posting API.

Until TikTok audits your app, videos can only be posted as private (SELF_ONLY).
TikTok does not offer comments through its public API, so there is no inbox here.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .base import AccountInfo, Connection, MediaFile, Provider, ProviderError, PublishResult, metrics

API = "https://open.tiktokapis.com/v2"
SCOPES = "user.info.basic,user.info.stats,video.publish,video.upload,video.list"


class TikTokProvider(Provider):
    key = "tiktok"
    name = "TikTok"
    auth = "oauth"
    required_settings = ("tiktok_client_key", "tiktok_client_secret")
    max_chars = 2200
    max_media = 1
    supports_images = False
    requires_media = True
    can_metrics = True
    docs_url = "https://developers.tiktok.com/doc/content-posting-api-get-started"
    notes = "Video only here. Unaudited apps post as private. No comments API."

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"client_key": self.settings.tiktok_client_key, "scope": SCOPES, "response_type": "code",
             "redirect_uri": self.redirect_uri, "state": state,
             "code_challenge": code_challenge, "code_challenge_method": "S256"}
        return f"https://www.tiktok.com/v2/auth/authorize/?{urlencode(q)}"

    def _store(self, creds: dict, tok: dict) -> datetime:
        if tok.get("error"):
            raise ProviderError(f"TikTok said: {tok.get('error_description') or tok['error']}", reauth=True)
        creds["access_token"] = tok["access_token"]
        creds["refresh_token"] = tok.get("refresh_token", creds.get("refresh_token", ""))
        exp = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 86400)))
        creds["expires_at"] = exp.timestamp()
        creds["open_id"] = tok.get("open_id", creds.get("open_id", ""))
        return exp

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        tok = self.http("POST", f"{API}/oauth/token/", data={
            "client_key": self.settings.tiktok_client_key, "client_secret": self.settings.tiktok_client_secret,
            "code": code, "grant_type": "authorization_code", "redirect_uri": self.redirect_uri,
            "code_verifier": code_verifier,
        })
        creds: dict = {}
        exp = self._store(creds, tok)
        me = self.http("GET", f"{API}/user/info/", headers={"Authorization": f"Bearer {creds['access_token']}"},
                       params={"fields": "open_id,display_name,avatar_url,username"}).get("data", {}).get("user", {})
        return [AccountInfo(external_id=me.get("open_id") or creds["open_id"], name=me.get("display_name", ""),
                            handle="@" + me.get("username", ""), avatar_url=me.get("avatar_url", ""),
                            credentials=creds, token_expires_at=exp)]

    def refresh(self, conn: Connection) -> None:
        if float(conn.credentials.get("expires_at", 0)) - time.time() > 600:
            return
        tok = self.http("POST", f"{API}/oauth/token/", data={
            "client_key": self.settings.tiktok_client_key, "client_secret": self.settings.tiktok_client_secret,
            "grant_type": "refresh_token", "refresh_token": conn.credentials.get("refresh_token", ""),
        })
        self._store(conn.credentials, tok)
        conn.credentials_changed = True

    def _h(self, conn: Connection) -> dict:
        return {"Authorization": f"Bearer {conn.credentials['access_token']}",
                "Content-Type": "application/json; charset=UTF-8"}

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        videos = [m for m in media if m.kind == "video"]
        if not videos:
            raise ProviderError("TikTok posts need a video")
        info = self.http("POST", f"{API}/post/publish/creator_info/query/", headers=self._h(conn)).get("data", {})
        options = info.get("privacy_level_options") or ["SELF_ONLY"]
        wanted = self.settings.tiktok_privacy_level or "PUBLIC_TO_EVERYONE"
        privacy = wanted if wanted in options else options[0]
        data = videos[0].read_bytes()
        size = len(data)
        chunk = size if size <= 64 * 1024 * 1024 else 10 * 1024 * 1024
        count = max(1, size // chunk)
        init = self.http("POST", f"{API}/post/publish/video/init/", headers=self._h(conn), json={
            "post_info": {"title": text[:2200], "privacy_level": privacy, "disable_comment": False,
                          "disable_duet": False, "disable_stitch": False},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                            "total_chunk_count": count},
        }).get("data", {})
        upload_url, publish_id = init["upload_url"], init["publish_id"]
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            self.http("PUT", upload_url, expect_json=False, content=data[start:end + 1], timeout=600,
                      headers={"Content-Type": videos[0].content_type or "video/mp4",
                               "Content-Range": f"bytes {start}-{end}/{size}"})
        for _ in range(60):
            st = self.http("POST", f"{API}/post/publish/status/fetch/", headers=self._h(conn),
                           json={"publish_id": publish_id}).get("data", {})
            status = st.get("status")
            if status == "PUBLISH_COMPLETE":
                ids = st.get("publicaly_available_post_id") or st.get("publicly_available_post_id") or []
                vid = str(ids[0]) if ids else publish_id
                handle = conn.handle.lstrip("@")
                url = f"https://www.tiktok.com/@{handle}/video/{vid}" if ids and handle else ""
                return PublishResult(external_id=vid, url=url)
            if status == "FAILED":
                raise ProviderError(f"TikTok could not publish: {st.get('fail_reason', 'unknown reason')}")
            time.sleep(5)
        # Private posts never get a public id, so keep the publish id.
        return PublishResult(external_id=publish_id)

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        ids = [i for i in external_ids if i.isdigit()]
        if not ids:
            return {}
        try:
            d = self.http("POST", f"{API}/video/query/", headers=self._h(conn),
                          params={"fields": "id,like_count,comment_count,share_count,view_count"},
                          json={"filters": {"video_ids": ids[:20]}})
        except ProviderError:
            return {}
        out = {}
        for v in d.get("data", {}).get("videos", []):
            out[str(v["id"])] = metrics(views=v.get("view_count"), impressions=v.get("view_count"),
                                        likes=v.get("like_count"), comments=v.get("comment_count"),
                                        shares=v.get("share_count"))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self.http("GET", f"{API}/user/info/", headers={"Authorization": f"Bearer {conn.credentials['access_token']}"},
                      params={"fields": "follower_count"})
        return {"followers": d.get("data", {}).get("user", {}).get("follower_count", 0)}
