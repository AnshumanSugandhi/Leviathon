import glob
import math
import os
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 24
SR = 44100

EPISODE_LABEL = "EP 04 · 3:14 AM ALERT"
BRAND_HANDLE = "@DEADLOCK.2D"
OUT_VIDEO = "deadlock_314am_final.mp4"
OUT_GRID = "preview_grid.png"

# Exact Hinglish script phrases mapped to scenes (0-indexed: 0..5)
SCRIPT_BEATS = [
    # Scene 0: Hook (3:14 AM Alert)
    (0, "RAAT KE 3 BAJKAR 14 MINUTE"),
    (0, "PHONE PAR EMERGENCY ALERT"),
    (0, "DARWAZE LOCK KAR LO"),
    (0, "BAHAR MAT DEKHNA"),
    # Scene 1: Rule 1 (Window Curtains)
    (1, "PEHLA NIYAM: BAHAR MAT DEKHO"),
    (1, "PEHLE 60 SECOND MEIN GALTI"),
    (1, "KHIDKI KE PARDE MAT HATANA"),
    (1, "NAZAR MILTE HI SHIKAAR"),
    # Scene 2: Rule 2 (Lights Out)
    (2, "DOOSRA NIYAM: BATTI BUJHA DO"),
    (2, "EK JALTI KHIDKI"),
    (2, "SEEDHA NISHANA BANA DETI HAI"),
    # Scene 3: Rule 3 (Barricade & Blackout)
    (3, "TEESRA NIYAM: BHAARI CHEEZ"),
    (3, "DARWAZE KE PEECHE ADDA DO"),
    (3, "SAANS BHI DHEERE LO"),
    (3, "POORA GHAR ANDHERE MEIN"),
    # Scene 4: The Twist (3 Knocks)
    (4, "DARWAZE PAR TEEN DASTAKEIN"),
    (4, "BAHAR KOI GIDGIDA RAHA HAI"),
    (4, "AAWAZ BILKUL DOST JAISI"),
    (4, "LEKIN WOH 50 KM DOOR HAI"),
    # Scene 5: Choice & CTA
    (5, "HAATH PEEPHOLE KI TARAF"),
    (5, "AAP KYA KARENGE?"),
    (5, "A: PEEPHOLE SE JHAANKEIN"),
    (5, "YA B: ANDHERE MEIN CHHIPEIN"),
    (5, "WAQT KHATAM HONE SE PEHLE"),
    (5, "PART 2: KAUN ZINDA BACHA"),
]

CRIMSON_WORDS = {
    "MAT", "DEKHNA", "DEKHO", "GALTI", "SHIKAAR", "NISHANA",
    "KHATAM", "ZINDA", "BACHA", "DOOR", "DASTAKEIN"
}
AMBER_WORDS = {
    "3", "14", "3:14", "EMERGENCY", "ALERT", "PEHLA", "DOOSRA",
    "TEESRA", "NIYAM:", "NIYAM", "60", "SECOND", "PEEPHOLE", "PART", "2:"
}
CYAN_WORDS = {
    "LOCK", "BATTI", "BUJHA", "ANDHERE", "50", "KM", "A:", "B:", "JHAANKEIN", "CHHIPEIN"
}


def find_assets():
    imgs = sorted(glob.glob("scene_*.png"))
    if len(imgs) < 6:
        imgs = sorted([p for p in glob.glob("*.png") if not p.startswith("preview_")])[:6]
    if len(imgs) < 6:
        raise FileNotFoundError("Place 6 PNGs named scene_01.png .. scene_06.png in this folder.")

    audios = sorted(glob.glob("*.mp3") + glob.glob("*.wav"))
    audios = [a for a in audios if a not in ("vo_norm.wav", "bed_sfx.wav", "final_mix.wav")]
    if not audios:
        raise FileNotFoundError("Place your Viraj .mp3 or .wav file in this folder.")
    return imgs[:6], audios[0]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def clean_and_prepare_scene(path: str) -> Image.Image:
    """Removes the bottom-right sparkle watermark via clean 9:16 crop & scales for Ken Burns."""
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    # Trim 6% from right & bottom (keeps exact 9:16 ratio and removes corner watermark)
    cw, ch = int(iw * 0.94), int(ih * 0.94)
    im = im.crop((0, 0, cw, ch))
    return im.resize((1280, 2276), Image.Resampling.BILINEAR)


def normalize_voiceover(src_audio: str) -> tuple[float, np.ndarray]:
    subprocess.run(
        ["ffmpeg", "-y", "-i", src_audio, "-ar", str(SR), "-ac", "1", "-sample_fmt", "s16", "vo_norm.wav"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    with wave.open("vo_norm.wav", "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    peak = np.max(np.abs(samples)) or 1.0
    samples = samples * (0.92 / peak)
    with wave.open("vo_norm.wav", "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((samples * 32767.0).astype(np.int16).tobytes())
    return len(samples) / SR, samples


def align_phrases(vo_samples: np.ndarray, duration: float):
    """Maps SCRIPT_BEATS onto active speech regions (or Whisper timestamps if installed)."""
    # Try faster_whisper / whisper first if available in .venv
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe("vo_norm.wav", word_timestamps=True)
        words = []
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    words.append((w.start, w.end, w.word.strip()))
        if len(words) >= 12:
            total_chars = sum(len(t) for _, t in SCRIPT_BEATS)
            word_idx = 0
            out = []
            for idx, (sc, text) in enumerate(SCRIPT_BEATS):
                share = max(1, round(len(words) * (len(text) / total_chars)))
                chunk = words[word_idx: min(len(words), word_idx + share)]
                if not chunk:
                    chunk = [words[-1]]
                st = chunk[0][0]
                en = chunk[-1][1] if idx < len(SCRIPT_BEATS) - 1 else duration
                word_idx = min(len(words) - 1, word_idx + share)
                out.append((st, max(st + 0.45, en), sc, text))
            for i in range(len(out) - 1):
                out[i] = (out[i][0], out[i + 1][0], out[i][2], out[i][3])
            out[-1] = (out[-1][0], duration, out[-1][2], out[-1][3])
            return out
    except Exception:
        pass

    # Fallback: RMS voice-activity weighted timeline so pauses stay respected
    win = int(0.05 * SR)
    n_wins = len(vo_samples) // win
    rms = np.sqrt(np.mean(vo_samples[: n_wins * win].reshape(n_wins, win) ** 2, axis=1))
    active = np.where(rms > 0.015, 1.0, 0.25)
    cum = np.cumsum(active)
    cum = cum / cum[-1]

    weights = np.array([len(t) + 4 for _, t in SCRIPT_BEATS], dtype=np.float64)
    targets = np.cumsum(weights) / np.sum(weights)

    cuts = [0.0]
    for tgt in targets[:-1]:
        w_idx = int(np.searchsorted(cum, tgt))
        cuts.append(min(duration - 0.5, max(cuts[-1] + 0.4, w_idx * 0.05)))
    cuts.append(duration)

    return [(cuts[i], cuts[i + 1], SCRIPT_BEATS[i][0], SCRIPT_BEATS[i][1]) for i in range(len(SCRIPT_BEATS))]


def build_thriller_audio(duration: float, scene_ranges: list[tuple[float, float]]):
    n = int(duration * SR)
    t = np.arange(n, dtype=np.float32) / SR
    mix = np.zeros(n, dtype=np.float32)

    # 1. 112 BPM sub-bass heartbeat pulse + dark tension drone
    beat_period = 60.0 / 112.0
    phase = (t % beat_period) / beat_period
    pulse_env = np.exp(-phase * 7.5)
    sub = 0.55 * np.sin(2 * np.pi * 55.0 * t) + 0.28 * np.sin(2 * np.pi * 110.0 * t)
    drone = 0.18 * np.sin(2 * np.pi * 82.41 * t + 0.4 * np.sin(2 * np.pi * 0.35 * t))
    drone += 0.12 * np.sin(2 * np.pi * 123.47 * t)
    mix += sub * pulse_env + drone

    def add_boom(at_sec: float, amp: float = 0.95):
        s0 = int(at_sec * SR)
        length = int(1.1 * SR)
        if s0 >= n:
            return
        e = min(n, s0 + length)
        lt = np.arange(e - s0, dtype=np.float32) / SR
        freq = 105.0 * np.exp(-lt * 4.5) + 34.0
        ph = 2 * np.pi * np.cumsum(freq) / SR
        env = np.exp(-lt * 3.8)
        mix[s0:e] += amp * np.sin(ph) * env

    def add_alert_ping(at_sec: float):
        for offset, f0 in [(0.0, 1320.0), (0.16, 1760.0)]:
            s0 = int((at_sec + offset) * SR)
            length = int(0.14 * SR)
            e = min(n, s0 + length)
            if s0 >= n:
                continue
            lt = np.arange(e - s0, dtype=np.float32) / SR
            env = np.exp(-lt * 22.0)
            mix[s0:e] += 0.42 * np.sin(2 * np.pi * f0 * lt) * env

    def add_slash_sfx(at_sec: float):
        s0 = int(at_sec * SR)
        length = int(0.45 * SR)
        e = min(n, s0 + length)
        if s0 >= n:
            return
        lt = np.arange(e - s0, dtype=np.float32) / SR
        rng = np.random.default_rng(42)
        noise = rng.standard_normal(e - s0).astype(np.float32)
        freq = 680.0 * np.exp(-lt * 8.0) + 95.0
        tone = np.sin(2 * np.pi * np.cumsum(freq) / SR)
        env = np.exp(-lt * 9.0)
        mix[s0:e] += (0.45 * tone + 0.25 * noise) * env

    def add_knock(at_sec: float):
        s0 = int(at_sec * SR)
        length = int(0.24 * SR)
        e = min(n, s0 + length)
        if s0 >= n:
            return
        lt = np.arange(e - s0, dtype=np.float32) / SR
        body = 0.75 * np.sin(2 * np.pi * 138.0 * lt) * np.exp(-lt * 28.0)
        thud = 0.95 * np.sin(2 * np.pi * 66.0 * lt) * np.exp(-lt * 18.0)
        mix[s0:e] += 0.85 * (body + thud)

    def add_tick(at_sec: float):
        s0 = int(at_sec * SR)
        length = int(0.035 * SR)
        e = min(n, s0 + length)
        if s0 >= n:
            return
        lt = np.arange(e - s0, dtype=np.float32) / SR
        mix[s0:e] += 0.35 * np.sin(2 * np.pi * 1150.0 * lt) * np.exp(-lt * 95.0)

    # Opening boom + phone alert ping
    add_boom(0.0, 1.0)
    add_alert_ping(1.1)

    # Scene cut booms & scene-specific SFX
    for idx, (st, en) in enumerate(scene_ranges):
        if idx > 0:
            add_boom(st, 0.72)
        if idx in (1, 2):  # Mistake X slashes on Rules 1 & 2
            add_slash_sfx(st + (en - st) * 0.45)
        if idx == 4:  # 3 slow door knocks
            mid = st + (en - st) * 0.22
            add_knock(mid)
            add_knock(mid + 0.65)
            add_knock(mid + 1.30)
        if idx == 5:  # Ticking clock during A/B choice
            tick_t = st + 0.4
            while tick_t < duration - 3.6:
                add_tick(tick_t)
                tick_t += 0.5

    # End-card reveal boom
    add_boom(max(0.0, duration - 3.6), 0.9)

    mix = np.tanh(mix) * 0.85
    with wave.open("bed_sfx.wav", "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((mix * 32767.0).astype(np.int16).tobytes())

    # Mix VO (0 dB) + thriller bed/SFX (-15.5 dB)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", "vo_norm.wav",
            "-i", "bed_sfx.wav",
            "-filter_complex", "[1:a]volume=-15.5dB[bed];[0:a][bed]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[out]",
            "-map", "[out]", "-ar", str(SR), "-ac", "2", "final_mix.wav",
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def wrap_two_lines(text: str, max_chars: int = 23) -> list[str]:
    words = text.split()
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if len(trial) <= max_chars or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    if len(lines) > 2:
        mid = len(words) // 2
        lines = [" ".join(words[:mid]), " ".join(words[mid:])]
    return lines


def word_color(word: str):
    clean = re.sub(r"[^A-Z0-9:]", "", word.upper())
    if clean in CRIMSON_WORDS or word.upper() in CRIMSON_WORDS:
        return (255, 77, 77)
    if clean in AMBER_WORDS or word.upper() in AMBER_WORDS:
        return (251, 191, 36)
    if clean in CYAN_WORDS or word.upper() in CYAN_WORDS:
        return (56, 189, 248)
    return (255, 255, 255)


def make_scrim() -> Image.Image:
    grad = np.zeros((H, W, 4), dtype=np.uint8)
    y = np.arange(H, dtype=np.float32)[:, None]
    top_a = np.clip((340.0 - y) / 340.0, 0.0, 1.0) * 195.0
    bot_a = np.clip((y - 1100.0) / 820.0, 0.0, 1.0) * 225.0
    grad[:, :, 3] = np.maximum(top_a, bot_a).astype(np.uint8)
    return Image.fromarray(grad, mode="RGBA")


def ken_burns_crop(scene_img: Image.Image, progress: float, mode: int) -> Image.Image:
    sw, sh = scene_img.size  # 1280 x 2276
    if mode == 0:  # Slow zoom in
        scale = 1.0 - 0.12 * progress
        cw, ch = int(sw * scale), int(sh * scale)
        x0, y0 = (sw - cw) // 2, (sh - ch) // 2
    elif mode == 1:  # Slow pan right
        cw, ch = int(sw * 0.90), int(sh * 0.90)
        x0 = int((sw - cw) * progress)
        y0 = (sh - ch) // 2
    elif mode == 2:  # Slow tilt up
        cw, ch = int(sw * 0.90), int(sh * 0.90)
        x0 = (sw - cw) // 2
        y0 = int((sh - ch) * (1.0 - progress))
    else:  # Slow zoom out
        scale = 0.88 + 0.12 * progress
        cw, ch = int(sw * scale), int(sh * scale)
        x0, y0 = (sw - cw) // 2, (sh - ch) // 2
    return scene_img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)


def draw_crimson_x(overlay: Image.Image, anim_p: float):
    if anim_p <= 0.0 or anim_p >= 1.0:
        return
    draw = ImageDraw.Draw(overlay)
    alpha = int(235 * math.sin(min(1.0, anim_p) * math.pi))
    cx, cy = W // 2, 740
    r = 210
    p1 = min(1.0, anim_p * 2.4)
    p2 = max(0.0, min(1.0, (anim_p - 0.18) * 2.4))
    # Subtle red flash
    draw.rectangle([0, 0, W, H], fill=(220, 20, 30, int(alpha * 0.14)))
    if p1 > 0:
        x1, y1 = cx - r, cy - r
        x2, y2 = int(x1 + 2 * r * p1), int(y1 + 2 * r * p1)
        draw.line([(x1, y1), (x2, y2)], fill=(255, 55, 55, alpha), width=28)
    if p2 > 0:
        x1, y1 = cx + r, cy - r
        x2, y2 = int(x1 - 2 * r * p2), int(y1 + 2 * r * p2)
        draw.line([(x1, y1), (x2, y2)], fill=(255, 55, 55, alpha), width=28)


def draw_ab_overlay(overlay: Image.Image, font_card: ImageFont.FreeTypeFont, timer_p: float):
    draw = ImageDraw.Draw(overlay)
    cards = [
        ("A", "PEEPHOLE SE JHAANKEIN", (255, 77, 77), 620),
        ("B", "ANDHERE MEIN CHHIPEIN", (56, 189, 248), 750),
    ]
    for key, label, col, y in cards:
        draw.rounded_rectangle([90, y, W - 90, y + 102], radius=18, fill=(12, 14, 20, 210), outline=(*col, 220), width=4)
        draw.rounded_rectangle([112, y + 16, 182, y + 86], radius=12, fill=(*col, 240))
        draw.text((133, y + 25), key, font=font_card, fill=(10, 12, 16, 255))
        draw.text((210, y + 28), label, font=font_card, fill=(255, 255, 255, 255))

    # Shrinking countdown bar
    bar_w = int((W - 180) * max(0.0, 1.0 - timer_p))
    draw.rounded_rectangle([90, 885, W - 90, 905], radius=10, fill=(30, 35, 45, 200))
    if bar_w > 10:
        draw.rounded_rectangle([90, 885, 90 + bar_w, 905], radius=10, fill=(251, 191, 36, 245))


def draw_captions(overlay: Image.Image, text: str, font: ImageFont.FreeTypeFont, age: float):
    lines = wrap_two_lines(text, max_chars=23)
    slide = int(max(0.0, 1.0 - age / 0.10) * 26)
    alpha = int(min(1.0, age / 0.08) * 255)
    draw = ImageDraw.Draw(overlay)

    line_h = 78
    start_y = 1365 + slide - ((len(lines) - 1) * line_h // 2)

    for li, line in enumerate(lines):
        words = line.split()
        space_w = draw.textbbox((0, 0), " ", font=font)[2]
        widths = [draw.textbbox((0, 0), w, font=font)[2] for w in words]
        total_w = sum(widths) + space_w * max(0, len(words) - 1)
        x = (W - total_w) // 2
        y = start_y + li * line_h

        for w, ww in zip(words, widths):
            col = word_color(w)
            # Drop shadow + thick dark outline
            draw.text((x + 4, y + 6), w, font=font, fill=(0, 0, 0, int(alpha * 0.85)))
            draw.text(
                (x, y), w, font=font,
                fill=(*col, alpha),
                stroke_width=7, stroke_fill=(8, 10, 14, alpha),
            )
            x += ww + space_w


def draw_end_card(frame: Image.Image, t_in_end: float, font_big: ImageFont.FreeTypeFont, font_med: ImageFont.FreeTypeFont):
    fade = min(1.0, t_in_end / 0.45)
    ov = Image.new("RGBA", (W, H), (8, 10, 15, int(225 * fade)))
    draw = ImageDraw.Draw(ov)

    cx, cy = W // 2, 720
    pulse = 1.0 + 0.05 * math.sin(t_in_end * 7.5)
    r_outer = int(148 * pulse)
    a = int(255 * fade)

    # Pulsing amber ring + emblem
    draw.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], outline=(251, 191, 36, a), width=10)
    draw.ellipse([cx - 126, cy - 126, cx + 126, cy + 126], fill=(18, 22, 30, a), outline=(255, 77, 77, a), width=4)
    draw.text((cx - 86, cy - 38), "D2D", font=font_big, fill=(251, 191, 36, a))

    # Stacked CTA copy
    items = [
        ("VOTE A OR B NOW", font_big, (255, 255, 255, a), 935),
        (BRAND_HANDLE, font_big, (251, 191, 36, a), 1025),
        ("LIKE + FOLLOW · PART 2 TOMORROW", font_med, (255, 77, 77, a), 1120),
    ]
    for txt, fnt, col, y in items:
        tw = draw.textbbox((0, 0), txt, font=fnt)[2]
        draw.text(((W - tw) // 2, y), txt, font=fnt, fill=col, stroke_width=5, stroke_fill=(0, 0, 0, a))

    # Amber accent bar
    draw.rounded_rectangle([cx - 180, 1205, cx + 180, 1217], radius=6, fill=(251, 191, 36, a))
    return Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")


def main():
    img_paths, audio_path = find_assets()
    print(f"Found {len(img_paths)} scenes and audio: {audio_path}")

    scenes = [clean_and_prepare_scene(p) for p in img_paths]
    duration, vo_samples = normalize_voiceover(audio_path)
    print(f"Voiceover duration: {duration:.2f}s")

    phrases = align_phrases(vo_samples, duration)

    # Derive contiguous scene time ranges from aligned phrases
    scene_ranges = []
    for s_idx in range(6):
        s_phrases = [p for p in phrases if p[2] == s_idx]
        st = s_phrases[0][0] if s_phrases else (duration * s_idx / 6.0)
        en = s_phrases[-1][1] if s_phrases else (duration * (s_idx + 1) / 6.0)
        scene_ranges.append((st, en))
    scene_ranges[0] = (0.0, scene_ranges[0][1])
    for i in range(5):
        scene_ranges[i] = (scene_ranges[i][0], scene_ranges[i + 1][0])
    scene_ranges[5] = (scene_ranges[5][0], duration)

    print("Synthesizing thriller sub-bass bed + SFX...")
    build_thriller_audio(duration, scene_ranges)

    font_cap = load_font(60)
    font_hdr = load_font(30)
    font_card = load_font(36)
    font_big = load_font(64)
    font_med = load_font(38)

    scrim = make_scrim()
    rng = np.random.default_rng(72)
    particles = np.column_stack([
        rng.uniform(40, W - 40, 45),
        rng.uniform(0, H, 45),
        rng.uniform(25, 70, 45),
        rng.uniform(2, 5, 45),
    ])

    total_frames = int(math.ceil(duration * FPS))
    endcard_start = max(0.0, duration - 3.6)
    sample_indices = {int(total_frames * r) for r in (0.06, 0.24, 0.42, 0.60, 0.78, 0.95)}
    grid_samples = []

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", "final_mix.wav",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        OUT_VIDEO,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    print(f"Rendering {total_frames} frames ({W}x{H} @ {FPS}fps)...")
    for f in range(total_frames):
        t = f / FPS
        # Active scene index
        s_idx = 5
        for idx, (st, en) in enumerate(scene_ranges):
            if st <= t < en:
                s_idx = idx
                break

        st, en = scene_ranges[s_idx]
        s_prog = min(1.0, max(0.0, (t - st) / max(0.1, en - st)))
        frame = ken_burns_crop(scenes[s_idx], s_prog, s_idx % 4)

        # 0.25s cross-dissolve from previous scene
        if s_idx > 0 and (t - st) < 0.25:
            blend_a = (t - st) / 0.25
            prev_frame = ken_burns_crop(scenes[s_idx - 1], 1.0, (s_idx - 1) % 4)
            frame = Image.blend(prev_frame, frame, blend_a)

        # Blackout flicker at end of Scene 3 ("poora ghar andhere mein")
        if s_idx == 3 and s_prog > 0.78:
            dark_k = max(0.12, 1.0 - (s_prog - 0.78) * 3.8)
            frame = Image.fromarray((np.asarray(frame, dtype=np.float32) * dark_k).astype(np.uint8))

        # Scrim + drifting amber/ash particles
        comp = Image.alpha_composite(frame.convert("RGBA"), scrim)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(ov)

        for px, py, spd, rad in particles:
            cy_p = (py - spd * t) % H
            cx_p = (px + 14.0 * math.sin(t * 1.4 + px)) % W
            pa = int(95 + 55 * math.sin(t * 3.0 + py))
            odraw.ellipse([cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad], fill=(251, 191, 36, pa))

        # Crimson X callout on Rules 1 & 2
        if s_idx in (1, 2):
            x_age = (t - (st + (en - st) * 0.42)) / 0.95
            draw_crimson_x(ov, x_age)

        # A/B interactive cards before end-card in Scene 5
        if s_idx == 5 and t < endcard_start:
            ab_p = (t - st) / max(0.5, endcard_start - st)
            draw_ab_overlay(ov, font_card, ab_p)

        # Top header + amber progress bar (y=152)
        odraw.text((64, 106), EPISODE_LABEL, font=font_hdr, fill=(255, 255, 255, 220))
        bw = odraw.textbbox((0, 0), "DEADLOCK.2D", font=font_hdr)[2]
        odraw.text((W - 64 - bw, 106), "DEADLOCK.2D", font=font_hdr, fill=(251, 191, 36, 220))
        odraw.rectangle([64, 152, W - 64, 160], fill=(255, 255, 255, 55))
        fill_x = 64 + int((W - 128) * min(1.0, t / duration))
        odraw.rectangle([64, 152, fill_x, 160], fill=(251, 191, 36, 245))

        # Synced kinetic captions (hidden during final CTA end-card)
        if t < endcard_start:
            for pst, pen, _, ptxt in phrases:
                if pst <= t < pen:
                    draw_captions(ov, ptxt, font_cap, t - pst)
                    break

        frame = Image.alpha_composite(comp, ov).convert("RGB")

        # Animated CTA End-Card for final 3.6s
        if t >= endcard_start:
            frame = draw_end_card(frame, t - endcard_start, font_big, font_med)

        if f in sample_indices and len(grid_samples) < 6:
            grid_samples.append(frame.resize((360, 640), Image.Resampling.BILINEAR))

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    proc.wait()

    # Build 3x2 verification contact sheet
    while len(grid_samples) < 6:
        grid_samples.append(grid_samples[-1])
    grid = Image.new("RGB", (360 * 3, 640 * 2), (10, 12, 16))
    for i, thumb in enumerate(grid_samples[:6]):
        grid.paste(thumb, ((i % 3) * 360, (i // 3) * 640))
    grid.save(OUT_GRID)

    print(f"Done! Created {OUT_VIDEO} and {OUT_GRID}")


if __name__ == "__main__":
    main()