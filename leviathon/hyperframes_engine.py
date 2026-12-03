"""HyperFrames HTML/CSS/GSAP deterministic video & key-art rendering engine for Leviathon.

Replaces procedural Pillow/NumPy frame loops with real headless-Chrome + GSAP + FFmpeg
renders via the `hyperframes` CLI (`heygen-com/hyperframes`), running 100% offline
with vendored GSAP and bundled Studio fonts.
"""
import html
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from studio import config as studio_config
from studio.media import NO_WINDOW

VENDOR_GSAP = Path(__file__).resolve().parent / "assets" / "vendor" / "gsap.min.js"
STYLE_PREVIEWS_DIR = Path(__file__).resolve().parent / "assets" / "style_previews"

RENDER_SIZES = {
    "9:16": (540, 960),
    "16:9": (960, 540),
    "1:1": (640, 640),
}

TARGET_SIZES = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}

_RENDER_LOCK = threading.Lock()

_PREVIEW_BRIEFS = {
    "claymation": ("Stop-motion plasticine clay office worker walking", "CLAYMATION", 0),
    "anime": ("Japanese 2D anime cel office summer window sea", "ANIME", 1),
    "pixel_art": ("16-bit retro synthwave night pixel office", "PIXEL ART", 2),
    "flat_vector": ("Lineless 2D flat vector botanical studio", "FLAT VECTOR", 0),
    "comic_book": ("Vintage pop-art ink halftone comic loft", "COMIC BOOK", 2),
    "3d_animation": ("Theatrical 3D CGI moonlit studio office", "3D ANIMATION", 0),
    "cartoon": ("Vibrant 2D TV cartoon Southwest cactus office", "CARTOON", 0),
    "retro_low_poly": ("Alpine daylight faceted retro low-poly 3D", "LOW POLY", 1),
    "storybook": ("Warm sepia ink watercolor cottage office", "STORYBOOK", 1),
    "toy_bricks": ("Miniature ABS plastic toy bricks office", "TOY BRICKS", 0),
    "none": ("Clean raw prompt studio canvas", "RAW PROMPT", 0),
}


def pick_archetype(prompt: str, idx: int = 0) -> str:
    """Choose a visually distinct motion motif from scene cues + index rotation."""
    low = (prompt or "").lower().replace("clean depth", "").replace("depth of field", "")
    rules = {
        "sacred_lotus": ("sacred", "lotus", "mandala", "yantra", "satyaloka", "brahma", "temple", "divine", "spirit", "soul", "meditat", "chakra", "crown", "merge"),
        "subterranean_vault": ("underworld", "subterranean", "nether", "patala", "atala", "vitala", "sutala", "mahatala", "rasatala", "abyss", "cavern", "plunges downward", "descending", "serpent", "naga", "obsidian", "crimson"),
        "celestial_strata": ("loka", "realm", "heaven", "tier", "plane", "ascend", "celestial", "swarga", "maharloka", "janaloka", "tapoloka", "pillar", "column", "stack", "stair", "summit"),
        "desire_drop": ("drop", "desire", "yearn", "water", "ocean", "ripple", "tear", "seed", "spark"),
        "big_bang": ("bang", "origin", "birth", "singularity", "explosion", "cosmic", "expand", "universe", "galaxy", "sphere", "world"),
        "constellation": ("connect", "mind", "conscious", "neuron", "lattice", "web", "star", "constellation", "network", "orbit", "node"),
        "aurora_flow": ("time", "flow", "aurora", "wave", "stream", "energy", "drift", "flare"),
    }
    rot = ("celestial_strata", "sacred_lotus", "aurora_flow", "constellation", "subterranean_vault", "big_bang", "desire_drop")
    best_name, best_score = rot[idx % len(rot)], 0
    for offset in range(len(rot)):
        name = rot[(idx + offset) % len(rot)]
        hits = sum(1 for kw in rules[name] if kw in low)
        score = hits * 10 - (offset if hits == 0 else 0)
        if name == rot[idx % len(rot)] and hits >= 1:
            score += 4
        if score > best_score:
            best_score, best_name = score, name
    return best_name


def _find_hyperframes_cmd() -> list[str]:
    """Locate the installed `hyperframes` CLI executable across Windows and POSIX."""
    env_bin = os.environ.get("LEVIATHON_HYPERFRAMES_BIN", "").strip()
    if env_bin:
        return [env_bin]
    direct = shutil.which("hyperframes")
    if direct:
        return [direct]
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        for cand in (
            Path(appdata) / "npm" / "hyperframes.cmd",
            Path(appdata) / "npm" / "hyperframes",
        ):
            if cand.is_file():
                return [str(cand)]
    npx = shutil.which("npx")
    if npx:
        return [npx, "--no-install", "hyperframes"]
    raise RuntimeError("HyperFrames CLI is not installed. Run: npm install -g hyperframes")


def _find_browser_path() -> str:
    """Return an installed Chrome/Edge executable so HyperFrames skips downloading headless-shell."""
    for var in ("HYPERFRAMES_BROWSER_PATH", "PRODUCER_HEADLESS_SHELL_PATH", "PUPPETEER_EXECUTABLE_PATH"):
        val = os.environ.get(var, "").strip()
        if val and Path(val).is_file():
            return val
    candidates = []
    if os.name == "nt":
        for base in (
            os.environ.get("ProgramW6432"),
            os.environ.get("PROGRAMFILES"),
            os.environ.get("PROGRAMFILES(X86)"),
            os.environ.get("LOCALAPPDATA"),
        ):
            if base:
                candidates.extend([
                    Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe",
                    Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                ])
    else:
        candidates.extend([
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/chromium"),
            Path("/usr/bin/chromium-browser"),
        ])
    for p in candidates:
        try:
            if p.is_file():
                return str(p)
        except OSError:
            continue
    return ""


def _build_env() -> dict:
    env = dict(os.environ)
    browser = _find_browser_path()
    if browser:
        env["HYPERFRAMES_BROWSER_PATH"] = browser
    # Clear any stale interrupted install lock from a prior crash if older than 120s? No, leave normal locking intact.
    return env


def _copy_runtime_assets(proj: Path) -> str:
    """Stage local gsap.min.js and bundled fonts into `proj` for offline deterministic rendering."""
    if VENDOR_GSAP.is_file():
        shutil.copyfile(VENDOR_GSAP, proj / "gsap.min.js")
        gsap_tag = '<script src="./gsap.min.js"></script>'
    else:
        gsap_tag = '<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>'

    fonts_dir = Path(studio_config.__file__).resolve().parent / "fonts"
    font_css = []
    for fname, family, weight in (
        ("Poppins-ExtraBold.ttf", "LevDisplay", "800"),
        ("Anton-Regular.ttf", "LevPoster", "700"),
        ("Bangers-Regular.ttf", "LevComic", "700"),
    ):
        fp = fonts_dir / fname
        if fp.is_file():
            shutil.copyfile(fp, proj / fname)
            font_css.append(
                f"@font-face {{ font-family: '{family}'; src: url('./{fname}') format('truetype'); font-weight: {weight}; font-display: block; }}"
            )
    return gsap_tag + "\n<style>\n" + "\n".join(font_css) + "\n</style>"


def _scene_svg(motif: str, preset: str, rw: int, rh: int, idx: int) -> str:
    """Build deterministic vector art SVG tailored to motif and visual style preset."""
    cx, cy = rw / 2, rh / 2
    s = min(rw, rh)

    if preset == "cartoon_2d":
        sky = "#FCE38A" if idx % 2 == 0 else "#BAE6FD"
        hill = "#F38181" if idx % 2 == 0 else "#6EE7B7"
        char_col = "#FF8B33" if idx % 2 == 0 else "#60A5FA"
        return f"""
        <svg class="art" viewBox="0 0 {rw} {rh}" width="{rw}" height="{rh}" xmlns="http://www.w3.org/2000/svg">
          <rect width="{rw}" height="{rh}" fill="{sky}"/>
          <path d="M0 {rh*0.66:.0f} Q {rw*0.35:.0f} {rh*0.56:.0f} {rw} {rh*0.68:.0f} L {rw} {rh} L 0 {rh} Z" fill="{hill}" stroke="#1E1612" stroke-width="6"/>
          <g id="hero-prop">
            <rect x="{cx - s*0.24:.0f}" y="{cy - s*0.22:.0f}" width="{s*0.48:.0f}" height="{s*0.42:.0f}" rx="28" fill="#FFFFFF" stroke="#1E1612" stroke-width="7"/>
            <rect x="{cx - s*0.16:.0f}" y="{cy - s*0.14:.0f}" width="{s*0.32:.0f}" height="{s*0.22:.0f}" rx="18" fill="{char_col}" stroke="#1E1612" stroke-width="5"/>
            <rect x="{cx - s*0.09:.0f}" y="{cy - s*0.07:.0f}" width="{s*0.06:.0f}" height="{s*0.06:.0f}" rx="6" fill="#1E1612"/>
            <rect x="{cx + s*0.03:.0f}" y="{cy - s*0.07:.0f}" width="{s*0.06:.0f}" height="{s*0.06:.0f}" rx="6" fill="#1E1612"/>
            <path d="M {cx - s*0.06:.0f} {cy + s*0.03:.0f} Q {cx:.0f} {cy + s*0.08:.0f} {cx + s*0.06:.0f} {cy + s*0.03:.0f}" fill="none" stroke="#1E1612" stroke-width="5" stroke-linecap="round"/>
          </g>
        </svg>"""

    if motif == "sacred_lotus":
        polys = []
        for layer_i in range(4):
            sides = 4 if layer_i % 2 == 0 else 8
            rad = s * (0.14 + layer_i * 0.075)
            col = "#FFC869" if layer_i % 2 == 0 else "#78DCFF"
            pts = " ".join(
                f"{cx + rad * __import__('math').cos(k * 6.283185 / sides + layer_i * 0.35):.1f},{cy + rad * __import__('math').sin(k * 6.283185 / sides + layer_i * 0.35):.1f}"
                for k in range(sides)
            )
            polys.append(f'<polygon class="ring ring-{layer_i}" points="{pts}" fill="none" stroke="{col}" stroke-width="2.5" stroke-opacity="0.82"/>')
        return f'<svg class="art" viewBox="0 0 {rw} {rh}" width="{rw}" height="{rh}" xmlns="http://www.w3.org/2000/svg">{"".join(polys)}</svg>'

    if motif == "subterranean_vault":
        lines = []
        for lv in range(7):
            py = rh * (0.24 + lv * 0.09)
            sp = rw * (0.18 + lv * 0.04)
            col = "#FF6E50" if lv % 2 == 0 else "#41E1C3"
            lines.append(f'<polyline class="strata" points="{cx-sp:.1f},{py:.1f} {cx:.1f},{py+rh*0.035:.1f} {cx+sp:.1f},{py:.1f}" fill="none" stroke="{col}" stroke-width="2.5" stroke-opacity="0.82"/>')
        return f'<svg class="art" viewBox="0 0 {rw} {rh}" width="{rw}" height="{rh}" xmlns="http://www.w3.org/2000/svg">{"".join(lines)}</svg>'

    if motif == "celestial_strata":
        tiers = []
        for lv in range(7):
            py = rh * (0.82 - lv * 0.09)
            sp = rw * (0.40 - lv * 0.032)
            col = "#FFC369" if lv % 2 == 0 else "#6EDCFF"
            tiers.append(f'<line class="strata" x1="{cx-sp:.1f}" y1="{py:.1f}" x2="{cx+sp:.1f}" y2="{py:.1f}" stroke="{col}" stroke-width="3" stroke-opacity="0.85"/>')
            tiers.append(f'<polyline class="strata" points="{cx-sp:.1f},{py:.1f} {cx:.1f},{py-rh*0.028:.1f} {cx+sp:.1f},{py:.1f}" fill="none" stroke="{col}" stroke-width="1.4" stroke-opacity="0.45"/>')
        return f'<svg class="art" viewBox="0 0 {rw} {rh}" width="{rw}" height="{rh}" xmlns="http://www.w3.org/2000/svg">{"".join(tiers)}</svg>'

    # Constellation / Aurora / Cosmic default SVG lattice
    import math
    nodes = []
    edges = []
    pts = []
    for k in range(10):
        ang = k * math.tau / 10.0 + idx * 0.4
        r = s * (0.20 + 0.12 * ((k * 3) % 3))
        px = cx + math.cos(ang) * r
        py = cy + math.sin(ang) * r * 0.85
        pts.append((px, py))
    for i, (ax, ay) in enumerate(pts):
        bx, by = pts[(i + 3) % len(pts)]
        edges.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#7DD2FF" stroke-width="1.6" stroke-opacity="0.48"/>')
        col = "#FFB95F" if i % 3 == 0 else "#AFE6FF"
        nodes.append(f'<polygon points="{ax:.1f},{ay-6:.1f} {ax+6:.1f},{ay:.1f} {ax:.1f},{ay+6:.1f} {ax-6:.1f},{ay:.1f}" fill="{col}" fill-opacity="0.9"/>')
    return f'<svg class="art" viewBox="0 0 {rw} {rh}" width="{rw}" height="{rh}" xmlns="http://www.w3.org/2000/svg">{"".join(edges)}{"".join(nodes)}</svg>'


def _build_html(prompt: str, dur: float, rw: int, rh: int, idx: int,
                chapter: str, style_preset: str, fps: int, header_scripts: str) -> str:
    """Create a deterministic, seekable HyperFrames HTML composition."""
    preset = (style_preset or "motion_graphics").strip().lower()
    motif = pick_archetype(prompt, idx)
    chap_raw = " ".join(re.sub(r"[^A-Za-z0-9\s\-:!?&/]", "", (chapter or "")).split()).upper()[:26]
    prompt_snippet = html.escape(" ".join((prompt or "").split())[:68])
    chap_words = chap_raw.split() if chap_raw else ["SCENE", f"{idx + 1:02d}"]
    lead_words = html.escape(" ".join(chap_words[:-1]))
    power_word = html.escape(chap_words[-1])

    bg_map = {
        "explainer_hud": "radial-gradient(circle at 50% 44%, #3D1219 0%, #19090D 58%, #090507 100%)",
        "cartoon_2d": "linear-gradient(180deg, #FEF3C7 0%, #FDE68A 100%)",
        "3d_animation": "radial-gradient(circle at 50% 36%, #2C1E4A 0%, #120E24 62%, #07060F 100%)",
        "kinetic_typography": "linear-gradient(155deg, #101218 0%, #1C1917 65%, #2B1610 100%)",
        "anime": "linear-gradient(180deg, #1E1B4B 0%, #7C2D12 68%, #090A14 100%)",
        "comic_noir": "radial-gradient(circle at 50% 45%, #27272A 0%, #09090B 82%)",
        "cinematic": "radial-gradient(circle at 50% 42%, #29201B 0%, #0E0B0A 78%)",
        "motion_graphics": "radial-gradient(circle at 50% 45%, #162447 0%, #0A0E1C 68%, #05070E 100%)",
        "none": "linear-gradient(160deg, #121520 0%, #090B12 100%)",
    }
    bg_css = bg_map.get(preset, bg_map["motion_graphics"])
    svg_layer = _scene_svg(motif, preset, rw, rh, idx)

    hud_block = ""
    if preset == "explainer_hud":
        step_num = (idx % 5) + 1
        pills = "".join(
            f'<span class="step-pill{" active" if s == step_num else ""}">0{s}</span>'
            for s in range(1, 6)
        )
        bars = "".join(f'<span class="wbar" data-i="{b}"></span>' for b in range(12))
        hud_block = f"""
        <div class="hud-steps clip" data-start="0" data-duration="{dur:.2f}" data-track-index="1">{pills}</div>
        <div class="hud-cards clip" data-start="0" data-duration="{dur:.2f}" data-track-index="2">
          <div class="hud-card" id="card-a">
            <div class="card-tag">STEP 0{step_num} · PIPELINE</div>
            <div class="card-title">{lead_words + " " if lead_words else ""}<span class="power">{power_word}</span></div>
            <div class="card-sub">{prompt_snippet}</div>
          </div>
          <div class="hud-card hud-wave" id="card-b">
            <div class="card-tag">AUDIO / MOTION SYNC</div>
            <div class="wave-row">{bars}</div>
          </div>
        </div>"""
    elif preset == "kinetic_typography":
        hud_block = f"""
        <div class="kinetic-wrap clip" data-start="0" data-duration="{dur:.2f}" data-track-index="1">
          <div class="k-bar" id="k-bar"></div>
          <div class="k-lead">{lead_words or "KEY INSIGHT"}</div>
          <div class="k-power">{power_word}</div>
          <div class="k-sub">{prompt_snippet}</div>
        </div>"""

    badge_block = ""
    if chap_raw and preset not in ("explainer_hud", "kinetic_typography"):
        badge_block = f"""
        <div class="chap-badge clip" id="chap-badge" data-start="0" data-duration="{dur:.2f}" data-track-index="1">
          <span class="chap-accent"></span>
          <span class="chap-text">{html.escape(chap_raw)}</span>
        </div>"""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width={rw}, height={rh}" />
  {header_scripts}
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    html, body {{ width: {rw}px; height: {rh}px; overflow: hidden; background: #07080D; }}
    #root {{
      position: relative; width: {rw}px; height: {rh}px; overflow: hidden;
      background: {bg_css};
      font-family: 'LevDisplay', system-ui, -apple-system, sans-serif;
      color: #F8FAFC;
    }}
    .stage {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }}
    .art {{ width: 100%; height: 100%; display: block; }}
    .glow-orb {{
      position: absolute; width: {int(min(rw, rh)*0.68)}px; height: {int(min(rw, rh)*0.68)}px;
      border-radius: 999px; filter: blur(48px); opacity: 0.32;
      background: radial-gradient(circle, #FF8B33 0%, #38BDF8 60%, transparent 100%);
    }}
    .chap-badge {{
      position: absolute; top: {int(rh*0.044)}px; left: {int(rw*0.06)}px; right: {int(rw*0.06)}px;
      display: flex; align-items: center; gap: 10px; padding: 10px 14px;
      background: rgba(10, 12, 20, 0.72); border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 10px;
    }}
    .chap-accent {{ width: 5px; height: 22px; border-radius: 4px; background: #FF8B33; flex: none; }}
    .chap-text {{ font-size: {max(16, int(rw*0.036))}px; font-weight: 800; letter-spacing: 0.04em; color: #F8F4F0; }}
    .hud-steps {{
      position: absolute; top: {int(rh*0.05)}px; left: {int(rw*0.06)}px; right: {int(rw*0.06)}px;
      display: flex; gap: 8px; justify-content: center;
    }}
    .step-pill {{
      padding: 6px 12px; border-radius: 999px; font-size: 13px; font-weight: 800;
      background: rgba(255,255,255,0.08); color: rgba(255,255,255,0.55); border: 1px solid rgba(255,255,255,0.12);
    }}
    .step-pill.active {{ background: #DC2626; color: #FFFFFF; border-color: #FCA5A5; }}
    .hud-cards {{
      position: absolute; left: {int(rw*0.07)}px; right: {int(rw*0.07)}px; top: {int(rh*0.24)}px;
      display: flex; flex-direction: column; gap: 18px;
    }}
    .hud-card {{
      padding: 20px; border-radius: 16px; background: rgba(20, 10, 14, 0.78);
      border: 1px solid rgba(255, 139, 51, 0.35);
    }}
    .card-tag {{ font-size: 12px; letter-spacing: 0.12em; color: #FDBA74; font-weight: 800; margin-bottom: 8px; }}
    .card-title {{ font-size: {max(24, int(rw*0.062))}px; font-weight: 800; line-height: 1.08; color: #FFFFFF; }}
    .card-title .power {{ color: #FB7185; display: inline-block; }}
    .card-sub {{ margin-top: 10px; font-size: {max(13, int(rw*0.027))}px; color: #CBD5E1; line-height: 1.35; }}
    .wave-row {{ display: flex; align-items: flex-end; gap: 7px; height: 48px; margin-top: 8px; }}
    .wbar {{ flex: 1; height: 14px; border-radius: 4px; background: linear-gradient(180deg, #FF8B33, #FB7185); }}
    .kinetic-wrap {{
      position: absolute; left: {int(rw*0.08)}px; right: {int(rw*0.08)}px; top: {int(rh*0.26)}px;
      display: flex; flex-direction: column; gap: 10px;
    }}
    .k-bar {{ width: 96px; height: 8px; background: #FF8B33; border-radius: 4px; }}
    .k-lead {{ font-size: {max(20, int(rw*0.048))}px; font-weight: 800; color: #CBD5E1; letter-spacing: 0.06em; }}
    .k-power {{ font-family: 'LevPoster', 'LevDisplay', sans-serif; font-size: {max(44, int(rw*0.13))}px; line-height: 0.96; color: #FFFFFF; }}
    .k-sub {{ font-size: {max(14, int(rw*0.03))}px; color: #94A3B8; max-width: 90%; }}
    .progress-bar {{
      position: absolute; left: 0; bottom: 0; height: 5px; width: 100%;
      background: #FF8B33; transform-origin: left center;
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.2f}" data-width="{rw}" data-height="{rh}" data-fps="{fps}">
    <div class="stage clip" id="stage" data-start="0" data-duration="{dur:.2f}" data-track-index="0">
      <div class="glow-orb" id="orb"></div>
      {svg_layer}
    </div>
    {hud_block}
    {badge_block}
    <div class="progress-bar clip" id="progress-bar" data-start="0" data-duration="{dur:.2f}" data-track-index="3"></div>
  </div>
  <script>
    const dur = {dur:.2f};
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#stage", {{ scale: 1.0, opacity: 0.88 }}, {{ scale: 1.07, opacity: 1.0, duration: dur, ease: "none" }}, 0);
    tl.fromTo("#orb", {{ scale: 0.85, opacity: 0.22 }}, {{ scale: 1.18, opacity: 0.42, duration: dur, ease: "sine.inOut" }}, 0);
    tl.fromTo("#progress-bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: dur, ease: "none" }}, 0);
    if (document.querySelector("#chap-badge")) {{
      tl.fromTo("#chap-badge", {{ opacity: 0, y: -14 }}, {{ opacity: 1, y: 0, duration: Math.min(0.45, dur * 0.35), ease: "power3.out" }}, 0);
    }}
    if (document.querySelector("#card-a")) {{
      tl.fromTo("#card-a", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: Math.min(0.45, dur * 0.3), ease: "power3.out" }}, 0.05);
      tl.fromTo("#card-b", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: Math.min(0.45, dur * 0.3), ease: "power3.out" }}, 0.2);
      document.querySelectorAll(".wbar").forEach((el, i) => {{
        const h = 18 + ((i * 19) % 28);
        tl.fromTo(el, {{ height: 10 }}, {{ height: h, duration: Math.max(0.4, dur * 0.45), yoyo: true, repeat: 1, ease: "sine.inOut" }}, 0.1 + (i % 4) * 0.06);
      }});
    }}
    if (document.querySelector("#k-bar")) {{
      tl.fromTo("#k-bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.35, ease: "power2.out" }}, 0);
      tl.fromTo(".k-power", {{ opacity: 0, y: 26 }}, {{ opacity: 1, y: 0, duration: 0.42, ease: "power3.out" }}, 0.08);
    }}
    if (document.querySelector("#hero-prop")) {{
      tl.fromTo("#hero-prop", {{ y: 14, scale: 0.94 }}, {{ y: -8, scale: 1.03, duration: dur, ease: "sine.inOut" }}, 0);
    }}
    document.querySelectorAll(".ring").forEach((el, i) => {{
      const dir = i % 2 === 0 ? 35 : -35;
      tl.fromTo(el, {{ rotation: 0, transformOrigin: "50% 50%" }}, {{ rotation: dir, duration: dur, ease: "none" }}, 0);
    }});
    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = tl;
    tl.seek(0);
  </script>
</body>
</html>"""


def _run_hyperframes(args: list[str], timeout: int = 180) -> None:
    cmd = _find_hyperframes_cmd() + args
    env = _build_env()
    with _RENDER_LOCK:
        p = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
            timeout=timeout,
        )
    if p.returncode != 0:
        msg = (p.stderr or p.stdout or "").strip()[-400:]
        raise RuntimeError(f"HyperFrames failed ({p.returncode}): {msg}")


def render_scene(prompt: str, out_mp4: Path, dur: float = 5.0, aspect: str = "9:16",
                 idx: int = 0, chapter: str = "", style_preset: str = "",
                 target_size: tuple | None = None) -> dict:
    """Render a deterministic animated MP4 scene via HyperFrames CLI + GSAP."""
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.5, float(dur or 5.0))
    fps = max(12, min(60, int(os.environ.get("LEVIATHON_HYPERFRAMES_FPS", "24") or 24)))
    quality = os.environ.get("LEVIATHON_HYPERFRAMES_QUALITY", "standard").strip() or "standard"
    rw, rh = target_size if target_size else RENDER_SIZES.get(aspect, (540, 960))

    proj = Path(tempfile.mkdtemp(prefix="lev-hf-"))
    try:
        header_scripts = _copy_runtime_assets(proj)
        html_src = _build_html(prompt, dur, rw, rh, idx, chapter, style_preset, fps, header_scripts)
        (proj / "index.html").write_text(html_src, encoding="utf-8")
        _run_hyperframes([
            "render", str(proj),
            "-o", str(out_mp4),
            f"--fps={fps}",
            f"--quality={quality}",
            "--workers=1",
            "--low-memory-mode",
            "--no-best-effort",
            "--quiet",
        ])
    finally:
        shutil.rmtree(proj, ignore_errors=True)

    if not out_mp4.is_file() or out_mp4.stat().st_size < 1000:
        raise RuntimeError("HyperFrames produced an empty video file.")
    return {"kind": "video", "path": str(out_mp4), "duration": dur}


def render_still(prompt: str, out_png: Path, aspect: str = "9:16", idx: int = 0,
                 chapter: str = "", style_preset: str = "",
                 target_size: tuple | None = None) -> dict:
    """Capture a crisp PNG keyframe via `hyperframes snapshot` (replaces Pillow cards)."""
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    rw, rh = target_size if target_size else RENDER_SIZES.get(aspect, (540, 960))
    proj = Path(tempfile.mkdtemp(prefix="lev-hfs-"))
    snap_dir = proj / "snaps"
    try:
        header_scripts = _copy_runtime_assets(proj)
        html_src = _build_html(prompt, 3.0, rw, rh, idx, chapter, style_preset, 24, header_scripts)
        (proj / "index.html").write_text(html_src, encoding="utf-8")
        _run_hyperframes([
            "snapshot", str(proj),
            "-o", str(snap_dir),
            "--at=0.6",
            "--no-end",
        ])
        shots = sorted(snap_dir.glob("*.png"))
        if not shots:
            raise RuntimeError("HyperFrames snapshot produced no PNG")
        shutil.copyfile(shots[0], out_png)
    finally:
        shutil.rmtree(proj, ignore_errors=True)
    return {"kind": "image", "path": str(out_png), "duration": 4.0}


def get_style_preview(style_id: str, cache_dir: Path | None = None) -> Path:
    """Return path to pre-generated (or freshly rendered via HyperFrames) style preview MP4."""
    sid = str(style_id or "3d_animation").strip().lower()
    skill_alias = {
        "ai_explainer_hud": "flat_vector",
        "cartoon_story": "cartoon",
        "cosmic_documentary": "3d_animation",
        "viral_fast_cuts": "comic_book",
        "explainer_hud": "flat_vector",
        "cartoon_2d": "cartoon",
        "motion_graphics": "3d_animation",
        "kinetic_typography": "flat_vector",
        "comic_noir": "comic_book",
        "cinematic": "3d_animation",
    }
    sid = skill_alias.get(sid, sid)
    if sid not in _PREVIEW_BRIEFS:
        sid = "3d_animation"
    STYLE_PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    for name in (f"{sid}.mp4", f"style-{sid}.mp4"):
        bundled = STYLE_PREVIEWS_DIR / name
        if bundled.is_file() and bundled.stat().st_size > 2000:
            return bundled
    out_dir = Path(cache_dir) if cache_dir else STYLE_PREVIEWS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"style-{sid}.mp4"
    if dst.is_file() and dst.stat().st_size > 2000:
        return dst
    pr, ch, idx = _PREVIEW_BRIEFS[sid]
    render_scene(pr, dst, dur=2.6, aspect="9:16", idx=idx, chapter=ch, style_preset=sid, target_size=(360, 640))
    return dst
