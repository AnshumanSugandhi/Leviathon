"""PeakCut 9:16 layouts, facecam box detection, ASS word-synced captions, and sequential MP4 render."""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from ...core.config import REPO_ROOT, settings
from ...core.jobs import job_store, normalize_channel_id
from ...core.media import extract_frame, probe
from ...layers import thumbnail as thumbnail_layer
from ..remotion_3d import qa as remotion_qa

OUT_W, OUT_H, OUT_FPS = 1080, 1920, 30
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

FONT_FILES: dict[str, str] = {
    "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Poppins Black": "Poppins-Black.ttf",
    "Anton": "Anton-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Bangers": "Bangers-Regular.ttf",
    "Luckiest Guy": "LuckiestGuy-Regular.ttf",
    "Lilita One": "LilitaOne-Regular.ttf",
    "Titan One": "TitanOne-Regular.ttf",
    "Permanent Marker": "PermanentMarker-Regular.ttf",
    "Righteous": "Righteous-Regular.ttf",
}

LAYOUT_SPECS: list[dict[str, Any]] = [
    {
        "id": "facecam_top",
        "label": "Facecam Top",
        "hint": "Auto-detects streamer cam (top 34%) stacked over gameplay / main action (bottom 66%)",
        "boxes": [{"flex": 34, "label": "Facecam"}, {"flex": 66, "label": "Main Action"}],
    },
    {
        "id": "podcast_split",
        "label": "Podcast Split",
        "hint": "2-speaker stacked 9:16 split (left half top, right half bottom)",
        "boxes": [{"flex": 50, "label": "Host A"}, {"flex": 50, "label": "Host B"}],
    },
    {
        "id": "blur",
        "label": "Full + Blurred BG",
        "hint": "16:9 widescreen centered cleanly over darkened Gaussian-blurred 9:16 background",
        "boxes": [{"flex": 28, "label": "Blur"}, {"flex": 44, "label": "16:9 Frame"}, {"flex": 28, "label": "Blur"}],
    },
    {
        "id": "crop",
        "label": "Center 9:16 Crop",
        "hint": "Full-bleed vertical punch-in crop filling the entire 1080x1920 frame",
        "boxes": [{"flex": 100, "label": "9:16 Full Bleed"}],
    },
    {
        "id": "stack_split",
        "label": "Stack Hook Split",
        "hint": "Top hook reaction crop stacked above zoomed detail / gameplay panel",
        "boxes": [{"flex": 46, "label": "Top Focus"}, {"flex": 54, "label": "Bottom Detail"}],
    },
]


def list_layouts() -> list[dict[str, Any]]:
    return list(LAYOUT_SPECS)


def _fonts_dir() -> Path:
    candidates = [
        settings.remotion_dir / "public" / "fonts",
        REPO_ROOT / "frontend" / "public" / "fonts",
    ]
    for c in candidates:
        if c.is_dir() and any(c.glob("*.ttf")):
            return c
    return candidates[0]


def detect_facecam_box(video_path: Path, src_w: int, src_h: int) -> tuple[int, int, int, int] | None:
    """Ported PeakCut facecam.py still-border webcam detector with sensible landscape corner fallback."""
    if src_h >= src_w:
        return None
    w_small, h_small, n_frames = 320, 180, 18
    try:
        dur = float(probe(video_path).get("duration") or 30.0)
        rate = max(n_frames / max(1.0, dur), 0.04)
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-vf",
                f"fps={rate:.4f},scale={w_small}:{h_small},format=gray",
                "-frames:v",
                str(n_frames),
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=90,
            creationflags=NO_WINDOW,
        )
        raw = proc.stdout or b""
        frame_bytes = w_small * h_small
        count = len(raw) // frame_bytes
        if count >= 4:
            arr = np.frombuffer(raw[: count * frame_bytes], dtype=np.uint8).reshape(count, h_small, w_small).astype(np.int16)
            gx = np.median(np.abs(np.diff(arr, axis=2)).sum(axis=1), axis=0)
            gy = np.median(np.abs(np.diff(arr, axis=1)).sum(axis=2), axis=0)
            med_x = float(np.median(gx)) or 1.0
            med_y = float(np.median(gy)) or 1.0
            vx = [i for i in range(int(w_small * 0.14), int(w_small * 0.45)) if gx[i] > med_x * 2.1]
            vy = [i for i in range(int(h_small * 0.14), int(h_small * 0.50)) if gy[i] > med_y * 2.1]
            # Check top-left corner rectangle bordered by clear still edges.
            if vx and vy:
                bw_s = min(vx, key=lambda x: abs(x - int(w_small * 0.28)))
                bh_s = min(vy, key=lambda y: abs(y - int(h_small * 0.32)))
                if bw_s >= int(w_small * 0.15) and bh_s >= int(h_small * 0.15):
                    fw = max(64, int(round((bw_s / w_small) * src_w / 2)) * 2)
                    fh = max(64, int(round((bh_s / h_small) * src_h / 2)) * 2)
                    return (0, 0, min(src_w, fw), min(src_h, fh))
    except Exception:
        pass

    # Fallback: clean top-left 16:9 streamer corner region.
    fw = max(64, int(round(src_w * 0.28 / 2)) * 2)
    fh = max(64, int(round(src_h * 0.34 / 2)) * 2)
    return (0, 0, min(src_w, fw), min(src_h, fh))


class _FontMetric:
    """Reads OS/2 & head TTF tables so ASS captions wrap & grow cleanly per PeakCut render.py."""

    _cache: dict[str, "_FontMetric"] = {}

    def __init__(self, font_name: str):
        fdir = _fonts_dir()
        path = fdir / FONT_FILES.get(font_name, FONT_FILES["Poppins ExtraBold"])
        if not path.is_file():
            # Fallback to any available .ttf in fonts dir
            any_ttf = next(fdir.glob("*.ttf"), None)
            if any_ttf:
                path = any_ttf
        self.path = str(path)
        self.upm = 1000
        self.asc = 900
        self.desc = 250
        self.cap = 700
        try:
            d = path.read_bytes()
            tables: dict[bytes, int] = {}
            num_t = struct.unpack(">H", d[4:6])[0]
            for i in range(num_t):
                tag, _, off, _ = struct.unpack(">4sIII", d[12 + 16 * i : 28 + 16 * i])
                tables[tag] = off
            self.upm = struct.unpack(">H", d[tables[b"head"] + 18 : tables[b"head"] + 20])[0] or 1000
            o = tables[b"OS/2"]
            self.asc, self.desc = struct.unpack(">HH", d[o + 74 : o + 78])
            self.cap = struct.unpack(">h", d[o + 88 : o + 90])[0] or int(self.upm * 0.7)
        except Exception:
            pass
        self._pil_font = None

    @classmethod
    def get(cls, font_name: str) -> "_FontMetric":
        if font_name not in cls._cache:
            cls._cache[font_name] = cls(font_name)
        return cls._cache[font_name]

    def em(self, size: int | float) -> float:
        return float(size) * self.upm / max(1, (self.asc + self.desc))

    def width(self, text: str, size: int | float) -> float:
        try:
            from PIL import ImageFont

            if self._pil_font is None:
                self._pil_font = ImageFont.truetype(self.path, 200)
            return float(self._pil_font.getlength(text) * self.em(size) / 200.0)
        except Exception:
            return len(text) * self.em(size) * 0.62

    def cap_shift(self, size: int | float) -> float:
        return ((self.asc - self.desc) / 2.0 - self.cap / 2.0) * float(size) / max(1, (self.asc + self.desc))


def _ts(t: float) -> str:
    t = max(0.0, float(t))
    h, m = int(t // 3600), int((t % 3600) // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def _clean_ass_text(text: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", re.sub(r"[{}\\]", "", str(text or ""))).strip()


def _bgr(hex_rgb: str, default_rgb: str = "FACC15") -> str:
    h = re.sub(r"[^0-9A-Fa-f]", "", str(hex_rgb or "")).upper()
    if len(h) != 6:
        h = default_rgb
    return h[4:6] + h[2:4] + h[0:2]


def _round_box_path(x0: float, y0: float, x1: float, y1: float, r: float) -> str:
    n = lambda v: f"{v:.0f}"  # noqa: E731
    return (
        f"m {n(x0 + r)} {n(y0)} l {n(x1 - r)} {n(y0)} b {n(x1)} {n(y0)} {n(x1)} {n(y0)} {n(x1)} {n(y0 + r)} "
        f"l {n(x1)} {n(y1 - r)} b {n(x1)} {n(y1)} {n(x1)} {n(y1)} {n(x1 - r)} {n(y1)} "
        f"l {n(x0 + r)} {n(y1)} b {n(x0)} {n(y1)} {n(x0)} {n(y1)} {n(x0)} {n(y1 - r)} "
        f"l {n(x0)} {n(y0 + r)} b {n(x0)} {n(y0)} {n(x0)} {n(y0)} {n(x0 + r)} {n(y0)}"
    )


def _group_words(words: list[dict[str, Any]], per_line: int) -> list[list[dict[str, Any]]]:
    out: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        if cur and (
            len(cur) >= per_line
            or sum(len(x["w"]) for x in cur) + len(w["w"]) > 17
            or (w["s"] - cur[-1]["e"]) > 0.45
            or cur[-1]["w"][-1:] in ".?!"
        ):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def _hook_events(hook_banner: str, dur: float, hook_y: int) -> list[str]:
    text = _clean_ass_text(hook_banner).replace("—", ",")
    if not text:
        return []
    font_name = "Poppins ExtraBold"
    f = _FontMetric.get(font_name)
    size = 66
    words = text.split()
    lines = [" ".join(words)]
    max_w = OUT_W - 180
    if f.width(lines[0], size) > max_w and len(words) >= 3:
        mid = len(words) // 2
        lines = [" ".join(words[:mid]), " ".join(words[mid:])]
    widest = max(f.width(ln, size) for ln in lines)
    if widest > max_w:
        size = max(38, int(size * max_w / max(1.0, widest)))
        widest = max(f.width(ln, size) for ln in lines)

    pad_x, pad_y = 34, 20
    line_h = f.em(size) * 1.15
    bw, bh = widest + 2 * pad_x, line_h * len(lines) + 2 * pad_y
    x0, y0 = (OUT_W - bw) / 2.0, hook_y - bh / 2.0
    x1, y1 = x0 + bw, y0 + bh
    box = _round_box_path(x0, y0, x1, y1, min(24.0, bh / 2.0))
    span = f"{_ts(0)},{_ts(dur)}"
    ev = [f"Dialogue: 3,{span},Hook,,0,0,0,,{{\\an7\\pos(0,0)\\fad(160,0)\\c&HFFFFFF&\\p1}}{box}{{\\p0}}"]
    for i, ln in enumerate(lines):
        mid_y = hook_y - line_h * (len(lines) - 1) / 2.0 + i * line_h
        ev.append(
            f"Dialogue: 4,{span},Hook,,0,0,0,,{{\\an5\\pos({OUT_W // 2},{mid_y - f.cap_shift(size):.0f})"
            f"\\fad(160,0)\\fs{size}\\fn{font_name}\\c&H0E1014&}}{ln}"
        )
    return ev


def build_clip_ass(
    words: list[dict[str, Any]],
    start_sec: float,
    end_sec: float,
    hook_banner: str = "",
    layout: str = "facecam_top",
    caption_font: str = "Poppins ExtraBold",
    caption_anim: str = "pop",
    words_per_line: int = 3,
    highlight_color: str = "#FACC15",
    caption_position: str = "bottom",
    highlight_words: list[str] | None = None,
) -> str:
    """Generate ASS subtitle track with word-level PeakCut animation + optional Hook Banner."""
    font_name = caption_font if caption_font in FONT_FILES else "Poppins ExtraBold"
    anim = str(caption_anim or "pop").lower()
    if anim not in ("pop", "box", "fill", "none"):
        anim = "pop"
    per_line = max(1, min(4, int(words_per_line or 3)))
    size = 112 if per_line == 1 else (96 if per_line == 2 else 82)
    outline = 0 if anim == "box" else 6
    shadow = 4 if anim in ("box", "none") else 0
    active_bgr = _bgr(highlight_color, "FACC15")
    base_bgr = "FFFFFF"
    strong_bgr = "FFD700"
    strong_set = {re.sub(r"[^a-z0-9]", "", str(x).lower()) for x in (highlight_words or []) if x}

    if layout == "podcast_split" or layout == "stack_split":
        hook_y = 200
        cap_y = 960 if caption_position == "middle" else (1420 if caption_position == "bottom" else 420)
    elif layout == "facecam_top":
        hook_y = 690
        cap_y = 1480 if caption_position == "bottom" else (1040 if caption_position == "middle" else 760)
    else:
        hook_y = 260
        cap_y = 1460 if caption_position == "bottom" else (960 if caption_position == "middle" else 400)

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {OUT_W}
PlayResY: {OUT_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name},{size},&H00{base_bgr},&H00{base_bgr},&H00000000,&H70000000,0,0,0,0,100,100,0,0,1,{outline},{shadow},5,0,0,0,1
Style: Hook,Poppins ExtraBold,66,&H000E1014,&H000E1014,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    dur = max(0.5, float(end_sec) - float(start_sec))
    ev: list[str] = _hook_events(hook_banner, dur, hook_y) if hook_banner.strip() else []

    inside = [
        {"w": _clean_ass_text(w.get("w", "")), "s": float(w.get("s", 0.0)), "e": float(w.get("e", 0.0))}
        for w in (words or [])
        if float(w.get("s", 0.0)) >= start_sec - 0.1 and float(w.get("s", 0.0)) < end_sec
    ]
    inside = [w for w in inside if w["w"]]
    inside.sort(key=lambda x: x["s"])
    for idx in range(len(inside) - 1):
        inside[idx]["e"] = max(inside[idx]["s"] + 0.05, min(inside[idx]["e"], inside[idx + 1]["s"]))

    f = _FontMetric.get(font_name)
    cap_max_w = OUT_W - 140
    groups = _group_words(inside, per_line)

    for gi, grp in enumerate(groups):
        g_start = max(0.0, grp[0]["s"] - start_sec)
        g_end = min(grp[-1]["e"] + 0.25, groups[gi + 1][0]["s"] if gi + 1 < len(groups) else end_sec) - start_sec
        if g_end - g_start < 0.03:
            continue
        texts = [re.sub(r"[.,;:]+$", "", x["w"]).upper() for x in grp]
        cur_size = size
        gap = f.width("n n", cur_size) - 2 * f.width("n", cur_size) + (2 * outline + 6)
        total_w = sum(f.width(t, cur_size) for t in texts) + gap * max(0, len(texts) - 1)
        if total_w > cap_max_w:
            cur_size = max(36, int(cur_size * cap_max_w / max(1.0, total_w)))
            gap = f.width("n n", cur_size) - 2 * f.width("n", cur_size) + (2 * outline + 6)
            total_w = sum(f.width(t, cur_size) for t in texts) + gap * max(0, len(texts) - 1)

        cy = cap_y - f.cap_shift(cur_size)
        x_cur = (OUT_W - total_w) / 2.0
        for wi, (w, txt) in enumerate(zip(grp, texts)):
            wd = f.width(txt, cur_size)
            cx = x_cur + wd / 2.0
            x_cur += wd + gap
            a = max(g_start, w["s"] - start_sec)
            b = (grp[wi + 1]["s"] - start_sec) if wi + 1 < len(grp) else g_end
            tok_key = re.sub(r"[^a-z0-9]", "", w["w"].lower())
            base_c = strong_bgr if tok_key in strong_set else base_bgr
            pos = f"\\an5\\pos({cx:.0f},{cy:.0f})\\fs{cur_size}"

            if anim == "none":
                ev.append(f"Dialogue: 1,{_ts(g_start)},{_ts(g_end)},Cap,,0,0,0,,{{{pos}\\c&H{base_c}&}}{txt}")
                continue
            if a - g_start >= 0.02:
                ev.append(f"Dialogue: 1,{_ts(g_start)},{_ts(a)},Cap,,0,0,0,,{{{pos}\\c&H{base_c}&}}{txt}")
            if b - a >= 0.02:
                if anim == "pop":
                    pop_pct = 112 if wd < 300 else 106
                    ev.append(
                        f"Dialogue: 2,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{{{pos}\\c&H{active_bgr}&\\fscx94\\fscy94"
                        f"\\t(0,85,\\fscx{pop_pct}\\fscy{pop_pct})\\t(85,180,\\fscx103\\fscy103)}}{txt}"
                    )
                elif anim == "box":
                    ch = f.cap * cur_size / max(1, (f.asc + f.desc))
                    px, py = cur_size * 0.18, ch * 0.44
                    bx = _round_box_path(cx - wd / 2.0 - px, cap_y - ch / 2.0 - py, cx + wd / 2.0 + px, cap_y + ch / 2.0 + py, min(cur_size * 0.18, ch))
                    ev.append(f"Dialogue: 0,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{{\\an7\\pos(0,0)\\bord0\\shad0\\c&H{active_bgr}&\\p1}}{bx}{{\\p0}}")
                    ev.append(f"Dialogue: 2,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{{{pos}\\bord0\\shad0\\c&H0E1014&}}{txt}")
                else:
                    ev.append(f"Dialogue: 2,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{{{pos}\\c&H{active_bgr}&}}{txt}")
            if g_end - b >= 0.02:
                tail_color = active_bgr if anim == "fill" else base_c
                ev.append(f"Dialogue: 1,{_ts(b)},{_ts(g_end)},Cap,,0,0,0,,{{{pos}\\c&H{tail_color}&}}{txt}")

    return head + "\n".join(ev) + "\n"


def _build_layout_filter(
    layout: str,
    src_w: int,
    src_h: int,
    facecam_box: tuple[int, int, int, int] | None,
) -> str:
    """Ported PeakCut 9:16 filtergraph supporting facecam_top, podcast_split, blur, crop, stack_split."""
    if src_h >= src_w and layout not in ("podcast_split", "stack_split"):
        layout = "crop"

    if layout == "facecam_top" and facecam_box and facecam_box[2] >= 32 and facecam_box[3] >= 32:
        fx, fy, fw, fh = facecam_box
        cam_h = 640
        game_h = OUT_H - cam_h
        return (
            f"[0:v]fps={OUT_FPS},split=2[fc][main];"
            f"[fc]crop={fw}:{fh}:{fx}:{fy},scale={OUT_W}:{cam_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{cam_h},setsar=1[top];"
            f"[main]scale={OUT_W}:{game_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{game_h},setsar=1[bot];"
            f"[top][bot]vstack,setsar=1[v0];"
        )

    if layout == "podcast_split":
        half_h = OUT_H // 2
        half_scale = f"scale={OUT_W}:{half_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{half_h},setsar=1"
        return (
            f"[0:v]fps={OUT_FPS},split=2[l][r];"
            f"[l]crop=iw/2:ih:0:0,{half_scale}[top];"
            f"[r]crop=iw/2:ih:iw/2:0,{half_scale}[bot];"
            f"[top][bot]vstack,setsar=1[v0];"
        )

    if layout == "stack_split":
        top_h = 880
        bot_h = OUT_H - top_h
        return (
            f"[0:v]fps={OUT_FPS},split=2[a][b];"
            f"[a]scale={OUT_W}:{top_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{top_h},setsar=1[top];"
            f"[b]crop=iw*0.62:ih:iw*0.19:0,scale={OUT_W}:{bot_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{bot_h},setsar=1[bot];"
            f"[top][bot]vstack,setsar=1[v0];"
        )

    if layout == "crop":
        return f"[0:v]fps={OUT_FPS},scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},setsar=1[v0];"

    # Default / blur: 16:9 centered cleanly over Gaussian-blurred 9:16 fill.
    fg_h = min(OUT_H, int(round(OUT_W * src_h / max(1, src_w) / 2)) * 2)
    return (
        f"[0:v]fps={OUT_FPS},split=2[bgsrc][fgsrc];"
        f"[bgsrc]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=6:2,"
        f"scale={OUT_W}:{OUT_H},eq=brightness=-0.14:saturation=1.15,setsar=1[bg];"
        f"[fgsrc]scale={OUT_W}:{fg_h}:force_original_aspect_ratio=increase,crop={OUT_W}:{fg_h},setsar=1[fg];"
        f"[bg][fg]overlay=0:(H-h)/2,setsar=1[v0];"
    )


def render_viral_clip(
    source_video: Path,
    source_meta: dict[str, Any],
    words: list[dict[str, Any]],
    moment: dict[str, Any],
    channel_id: str = "clipper",
    layout: str = "",
    caption_font: str = "Poppins ExtraBold",
    caption_anim: str = "pop",
    words_per_line: int = 3,
    highlight_color: str = "#FACC15",
    caption_position: str = "bottom",
    facecam_box: tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    """Render one 9:16 clip at 1080x1920 30fps H.264/AAC and persist as a first-class Studio job."""
    cid = normalize_channel_id(channel_id or "clipper")
    start_sec = max(0.0, float(moment.get("start_sec") or 0.0))
    end_sec = max(start_sec + 3.0, float(moment.get("end_sec") or (start_sec + 30.0)))
    dur = end_sec - start_sec
    chosen_layout = str(layout or moment.get("suggested_layout") or "facecam_top")
    if chosen_layout not in {x["id"] for x in LAYOUT_SPECS}:
        chosen_layout = "facecam_top"

    src_w = int(source_meta.get("width") or 1920)
    src_h = int(source_meta.get("height") or 1080)
    if chosen_layout == "facecam_top" and facecam_box is None and src_w > src_h:
        facecam_box = detect_facecam_box(source_video, src_w, src_h)

    hook_banner = str(moment.get("hook_banner") or "").strip()
    title = str(moment.get("title") or hook_banner or "Viral Clip")[:100]
    tags = [str(t).lstrip("#") for t in (moment.get("hashtags") or ["shorts", "viral", "clips"]) if str(t).strip()][:5]

    job = job_store.create(
        {
            "channel_id": cid,
            "topic": title,
            "duration": int(round(dur)),
            "scenes": 1,
            "lang": "hinglish" if cid == "chupchaap" else "english",
            "aspect": "9:16",
            "quality": "hd",
            "render_mode": "local",
            "layout": chosen_layout,
            "caption_config": {
                "enabled": True,
                "fontFamily": caption_font,
                "style": {"pop": "bold", "box": "pill", "fill": "karaoke", "none": "minimal"}.get(caption_anim, "bold"),
                "wordsPerLine": words_per_line,
                "highlightColor": highlight_color,
                "position": caption_position,
                "uppercase": True,
            },
        },
        status="running",
        stage="Clipper · Rendering 9:16 Clip",
        channel_id=cid,
    )
    jdir = Path(job["dir"])
    final_mp4 = jdir / "clips" / "final.mp4"

    ass_text = build_clip_ass(
        words=words,
        start_sec=start_sec,
        end_sec=end_sec,
        hook_banner=hook_banner,
        layout=chosen_layout,
        caption_font=caption_font,
        caption_anim=caption_anim,
        words_per_line=words_per_line,
        highlight_color=highlight_color,
        caption_position=caption_position,
        highlight_words=moment.get("highlight_words") or [],
    )
    fc = _build_layout_filter(chosen_layout, src_w, src_h, facecam_box) + "[v0]ass=clip.ass:fontsdir=f[vout]"

    work = Path(tempfile.mkdtemp(prefix="pkc"))
    try:
        (work / "clip.ass").write_text(ass_text, encoding="utf-8")
        f_work = work / "f"
        f_work.mkdir(exist_ok=True)
        for font_file in _fonts_dir().glob("*.ttf"):
            shutil.copy2(font_file, f_work / font_file.name)

        raw_out = work / "out.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start_sec:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            str(source_video),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-map",
            "0:a:0?",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(OUT_FPS),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-shortest",
            str(raw_out),
        ]
        res = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480, creationflags=NO_WINDOW)
        if res.returncode != 0 or not raw_out.is_file():
            raise RuntimeError(f"FFmpeg clipper render failed: {(res.stderr or '')[:350]}")
        shutil.move(str(raw_out), str(final_mp4))
    except Exception as exc:
        job["status"] = "error"
        job["stage"] = "Failed"
        job["error"] = str(exc)
        job_store.save(job)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # Save Frame Editor & SEO artifacts so this clip works across /library, /editor/:jobId, /insights, and PublishModal.
    clip_words = [
        {
            "w": w["w"],
            "s": round(max(0.0, float(w["s"]) - start_sec), 2),
            "e": round(max(0.05, float(w["e"]) - start_sec), 2),
            "speaker": "host",
        }
        for w in (words or [])
        if float(w.get("s", 0.0)) >= start_sec - 0.05 and float(w.get("s", 0.0)) < end_sec
    ]
    (jdir / "words.json").write_text(json.dumps(clip_words, indent=2), encoding="utf-8")

    clip_script = {
        "title": title,
        "thumbnail_text": hook_banner[:28],
        "scenes": [
            {
                "scene_number": 1,
                "chapter": "Viral Clip",
                "speaker": "host",
                "voiceover": " ".join(w["w"] for w in clip_words),
                "duration": round(dur, 2),
            }
        ],
    }
    (jdir / "script.json").write_text(json.dumps(clip_script, indent=2, ensure_ascii=False), encoding="utf-8")
    job["script"] = clip_script

    total_frames = max(OUT_FPS, int(round(dur * OUT_FPS)))
    max_seg = int(OUT_FPS * 6.5)
    clip_shots = []
    cur_f = 0
    s_idx = 1
    while cur_f < total_frames:
        nxt_f = min(total_frames, cur_f + max_seg)
        clip_shots.append(
            {
                "id": f"shot_{s_idx:02d}",
                "a": cur_f,
                "b": nxt_f,
                "set_id": chosen_layout,
                "light": "day",
                "camera_preset": "medium_two_shot",
                "actors": [{"cast_id": "host", "anchor": "center", "expression": "excited", "action": "talk", "facing": "camera"}],
                "beat_note": moment.get("reason") or hook_banner,
            }
        )
        cur_f = nxt_f
        s_idx += 1

    clip_blueprint = {
        "title": title,
        "set_id": chosen_layout,
        "style": "clipper",
        "fps": OUT_FPS,
        "total_frames": total_frames,
        "aspect": "9:16",
        "cast": [{"id": "host", "role": "host", "outfit_color": "#FF8B33", "hat": "none", "scale": 1.0}],
        "shots": clip_shots,
    }
    (jdir / "episode.json").write_text(json.dumps(clip_blueprint, indent=2), encoding="utf-8")
    (jdir / "remotion_props.json").write_text(
        json.dumps(
            {
                "blueprint": clip_blueprint,
                "words": clip_words,
                "captionConfig": job["options"]["caption_config"],
                "fxConfig": {"vignette": False, "filmGrain": False, "zoomPunch": False, "flashOnCuts": False, "impactShake": False},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    thumb_path = jdir / "clips" / "thumbnail.jpg"
    try:
        thumbnail_layer.render_thumbnail(
            video=final_mp4,
            out_jpg=thumb_path,
            text=hook_banner or title,
            at_sec=min(1.5, dur * 0.25),
            width=1080,
        )
        shutil.copy2(thumb_path, jdir / "clips" / "final.jpg")
    except Exception:
        extract_frame(final_mp4, thumb_path, at_sec=min(1.5, dur * 0.25))

    yt_desc = f"{moment.get('youtube_caption') or title}\n\n" + " ".join(f"#{t}" for t in tags)
    seo_pack = {
        "youtube": {"title": title[:70], "description": yt_desc.strip(), "tags": tags},
        "instagram": {
            "first_line": hook_banner or title,
            "caption": str(moment.get("instagram_caption") or moment.get("reason") or title),
            "hashtags": tags,
        },
        "pinned_comment": "Wait for the twist! Agree or disagree? 👇",
    }

    qa_report = remotion_qa.check_rendered_animation(final_mp4, clip_blueprint)
    job["layers"]["story"].update(status="done", model="whisper-large-v3-turbo")
    job["layers"]["voice"].update(status="done", engine="source-audio", duration=round(dur, 2))
    job["layers"]["visuals"].update(status="done", engine="clipper", render_mode=chosen_layout, scale=1.0, qa=qa_report)
    job["layers"]["thumbnail"].update(status="done", engine="pillow-headline")
    job["layers"]["publish"].update(status="done", model="clipper-seo")
    job["blueprint"] = clip_blueprint
    job["qa"] = qa_report
    job["seo"] = seo_pack
    job["thumbnail_text"] = hook_banner[:28]
    job["thumbnail_url"] = f"/api/jobs/{job['id']}/thumbnail"
    job["status"] = "done"
    job["stage"] = "Ready"
    job["progress"] = 1.0
    job_store.save(job)
    return job
