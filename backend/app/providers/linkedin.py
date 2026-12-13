"""LinkedIn personal profiles, and company pages when LINKEDIN_INCLUDE_ORGS is on.

Company pages need the Community Management API product on your LinkedIn app.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, metrics, parse_time

API = "https://api.linkedin.com/rest"
MEMBER_SCOPES = ["openid", "profile", "email", "w_member_social"]
ORG_SCOPES = ["r_organization_social", "w_organization_social", "rw_organization_admin"]

_RESERVED = re.compile(r"([\\|{}@\[\]()<>*_~])")


def escape_commentary(text: str) -> str:
    """LinkedIn treats some characters as markup. Escape them but keep #hashtags working."""
    out = _RESERVED.sub(r"\\\1", text)
    return re.sub(r"#(?![\w])", r"\\#", out)


class LinkedInProvider(Provider):
    key = "linkedin"
    name = "LinkedIn"
    auth = "oauth"
    required_settings = ("linkedin_client_id", "linkedin_client_secret")
    max_chars = 3000
    max_media = 9
    can_read_comments = True
    can_reply = True
    can_metrics = True
    docs_url = "https://learn.microsoft.com/linkedin/marketing/community-management/shares/posts-api"
    notes = "Personal profiles show likes and comments only. Views need a company page."

    def _scopes(self) -> list[str]:
        return MEMBER_SCOPES + (ORG_SCOPES if self.settings.linkedin_include_orgs else [])

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"response_type": "code", "client_id": self.settings.linkedin_client_id,
             "redirect_uri": self.redirect_uri, "state": state, "scope": " ".join(self._scopes())}
        return f"https://www.linkedin.com/oauth/v2/authorization?{urlencode(q)}"

    def _headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "LinkedIn-Version": self.settings.linkedin_version,
                "X-Restli-Protocol-Version": "2.0.0"}

    def exchange_code(self, code: str, code_verifier: str) -> list[AccountInfo]:
        tok = self.http("POST", "https://www.linkedin.com/oauth/v2/accessToken", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri,
            "client_id": self.settings.linkedin_client_id, "client_secret": self.settings.linkedin_client_secret,
        })
        token = tok["access_token"]
        exp = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 5_184_000)))
        creds = {"access_token": token, "refresh_token": tok.get("refresh_token", ""), "expires_at": exp.timestamp()}
        me = self.http("GET", "https://api.linkedin.com/v2/userinfo", headers={"Authorization": f"Bearer {token}"})
        out = [AccountInfo(external_id=f"urn:li:person:{me['sub']}", name=me.get("name", ""),
                           avatar_url=me.get("picture", ""), credentials=dict(creds), token_expires_at=exp)]
        if self.settings.linkedin_include_orgs:
            try:
                acl = self.http("GET", f"{API}/organizationAcls", headers=self._headers(token),
                                params={"q": "roleAssignee", "role": "ADMINISTRATOR", "state": "APPROVED"})
                for el in acl.get("elements", []):
                    org = el.get("organization", "")
                    oid = org.rsplit(":", 1)[-1]
                    info = self.http("GET", f"{API}/organizations/{oid}", headers=self._headers(token))
                    out.append(AccountInfo(external_id=org, name=info.get("localizedName", "Company page"),
                                           handle=info.get("vanityName", ""), credentials=dict(creds),
                                           token_expires_at=exp))
            except ProviderError:
                pass
        return out

    def refresh(self, conn: Connection) -> None:
        exp = float(conn.credentials.get("expires_at", 0))
        if not exp or exp - time.time() > 3 * 86400:
            return
        if not conn.credentials.get("refresh_token"):
            if exp < time.time():
                raise ProviderError("LinkedIn sign-in expired. Connect the account again.", reauth=True)
            return
        tok = self.http("POST", "https://www.linkedin.com/oauth/v2/accessToken", data={
            "grant_type": "refresh_token", "refresh_token": conn.credentials["refresh_token"],
            "client_id": self.settings.linkedin_client_id, "client_secret": self.settings.linkedin_client_secret,
        })
        conn.credentials["access_token"] = tok["access_token"]
        conn.credentials["expires_at"] = time.time() + int(tok.get("expires_in", 5_184_000))
        if tok.get("refresh_token"):
            conn.credentials["refresh_token"] = tok["refresh_token"]
        conn.credentials_changed = True

    def _h(self, conn: Connection) -> dict:
        return self._headers(conn.credentials["access_token"])

    def _upload_image(self, conn: Connection, m: MediaFile) -> str:
        init = self.http("POST", f"{API}/images?action=initializeUpload", headers=self._h(conn),
                         json={"initializeUploadRequest": {"owner": conn.external_id}})["value"]
        self.http("PUT", init["uploadUrl"], expect_json=False, content=m.read_bytes(),
                  headers={"Authorization": f"Bearer {conn.credentials['access_token']}"}, timeout=300)
        return init["image"]

    def _upload_video(self, conn: Connection, m: MediaFile) -> str:
        data = m.read_bytes()
        init = self.http("POST", f"{API}/videos?action=initializeUpload", headers=self._h(conn), json={
            "initializeUploadRequest": {"owner": conn.external_id, "fileSizeBytes": len(data),
                                        "uploadCaptions": False, "uploadThumbnail": False}})["value"]
        etags = []
        for part in init["uploadInstructions"]:
            r = self.http("PUT", part["uploadUrl"], expect_json=False,
                          content=data[part["firstByte"]:part["lastByte"] + 1], timeout=600)
            etags.append(r.headers.get("etag", ""))
        self.http("POST", f"{API}/videos?action=finalizeUpload", headers=self._h(conn), json={
            "finalizeUploadRequest": {"video": init["video"], "uploadToken": init.get("uploadToken", ""),
                                      "uploadedPartIds": etags}})
        return init["video"]

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        body: dict = {
            "author": conn.external_id,
            "commentary": escape_commentary(text),
            "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }
        videos = [m for m in media if m.kind == "video"]
        images = [m for m in media if m.kind == "image"]
        if videos:
            body["content"] = {"media": {"id": self._upload_video(conn, videos[0])}}
        elif len(images) == 1:
            body["content"] = {"media": {"id": self._upload_image(conn, images[0]), "altText": images[0].alt_text}}
        elif images:
            body["content"] = {"multiImage": {"images": [{"id": self._upload_image(conn, m), "altText": m.alt_text}
                                                         for m in images[:9]]}}
        r = self.http("POST", f"{API}/posts", headers=self._h(conn), json=body, expect_json=False)
        urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id", "")
        return PublishResult(external_id=urn, url=f"https://www.linkedin.com/feed/update/{urn}/")

    def _comment(self, conn: Connection, target_urn: str, text: str, parent: str = "") -> str:
        body: dict = {"actor": conn.external_id, "object": target_urn, "message": {"text": text}}
        if parent:
            body["parentComment"] = parent
        r = self.http("POST", f"{API}/socialActions/{quote(parent or target_urn, safe='')}/comments",
                      headers=self._h(conn), json=body, expect_json=False)
        return r.headers.get("x-restli-id", "")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return self._comment(conn, post_external_id, text)

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        for urn in external_ids:
            try:
                d = self.http("GET", f"{API}/socialActions/{quote(urn, safe='')}", headers=self._h(conn))
            except ProviderError:
                continue
            out[urn] = metrics(likes=d.get("likesSummary", {}).get("totalLikes"),
                               comments=d.get("commentsSummary", {}).get("aggregatedTotalComments"))
        return out

    def account_metrics(self, conn: Connection) -> dict:
        if not conn.external_id.startswith("urn:li:organization:"):
            return {}
        d = self.http("GET", f"{API}/networkSizes/{quote(conn.external_id, safe='')}", headers=self._h(conn),
                      params={"edgeType": "COMPANY_FOLLOWED_BY_MEMBER"})
        return {"followers": d.get("firstDegreeSize", 0)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        items = []
        for urn in post_external_ids[:25]:
            try:
                d = self.http("GET", f"{API}/socialActions/{quote(urn, safe='')}/comments", headers=self._h(conn))
            except ProviderError:
                continue
            for c in d.get("elements", []):
                actor = c.get("actor", "")
                items.append(IncomingItem(
                    kind="comment", external_id=c.get("$URN") or c.get("commentUrn") or str(c.get("id")),
                    text=c.get("message", {}).get("text", ""), author_name=actor.rsplit(":", 1)[-1],
                    author_external_id=actor, thread_key=f"post:{urn}", parent_external_id=urn,
                    post_external_id=urn, received_at=parse_time((c.get("created", {}).get("time") or 0) / 1000 or None),
                    is_outgoing=actor == conn.external_id, raw={"object": urn},
                ))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return self._comment(conn, item.post_external_id or item.parent_external_id, text, parent=item.external_id)
