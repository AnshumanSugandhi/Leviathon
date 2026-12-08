"""Layer 5: YouTube Shorts & Instagram Reels SEO / Caption Pack driven by active publish skills."""
from __future__ import annotations

import re
from typing import Any

from ..core.llm import call_json_llm
from ..skills.registry import compose_layer_instructions
from .story import strip_ai_slop


def _clean_tag(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", str(raw or "").lstrip("#")).lower()[:30]


def sanitize_publish_pack(pack: dict[str, Any], fallback_title: str = "") -> dict[str, Any]:
    yt = dict(pack.get("youtube") or {}) if isinstance(pack.get("youtube"), dict) else {}
    ig = dict(pack.get("instagram") or {}) if isinstance(pack.get("instagram"), dict) else {}

    yt_title = strip_ai_slop(str(yt.get("title") or fallback_title or ""))[:70]
    yt_desc = strip_ai_slop(str(yt.get("description") or ""))[:400]
    yt_tags = [_clean_tag(t) for t in (yt.get("tags") or [])]
    yt_tags = [t for t in yt_tags if t][:10]

    ig_first = strip_ai_slop(str(ig.get("first_line") or yt_title or fallback_title or ""))[:140]
    ig_cap = strip_ai_slop(str(ig.get("caption") or ""))[:600]
    ig_tags = [_clean_tag(t) for t in (ig.get("hashtags") or [])]
    ig_tags = [t for t in ig_tags if t][:5]

    pinned = strip_ai_slop(str(pack.get("pinned_comment") or ""))[:220]
    return {
        "youtube": {"title": yt_title, "description": yt_desc, "tags": yt_tags},
        "instagram": {"first_line": ig_first, "caption": ig_cap, "hashtags": ig_tags},
        "pinned_comment": pinned,
    }


def optimize_publish_pack(
    topic: str,
    script: dict[str, Any],
    lang: str = "hinglish",
    skill_ids: list[str] | None = None,
) -> dict[str, Any]:
    publish_skills = compose_layer_instructions(
        skill_ids or ["youtube_publishing", "ig_reel"],
        layer="publish",
    )
    prompt = f"""Generate a ready-to-post YouTube Shorts + Instagram Reels publishing pack in language "{lang}".
Topic: {topic}
Draft Title: {script.get("title", "")}
Draft Summary: {script.get("description", "")}

ACTIVE PUBLISHING SKILLS:
{publish_skills}

Rules: Write crisp, natural human phrasing. ZERO em-dashes, ZERO AI buzzwords (no delve, unleash, unlock, elevate, game-changer, tapestry).
Return ONE JSON object:
{{
  "youtube": {{
    "title": "<= 70 chars high-CTR truthful title",
    "description": "2-3 punchy SEO lines + CTA",
    "tags": ["10 search keywords without #"]
  }},
  "instagram": {{
    "first_line": "scroll-stopping line surviving the ...more cut",
    "caption": "natural human body + single ask (no AI slop, no em-dashes)",
    "hashtags": ["3-5 focused hashtags without #"]
  }},
  "pinned_comment": "1 engaging comment to spark replies"
}}
"""
    fallback_title = str(script.get("title") or topic or "")[:70]
    try:
        out, model, provider, tokens = call_json_llm("seo", prompt, temperature=0.35, max_tokens=1600)
        return {"pack": sanitize_publish_pack(out, fallback_title=fallback_title), "model": model, "provider": provider, "tokens": tokens}
    except Exception:
        fallback = sanitize_publish_pack(
            {
                "youtube": {"title": script.get("title", topic), "description": script.get("description", ""), "tags": script.get("hashtags", [])},
                "instagram": {"first_line": script.get("title", topic), "caption": script.get("description", ""), "hashtags": (script.get("hashtags") or [])[:3]},
                "pinned_comment": "",
            },
            fallback_title=fallback_title,
        )
        return {"pack": fallback, "model": "fallback", "provider": "local", "tokens": 0}
