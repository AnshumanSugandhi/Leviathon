"""Layer 5: YouTube Shorts & Instagram Reels SEO / Caption Pack driven by active publish skills."""
from __future__ import annotations

from typing import Any

from ..core.llm import call_json_llm
from ..skills.registry import compose_layer_instructions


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
    try:
        out, model, provider, tokens = call_json_llm("seo", prompt, temperature=0.35, max_tokens=1600)
        return {"pack": out, "model": model, "provider": provider, "tokens": tokens}
    except Exception:
        return {
            "pack": {
                "youtube": {"title": script.get("title", topic), "description": script.get("description", ""), "tags": script.get("hashtags", [])},
                "instagram": {"first_line": script.get("title", topic), "caption": script.get("description", ""), "hashtags": (script.get("hashtags") or [])[:3]},
                "pinned_comment": "",
            },
            "model": "fallback",
            "provider": "local",
            "tokens": 0,
        }
