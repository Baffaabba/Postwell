"""Facebook Pages, Instagram (business and creator accounts) and WhatsApp Business.

All three use Meta's Graph API and one Meta app (META_APP_ID and META_APP_SECRET).
Instagram posting needs media at a public https address, so set PUBLIC_BASE_URL
(or S3 storage) before you post to Instagram.
"""
from __future__ import annotations

import time
from urllib.parse import urlencode

from .base import (
    AccountInfo,
    Connection,
    IncomingItem,
    MediaFile,
    Provider,
    ProviderError,
    PublishResult,
    metrics,
    parse_time,
)

FB_SCOPES = [
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_posts",
    "pages_manage_engagement",
    "pages_read_user_content",
    "pages_messaging",
    "read_insights",
    "business_management",
]
IG_SCOPES = [
    "instagram_basic",
    "instagram_content_publish",
    "instagram_manage_comments",
    "instagram_manage_insights",
    "instagram_manage_messages",
]


class _MetaBase(Provider):
    required_settings = ("meta_app_id", "meta_app_secret")
    scopes: list[str] = []

    @property
    def graph(self) -> str:
        return f"https://graph.facebook.com/{self.settings.graph_api_version}"

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {
            "client_id": self.settings.meta_app_id,
            "redirect_uri": self.redirect_uri,
            "state": state,
            "scope": ",".join(self.scopes),
            "response_type": "code",
        }
        return f"https://www.facebook.com/{self.settings.graph_api_version}/dialog/oauth?{urlencode(q)}"

    def _user_token(self, code: str) -> str:
        short = self.http("GET", f"{self.graph}/oauth/access_token", params={
            "client_id": self.settings.meta_app_id,
            "client_secret": self.settings.meta_app_secret,
            "redirect_uri": self.redirect_uri,
            "code": code,
        })["access_token"]
        # Swap for a long-lived token so page tokens do not expire.
        long = self.http("GET", f"{self.graph}/oauth/access_token", params={
            "grant_type": "fb_exchange_token",
            "client_id": self.settings.meta_app_id,
            "client_secret": self.settings.meta_app_secret,
            "fb_exchange_token": short,
        })
        return long.get("access_token", short)

    def _pages(self, user_token: str) -> list[dict]:
        data = self.http("GET", f"{self.graph}/me/accounts", params={
            "access_token": user_token,
            "fields": "id,name,access_token,picture{url},"
                      "instagram_business_account{id,username,name,profile_picture_url}",
            "limit": 100,
        })
        return data.get("data", [])

    def _get(self, path: str, token: str, **params) -> dict:
        params["access_token"] = token
        return self.http("GET", f"{self.graph}/{path.lstrip('/')}", params=params)

    def _post(self, path: str, token: str, **data) -> dict:
        data["access_token"] = token
        return self.http("POST", f"{self.graph}/{path.lstrip('/')}", data=data)

    # Messenger and Instagram direct messages both go through the Page.
    def _conversations(self, conn: Connection, platform: str) -> list[IncomingItem]:
        page_id = conn.credentials.get("page_id") or conn.external_id
        token = conn.credentials["page_token"]
        own_id = conn.credentials.get("ig_user_id") if platform == "instagram" else page_id
        try:
            data = self._get(f"{page_id}/conversations", token, platform=platform, limit=25,
                             fields="id,updated_time,messages.limit(10){id,message,from,created_time}")
        except ProviderError:
            return []
        items = []
        for conv in data.get("data", []):
            for m in conv.get("messages", {}).get("data", []):
                frm = m.get("from") or {}
                outgoing = str(frm.get("id")) == str(own_id)
                items.append(IncomingItem(
                    kind="message", external_id=m["id"], text=m.get("message", ""),
                    author_name=frm.get("name") or frm.get("username", ""),
                    author_handle=frm.get("username", ""), author_external_id=str(frm.get("id", "")),
                    thread_key=f"conv:{conv['id']}", received_at=parse_time(m.get("created_time")),
                    is_outgoing=outgoing, raw={"conversation_id": conv["id"]},
                ))
        return items

    def _send_message(self, conn: Connection, recipient: dict, text: str) -> str:
        page_id = conn.credentials.get("page_id") or conn.external_id
        r = self.http("POST", f"{self.graph}/{page_id}/messages",
                      params={"access_token": conn.credentials["page_token"]},
                      json={"recipient": recipient, "message": {"text": text}, "messaging_type": "RESPONSE"})
        return str(r.get("message_id", ""))


class FacebookProvider(_MetaBase):
    key = "facebook"
    name = "Facebook Page"
    auth = "oauth"
    scopes = FB_SCOPES
    max_chars = 63206
    max_media = 10
    can_read_comments = True
    can_read_messages = True
    can_reply = True
    can_metrics = True
    docs_url = "https://developers.facebook.com/docs/pages-api"
    credential_fields = [
        {"name": "page_id", "label": "Page ID", "type": "text"},
        {"name": "page_token", "label": "Page access token", "type": "password",
         "help": "From Graph API Explorer. Sign in with Facebook is easier once your Meta app is set."},
    ]

    def connect(self, fields: dict) -> list[AccountInfo]:
        page_id, token = fields.get("page_id", "").strip(), fields.get("page_token", "").strip()
        if not page_id or not token:
            raise ProviderError("Page ID and page token are both needed")
        p = self._get(page_id, token, fields="id,name,picture{url}")
        return [AccountInfo(external_id=p["id"], name=p.get("name", ""),
                            avatar_url=p.get("picture", {}).get("data", {}).get("url", ""),
                            credentials={"page_token": token, "page_id": p["id"]})]

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        user_token = self._user_token(code)
        out = []
        for p in self._pages(user_token):
            out.append(AccountInfo(external_id=p["id"], name=p.get("name", ""),
                                   avatar_url=p.get("picture", {}).get("data", {}).get("url", ""),
                                   credentials={"page_token": p["access_token"], "page_id": p["id"]}))
        if not out:
            raise ProviderError("No Facebook Pages were shared. Pick at least one Page when you sign in.")
        return out

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        token, page = conn.credentials["page_token"], conn.external_id
        videos = [m for m in media if m.kind == "video"]
        images = [m for m in media if m.kind == "image"]
        if videos:
            v = videos[0]
            r = self.http("POST", f"https://graph-video.facebook.com/{self.settings.graph_api_version}/{page}/videos",
                          data={"access_token": token, "description": text},
                          files={"source": ("video.mp4", v.read_bytes(), v.content_type)}, timeout=600)
            vid = str(r.get("id"))
            return PublishResult(external_id=f"{page}_{vid}", url=f"https://www.facebook.com/{page}/videos/{vid}")
        if len(images) == 1:
            img = images[0]
            r = self.http("POST", f"{self.graph}/{page}/photos",
                          data={"access_token": token, "caption": text},
                          files={"source": ("image", img.read_bytes(), img.content_type)}, timeout=180)
            pid = str(r.get("post_id") or r.get("id"))
            return PublishResult(external_id=pid, url=f"https://www.facebook.com/{pid}")
        data = {"message": text}
        for i, img in enumerate(images):
            r = self.http("POST", f"{self.graph}/{page}/photos",
                          data={"access_token": token, "published": "false"},
                          files={"source": ("image", img.read_bytes(), img.content_type)}, timeout=180)
            data[f"attached_media[{i}]"] = '{"media_fbid":"%s"}' % r["id"]
        r = self._post(f"{page}/feed", token, **data)
        pid = str(r["id"])
        return PublishResult(external_id=pid, url=f"https://www.facebook.com/{pid}")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return str(self._post(f"{post_external_id}/comments", conn.credentials["page_token"], message=text).get("id"))

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        token = conn.credentials["page_token"]
        out = {}
        for pid in external_ids:
            try:
                d = self._get(pid, token, fields="shares,reactions.summary(total_count).limit(0),"
                                                 "comments.summary(total_count).limit(0)")
            except ProviderError:
                continue
            m = {
                "likes": d.get("reactions", {}).get("summary", {}).get("total_count", 0),
                "comments": d.get("comments", {}).get("summary", {}).get("total_count", 0),
                "shares": d.get("shares", {}).get("count", 0),
            }
            # Insight names change often, so ask for each one on its own and skip the ones Meta rejects.
            for metric, field in (("post_impressions_unique", "reach"), ("post_clicks", "clicks"),
                                  ("post_media_view", "impressions"), ("post_impressions", "impressions")):
                if m.get(field):
                    continue
                try:
                    ins = self._get(f"{pid}/insights", token, metric=metric)
                    vals = ins.get("data", [{}])[0].get("values", [{}])
                    m[field] = vals[0].get("value", 0) if vals else 0
                except (ProviderError, IndexError):
                    pass
            out[pid] = metrics(**m)
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self._get(conn.external_id, conn.credentials["page_token"], fields="followers_count,fan_count")
        return {"followers": d.get("followers_count") or d.get("fan_count") or 0}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        token = conn.credentials["page_token"]
        items: list[IncomingItem] = []
        for pid in post_external_ids[:25]:
            try:
                d = self._get(f"{pid}/comments", token, filter="stream", order="reverse_chronological",
                              limit=50, fields="id,message,from{id,name},created_time,parent{id}")
            except ProviderError:
                continue
            for c in d.get("data", []):
                frm = c.get("from") or {}
                items.append(IncomingItem(
                    kind="comment", external_id=c["id"], text=c.get("message", ""),
                    author_name=frm.get("name", ""), author_external_id=str(frm.get("id", "")),
                    thread_key=f"post:{pid}", parent_external_id=(c.get("parent") or {}).get("id", pid),
                    post_external_id=pid, received_at=parse_time(c.get("created_time")),
                    is_outgoing=str(frm.get("id")) == str(conn.external_id),
                ))
        items.extend(self._conversations(conn, "messenger"))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        if item.kind == "message":
            return self._send_message(conn, {"id": item.author_external_id}, text)
        return self.comment(conn, item.external_id, text)

    def send_private(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return self._send_message(conn, {"comment_id": item.external_id}, text)


class InstagramProvider(_MetaBase):
    key = "instagram"
    name = "Instagram"
    auth = "oauth"
    scopes = ["pages_show_list", "pages_read_engagement", "pages_manage_metadata", "business_management",
              *IG_SCOPES]
    max_chars = 2200
    max_media = 10
    requires_media = True
    can_read_comments = True
    can_read_messages = True
    can_reply = True
    can_metrics = True
    docs_url = "https://developers.facebook.com/docs/instagram-platform"
    notes = "Needs a business or creator account linked to a Facebook Page. Media must be at a public https link."
    credential_fields = [
        {"name": "ig_user_id", "label": "Instagram account ID", "type": "text"},
        {"name": "page_id", "label": "Linked Facebook Page ID", "type": "text"},
        {"name": "page_token", "label": "Page access token", "type": "password"},
    ]

    def connect(self, fields: dict) -> list[AccountInfo]:
        ig, page, token = (fields.get(k, "").strip() for k in ("ig_user_id", "page_id", "page_token"))
        if not (ig and token):
            raise ProviderError("Instagram account ID and page token are needed")
        p = self._get(ig, token, fields="id,username,name,profile_picture_url")
        return [AccountInfo(external_id=p["id"], name=p.get("name") or p.get("username", ""),
                            handle="@" + p.get("username", ""), avatar_url=p.get("profile_picture_url", ""),
                            credentials={"page_token": token, "page_id": page, "ig_user_id": p["id"]})]

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        user_token = self._user_token(code)
        out = []
        for p in self._pages(user_token):
            ig = p.get("instagram_business_account")
            if not ig:
                continue
            out.append(AccountInfo(external_id=ig["id"], name=ig.get("name") or ig.get("username", ""),
                                   handle="@" + ig.get("username", ""), avatar_url=ig.get("profile_picture_url", ""),
                                   credentials={"page_token": p["access_token"], "page_id": p["id"],
                                                "ig_user_id": ig["id"]}))
        if not out:
            raise ProviderError("No Instagram business or creator account is linked to the Pages you shared.")
        return out

    def _wait_ready(self, container_id: str, token: str, timeout: int = 300) -> None:
        start = time.time()
        while time.time() - start < timeout:
            st = self._get(container_id, token, fields="status_code,status").get("status_code")
            if st == "FINISHED":
                return
            if st in ("ERROR", "EXPIRED"):
                raise ProviderError("Instagram could not process this media. Check the format and length.")
            time.sleep(5)
        raise ProviderError("Instagram took too long to process the video", retry=True)

    def _container(self, ig: str, token: str, m: MediaFile, **extra) -> str:
        if not m.url.startswith("https://"):
            raise ProviderError("Instagram needs media at a public https link. Set PUBLIC_BASE_URL or S3 storage.")
        if m.kind == "video":
            data = {"media_type": extra.pop("video_type", "REELS"), "video_url": m.url, **extra}
        else:
            data = {"image_url": m.url, **extra}
        cid = self._post(f"{ig}/media", token, **data)["id"]
        if m.kind == "video":
            self._wait_ready(cid, token)
        return cid

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        token, ig = conn.credentials["page_token"], conn.external_id
        if not media:
            raise ProviderError("Instagram posts need at least one photo or video")
        if len(media) == 1:
            cid = self._container(ig, token, media[0], caption=text)
        else:
            children = [self._container(ig, token, m, is_carousel_item="true", video_type="VIDEO")
                        for m in media[:10]]
            cid = self._post(f"{ig}/media", token, media_type="CAROUSEL", children=",".join(children),
                             caption=text)["id"]
            self._wait_ready(cid, token)
        mid = self._post(f"{ig}/media_publish", token, creation_id=cid)["id"]
        try:
            link = self._get(mid, token, fields="permalink").get("permalink", "")
        except ProviderError:
            link = ""
        return PublishResult(external_id=str(mid), url=link)

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return str(self._post(f"{post_external_id}/comments", conn.credentials["page_token"], message=text).get("id"))

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        token = conn.credentials["page_token"]
        out = {}
        for mid in external_ids:
            m: dict = {}
            try:
                base = self._get(mid, token, fields="like_count,comments_count")
                m.update(likes=base.get("like_count", 0), comments=base.get("comments_count", 0))
            except ProviderError:
                continue
            for name in ("reach", "views", "shares", "saved", "total_interactions"):
                try:
                    ins = self._get(f"{mid}/insights", token, metric=name)
                    val = ins.get("data", [{}])[0].get("values", [{}])[0].get("value", 0)
                    m["saves" if name == "saved" else name] = val
                except (ProviderError, IndexError):
                    pass
            out[mid] = metrics(**m)
        return out

    def account_metrics(self, conn: Connection) -> dict:
        d = self._get(conn.external_id, conn.credentials["page_token"], fields="followers_count")
        return {"followers": d.get("followers_count", 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        token = conn.credentials["page_token"]
        items: list[IncomingItem] = []
        for mid in post_external_ids[:25]:
            try:
                d = self._get(f"{mid}/comments", token, limit=50,
                              fields="id,text,username,timestamp,from{id,username},"
                                     "replies{id,text,username,timestamp,from{id,username}}")
            except ProviderError:
                continue
            for c in d.get("data", []):
                for node, parent in [(c, mid)] + [(r, c["id"]) for r in c.get("replies", {}).get("data", [])]:
                    frm = node.get("from") or {}
                    items.append(IncomingItem(
                        kind="comment", external_id=node["id"], text=node.get("text", ""),
                        author_name=node.get("username", ""), author_handle="@" + node.get("username", ""),
                        author_external_id=str(frm.get("id", "")), thread_key=f"post:{mid}",
                        parent_external_id=parent, post_external_id=mid,
                        received_at=parse_time(node.get("timestamp")),
                        is_outgoing=str(frm.get("id")) == str(conn.external_id),
                    ))
        if conn.credentials.get("page_id"):
            items.extend(self._conversations(conn, "instagram"))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        if item.kind == "message":
            return self._send_message(conn, {"id": item.author_external_id}, text)
        return str(self._post(f"{item.external_id}/replies", conn.credentials["page_token"], message=text).get("id"))

    def send_private(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return self._send_message(conn, {"comment_id": item.external_id}, text)


class WhatsAppProvider(_MetaBase):
    key = "whatsapp"
    name = "WhatsApp Business"
    auth = "token"
    required_settings = ()
    can_publish = False
    can_read_messages = True
    can_reply = True
    max_chars = 4096
    docs_url = "https://developers.facebook.com/docs/whatsapp/cloud-api"
    notes = ("Inbox only. Messages arrive through the Meta webhook. You can reply freely for 24 hours "
             "after the customer's last message.")
    credential_fields = [
        {"name": "phone_number_id", "label": "Phone number ID", "type": "text"},
        {"name": "access_token", "label": "Permanent access token", "type": "password",
         "help": "Make a system user token in Meta Business settings with whatsapp_business_messaging."},
    ]

    def is_configured(self) -> bool:
        return True

    def connect(self, fields: dict) -> list[AccountInfo]:
        pid, token = fields.get("phone_number_id", "").strip(), fields.get("access_token", "").strip()
        if not pid or not token:
            raise ProviderError("Phone number ID and token are both needed")
        d = self._get(pid, token, fields="display_phone_number,verified_name")
        return [AccountInfo(external_id=pid, name=d.get("verified_name", "WhatsApp"),
                            handle=d.get("display_phone_number", ""),
                            credentials={"access_token": token, "phone_number_id": pid})]

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        r = self.http("POST", f"{self.graph}/{conn.external_id}/messages",
                      headers={"Authorization": f"Bearer {conn.credentials['access_token']}"},
                      json={"messaging_product": "whatsapp", "to": item.author_external_id,
                            "type": "text", "text": {"body": text}})
        msgs = r.get("messages") or [{}]
        return str(msgs[0].get("id", ""))
