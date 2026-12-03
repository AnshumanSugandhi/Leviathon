"""Selectable 2D Video Production Skills pairing Story Blueprint + Voice Style + PyCairo Engine."""

VIDEO_SKILLS = [
    {
        "id": "horror_cutout_studio",
        "name": "Manish Tech 2D Horror Studio",
        "badge": "Cutout Puppet · 30fps",
        "desc": "Full-body 3/4 ink-outlined cutout puppets with unique Cast DNA, textured Indian rooms, swinging lanterns, diyas, ghost/villain faces & 30fps audio lip-sync.",
        "visual_style": "horror_cutout_studio",
        "visual_engine": "skill_2d",
        "voice_style": "suspense",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Pure 2D Full-Body Horror Cutout Studio:\n"
            "- Write an atmospheric suspense story with concrete physical actions per scene (walking into kitchen/courtyard/bedroom, holding a lantern or phone, opening a door, confrontation).\n"
            "- Keep dialogue woven cleanly into single-narrator lines without bracketed audio tags.\n"
            "- Give each scene vivid action cues (character posture, prop, room lighting, twist beat) so the 2D puppet rig acts every sentence."
        ),
    },
    {
        "id": "lineless_dark_mystery",
        "name": "Lineless Dark Cinema Mystery",
        "badge": "Lineless 2D · 30fps",
        "desc": "Flat-vector lineless characters inside dark spotlight vignettes, night windows with glowing eyes, close-up hand/clock inserts & smooth 30fps lip-sync.",
        "visual_style": "lineless_dark_mystery",
        "visual_engine": "skill_2d",
        "voice_style": "suspense",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Lineless Dark Mystery Cinema:\n"
            "- Structure as escalating mystery clues (unsettling sound -> eerie observation -> midnight reveal -> unforgettable twist).\n"
            "- Include tactile sensory cues (ticking clock, flickering bulb, cold draft, hand gripping object) every 2-4 seconds."
        ),
    },
    {
        "id": "mythology_cosmos_2d",
        "name": "Mythology, Serpents & Folklore 2D",
        "badge": "Mythic 2D · 30fps",
        "desc": "Sacred moonlit temple colonnades, glowing-eyed coiling serpent silhouettes, drifting golden embers, sage narrator puppets & dramatic lightning reveals.",
        "visual_style": "mythology_cosmos_2d",
        "visual_engine": "skill_2d",
        "voice_style": "storyteller",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "hook_banner": True,
        "story_prompt": (
            "Skill Template — Mythology & Folklore Illustrated Story:\n"
            "- Open with a gripping ancient legend or forbidden secret, escalate across sacred shrines/creatures/realms, and deliver an awe-inspiring reveal.\n"
            "- Use concrete mythic visual cues in each scene prompt (coiling serpent, stone temple pillars, sacred flame/diya, moonlit mist, sage narrator)."
        ),
    },
    {
        "id": "explainer_presenter_2d",
        "name": "Tech & AI Studio Explainer",
        "badge": "Explainer Studio · 30fps",
        "desc": "Dark obsidian studio deck with animated waveforms, bar charts, step tracker cards & a 30fps lip-synced 2D host puppet explaining each step.",
        "visual_style": "explainer_presenter_2d",
        "visual_engine": "skill_2d",
        "voice_style": "hype_shorts",
        "sfx_preset": "ui_pops",
        "caption_style": "bounce",
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — High-Retention Tech & Explainer Host:\n"
            "- Structure scenes as progressive steps (01 Hook Question -> 02 Core Mechanism -> 03 How It Works -> 04 Proof/Comparison -> 05 Takeaway).\n"
            "- Keep `chapter` titles short (2-3 uppercase words) and `voiceover` punchy (~12-18 words/scene)."
        ),
    },
    {
        "id": "storytime_cartoon_2d",
        "name": "Daytime 2D Storytime & Comedy",
        "badge": "Daytime 2D · 30fps",
        "desc": "Bright sunlit rooms, lively ink-outlined 2D characters walking, sitting & conversing with comedic expressions, warm palettes & bounce captions.",
        "visual_style": "storytime_cartoon_2d",
        "visual_engine": "skill_2d",
        "voice_style": "comic",
        "sfx_preset": "cartoon_fx",
        "caption_style": "bounce",
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Daytime Animated Storytime:\n"
            "- Open mid-action with a relatable everyday situation, snappy dialogue beats, and a funny or clever twist.\n"
            "- Describe visible character interactions in bright everyday rooms (kitchen, dining table, courtyard)."
        ),
    },
    {
        "id": "true_crime_dossier",
        "name": "Midnight Noir & Casefile Doc",
        "badge": "Noir Doc · 30fps",
        "desc": "Smoky midnight dossier study, sepia evidence photo frames, ticking pendulum clock, clue shockwave rings & calm authoritative 30fps narrator.",
        "visual_style": "true_crime_dossier",
        "visual_engine": "skill_2d",
        "voice_style": "documentary",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "hype",
        "hook_banner": True,
        "story_prompt": (
            "Skill Template — Midnight Casefile Documentary:\n"
            "- Present real-feeling clues chronologically with timestamps/locations, suspect tension, and a sharp evidentiary reveal.\n"
            "- Keep chapters concise and grounded."
        ),
    },
]

_SKILL_MAP = {s["id"]: s for s in VIDEO_SKILLS}
_SKILL_ALIASES = {
    "ai_explainer_hud": "explainer_presenter_2d",
    "cartoon_story": "storytime_cartoon_2d",
    "cosmic_documentary": "mythology_cosmos_2d",
    "viral_fast_cuts": "explainer_presenter_2d",
    "manish_horror": "horror_cutout_studio",
    "cutout_ink": "horror_cutout_studio",
    "lineless_cinema": "lineless_dark_mystery",
    "lineless_vector": "lineless_dark_mystery",
}


def normalize_skill_id(skill_id: str) -> str:
    s = str(skill_id or "").strip().lower()
    s = _SKILL_ALIASES.get(s, s)
    return s if s in _SKILL_MAP else ""


def get_skill(skill_id: str) -> dict | None:
    sid = normalize_skill_id(skill_id)
    return _SKILL_MAP.get(sid) if sid else None
