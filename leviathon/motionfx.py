"""Fast 24fps procedural Motion Graphics video engine (vectorized glow shaders + Pillow + FFmpeg pipe).

Generates true animated MP4 scenes tailored to prompt motifs without slow pixel loops or flat circle cards:
- `big_bang`: 3D warp star-streaks + volumetric rotating light rays + deep cosmos nebula
- `desire_drop`: smooth optical teardrop shader falling onto a shimmering cosmic horizon + rising light trails
- `aurora_flow`: silky multi-layered aurora curtains + diagonal light streaks
- `constellation`: rotating 3D glowing lattice filaments + traveling energy pulses
"""
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from studio import config as studio_config
from studio.media import NO_WINDOW

RENDER_SIZES = {
    "9:16": (540, 960),
    "16:9": (960, 540),
    "1:1": (640, 640),
}

SHADER_SIZES = {
    "9:16": (135, 240),
    "16:9": (240, 135),
    "1:1": (160, 160),
}

TARGET_SIZES = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}


def pick_archetype(prompt: str, idx: int = 0) -> str:
    """Choose visual motion-graphics motif cleanly from prompt keywords."""
    low = (prompt or "").lower()
    if any(k in low for k in ("drop", "desire", "yearn", "water", "ocean", "ripple", "tear", "seed", "spark")):
        return "desire_drop"
    if any(k in low for k in ("bang", "origin", "birth", "singularity", "explosion", "cosmic", "expand", "universe", "galaxy")):
        return "big_bang"
    if any(k in low for k in ("connect", "mind", "conscious", "neuron", "lattice", "web", "star", "constellation", "network")):
        return "constellation"
    if any(k in low for k in ("time", "flow", "aurora", "wave", "stream", "energy", "light", "drift")):
        return "aurora_flow"
    return ("big_bang", "desire_drop", "aurora_flow", "constellation")[idx % 4]


def _chapter_font(px: int):
    fonts_dir = Path(studio_config.__file__).resolve().parent / "fonts"
    for name in ("Poppins-ExtraBold.ttf", "Poppins-Black.ttf", "ArchivoBlack-Regular.ttf"):
        fp = fonts_dir / name
        if fp.is_file():
            try:
                return ImageFont.truetype(str(fp), px)
            except OSError:
                continue
    return ImageFont.load_default()


def render_motion_scene(prompt: str, out_mp4: Path, dur: float = 5.0, aspect: str = "9:16",
                        idx: int = 0, chapter: str = "") -> dict:
    """Render an animated 24fps MP4 motion-graphics clip matching `prompt`."""
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    rw, rh = RENDER_SIZES.get(aspect, (540, 960))
    sw, sh = SHADER_SIZES.get(aspect, (135, 240))
    tw, th = TARGET_SIZES.get(aspect, (1080, 1920))
    fps = 24
    dur = max(2.0, min(30.0, float(dur or 5.0)))
    total_frames = max(48, int(round(dur * fps)))

    motif = pick_archetype(prompt, idx)
    rng = np.random.default_rng(104729 + idx * 7919)

    palettes = [
        ((6, 9, 22), (24, 30, 82), (255, 139, 51)),     # Obsidian + cosmic indigo + amber
        ((9, 7, 20), (48, 20, 88), (56, 189, 248)),     # Deep violet + cyan
        ((10, 8, 16), (62, 24, 48), (251, 191, 36)),    # Midnight plum + gold
        ((5, 13, 20), (16, 58, 72), (167, 139, 250)),   # Deep teal + lavender
    ]
    c0, c1, c2 = [np.array(x, np.float32) for x in palettes[idx % len(palettes)]]

    # Precomputed normalized shader coordinate grid (sw x sh -> upscaled bilinearly per frame!)
    yg = np.linspace(-1.0, 1.0, sh, dtype=np.float32)[:, None]
    xg = np.linspace(-1.0, 1.0, sw, dtype=np.float32)[None, :]
    aspect_k = rh / float(rw)

    # 3D warp / light-streak particles
    n_stars = 120
    sx = rng.uniform(-1.0, 1.0, n_stars)
    sy = rng.uniform(-1.0, 1.0, n_stars)
    sz = rng.uniform(0.15, 1.0, n_stars)
    scol = rng.choice([0, 1, 2], size=n_stars, p=[0.55, 0.28, 0.17])

    # Constellation 3D points
    n_nodes = 20
    nx = rng.uniform(-0.8, 0.8, n_nodes)
    ny = rng.uniform(-0.75, 0.75, n_nodes)
    nz = rng.uniform(0.3, 1.0, n_nodes)
    nvx = rng.uniform(-0.09, 0.09, n_nodes)
    nvy = rng.uniform(-0.09, 0.09, n_nodes)

    # Rising light-streak embers for desire_drop
    n_sparks = 44
    sp_ang = rng.uniform(-math.pi * 0.90, -math.pi * 0.10, n_sparks)
    sp_spd = rng.uniform(0.22, 0.92, n_sparks)

    font = _chapter_font(max(16, int(rw * 0.036)))
    chap_clean = " ".join(str(chapter or "").strip().split()).upper()[:34]

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{rw}x{rh}", "-r", str(fps),
        "-i", "-",
        "-vf", f"scale={tw}:{th}:flags=lanczos,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an",
        str(out_mp4),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    try:
        for f in range(total_frames):
            u = f / max(1, total_frames - 1)
            t = f / float(fps)

            # Smooth nebula clouds rendered in fast low-res shader then upscaled silky-smooth
            wave1 = 0.5 + 0.5 * np.sin(xg * 2.2 + yg * 1.5 + t * 0.65)
            wave2 = 0.5 + 0.5 * np.cos(yg * 2.5 - xg * 1.4 - t * 0.45)
            w_mid = np.clip(wave1 * 0.55 + wave2 * 0.45, 0.0, 1.0)[..., None]
            glow = np.exp(-((xg * 0.9) ** 2 + ((yg + 0.05) * 0.85) ** 2) * 2.4)[..., None]
            bg = c0 * (1.0 - w_mid) + c1 * w_mid + (c2 - c0) * (glow * (0.35 + 0.15 * math.sin(t * 1.5)))

            if motif == "big_bang":
                # Bright optical singularity glow in shader space
                core = np.exp(-((xg) ** 2 + (yg * aspect_k) ** 2) * (16.0 - 9.0 * min(1.0, u * 1.3)))[..., None]
                bg += core * np.array([255.0, 210.0, 130.0], np.float32) * 0.85

            elif motif == "desire_drop":
                impact_u = 0.46
                hy_n = 0.44  # corresponds to 0.72 * rh
                # Shimmering reflection horizon glow
                refl = np.exp(-((yg - hy_n) * 14.0) ** 2 - (xg * 1.1) ** 2)[..., None]
                bg += refl * c2 * (0.45 + 0.45 * max(0.0, u - impact_u))
                if u < impact_u:
                    fall = (u / impact_u) ** 1.65
                    dy_n = -0.68 + (hy_n - (-0.68)) * fall
                    # Smooth optical teardrop field (narrower tapered top, soft glow aura)
                    ty = (yg - dy_n) * aspect_k
                    taper = np.where(ty < 0, 1.0 + np.clip(-ty * 6.5, 0.0, 2.2), 1.0)
                    r2 = (xg * taper * 11.5) ** 2 + (ty * 8.5) ** 2
                    drop_glow = np.exp(-r2 * 1.2)[..., None] + 0.55 * np.exp(-r2 * 0.25)[..., None]
                    bg += drop_glow * np.array([255.0, 185.0, 80.0], np.float32) * 0.75
                else:
                    post = (u - impact_u) / (1.0 - impact_u)
                    # Expanding luminous water-ripple sheen + upward beam
                    beam = np.exp(-(xg * 16.0) ** 2 - np.clip(hy_n - yg, 0.0, 2.0) * 3.0)[..., None] * max(0.0, 1.0 - post * 1.2)
                    bg += beam * np.array([255.0, 215.0, 135.0], np.float32) * 0.7

            elif motif == "aurora_flow":
                for k in range(3):
                    phase = t * (0.9 + 0.25 * k) + k * 1.8
                    band = np.exp(-((yg - 0.34 * np.sin(xg * 2.4 + phase) + (k - 1) * 0.26) ** 2) * 16.0)[..., None]
                    tint = c2 if k % 2 == 0 else np.array([72.0, 210.0, 255.0], np.float32)
                    bg += band * tint * 0.48

            sh_rgb = np.clip(bg, 0, 255).astype(np.uint8)
            frame = Image.fromarray(sh_rgb, mode="RGB").resize((rw, rh), Image.Resampling.BILINEAR)
            draw = ImageDraw.Draw(frame, "RGBA")

            cx0, cy0 = rw * 0.5, rh * 0.5

            # Vector line streaks / parallax star-trails (NO flat circles!)
            for i in range(n_stars):
                if motif == "big_bang":
                    z = (sz[i] - t * 0.26) % 0.95 + 0.05
                    px = cx0 + (sx[i] / z) * (rw * 0.36)
                    py = cy0 + (sy[i] / z) * (rh * 0.36)
                    pz = min(1.0, z + 0.045)
                    px0 = cx0 + (sx[i] / pz) * (rw * 0.36)
                    py0 = cy0 + (sy[i] / pz) * (rh * 0.36)
                else:
                    y_norm = ((sy[i] - t * 0.08 / sz[i] + 1.0) % 2.0) - 1.0
                    px = (sx[i] * 0.5 + 0.5) * rw
                    py = (y_norm * 0.5 + 0.5) * rh
                    px0 = px
                    py0 = py + 5.0 * (1.2 - sz[i])
                if -24 <= px <= rw + 24 and -24 <= py <= rh + 24:
                    al = int(min(235, (1.0 - sz[i] * 0.6) * 210))
                    col = (255, 205, 130) if scol[i] == 2 else ((145, 220, 255) if scol[i] == 1 else (235, 240, 255))
                    draw.line([(px0, py0), (px, py)], fill=(*col, al), width=2 if scol[i] == 2 else 1)

            if motif == "big_bang":
                flare = 0.65 + 0.35 * math.sin(t * 3.0)
                for b in range(16):
                    ang = (b / 16.0) * math.tau + t * 0.16
                    length = rw * (0.4 + 0.6 * min(1.0, u * 1.4)) * (0.75 + 0.25 * math.sin(t * 2.2 + b))
                    ex = cx0 + math.cos(ang) * length
                    ey = cy0 + math.sin(ang) * length
                    draw.line([(cx0, cy0), (ex, ey)], fill=(255, 195, 110, int(65 * flare)), width=2)

            elif motif == "desire_drop":
                hy = rh * 0.72
                # Perspective grid/horizon reflection plane lines
                for g in range(-5, 6):
                    gx_top = cx0 + g * rw * 0.06
                    gx_bot = cx0 + g * rw * 0.19
                    draw.line([(gx_top, hy), (gx_bot, rh)], fill=(255, 180, 95, 28), width=1)
                draw.line([(rw * 0.06, hy), (rw * 0.94, hy)], fill=(255, 205, 135, 110), width=2)

                impact_u = 0.46
                if u >= impact_u:
                    post = (u - impact_u) / (1.0 - impact_u)
                    # Perspective elliptical ripples along the flat plane (y-foreshortened)
                    for wv in range(4):
                        phase = post * 1.7 - wv * 0.18
                        if 0.0 < phase < 1.25:
                            rx = rw * 0.46 * phase
                            ry = rx * 0.12
                            al = int(max(0, (1.0 - phase / 1.25) * 195))
                            col = (255, 180, 85) if wv % 2 == 0 else (110, 220, 255)
                            draw.arc((cx0 - rx, hy - ry, cx0 + rx, hy + ry), 0, 360, fill=(*col, al), width=2)
                    # Shooting light-spark trails upward
                    for k in range(n_sparks):
                        pt1 = post * sp_spd[k] * 1.45
                        pt0 = max(0.0, pt1 - 0.09)
                        x0 = cx0 + math.cos(sp_ang[k]) * rw * pt0 * 0.9
                        y0 = hy + math.sin(sp_ang[k]) * rh * pt0 * 0.70
                        x1 = cx0 + math.cos(sp_ang[k]) * rw * pt1 * 0.9
                        y1 = hy + math.sin(sp_ang[k]) * rh * pt1 * 0.70
                        al = int(max(0, (1.0 - post) * 235))
                        draw.line([(x0, y0), (x1, y1)], fill=(255, 210, 125, al), width=2)

            elif motif == "constellation":
                pts = []
                for k in range(n_nodes):
                    px = cx0 + (nx[k] + nvx[k] * t * 1.9) * (rw * 0.48)
                    py = cy0 + (ny[k] + nvy[k] * t * 1.9) * (rh * 0.44)
                    pts.append((px, py, nz[k]))
                max_d = rw * 0.36
                for a in range(n_nodes):
                    ax, ay, az = pts[a]
                    for b in range(a + 1, n_nodes):
                        bx, by, _ = pts[b]
                        dist = math.hypot(ax - bx, ay - by)
                        if dist < max_d:
                            fade = 1.0 - dist / max_d
                            draw.line([(ax, ay), (bx, by)], fill=(125, 210, 255, int(165 * fade)), width=2 if fade > 0.55 else 1)
                    # Sleek diamond / spark vertex instead of circles
                    d_sz = 3.5 * az + 1.5
                    col = (255, 185, 95, 235) if a % 4 == 0 else (175, 230, 255, 235)
                    draw.polygon([(ax, ay - d_sz), (ax + d_sz, ay), (ax, ay + d_sz), (ax - d_sz, ay)], fill=col)

            elif motif == "aurora_flow":
                for k in range(10):
                    bx = rw * ((k + 0.5) / 10.0) + math.sin(t * 0.75 + k) * 20
                    by0 = rh * (0.18 + 0.1 * math.sin(t + k))
                    by1 = rh * (0.82 + 0.1 * math.cos(t * 0.8 + k))
                    col = (255, 165, 80, 65) if k % 3 == 0 else (100, 215, 255, 50)
                    draw.line([(bx, by0), (bx + math.cos(t + k) * 24, by1)], fill=col, width=2)

            # Editorial accent-bar chapter tag (sharp left-accent rectangle, zero rounded oval!)
            if chap_clean:
                box_y = int(rh * 0.08)
                x_pad = int(rw * 0.07)
                draw.rectangle([(x_pad, box_y), (x_pad + 4, box_y + int(rw * 0.05))], fill=(255, 139, 51, 240))
                draw.text((x_pad + 12, box_y - 2), chap_clean, font=font, fill=(248, 244, 240, 230))

            # Bottom progress hairline
            draw.rectangle([(0, rh - 4), (int(rw * u), rh)], fill=(255, 139, 51, 210))
            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        err = proc.stderr.read().decode(errors="replace")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg motionfx failed ({rc}): {err[-300:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
    return {"kind": "video", "path": str(out_mp4), "duration": dur}
