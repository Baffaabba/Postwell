"""Telegram channels and groups through a bot you make with @BotFather.

Add the bot to your channel as an admin. Messages people send to the bot show in the
inbox. Comments show too when the channel's discussion group has the bot as admin.
"""
from __future__ import annotations

import json

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, ProviderError, PublishResult, parse_time


class TelegramProvider(Provider):
    key = "telegram"
    name = "Telegram"
    auth = "token"
    max_chars = 4096
    max_media = 10
    can_read_comments = True
    can_read_messages = True
    can_reply = True
    can_metrics = False
    docs_url = "https://core.telegram.org/bots/api"
    notes = "Captions on photos and videos are limited to 1024 characters. Telegram bots cannot read view counts."
    credential_fields = [
        {"name": "bot_token", "label": "Bot token", "type": "password", "help": "From @BotFather"},
        {"name": "chat_id", "label": "Channel username or chat ID", "type": "text",
         "help": "For example @myshop or -1001234567890. The bot must be an admin there."},
    ]

    def is_configured(self) -> bool:
        return True

    def _api(self, token: str, method: str, **kw) -> dict:
        d = self.http("POST", f"https://api.telegram.org/bot{token}/{method}", **kw)
        if not d.get("ok", False):
            raise ProviderError(f"Telegram said: {d.get('description', 'unknown error')}")
        return d.get("result", {})

    def connect(self, fields: dict) -> list[AccountInfo]:
        token, chat = fields.get("bot_token", "").strip(), fields.get("chat_id", "").strip()
        if not token or not chat:
            raise ProviderError("Bot token and channel are both needed")
        bot = self._api(token, "getMe")
        info = self._api(token, "getChat", data={"chat_id": chat})
        username = info.get("username", "")
        return [AccountInfo(external_id=str(info["id"]), name=info.get("title") or info.get("first_name", chat),
                            handle=("@" + username) if username else "",
                            credentials={"bot_token": token, "chat_id": str(info["id"]), "username": username,
                                         "bot_id": str(bot.get("id"))})]

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        token, chat = conn.credentials["bot_token"], conn.credentials["chat_id"]
        if not media:
            msg = self._api(token, "sendMessage", data={"chat_id": chat, "text": text})
        elif len(media) == 1:
            m = media[0]
            method, field = ("sendVideo", "video") if m.kind == "video" else ("sendPhoto", "photo")
            msg = self._api(token, method, data={"chat_id": chat, "caption": text[:1024]},
                            files={field: ("file", m.read_bytes(), m.content_type)}, timeout=600)
        else:
            files, group = {}, []
            for i, m in enumerate(media[:10]):
                files[f"f{i}"] = (f"f{i}", m.read_bytes(), m.content_type)
                entry = {"type": "video" if m.kind == "video" else "photo", "media": f"attach://f{i}"}
                if i == 0:
                    entry["caption"] = text[:1024]
                group.append(entry)
            msgs = self._api(token, "sendMediaGroup", data={"chat_id": chat, "media": json.dumps(group)},
                             files=files, timeout=600)
            msg = msgs[0] if isinstance(msgs, list) and msgs else {}
        mid = str(msg.get("message_id", ""))
        username = conn.credentials.get("username")
        return PublishResult(external_id=mid, url=f"https://t.me/{username}/{mid}" if username else "")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        msg = self._api(conn.credentials["bot_token"], "sendMessage", data={
            "chat_id": conn.credentials["chat_id"], "text": text,
            "reply_parameters": json.dumps({"message_id": int(post_external_id)})})
        return str(msg.get("message_id", ""))

    def account_metrics(self, conn: Connection) -> dict:
        n = self._api(conn.credentials["bot_token"], "getChatMemberCount", data={"chat_id": conn.credentials["chat_id"]})
        return {"followers": int(n) if isinstance(n, int) else 0}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        token = conn.credentials["bot_token"]
        params = {"timeout": 0, "allowed_updates": json.dumps(["message", "channel_post"])}
        if conn.state.get("offset"):
            params["offset"] = conn.state["offset"]
        try:
            updates = self._api(token, "getUpdates", data=params)
        except ProviderError:
            return []
        items = []
        bot_id = conn.credentials.get("bot_id")
        for up in updates:
            conn.state["offset"] = up["update_id"] + 1
            m = up.get("message")
            if not m or not m.get("text"):
                continue
            frm = m.get("from", {})
            if str(frm.get("id")) == bot_id:
                continue
            chat = m.get("chat", {})
            name = " ".join(filter(None, [frm.get("first_name"), frm.get("last_name")]))
            if chat.get("type") == "private":
                kind, thread = "message", f"dm:{chat['id']}"
            else:
                kind, thread = "comment", f"chat:{chat['id']}"
            items.append(IncomingItem(
                kind=kind, external_id=f"{chat['id']}:{m['message_id']}", text=m["text"],
                author_name=name, author_handle=("@" + frm["username"]) if frm.get("username") else "",
                author_external_id=str(frm.get("id", "")), thread_key=thread,
                received_at=parse_time(m.get("date")),
                raw={"chat_id": chat.get("id"), "message_id": m.get("message_id")},
            ))
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        chat_id = item.raw.get("chat_id") or item.external_id.split(":")[0]
        message_id = item.raw.get("message_id") or item.external_id.split(":")[-1]
        msg = self._api(conn.credentials["bot_token"], "sendMessage", data={
            "chat_id": chat_id, "text": text,
            "reply_parameters": json.dumps({"message_id": int(message_id)})})
        return str(msg.get("message_id", ""))
