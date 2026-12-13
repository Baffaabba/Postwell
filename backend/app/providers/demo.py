"""A pretend platform so you can try every screen without any API keys.

Posts "publish" at once, numbers grow over time, and comments and messages arrive
every few minutes, including price questions so you can test auto replies.
"""
from __future__ import annotations

import hashlib
import random
import time
from datetime import datetime, timezone

from .base import AccountInfo, Connection, IncomingItem, MediaFile, Provider, PublishResult, metrics

SAMPLE_COMMENTS = [
    "How much is this?",
    "Price please",
    "Nawa ne farashin?",
    "Do you deliver to Abuja?",
    "This is so nice, well done!",
    "Is it still available?",
    "I want to order two",
    "Where is your shop?",
    "Love it",
    "Can I pay on delivery?",
    "Ina son wannan, ya ake samu?",
    "Wow, the colour is fine",
    "I ordered last week and nothing has come. Not happy.",
    "What sizes do you have?",
    "DM me the price",
]

SAMPLE_MESSAGES = [
    "Hello, I saw your post. How much?",
    "Good evening, do you have this in black?",
    "Assalamu alaikum, ina da tambaya game da farashi",
    "How long does delivery take?",
    "I want to buy for my shop, do you sell in bulk?",
    "Please send your account number",
    "My order has not arrived, I want a refund",
]

NAMES = ["Aisha Bello", "Musa Ibrahim", "Chioma Okafor", "Tunde Adeyemi", "Fatima Sani",
         "Emeka Obi", "Zainab Yusuf", "Kemi Ade", "Sadiq Lawal", "Grace John"]


def _rng(*parts: object) -> random.Random:
    seed = int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)
    return random.Random(seed)


class DemoProvider(Provider):
    key = "demo"
    name = "Demo channel"
    auth = "token"
    credential_fields = [
        {"name": "name", "label": "Channel name", "type": "text", "help": "Any name, for example My Shop (demo)"},
    ]
    max_chars = 2200
    can_read_comments = True
    can_read_messages = True
    can_reply = True
    can_metrics = True
    notes = "Pretend channel for testing. Nothing is posted anywhere."

    def is_configured(self) -> bool:
        return True

    def connect(self, fields: dict) -> list[AccountInfo]:
        name = (fields.get("name") or "Demo shop").strip()[:80]
        ext = "demo-" + hashlib.sha1(f"{name}{time.time()}".encode()).hexdigest()[:10]
        return [AccountInfo(external_id=ext, name=name, handle="@" + name.lower().replace(" ", ""),
                            credentials={"created": int(time.time())})]

    def publish(self, conn: Connection, text: str, media: list[MediaFile]) -> PublishResult:
        if "#fail" in text.lower():
            from .base import ProviderError
            raise ProviderError("Demo failure because the post contains #fail")
        ext = f"demo_{int(time.time())}_{random.randint(1000, 9999)}"
        return PublishResult(external_id=ext, url=f"https://example.com/demo/{ext}")

    def comment(self, conn: Connection, post_external_id: str, text: str) -> str:
        return f"democ_{int(time.time())}_{random.randint(1000, 9999)}"

    def post_metrics(self, conn: Connection, external_ids: list[str]) -> dict[str, dict]:
        out = {}
        now = time.time()
        for ext in external_ids:
            try:
                ts = int(ext.split("_")[1])
            except (IndexError, ValueError):
                ts = int(now) - 3600
            hours = max(0.0, (now - ts) / 3600)
            r = _rng(ext)
            quality = r.uniform(0.4, 2.2)
            curve = 1 - 2.718 ** (-hours / 18)  # most views come in the first day
            views = int(quality * 1800 * curve)
            reach = int(views * r.uniform(0.6, 0.9))
            likes = int(views * r.uniform(0.03, 0.09))
            out[ext] = metrics(
                impressions=int(views * 1.3), reach=reach, views=views, likes=likes,
                comments=int(likes * r.uniform(0.05, 0.2)), shares=int(likes * r.uniform(0.02, 0.12)),
                saves=int(likes * r.uniform(0.02, 0.15)), clicks=int(views * r.uniform(0.005, 0.03)),
            )
        return out

    def account_metrics(self, conn: Connection) -> dict:
        created = int(conn.credentials.get("created", time.time()))
        days = max(0.0, (time.time() - created) / 86400)
        base = _rng(conn.external_id).randint(300, 3000)
        return {"followers": int(base + days * 14 + (time.time() % 3600) / 600)}

    def fetch_inbox(self, conn: Connection, post_external_ids: list[str]) -> list[IncomingItem]:
        # One new item every 3 minutes of wall time, at most 5 per sync.
        bucket_now = int(time.time() // 180)
        last = int(conn.state.get("bucket", bucket_now - 2))
        items: list[IncomingItem] = []
        for b in range(max(last + 1, bucket_now - 4), bucket_now + 1):
            r = _rng(conn.external_id, b)
            name = r.choice(NAMES)
            handle = "@" + name.split()[0].lower() + str(r.randint(1, 99))
            if post_external_ids and r.random() < 0.6:
                post = r.choice(post_external_ids)
                items.append(IncomingItem(
                    kind="comment", external_id=f"dc_{conn.external_id}_{b}", text=r.choice(SAMPLE_COMMENTS),
                    author_name=name, author_handle=handle, author_external_id=handle,
                    thread_key=f"post:{post}", parent_external_id=post, post_external_id=post,
                    received_at=datetime.fromtimestamp(b * 180, timezone.utc),
                ))
            else:
                items.append(IncomingItem(
                    kind="message", external_id=f"dm_{conn.external_id}_{b}", text=r.choice(SAMPLE_MESSAGES),
                    author_name=name, author_handle=handle, author_external_id=handle,
                    thread_key=f"dm:{handle}", received_at=datetime.fromtimestamp(b * 180, timezone.utc),
                ))
        conn.state["bucket"] = bucket_now
        return items

    def reply(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return f"dr_{int(time.time())}_{random.randint(1000, 9999)}"

    def send_private(self, conn: Connection, item: IncomingItem, text: str) -> str:
        return f"dp_{int(time.time())}_{random.randint(1000, 9999)}"
