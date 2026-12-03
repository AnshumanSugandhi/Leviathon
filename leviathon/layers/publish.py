"""Layer 5: YouTube & Social Publish SEO Optimizer (fast titles, chapters, descriptions & tags)."""
import re

from studio import brain

from .. import router

SEO_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tagline": {"type": "STRING"},
        "title": {"type": "STRING"},
        "description": {"type": "STRING"},
        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["tagline", "title", "description", "hashtags"],
}


def _chapter_lines(scenes: list, durations: list[float] | None = None) -> str:
    """Format YouTube 00:00 chapter markers from scene beats."""
    lines, cur = [], 0.0
    for i, s in enumerate(scenes or []):
        d = float(durations[i]) if durations and i < len(durations) else float(s.get("duration") or 5)
        ch = str(s.get("chapter") or "").strip()
        if i == 0 and not ch:
            ch = "Intro"
        if ch:
            mm, ss = divmod(max(0, int(round(cur))), 60)
            lines.append(f"{mm:02d}:{ss:02d} {ch}")
        cur += d
    return "\n".join(lines) if len(lines) >= 2 else ""


def optimize_seo(topic: str, title: str, description: str, scenes: list,
                 durations: list[float] | None = None, aspect: str = "9:16", lang: str = "en",
                 model_override: str = "", transcript: str = "") -> dict:
    """Layer 5: Generate high-CTR tagline, title, description (+ chapters for 16:9) & SEO tags."""
    chapters = _chapter_lines(scenes, durations) if aspect == "16:9" else ""
    tr_snip = brain._safe(transcript, 1400) if transcript else ""
    try:
        prompt = f"""You are a YouTube growth & SEO specialist optimizing metadata in "{brain._safe(lang, 20)}".
Topic / Context: {brain._safe(topic, 300)}
Draft title: {brain._safe(title, 120)}
Draft summary: {brain._safe(description, 400)}
{f"Spoken video transcript: {tr_snip}" if tr_snip else ""}
Format: {"YouTube 16:9 video" if aspect == "16:9" else "YouTube Short / Reels / TikTok"}

Return ONE JSON object:
- tagline: 1 punchy curiosity-hook tagline / pinned comment line (<= 95 characters).
- title: high-CTR clickable title (strictly <= 90 characters, no clickbait lies, preserve meaning).
- description: 2-3 punchy SEO sentences naturally including core keywords and an engagement CTA.
- hashtags: 10 high-signal search tags/keywords (plain words/phrases without #).
"""
        out, model, prov, tokens = router.call_layer_text("seo", prompt, SEO_SCHEMA, usage_label="Layer 5 · SEO", temperature=0.3, model_override=model_override)
        final_tag = brain._text(out.get("tagline") or "", 110)
        final_title = brain._text(out.get("title") or title, 95)
        final_desc = brain._text(out.get("description") or description, 1400)
        tags = [re.sub(r"^#+", "", brain._text(h, 35)) for h in (out.get("hashtags") or []) if h][:12]
        if chapters:
            final_desc = (final_desc + "\n\nChapters:\n" + chapters).strip()
        return {
            "tagline": final_tag,
            "title": final_title or title,
            "description": final_desc,
            "hashtags": tags,
            "model": model,
            "provider": prov,
            "tokens": tokens,
        }
    except Exception:  # noqa: BLE001 - never fail finishing a video because SEO polish errored
        desc = description or (f"{tr_snip[:240]}..." if tr_snip else "")
        if chapters and "Chapters:" not in desc:
            desc = (desc + "\n\nChapters:\n" + chapters).strip()
        words = [re.sub(r"[^\w]", "", w.lower()) for w in (topic or title or tr_snip).split()]
        fallback_tags = list(dict.fromkeys([w for w in words if len(w) > 3]))[:8]
        return {"tagline": title[:90] if title else "", "title": title, "description": desc, "hashtags": fallback_tags, "model": None, "provider": None, "tokens": 0}
