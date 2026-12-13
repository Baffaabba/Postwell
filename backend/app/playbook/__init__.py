"""Hooks and best practices, built in.

This is the knowledge the app uses when no AI is set up, and the content of the
Playbook screen. Everything is plain data so it is easy to read, change and translate.
"""
from __future__ import annotations

import random
import re

from .content import (  # noqa: F401
    HOOK_STYLES,
    PLATFORM_TIPS,
    POST_FORMULAS,
    REPLY_STARTERS,
    TEXT_RULES,
    VIDEO_RULES,
    WEAK_OPENERS,
)


def _clean_topic(topic: str) -> str:
    topic = (topic or "").strip().rstrip(".!?")
    return topic or "your product"


def fill_hooks(topic: str, kind: str = "hooks", platform: str = "general", count: int = 8) -> list[str]:
    """Fill hook templates with a topic. Used when no AI is set up."""
    t = _clean_topic(topic)
    rng = random.Random(f"{t}|{kind}|{platform}")
    if kind == "hashtags":
        words = [w for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 2][:3]
        base = "".join(w.capitalize() for w in words) or "Shop"
        sets = [
            f"#{base} #SmallBusiness #ShopLocal #NaijaBusiness #{base}Lovers",
            f"#{base} #BuyNigerian #MadeInNigeria #OnlineShopping #{base}Deals",
            f"#{base} #Entrepreneur #SupportSmallBusiness #Kano #Lagos",
        ]
        return sets
    if kind == "ideas":
        ideas = [f.format(topic=t) for f in POST_FORMULAS]
        rng.shuffle(ideas)
        return ideas[:10]
    hooks: list[str] = []
    styles = list(HOOK_STYLES)
    rng.shuffle(styles)
    for style in styles:
        tpl = rng.choice(style["templates"])
        hooks.append(tpl.format(topic=t))
        if len(hooks) >= count:
            break
    if kind == "caption":
        out = []
        for h in hooks[:3]:
            out.append(f"{h}\n\nHere is the one thing most people miss about {t}: keep it simple and show the result.\n\n"
                       f"Send us a message to order, or tap the link in our bio.")
        return out
    if kind == "script":
        h = hooks[0]
        return [
            f"HOOK (0-3s): Say \"{h}\" while showing the finished result. On-screen text: {h}\n"
            f"BODY 1 (3-10s): Show the problem people have before {t}.\n"
            f"BODY 2 (10-20s): Show {t} solving it, close up, no long talk.\n"
            f"BODY 3 (20-30s): One proof: a customer review, a number, or a before and after.\n"
            f"CTA (last 3s): \"Comment 'price' and we'll send it to you.\"\n"
            f"FIRST SHOT: The best looking moment of {t}, moving, filling the frame."
        ]
    if kind == "rewrite":
        return [f"{h}\n\n{topic}" for h in hooks[:3]]
    return hooks


def score_hook(text: str, platform: str = "general") -> dict:
    """Give a first line a 0 to 100 score with plain tips. A quick check, not a promise."""
    text = (text or "").strip()
    first = text.splitlines()[0].strip() if text else ""
    words = re.findall(r"[\w'₦$%]+", first)
    lower = first.lower()
    checks: list[dict] = []

    def check(ok: bool, label: str, tip: str, weight: int) -> None:
        checks.append({"ok": ok, "label": label, "tip": "" if ok else tip, "weight": weight})

    n = len(words)
    check(0 < n <= 12, "Short enough to read in a second",
          f"Your first line has {n} words. Aim for 12 or fewer.", 20)
    check(not any(lower.startswith(w) for w in WEAK_OPENERS), "Gets to the point",
          "Skip greetings and 'in this video'. Start with the result, the problem or a bold line.", 20)
    check(bool(re.search(r"\byou(r|'re)?\b", lower)), "Talks to the viewer",
          "Use 'you' or 'your' so the reader feels it is about them.", 10)
    check(bool(re.search(r"\d|₦|\$|%", first)), "Has a number or something specific",
          "Add a number, price, time or result. Specific beats vague.", 15)
    curiosity = ("why", "how", "secret", "mistake", "nobody", "stop", "never", "truth", "before", "don't", "wrong",
                 "this is", "what happens", "?")
    check(any(c in lower for c in curiosity), "Makes people curious",
          "Open a question in their mind: a mistake, a why, a before and after, or a question.", 15)
    caps_words = [w for w in words if len(w) > 2 and w.isupper()]
    check(len(caps_words) <= 2, "Not shouting", "Too many CAPITAL words reads like spam.", 5)
    check(not re.match(r"^[^\w₦$]", first or "a"), "Starts with words, not symbols",
          "Start with words. Emojis and symbols first get skipped.", 5)
    tips = PLATFORM_TIPS.get(platform, {})
    preview = tips.get("preview_chars")
    if preview:
        check(len(first) <= preview, f"Fits before the 'more' cut on {tips.get('name', platform)}",
              f"Only about {preview} characters show before people tap more. Yours is {len(first)}.", 10)
    total = sum(c["weight"] for c in checks)
    got = sum(c["weight"] for c in checks if c["ok"])
    score = round(100 * got / total) if total and first else 0
    verdict = "Strong" if score >= 80 else "Good" if score >= 60 else "Needs work"
    return {"score": score, "verdict": verdict, "first_line": first, "checks": checks}


def guide() -> dict:
    return {
        "hook_styles": HOOK_STYLES,
        "video_rules": VIDEO_RULES,
        "text_rules": TEXT_RULES,
        "platforms": PLATFORM_TIPS,
        "post_formulas": POST_FORMULAS,
        "reply_starters": REPLY_STARTERS,
    }
