"""Unified Multi-Skill 2D Puppet & Vector Video Director (PyCairo -> FFmpeg pipe).

Powers all 6 Studio Production Skills using deterministic, zero-watermark,
zero-AI-slideshow 30fps animation synced directly to Layer 2 voiceover audio.
"""
import math
import subprocess
from pathlib import Path

import cairo
import numpy as np

from . import horror_engine as he, skills

RENDER_DIMS = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
    "1:1": (720, 720),
}
STAGE_W = 2800
STAGE_H = 1080


def extract_lipsync(audio_path: Path | None, dur: float, fps: int = 30, has_speech: bool = True) -> list[str]:
    """Extract per-frame mouth states ('closed'|'half'|'open') from voiceover audio via FFmpeg RMS."""
    n_frames = max(1, int(round(max(0.5, float(dur or 4.0)) * fps)))
    if not audio_path or not Path(audio_path).is_file():
        if not has_speech:
            return ["closed"] * n_frames
        return [
            "open" if (i % 11 in (1, 2, 3, 7, 8)) else ("half" if (i % 11 in (0, 4, 6, 9)) else "closed")
            for i in range(n_frames)
        ]

    sr = 16000
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(audio_path),
        "-ac", "1", "-ar", str(sr), "-f", "s16le", "pipe:1",
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or len(r.stdout) < 64:
        return ["closed"] * n_frames

    pcm = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    spf = max(1, int(round(sr / float(fps))))
    rms = np.zeros(n_frames, dtype=np.float32)
    for fi in range(n_frames):
        s0 = fi * spf
        s1 = min(len(pcm), s0 + spf)
        if s1 > s0:
            chunk = pcm[s0:s1]
            rms[fi] = float(np.sqrt(np.mean(chunk * chunk)))

    nz = rms[rms > 0.004]
    peak = float(np.percentile(nz, 92)) if len(nz) else 0.1
    peak = max(peak, 0.02)

    out = []
    for v in rms:
        ratio = float(v) / peak
        if ratio < 0.16:
            out.append("closed")
        elif ratio < 0.44:
            out.append("half")
        else:
            out.append("open")
    return out


# ── Custom 2D Environments Extending horror_engine ─────────────────────────────

def draw_mythic_serpent(ctx, x: float, y: float, t: float, scale: float = 1.0,
                        body_color: str = "#1B5E4A", belly_color: str = "#D4A44C",
                        glow_eyes: bool = True, ink_outline: bool = True):
    """Animated coiling serpent / Naga silhouette with raised hood and glowing eyes."""
    sway = math.sin(t * 2.2) * 14.0
    coil_bob = math.cos(t * 2.8) * 6.0
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)

    # Mystical aura behind hood
    halo = cairo.RadialGradient(0, -210 + coil_bob, 20, 0, -210 + coil_bob, 260)
    halo.add_color_stop_rgba(0.0, 0.96, 0.72, 0.22, 0.36)
    halo.add_color_stop_rgba(0.55, 0.14, 0.65, 0.48, 0.16)
    halo.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(halo)
    ctx.arc(0, -210 + coil_bob, 260, 0, math.tau)
    ctx.fill()

    # Coiled lower body loops on floor
    for loop_i, (lx, ly, rx, ry) in enumerate([(-20, 20, 145, 42), (10, -24, 115, 34), (-5, -62, 84, 28)]):
        ctx.save()
        ctx.translate(lx + sway * 0.15 * (loop_i + 1), ly)
        ctx.scale(1.0, ry / float(rx))
        ctx.arc(0, 0, rx, 0, math.tau)
        ctx.set_source_rgba(*he.hex_rgba(body_color))
        ctx.fill_preserve()
        he._stroke_if_ink(ctx, ink_outline, 3.5)
        ctx.restore()

        # Golden ventral scale stripes
        ctx.set_source_rgba(*he.hex_rgba(belly_color, 0.72))
        ctx.set_line_width(4.0)
        ctx.arc(lx + sway * 0.15 * (loop_i + 1), ly + 4, rx * 0.65, 0.25, math.pi - 0.25)
        ctx.stroke()

    # S-curved neck + flared cobra hood
    hx = sway * 0.9
    hy = -235 + coil_bob
    ctx.move_to(-32, -50)
    ctx.curve_to(-55, -135, hx - 74, hy + 25, hx - 58, hy - 18)
    ctx.curve_to(hx - 35, hy - 68, hx + 35, hy - 68, hx + 58, hy - 18)
    ctx.curve_to(hx + 74, hy + 25, 48, -120, 28, -50)
    ctx.close_path()
    ctx.set_source_rgba(*he.hex_rgba(body_color))
    ctx.fill_preserve()
    he._stroke_if_ink(ctx, ink_outline, 3.8)

    # Hood ribs / golden markings
    ctx.set_source_rgba(*he.hex_rgba(belly_color, 0.85))
    ctx.set_line_width(3.2)
    for dy in (-20, 2, 24):
        ctx.move_to(hx - 26, hy + dy)
        ctx.curve_to(hx, hy + dy - 10, hx, hy + dy - 10, hx + 26, hy + dy)
        ctx.stroke()

    # Crown & eyes
    for ex in (hx - 20, hx + 18):
        ey = hy - 22
        if glow_eyes:
            eg = cairo.RadialGradient(ex, ey, 2, ex, ey, 26)
            eg.add_color_stop_rgba(0.0, 1.0, 0.88, 0.25, 0.95)
            eg.add_color_stop_rgba(0.5, 1.0, 0.35, 0.12, 0.45)
            eg.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
            ctx.set_source(eg)
            ctx.arc(ex, ey, 26, 0, math.tau)
            ctx.fill()
        ctx.set_source_rgba(1.0, 0.90, 0.28, 1.0)
        ctx.arc(ex, ey, 6.0, 0, math.tau)
        ctx.fill()
        ctx.set_source_rgba(0.08, 0.04, 0.04, 1.0)
        ctx.rectangle(ex - 1.4, ey - 4.8, 2.8, 9.6)
        ctx.fill()

    # Flickering forked tongue pulse
    if math.sin(t * 7.5) > 0.25:
        tlen = 24 + 10 * math.sin(t * 16.0)
        ctx.set_source_rgba(0.92, 0.18, 0.22, 0.95)
        ctx.set_line_width(2.6)
        ctx.move_to(hx, hy + 2)
        ctx.line_to(hx + 4, hy + tlen)
        ctx.line_to(hx - 5, hy + tlen + 10)
        ctx.move_to(hx + 4, hy + tlen)
        ctx.line_to(hx + 12, hy + tlen + 9)
        ctx.stroke()

    ctx.restore()


def draw_mythology_temple(ctx, w: int = STAGE_W, h: int = STAGE_H, t: float = 0.0,
                          show_serpent: bool = True, lightning: bool = False):
    """Sacred moonlit temple colonnade with stone pillars, mist, golden embers & optional serpent."""
    pat = cairo.LinearGradient(0, 0, 0, h * 0.72)
    pat.add_color_stop_rgba(0.0, *he.hex_rgba("#090D1C"))
    pat.add_color_stop_rgba(0.65, *he.hex_rgba("#16213E"))
    pat.add_color_stop_rgba(1.0, *he.hex_rgba("#241F36"))
    ctx.set_source(pat)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()

    # Giant sacred moon & halo
    mx, my = w * 0.56, 220
    halo = cairo.RadialGradient(mx, my, 40, mx, my, 420)
    halo.add_color_stop_rgba(0.0, 0.98, 0.86, 0.56, 0.42)
    halo.add_color_stop_rgba(0.55, 0.52, 0.62, 0.88, 0.16)
    halo.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(halo)
    ctx.arc(mx, my, 420, 0, math.tau)
    ctx.fill()
    ctx.arc(mx, my, 108, 0, math.tau)
    ctx.set_source_rgba(*he.hex_rgba("#F6E7C8", 0.92))
    ctx.fill()

    # Distant carved temple shikhara silhouettes
    ctx.set_source_rgba(*he.hex_rgba("#101629", 0.92))
    for tx, tw, th in [(380, 260, 420), (2100, 300, 460)]:
        ctx.move_to(tx, 740)
        ctx.line_to(tx + tw * 0.18, 740 - th)
        ctx.line_to(tx + tw * 0.5, 740 - th - 90)
        ctx.line_to(tx + tw * 0.82, 740 - th)
        ctx.line_to(tx + tw, 740)
        ctx.close_path()
        ctx.fill()

    # Carved sandstone temple pillars
    for px in (240, 780, 1980, 2460):
        he._ink_rect(ctx, px, 70, 96, 680, "#3D312E", lw=3.2)
        he.draw_wall_texture(ctx, px, 70, 96, 680, seed=px, alpha=0.10)
        he._ink_rect(ctx, px - 18, 60, 132, 42, "#4F3F3A", lw=3.0)
        he._ink_rect(ctx, px - 16, 708, 128, 44, "#4F3F3A", lw=3.0)

    # Stone temple courtyard floor
    he._ink_rect(ctx, 0, 740, w, h - 740, "#1D1922", lw=3.5)
    he._draw_floor_seam(ctx, w, 740)
    ctx.set_source_rgba(0.92, 0.74, 0.42, 0.12)
    ctx.set_line_width(2.0)
    for fx in range(0, w, 260):
        ctx.move_to(fx, 740)
        ctx.line_to(fx - 120, h)
        ctx.stroke()

    # Sacred glowing diyas flanking center altar
    he.draw_flickering_diya(ctx, 940, 738, t, scale=1.05, ink_outline=True)
    he.draw_flickering_diya(ctx, 1860, 738, t + 0.7, scale=1.05, ink_outline=True)

    # Mythological Serpent centerpiece when active
    if show_serpent:
        draw_mythic_serpent(ctx, 1620, 825, t, scale=1.22, glow_eyes=True, ink_outline=True)

    # Drifting golden embers
    he.draw_floating_particles(ctx, w, h, t, count=34, color_hex="#FBBF24", mode="embers", alpha_scale=0.65)

    if lightning and math.sin(t * 9.0) > 0.88:
        ctx.set_source_rgba(0.85, 0.92, 1.0, 0.28)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()


def draw_studio_explainer_set(ctx, w: int = STAGE_W, h: int = STAGE_H, t: float = 0.0, idx: int = 0, total: int = 1):
    """Dark obsidian/maroon explainer deck with animated HUD bar charts & soundwave display."""
    he.draw_radial_spotlight(ctx, w, h, w * 0.52, h * 0.44, inner_hex="#3D161E", outer_hex="#0B0D14", radius=1100, inner_alpha=0.88)

    # Subtle studio grid lines
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.04)
    ctx.set_line_width(1.5)
    for gx in range(0, w, 120):
        ctx.move_to(gx, 0); ctx.line_to(gx, 780); ctx.stroke()
    for gy in range(0, 780, 120):
        ctx.move_to(0, gy); ctx.line_to(w, gy); ctx.stroke()

    # Studio desk floor
    he._ink_rect(ctx, 0, 760, w, h - 760, "#141620", lw=3.0)
    he._draw_floor_seam(ctx, w, 760)

    # Large floating HUD glass screen behind/beside presenter
    sx, sy, sw, sh = 1480, 210, 620, 390
    he._ink_rect(ctx, sx, sy, sw, sh, "#161B28", lw=3.0, alpha=0.92)
    ctx.set_source_rgba(*he.hex_rgba("#F59E0B", 0.35))
    ctx.set_line_width(2.0)
    ctx.rectangle(sx + 10, sy + 10, sw - 20, sh - 20)
    ctx.stroke()

    # Animated bars inside HUD card
    bar_cols = ["#F59E0B", "#38BDF8", "#10B981", "#FB7185", "#A78BFA"]
    for bi, bc in enumerate(bar_cols):
        bh = 90 + 130 * (0.5 + 0.5 * math.sin(t * 2.4 + bi * 0.8 + idx))
        bx = sx + 60 + bi * 105
        by = sy + 275 - bh
        he._ink_rect(ctx, bx, by, 68, bh, bc, lw=2.0, alpha=0.9)

    # Animated audio waveform strip inside HUD card
    ctx.set_source_rgba(*he.hex_rgba("#38BDF8", 0.88))
    ctx.set_line_width(3.2)
    for wx in range(0, sw - 90, 14):
        amp = 8 + 18 * abs(math.sin(t * 6.5 + wx * 0.08))
        px = sx + 45 + wx
        py = sy + 335
        ctx.move_to(px, py - amp)
        ctx.line_to(px, py + amp)
    ctx.stroke()

    # Step tracker indicator dots (left top of stage)
    n_dots = max(1, min(10, int(total or 1)))
    for di in range(n_dots):
        dx = 980 + di * 46
        active = di == (idx % n_dots)
        ctx.arc(dx, 140, 11 if active else 7, 0, math.tau)
        ctx.set_source_rgba(*he.hex_rgba("#F59E0B" if active else "#475569"))
        ctx.fill()


def draw_noir_dossier_set(ctx, w: int = STAGE_W, h: int = STAGE_H, t: float = 0.0):
    """Midnight detective dossier room with evidence board, pendulum clock & shockwave clues."""
    he.draw_radial_spotlight(ctx, w, h, w * 0.48, h * 0.42, inner_hex="#1E283D", outer_hex="#080A10", radius=1150, inner_alpha=0.85)
    he.draw_wall_texture(ctx, 0, 0, w, 760, seed=71, alpha=0.07)
    he._ink_rect(ctx, 0, 760, w, h - 760, "#12131A", lw=3.0)
    he._draw_floor_seam(ctx, w, 760)
    he.draw_pendulum_clock(ctx, 1980, 290, 11, 55, t, scale=0.82)
    # Framed sepia evidence board photo on back wall
    he._ink_rect(ctx, 1520, 210, 320, 230, "#2A2118", lw=3.5)
    he._ink_rect(ctx, 1538, 228, 284, 194, "#8E6F4E", lw=2.0, alpha=0.78)
    he.draw_shockwave_rings(ctx, 1680, 325, (t * 0.5) % 1.0, color_hex="#F59E0B", ring_count=3)
    he.draw_night_window(ctx, 760, 280, 340, 300, t, red_eyes_alpha=0.0)


# ── Semantic Scene Cue Detector ──────────────────────────────────────────────

def _pick_scene_plan(scene: dict, skill_id: str, idx: int, total: int, topic: str = "") -> dict:
    blob = " ".join([
        str(topic or ""),
        str(scene.get("chapter") or ""),
        str(scene.get("prompt") or ""),
        str(scene.get("voiceover") or ""),
    ]).lower()

    sid = skills.normalize_skill_id(skill_id) or "horror_cutout_studio"
    ink = sid in ("horror_cutout_studio", "storytime_cartoon_2d", "mythology_cosmos_2d", "true_crime_dossier")
    night = sid != "storytime_cartoon_2d"

    # Environment pick
    if sid == "mythology_cosmos_2d":
        env = "temple"
    elif sid == "explainer_presenter_2d":
        env = "studio"
    elif sid == "true_crime_dossier":
        env = "noir"
    else:
        if any(k in blob for k in ("kitchen", "rasoi", "chai", "roti", "stove", "tea", "cook")):
            env = "kitchen"
        elif any(k in blob for k in ("dining", "dinner", "table", "meal", "eat", "plate")):
            env = "dining"
        elif any(k in blob for k in ("bed", "sleep", "pillow", "room", "bedroom", "dream")):
            env = "bedroom"
        elif any(k in blob for k in ("temple", "snake", "serpent", "cobra", "naga", "forest", "shrine", "myth")):
            env = "temple"
        else:
            rooms = ("courtyard", "kitchen", "dining", "bedroom")
            env = rooms[idx % len(rooms)]

    has_serpent = any(k in blob for k in ("snake", "serpent", "cobra", "naga", "vasuki", "shesha", "python", "saamp", "naag"))
    has_scare = any(k in blob for k in ("ghost", "chudail", "spirit", "scream", "terror", "curse", "bite", "strike", "blood", "demon", "haunt"))
    has_villain = any(k in blob for k in ("villain", "smirk", "greed", "trick", "betray", "secret", "suspect", "culprit"))

    if has_scare:
        emotion = "scared" if idx % 2 == 0 else "sinister"
    elif has_villain:
        emotion = "human_villain"
    elif sid == "horror_cutout_studio" and idx == total - 1:
        emotion = "scared"
    else:
        emotion = "neutral"

    if any(k in blob for k in ("walk", "step", "enter", "approach", "corridor", "path")):
        posture = "walking"
    elif env == "dining" or any(k in blob for k in ("sit", "chair", "table", "desk")):
        posture = "sitting"
    else:
        posture = "standing"

    if any(k in blob for k in ("phone", "call", "screen", "message", "app")):
        pose, prop = "holding_phone", "phone"
    elif any(k in blob for k in ("lantern", "lamp", "torch")):
        pose, prop = "holding_diya", "lantern"
    elif any(k in blob for k in ("diya", "fire", "flame", "temple", "aarti")):
        pose, prop = "holding_diya", "diya"
    elif any(k in blob for k in ("point", "show", "look", "reveal", "explain", "chart")):
        pose, prop = "pointing", "none"
    elif has_scare:
        pose, prop = "scared_hands", "none"
    elif sid in ("explainer_presenter_2d", "storytime_cartoon_2d", "true_crime_dossier"):
        pose, prop = "talking", "none"
    else:
        pose, prop = ("holding_diya", "lantern") if night else ("talking", "none")

    return {
        "skill_id": sid,
        "ink": ink,
        "night": night,
        "env": env,
        "has_serpent": has_serpent or (sid == "mythology_cosmos_2d" and idx % 2 == 0),
        "has_scare": has_scare,
        "emotion": emotion,
        "posture": posture,
        "pose": pose,
        "prop": prop,
    }


def render_skill_scene(scene: dict, out_mp4: Path, skill_id: str = "horror_cutout_studio",
                       audio_path: Path | None = None, cast: dict | None = None,
                       aspect: str = "9:16", dur: float = 5.0, idx: int = 0,
                       total: int = 1, topic: str = "") -> dict:
    """Render one animated 30fps MP4 scene matching the selected Studio Skill & lip-synced to audio."""
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    fps = 30
    w, h = RENDER_DIMS.get(aspect, (720, 1280))
    dur = max(1.5, float(dur or scene.get("duration") or 5.0))
    n_frames = max(1, int(round(dur * fps)))

    has_speech = bool(str(scene.get("voiceover") or "").strip()) or bool(audio_path)
    mouth_frames = extract_lipsync(audio_path, dur, fps=fps, has_speech=has_speech)
    if not cast:
        cast = he.generate_unique_cast(story_seed=topic or scene.get("prompt") or "leviathon-skill")
    plan = _pick_scene_plan(scene, skill_id, idx, total, topic=topic)

    # Ground height inside the 2800x1080 virtual stage so full-body feet rest naturally
    floor_y = 875.0 if plan["env"] != "dining" else 845.0
    lead_x0 = 1220.0
    companion_x = 1585.0

    # Framing adapted smoothly for 16:9 wide, 9:16 vertical Shorts, or 1:1 square
    if aspect == "9:16":
        z0 = 1.20
        z1 = 1.32
        x0 = 1240.0
        x1 = 1480.0 if (plan["has_serpent"] or plan["env"] in ("studio", "noir")) else 1320.0
        y0, y1 = 540.0, 520.0
    else:
        z0 = 0.78
        z1 = 0.90
        x0 = 1140.0
        x1 = 1500.0
        y0, y1 = 550.0, 535.0

    cam = he.Camera2D(view_w=w, view_h=h, x=x0, y=y0, zoom=z0, stage_w=STAGE_W, stage_h=STAGE_H)
    pipe = he.FFmpegPipeRenderer(str(out_mp4), width=w, height=h, fps=fps)

    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            prog = fi / float(max(1, n_frames - 1))
            ctx = pipe.ctx
            mouth = mouth_frames[min(fi, len(mouth_frames) - 1)]

            # Base fill
            ctx.set_source_rgba(0.04, 0.04, 0.06, 1.0)
            ctx.rectangle(0, 0, w, h)
            ctx.fill()

            # Camera pan/zoom progression + optional scare shake on final beat
            cam.pan_to(x0, y0, x1, y1, prog, z0=z0, z1=z1)
            if plan["has_scare"] and prog > 0.78:
                sx, sy, _sc = he.jumpscare_shake(t - dur * 0.78, dur=max(0.35, dur * 0.22), amp=12.0)
                cam.shake_x, cam.shake_y = sx, sy
            else:
                cam.shake_x, cam.shake_y = 0.0, 0.0

            cam.apply(ctx)

            # 1. Backdrop / Room layer
            env = plan["env"]
            if env == "temple":
                draw_mythology_temple(ctx, STAGE_W, STAGE_H, t=t, show_serpent=plan["has_serpent"], lightning=plan["has_scare"])
            elif env == "studio":
                draw_studio_explainer_set(ctx, STAGE_W, STAGE_H, t=t, idx=idx, total=total)
            elif env == "noir":
                draw_noir_dossier_set(ctx, STAGE_W, STAGE_H, t=t)
            elif env == "kitchen":
                he.draw_indian_kitchen_room(ctx, STAGE_W, STAGE_H, t=t, night=plan["night"])
            elif env == "bedroom":
                he.draw_indian_bedroom(ctx, STAGE_W, STAGE_H, t=t, night=plan["night"])
            elif env == "dining":
                he.draw_indian_dining_room(ctx, STAGE_W, STAGE_H, t=t, night=plan["night"], layer="bg")
            else:
                he.draw_indian_courtyard(ctx, STAGE_W, STAGE_H, t=t, night=plan["night"])

            # 2. Full-Body Articulated Characters with Unique Cast DNA & 30fps Lip-Sync
            walk_shift = (prog * 140.0) if plan["posture"] == "walking" else 0.0
            lead_x = lead_x0 + walk_shift
            he.draw_full_body_puppet_34(
                ctx, lead_x, floor_y,
                scale=1.12, t=t,
                facing="right",
                posture=plan["posture"],
                pose=plan["pose"],
                prop=plan["prop"],
                mouth_state=mouth,
                emotion=plan["emotion"],
                red_eyes=(plan["emotion"] == "sinister"),
                sweat=(plan["emotion"] == "scared"),
                walk_phase=(t * 5.2 if plan["posture"] == "walking" else 0.0),
                ink_outline=plan["ink"],
                **cast["lead"],
            )

            # Add secondary reacting character in dialogue / dining / storytime scenes
            if env in ("dining", "courtyard", "kitchen") and "companion" in cast and idx % 2 == 1:
                he.draw_full_body_puppet_34(
                    ctx, companion_x, floor_y,
                    scale=1.08, t=t + 0.4,
                    facing="left",
                    posture="sitting" if env == "dining" else "standing",
                    pose="arms_folded" if plan["skill_id"] == "storytime_cartoon_2d" else "idle",
                    prop="none",
                    mouth_state="closed",
                    emotion="human_villain" if plan["emotion"] == "human_villain" else "neutral",
                    ink_outline=plan["ink"],
                    **cast["companion"],
                )

            if env == "dining":
                he.draw_indian_dining_room(ctx, STAGE_W, STAGE_H, t=t, night=plan["night"], layer="fg")

            cam.restore(ctx)

            # 3. Framing vignette (subtle, zero watermarks)
            if plan["night"]:
                he.draw_vignette(ctx, w, h, strength=0.48 if aspect != "9:16" else 0.36)

            pipe.push_frame()
    finally:
        pipe.close()

    return {"kind": "video", "path": str(out_mp4), "duration": dur}


def render_all(scenes: list, job_dir: Path, skill_id: str = "horror_cutout_studio",
               aspect: str = "9:16", voiceovers: list | None = None,
               story_seed: str = "", on_progress=None) -> list:
    """Render an entire sequence of Skill scenes with one consistent Cast DNA & per-scene lip-sync."""
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    cast = he.generate_unique_cast(story_seed=story_seed or str(job_dir.name))
    total = max(1, len(scenes))
    vo_list = list(voiceovers or [])
    out = []
    for i, sc in enumerate(scenes):
        vo_item = vo_list[i] if i < len(vo_list) else {}
        vo_path = Path(vo_item["path"]) if vo_item.get("path") else None
        dur = float(vo_item.get("duration") or sc.get("duration") or 5.0)
        mp4 = assets_dir / f"scene-{i:02d}.mp4"
        asset = render_skill_scene(
            sc, out_mp4=mp4, skill_id=skill_id, audio_path=vo_path,
            cast=cast, aspect=aspect, dur=dur, idx=i, total=total, topic=story_seed,
        )
        out.append(asset)
        if on_progress:
            on_progress((i + 1) / total)
    return out


_PREVIEW_SCENES = {
    "horror_cutout_studio": {"prompt": "Walking through a haunted courtyard at night holding a flickering lantern", "chapter": "HORROR STUDIO", "voiceover": "Someone was waiting in the courtyard."},
    "lineless_dark_mystery": {"prompt": "Midnight bedroom shadow behind the night window with ticking clock", "chapter": "DARK MYSTERY", "voiceover": "At twelve o'clock the footsteps stopped."},
    "mythology_cosmos_2d": {"prompt": "Ancient moonlit stone temple where a glowing serpent emerges in mist", "chapter": "MYTHOLOGY", "voiceover": "The sacred serpent guarded the temple gate."},
    "explainer_presenter_2d": {"prompt": "Modern studio host pointing at animated waveform and chart step", "chapter": "STUDIO DECK", "voiceover": "Here is how the 3 step system works."},
    "storytime_cartoon_2d": {"prompt": "Bright sunlit kitchen conversation while cooking chai together", "chapter": "STORYTIME", "voiceover": "And that is how everything changed today."},
    "true_crime_dossier": {"prompt": "Midnight detective study with clock and suspect secret clue", "chapter": "CASEFILE", "voiceover": "One forgotten clue solved the mystery."},
}


def get_skill_preview(skill_id: str, cache_dir: Path | None = None) -> Path:
    """Return path to a real 2.5s PyCairo-rendered looping 9:16 preview MP4 for any Skill."""
    sid = skills.normalize_skill_id(skill_id) or "horror_cutout_studio"
    bundled_dir = Path(__file__).resolve().parent / "assets" / "style_previews"
    bundled_dir.mkdir(parents=True, exist_ok=True)
    bundled = bundled_dir / f"skill-{sid}.mp4"
    if bundled.is_file() and bundled.stat().st_size > 2000:
        return bundled
    out_dir = Path(cache_dir) if cache_dir else bundled_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"skill-{sid}.mp4"
    if dst.is_file() and dst.stat().st_size > 2000:
        return dst
    sc = _PREVIEW_SCENES.get(sid, _PREVIEW_SCENES["horror_cutout_studio"])
    # Render quickly at 360x640-compatible 9:16 using temporary high-res or fast 2.4s loop
    render_skill_scene(sc, out_mp4=dst, skill_id=sid, aspect="9:16", dur=2.4, idx=0, total=3, topic=sid)
    return dst
