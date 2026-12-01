"""Layer 3: Visuals, 3D Animation Scene Rendering & Caption Assembly."""
from pathlib import Path

from .. import assemble, router, videogen

STYLE_SUFFIXES = {
    "3d_animation": ", Pixar/Blender 3D stylized CGI animation, volumetric lighting, rich colors, crisp silhouette",
    "cinematic": ", photorealistic 8k cinema camera, dramatic lighting, shallow depth of field",
    "anime": ", high-budget anime film style, dynamic framing, atmospheric lighting",
    "motion_graphics": ", clean sleek dark-mode 3D motion graphics, studio rim light",
    "none": "",
}


def styled_scenes(scenes: list, style_preset: str = "3d_animation") -> list:
    """Return a copy of scenes with optional cohesive visual style cue appended to prompts."""
    suf = STYLE_SUFFIXES.get(style_preset or "none", "")
    if not suf:
        return [dict(s) for s in scenes]
    out = []
    for s in scenes:
        sc = dict(s)
        p = str(sc.get("prompt") or "").strip()
        ip = str(sc.get("image_prompt") or p).strip()
        if p and suf.strip(", ")[:12].lower() not in p.lower():
            sc["prompt"] = p + suf
        if ip and suf.strip(", ")[:12].lower() not in ip.lower():
            sc["image_prompt"] = ip + suf
        out.append(sc)
    return out


def generate_assets(scenes: list, job_dir: Path, aspect: str = "9:16", engine: str = "auto",
                    style_preset: str = "", on_progress=None) -> dict:
    """Layer 3A: Generate scene video clips or 3D/stylized key-art images."""
    rec = router.recommend_for_layer("visuals")
    sel = rec.get("selected") or {}
    cfg = rec.get("override") or {}
    resolved_engine = engine if (engine and engine != "auto") else (sel.get("engine") or "auto")
    resolved_model = sel.get("model") or "" if resolved_engine == sel.get("engine") else ""
    preset = style_preset if style_preset != "" else (cfg.get("style_preset") or "3d_animation")
    if preset == "motion_graphics" and (not engine or engine == "auto"):
        resolved_engine = "motion"
        resolved_model = "motionfx-24fps"

    prepared = styled_scenes(scenes, style_preset=preset)
    assets = videogen.generate_all(
        prepared,
        job_dir,
        on_progress=on_progress,
        aspect=aspect,
        engine=resolved_engine,
        model_override=resolved_model,
    )
    return {
        "assets": assets,
        "engine": resolved_engine,
        "model": resolved_model or resolved_engine,
        "style_preset": preset,
    }


def render_video(assets: list, voiceovers: list, words: list, out_path: Path, style: str = "bounce",
                 hook: str = "", duration: float | None = None, aspect: str = "9:16",
                 captions: bool = True) -> dict:
    """Layer 3B: Assemble scenes, voiceover audio, hook badge, and captions into MP4."""
    return assemble.assemble(
        assets,
        voiceovers,
        words,
        out_path,
        style=style,
        hook=hook,
        duration=duration,
        aspect=aspect,
        captions=captions,
    )
