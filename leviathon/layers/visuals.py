"""Layer 3: Visuals, 3D Animation Scene Rendering & Caption Assembly."""
from pathlib import Path

from .. import assemble, router, skill_director, skills, videogen

ANIMATION_STYLES = [
    {"id": "claymation", "label": "Claymation (Stop-Motion 12fps)", "desc": "Hand-sculpted plasticine clay, subtle fingerprint ridges, physical tabletop stage & stepped 12fps motion"},
    {"id": "anime", "label": "Anime (Japanese 2D Cel)", "desc": "Fine dark-brown ink outlines, crisp two-tone cel shading & painterly gouache backgrounds"},
    {"id": "pixel_art", "label": "Pixel Art (16-Bit Retro)", "desc": "Crisp aliased square pixel grid, 1-pixel sprite outlines, stepped dithering & synthwave night palette"},
    {"id": "flat_vector", "label": "Flat Vector (2D Geometric)", "desc": "Razor-sharp lineless 2D geometric shapes, solid color fills, minimal flat shadow planes & 24fps puppet motion"},
    {"id": "comic_book", "label": "Comic Book (Pop-Art Ink)", "desc": "Bold black India-ink outlines, spot-blacks, crosshatching & Ben-Day halftone dot shading"},
    {"id": "3d_animation", "label": "3D Animation (Theatrical CGI)", "desc": "Polished Pixar-grade stylized 3D forms, subsurface-scattered skin, fabric shaders & 24fps PBR lighting"},
    {"id": "cartoon", "label": "Cartoon (2D TV Cel)", "desc": "Vibrant Western 2D TV cartoon, thick uniform black outlines & saturated flat cel fills"},
    {"id": "retro_low_poly", "label": "Retro Low-Poly (3D Faceted)", "desc": "Crisp lineless flat-shaded triangular & quad polygon facets, hard geometric edges & alpine daylight"},
    {"id": "storybook", "label": "Storybook (Watercolor & Ink)", "desc": "Warm sepia ink & colored-pencil outlines, translucent watercolor washes & cold-press paper grain"},
    {"id": "toy_bricks", "label": "Toy Bricks (Miniature ABS)", "desc": "Glossy interlocking ABS plastic bricks, studded plates, articulated minifigure & macro depth of field"},
]

STYLE_SUFFIXES = {
    "claymation": (
        ", Stop-motion miniature film still on a physical tabletop stage, hand-sculpted plasticine clay, "
        "subtle sculptor fingerprint ridges, matte-waxy clay texture, warm 4000K directional studio key light, "
        "Kodak Vision3 250D film look, crisp tactile micro-contrast, zero glossy CGI, zero text, zero watermark"
    ),
    "anime": (
        ", Japanese 2D animated film still, fine dark-brown ink outlines, crisp two-tone cel shading on subjects, "
        "painterly gouache background brushwork, sunlit atmospheric depth, zero clay texture, zero 3D CGI blur, zero text"
    ),
    "pixel_art": (
        ", 16-bit retro game scene on a crisp aliased square pixel grid, dark one-pixel sprite outlines, "
        "stepped pixel-cluster shading, subtle dithering, synthwave indigo-cyan-magenta lighting, zero anti-aliasing smear, zero text"
    ),
    "flat_vector": (
        ", Lineless 2D flat vector illustration, razor-sharp geometric shapes, smooth solid color fills, "
        "minimal flat shadow planes, clean modern color-blocked studio palette, zero outlines, zero gradients, zero text"
    ),
    "comic_book": (
        ", Bold vintage American pop-art comic book print, variable black India-ink outlines, solid spot-blacks, "
        "ink crosshatching, Ben-Day halftone dot shading, punchy graphic contrast, zero speech bubbles, zero text"
    ),
    "3d_animation": (
        ", Polished theatrical 3D CGI animated film still, smooth stylized 3D forms, subsurface-scattered skin, "
        "woven fabric shaders, rich PBR lighting, warm global illumination, subtle cinematic depth of field, zero clay texture, zero text"
    ),
    "cartoon": (
        ", Vibrant Western 2D TV cartoon style, bold uniform black outlines, simplified rounded shapes, "
        "saturated flat cel shading, expressive staging, crisp oval contact shadows, zero 3D shading, zero text"
    ),
    "retro_low_poly": (
        ", Retro low-poly 3D style, crisp lineless flat-shaded triangular and quad polygon facets, "
        "hard geometric edges, angular blocky volumes, crisp directional facet lighting, zero smooth subdivision, zero text"
    ),
    "storybook": (
        ", Hand-painted storybook illustration, delicate warm-sepia ink and colored-pencil outlines, "
        "translucent watercolor washes, soft pigment bleeds, visible cold-press paper grain, golden-hour warmth, zero text"
    ),
    "toy_bricks": (
        ", Miniature toy-bricks construction, glossy interlocking ABS plastic bricks, raised cylindrical studded plates, "
        "articulated plastic minifigure proportions, macro cinema depth of field, bright daylight specular highlights, zero text"
    ),
    "none": "",
}

MOTION_SUFFIXES = {
    "claymation": ", crisp stepped 12-fps stop-motion cadence on twos, zero motion blur, rigid sculpted clay volumes, grounded contact shadows, multi-plane tabletop parallax",
    "anime": ", Japanese 2D cel animation on twos (12 fps) over smooth 24-fps multi-plane painted background pan, zero 3D CGI blur",
    "pixel_art": ", crisp stepped 8-to-10 fps sprite animation, strict pixel-grid alignment, multi-layer arcade parallax, zero sub-pixel smear",
    "flat_vector": ", smooth 24-fps lineless 2D vector puppet animation, crisp graphic parallax planes, zero motion blur",
    "comic_book": ", hand-inked 12-fps animation on twos, stable Ben-Day halftone dots locked to surfaces, layered comic parallax",
    "3d_animation": ", fluid 24-fps theatrical 3D CGI motion, natural weight transfer, rich PBR lighting, smooth 3D depth parallax",
    "cartoon": ", snappy 12-to-24 fps digital ink-and-paint 2D cel animation, bold uniform black outlines, zero motion blur",
    "retro_low_poly": ", clean 24-fps rigid skeletal low-poly motion, crisp per-polygon facet lighting, zero smooth mesh deformation",
    "storybook": ", gentle 12-fps hand-painted watercolor-and-ink motion on twos, calm paper grain without boiling flicker",
    "toy_bricks": ", smooth 24-fps macro toy-brick animation, crisp rigid mechanical articulation, shallow macro bokeh parallax",
    "none": "",
}

_STYLE_ALIASES = {
    "cartoon_2d": "cartoon",
    "comic_noir": "comic_book",
    "explainer_hud": "flat_vector",
    "motion_graphics": "3d_animation",
    "kinetic_typography": "flat_vector",
    "cinematic": "3d_animation",
}


def normalize_style(style_preset: str) -> str:
    s = str(style_preset or "3d_animation").strip().lower()
    s = _STYLE_ALIASES.get(s, s)
    return s if s in STYLE_SUFFIXES else "3d_animation"


def styled_scenes(scenes: list, style_preset: str = "3d_animation") -> list:
    """Return a copy of scenes with cohesive image & motion style cues appended."""
    preset = "none" if style_preset == "none" else normalize_style(style_preset)
    img_suf = STYLE_SUFFIXES.get(preset, "")
    mot_suf = MOTION_SUFFIXES.get(preset, "")
    out = []
    for s in scenes:
        sc = dict(s)
        sc["style_preset"] = preset
        p = str(sc.get("prompt") or "").strip()
        ip = str(sc.get("image_prompt") or p).strip()
        if img_suf:
            if ip and img_suf.strip(", ")[:14].lower() not in ip.lower():
                sc["image_prompt"] = ip + img_suf
            if p and mot_suf:
                if img_suf.strip(", ")[:14].lower() not in p.lower():
                    sc["prompt"] = p + img_suf + mot_suf
            elif p and img_suf.strip(", ")[:14].lower() not in p.lower():
                sc["prompt"] = p + img_suf
        out.append(sc)
    return out


def generate_assets(scenes: list, job_dir: Path, aspect: str = "9:16", engine: str = "auto",
                    style_preset: str = "", on_progress=None, voiceovers: list | None = None,
                    video_skill: str = "", story_seed: str = "", script: dict | None = None,
                    words: list | None = None, master_wav: str = "", model_override: str = "") -> dict:
    """Layer 3A: Route to Remotion 3D Cartoon World, PyCairo 2D Skills, or AI key-art/video.

    Fixes vs original Leviathon:
    - Respects each skill's declared `visual_engine` instead of hijacking every skill into PyCairo `skill_2d`.
    - Adds first-class `remotion_3d` routing returning a ready-to-publish `final_mp4`.
    """
    rec = router.recommend_for_layer("visuals")
    sel = rec.get("selected") or {}
    cfg = rec.get("override") or {}
    caller_auto = (not engine or engine == "auto")
    raw_preset = style_preset if style_preset != "" else (cfg.get("style_preset") or "3d_animation")
    norm_skill = skills.normalize_skill_id(video_skill or raw_preset)
    sk = skills.get_skill(norm_skill) if norm_skill else None
    skill_engine = str(sk.get("visual_engine") or "").strip() if sk else ""

    resolved_engine = engine if not caller_auto else (skill_engine or sel.get("engine") or "auto")
    if resolved_engine == "motion":
        resolved_engine = "hyperframes"
    resolved_model = sel.get("model") or "" if resolved_engine == sel.get("engine") else ""

    if resolved_engine == "remotion_3d":
        from ..remotion_3d import renderer as remotion_renderer
        return remotion_renderer.render_episode(
            script=script or {"title": story_seed or "Cartoon 3D Short", "scenes": scenes},
            words=words or [],
            voiceovers=voiceovers or [],
            job_dir=job_dir,
            aspect=aspect,
            model_override=model_override,
            master_wav=master_wav,
            on_progress=on_progress,
        )

    if resolved_engine == "skill_2d":
        sid = norm_skill or "horror_cutout_studio"
        assets = skill_director.render_all(
            scenes,
            job_dir,
            skill_id=sid,
            aspect=aspect,
            voiceovers=voiceovers,
            story_seed=story_seed or sid,
            on_progress=on_progress,
        )
        return {
            "assets": assets,
            "engine": "skill_2d",
            "model": f"skill-2d:{sid}",
            "style_preset": sid,
        }

    preset = "none" if raw_preset == "none" else normalize_style(raw_preset)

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
                 captions: bool = True, sfx_preset: str = "cinematic_sfx") -> dict:
    """Layer 3B: Assemble scenes, voiceover audio, hook badge, SFX, and captions into MP4."""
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
        sfx_preset=sfx_preset,
    )
