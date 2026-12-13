"""Optional AI help: reply drafts, captions, hooks and scripts.

Works with any server that speaks the OpenAI style /chat/completions API. That covers
free and cheap options such as Groq, OpenRouter, Google's OpenAI compatible endpoint,
and a local Ollama on your own computer. When no AI is set, the app falls back to the
built-in hook library so every screen still works.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AISettings, InboxItem, Workspace
from ..playbook import PLATFORM_TIPS, fill_hooks
from ..security import decrypt_str


class AIError(Exception):
    pass


@dataclass
class AIConfig:
    base_url: str
    model: str
    api_key: str
    tone: str
    extra: str
    max_chars: int
    escalate: list[str]

    @property
    def ready(self) -> bool:
        return bool(self.base_url and self.model)


def get_ai_settings(db: Session, workspace_id: int) -> AISettings:
    row = db.scalar(select(AISettings).where(AISettings.workspace_id == workspace_id))
    if not row:
        row = AISettings(workspace_id=workspace_id)
        db.add(row)
        db.flush()
    return row


def config_for(db: Session, workspace_id: int) -> AIConfig:
    s = get_settings()
    row = get_ai_settings(db, workspace_id)
    return AIConfig(
        base_url=(row.base_url or s.ai_base_url).rstrip("/") if row.enabled else "",
        model=(row.model or s.ai_model) if row.enabled else "",
        api_key=decrypt_str(row.api_key_enc) or s.ai_api_key,
        tone=row.tone or "friendly, short and clear",
        extra=row.extra_instructions or "",
        max_chars=row.max_reply_chars or 400,
        escalate=list(row.escalate_intents or []),
    )


def chat(cfg: AIConfig, system: str, user: str, temperature: float = 0.6, max_tokens: int = 800) -> str:
    if not cfg.ready:
        raise AIError("AI is not set up. Add it in Settings > AI.")
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    body = {"model": cfg.model, "temperature": temperature, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    try:
        r = httpx.post(f"{cfg.base_url}/chat/completions", headers=headers, json=body, timeout=90)
    except httpx.HTTPError as exc:
        raise AIError(f"Could not reach the AI server: {exc}") from exc
    if r.status_code >= 400:
        raise AIError(f"AI server error {r.status_code}: {r.text[:300]}")
    try:
        return r.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError) as exc:
        raise AIError("The AI server sent an answer this app could not read") from exc


def _json_from(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise AIError("The AI did not answer in the expected format")
    try:
        return json.loads(m.group(0))
    except ValueError as exc:
        raise AIError("The AI did not answer in the expected format") from exc


# ------------------------------------------------------------------ replies

REPLY_SYSTEM = """You answer customers for a business on social media.
Business facts (only use these, never invent prices, stock or promises):
{profile}

Rules:
- Tone: {tone}.
- Reply in the same language the customer used (English, Hausa, Pidgin, Yoruba, Igbo, French or any other).
- Keep it under {max_chars} characters. No hashtags. At most one emoji.
- If the answer is not in the business facts, say a team member will reply soon. Do not guess.
- Public comments: never share private details; invite the person to send a direct message for orders.
{extra}
Answer only with JSON: {{"reply": "...", "intent": "price|order|delivery|availability|complaint|refund|praise|question|greeting|spam|other", "sentiment": "positive|neutral|negative", "confident": true|false}}"""


def draft_reply(db: Session, ws: Workspace, item: InboxItem, history: list[InboxItem]) -> dict:
    cfg = config_for(db, ws.id)
    convo = "\n".join(
        f"{'Business' if h.is_outgoing else (h.author_name or 'Customer')}: {h.text}" for h in history[-8:]
    )
    where = "a public comment" if item.kind == "comment" else "a private message"
    user = (f"Channel: {item.account.provider if item.account else ''}. This is {where}.\n"
            f"Earlier messages:\n{convo or '(none)'}\n\nNew message from {item.author_name or 'a customer'}:\n{item.text}")
    system = REPLY_SYSTEM.format(profile=ws.business_profile or "(no business facts given yet)", tone=cfg.tone,
                                 max_chars=cfg.max_chars, extra=cfg.extra)
    data = _json_from(chat(cfg, system, user, temperature=0.4, max_tokens=500))
    reply = str(data.get("reply", "")).strip()[: cfg.max_chars + 100]
    if not reply:
        raise AIError("The AI gave an empty reply")
    return {"reply": reply, "intent": str(data.get("intent", "other")), "sentiment": str(data.get("sentiment", "")),
            "confident": bool(data.get("confident", False)), "escalate_intents": cfg.escalate}


# ------------------------------------------------------------------ content help

CONTENT_SYSTEM = """You help a small business write social media content.
Business facts: {profile}
Write in plain, simple words. No em dashes. Sound like a real person, not an ad.
Platform: {platform}. Platform tips: {tips}
{extra}"""

KIND_PROMPTS = {
    "hooks": "Write 8 different opening hooks (first line of a post or first spoken line of a video) about: {topic}. "
             "Use different styles: question, bold claim, number list, mistake, story, before and after, curiosity, "
             'direct call-out. Each under 15 words. Answer only with JSON: {{"items": ["...", "..."]}}',
    "caption": "Write 3 complete captions about: {topic}. Each starts with a strong hook line, gives one useful idea, "
               'and ends with one clear call to action. Answer only with JSON: {{"items": ["...", "..."]}}',
    "script": "Write a short vertical video script (20 to 40 seconds) about: {topic}. Include: HOOK (0-3s, spoken line "
              "and on-screen text), 3 short BODY beats, and a CTA. Also suggest the first shot. "
              'Answer only with JSON: {{"items": ["full script as one text"]}}',
    "hashtags": "Suggest 3 sets of hashtags for: {topic}. Mix 2 broad, 3 niche and 1 local or brand tag per set. "
                'Answer only with JSON: {{"items": ["#a #b ...", "..."]}}',
    "ideas": "Give 10 post ideas for the next two weeks about: {topic}. Mix teach, show, prove and sell posts. "
             'One line each. Answer only with JSON: {{"items": ["...", "..."]}}',
    "rewrite": "Rewrite this post so it fits {platform} and opens with a stronger hook. Keep the meaning. "
               'Give 3 versions. Post: {topic}. Answer only with JSON: {{"items": ["...", "..."]}}',
}


def generate(db: Session, ws: Workspace, kind: str, topic: str, platform: str = "general") -> dict:
    if kind not in KIND_PROMPTS:
        raise AIError(f"Unknown kind: {kind}")
    cfg = config_for(db, ws.id)
    if not cfg.ready:
        return {"items": fill_hooks(topic, kind, platform), "source": "library"}
    system = CONTENT_SYSTEM.format(profile=ws.business_profile or "(not given)", platform=platform,
                                   tips="; ".join(PLATFORM_TIPS.get(platform, {}).get("tips", [])[:4]), extra=cfg.extra)
    data = _json_from(chat(cfg, system, KIND_PROMPTS[kind].format(topic=topic, platform=platform),
                           temperature=0.8, max_tokens=1500))
    items = [str(i).strip() for i in data.get("items", []) if str(i).strip()]
    return {"items": items, "source": "ai"}


def test_connection(cfg: AIConfig) -> str:
    return chat(cfg, "Answer in five words or fewer.", "Say hello.", max_tokens=20)
