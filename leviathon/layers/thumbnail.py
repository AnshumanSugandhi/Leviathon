"""Layer 4: High-CTR Thumbnail Studio (AI key art + Unicode/Hindi shaped bold typography)."""
import base64
import html
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

from studio import config as studio_config

from .. import providers, router, skills, videogen

SIZES = {
    "16:9": (1280, 720),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
}

ACCENT_COLORS = {
    "amber": (255, 139, 51, 255),
    "yellow": (250, 204, 21, 255),
    "cyan": (56, 189, 248, 255),
    "red": (244, 63, 94, 255),
    "white": (255, 255, 255, 255),
}

_ACCENT_HEX = {
    "amber": "#FF8B33",
    "yellow": "#FACC15",
    "cyan": "#38BDF8",
    "red": "#F43F5E",
    "white": "#FFFFFF",
}


def _find_browser() -> str | None:
    """Locate Chrome/Edge headless binary for HarfBuzz/DirectWrite multi-script text shaping."""
    for exe in ("chrome", "google-chrome", "chromium", "msedge"):
        found = shutil.which(exe)
        if found:
            return found
    for win_path in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(win_path).is_file():
            return win_path
    return None


def _find_font(px: int, unicode_text: bool = False):
    from PIL import ImageFont
    fonts_dir = Path(studio_config.__file__).resolve().parent / "fonts"
    cands = []
    if not unicode_text:
        cands.extend([
            fonts_dir / "Anton-Regular.ttf",
            fonts_dir / "Poppins-Black.ttf",
            fonts_dir / "Poppins-ExtraBold.ttf",
            fonts_dir / "BebasNeue-Regular.ttf",
        ])
    cands.extend([
        Path(r"C:\Windows\Fonts\Nirmala.ttc"),
        Path(r"C:\Windows\Fonts\NotoSans-Bold.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ])
    for fp in cands:
        if fp.is_file():
            try:
                return ImageFont.truetype(str(fp), px)
            except OSError:
                continue
    return ImageFont.load_default()


def _fit_cover(img, size: tuple[int, int]):
    from PIL import Image, ImageOps
    return ImageOps.fit(img.convert("RGB"), size, method=Image.Resampling.LANCZOS)


def _wrap_headline(text: str, font_scale: str, size: tuple[int, int]) -> list[str]:
    w, h = size
    wrap_w = 15 if font_scale == "small" else (11 if font_scale == "large" else (13 if w >= h else 11))
    lines = textwrap.wrap(text, width=wrap_w, break_long_words=False, break_on_hyphens=False)
    if not lines:
        return [text]
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return lines[:2]


def _render_html_overlay(raw_path: Path, out_jpg: Path, size: tuple[int, int],
                         headline: str, accent_color: str, text_pos: str,
                         font_scale: str, browser: str) -> bool:
    """Render High-CTR headline overlay using headless Chrome/Edge (perfect Devanagari/Arabic/Latin shaping)."""
    from PIL import Image
    w, h = size
    pos = text_pos if text_pos in ("bottom", "center", "top") else "bottom"
    scale_mul = {"small": 0.82, "medium": 1.0, "large": 1.18}.get(font_scale or "medium", 1.0)
    font_px = int(w * (0.095 if w >= h else 0.112) * scale_mul)
    accent_hex = _ACCENT_HEX.get(accent_color or "amber", "#FF8B33")
    lines = _wrap_headline(headline, font_scale, size)

    if len(lines) > 1:
        text_html = f'<span class="hl">{html.escape(lines[0])}</span><br/>{html.escape(lines[1])}'
    else:
        text_html = html.escape(lines[0])

    # Pre-fit raw image exactly so object-fit matches PIL cover behavior
    fitted = _fit_cover(Image.open(raw_path), size)
    with tempfile.TemporaryDirectory(prefix="lev-th-") as td:
        td_p = Path(td)
        bg_jpg = td_p / "bg.jpg"
        fitted.save(bg_jpg, format="JPEG", quality=92)
        b64 = base64.b64encode(bg_jpg.read_bytes()).decode("ascii")

        if pos == "top":
            grad_css = "top:0;height:52%;background:linear-gradient(to top,rgba(12,9,7,0) 0%,rgba(12,9,7,0.86) 100%)"
            wrap_css = f"top:{int(h*0.075)}px"
        elif pos == "center":
            grad_css = "top:25%;height:50%;background:rgba(12,9,7,0.54)"
            wrap_css = "top:50%;transform:translateY(-50%)"
        else:
            grad_css = "bottom:0;height:54%;background:linear-gradient(to bottom,rgba(12,9,7,0) 0%,rgba(12,9,7,0.88) 100%)"
            wrap_css = f"bottom:{int(h*0.09)}px"

        stroke_px = max(10, int(font_px * 0.19))
        pad_x = int(w * 0.062)
        html_src = f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{w}px;height:{h}px;overflow:hidden;position:relative;background:#0b0907;
font-family:"Nirmala UI","Noto Sans Devanagari","Noto Kufi Arabic","Poppins","Segoe UI",sans-serif}}
.bg{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.grad{{position:absolute;left:0;right:0;{grad_css}}}
.wrap{{position:absolute;left:{pad_x}px;right:{pad_x}px;{wrap_css};display:flex;align-items:stretch;gap:20px}}
.bar{{width:14px;border-radius:7px;background:{accent_hex};flex:none}}
.txt{{font-size:{font_px}px;font-weight:900;line-height:1.15;color:#fff;
-webkit-text-stroke:{stroke_px}px #0f0b09;paint-order:stroke fill;
text-shadow:0 6px 24px rgba(0,0,0,0.88);word-break:break-word}}
.hl{{color:{accent_hex}}}
</style></head><body>
<img class="bg" src="data:image/jpeg;base64,{b64}"/>
<div class="grad"></div>
<div class="wrap"><div class="bar"></div><div class="txt">{text_html}</div></div>
</body></html>"""
        hp = td_p / "thumb.html"
        shot = td_p / "thumb.png"
        hp.write_text(html_src, encoding="utf-8")
        r = subprocess.run([
            browser, "--headless=new", "--disable-gpu", "--no-sandbox",
            "--hide-scrollbars", f"--window-size={w},{h}",
            "--force-device-scale-factor=1", f"--screenshot={shot}", hp.as_uri(),
        ], capture_output=True, timeout=15)
        if r.returncode != 0 or not shot.is_file():
            return False
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        Image.open(shot).convert("RGB").save(out_jpg, format="JPEG", quality=93, optimize=True)
        return True


def _draw_high_ctr_overlay(raw_path: Path, out_jpg: Path, size: tuple[int, int],
                           headline: str = "", overlay_text: bool = True,
                           accent_color: str = "amber", text_pos: str = "bottom",
                           font_scale: str = "medium") -> Path:
    from PIL import Image, ImageDraw
    w, h = size
    raw_txt = " ".join(str(headline or "").strip().split())[:56]
    # Preserve exact case for Unicode scripts; uppercase pure-ASCII headlines for impact
    has_unicode = any(ord(c) > 127 for c in raw_txt)
    text = raw_txt if has_unicode else raw_txt.upper()

    if overlay_text and text and has_unicode:
        browser = _find_browser()
        if browser and _render_html_overlay(raw_path, out_jpg, size, text, accent_color, text_pos, font_scale, browser):
            return out_jpg

    im = _fit_cover(Image.open(raw_path), size).convert("RGBA")
    if overlay_text and text:
        grad = Image.new("RGBA", size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        pos = text_pos if text_pos in ("bottom", "center", "top") else "bottom"
        if pos == "bottom":
            band_top = int(h * 0.48)
            for y in range(band_top, h):
                t = (y - band_top) / max(1, h - band_top)
                gd.line([(0, y), (w, y)], fill=(12, 9, 7, int(205 * (t ** 1.35))))
        elif pos == "top":
            band_bot = int(h * 0.50)
            for y in range(0, band_bot):
                t = 1.0 - (y / max(1, band_bot))
                gd.line([(0, y), (w, y)], fill=(12, 9, 7, int(205 * (t ** 1.35))))
        else:
            gd.rectangle([(0, int(h * 0.28)), (w, int(h * 0.72))], fill=(12, 9, 7, 130))
        im = Image.alpha_composite(im, grad)

        draw = ImageDraw.Draw(im)
        scale_mul = {"small": 0.82, "medium": 1.0, "large": 1.22}.get(font_scale or "medium", 1.0)
        font_px = int(w * (0.112 if w >= h else 0.122) * scale_mul)
        font = _find_font(font_px, unicode_text=has_unicode)
        wrapped = _wrap_headline(text, font_scale, size)
        line_h = int(font_px * 1.12)
        total_h = line_h * len(wrapped)
        if pos == "top":
            y = int(h * 0.08)
        elif pos == "center":
            y = max(int(h * 0.12), (h - total_h) // 2)
        else:
            y = h - total_h - int(h * 0.135)
        x = int(w * 0.065)

        accent_rgba = ACCENT_COLORS.get(accent_color or "amber", ACCENT_COLORS["amber"])
        draw.rounded_rectangle([(x - 20, y + 6), (x - 8, y + total_h - 4)], radius=6, fill=accent_rgba)

        for i, ln in enumerate(wrapped):
            fill = accent_rgba if (i == 0 and len(wrapped) > 1) else (255, 255, 255, 255)
            draw.text((x, y), ln, font=font, fill=fill, stroke_width=max(4, font_px // 14), stroke_fill=(15, 11, 9, 255))
            y += line_h

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_jpg, format="JPEG", quality=93, optimize=True)
    return out_jpg


def _save_clean_raw(src: Path, dst: Path, crop_bottom: bool = False):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    if crop_bottom and im.height >= 200:
        # Remove small bottom-right free-tier provider watermarks cleanly
        im = im.crop((0, 0, im.width, int(im.height * 0.935)))
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, format="PNG")


def _grab_video_frame(video_mp4: Path, out_png: Path) -> bool:
    if not video_mp4.is_file():
        return False
    r = subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-ss", "2.0", "-i", str(video_mp4),
        "-vframes", "1", str(out_png),
    ], capture_output=True)
    return r.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 1000


def _render_skill_key_art(prompt: str, title: str, aspect: str, out_png: Path, video_skill: str = "") -> bool:
    try:
        from .. import skill_director
        sid = skills.normalize_skill_id(video_skill) or "mythology_cosmos_2d"
        tmp_mp4 = out_png.with_suffix(".mp4")
        skill_director.render_skill_scene(
            {"prompt": prompt or title, "voiceover": title or prompt, "duration": 2.0},
            out_mp4=tmp_mp4, skill_id=sid, aspect=aspect, dur=2.0, idx=0, total=1, topic=prompt or title,
        )
        r = subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", str(tmp_mp4), "-vframes", "1", str(out_png),
        ], capture_output=True)
        tmp_mp4.unlink(missing_ok=True)
        return r.returncode == 0 and out_png.is_file()
    except Exception:  # noqa: BLE001
        return False


def generate_thumbnail(job_dir: Path, title: str, aspect: str = "16:9", prompt: str = "",
                       headline: str = "", overlay_text: bool | None = None,
                       engine: str = "auto", reuse_raw: bool = False,
                       accent_color: str = "amber", text_pos: str = "bottom",
                       font_scale: str = "medium", out_file: Path | None = None,
                       from_video: bool = False, video_skill: str = "") -> dict:
    """Layer 4: Generate or restyle a High-CTR JPEG thumbnail at clips/final.jpg (or custom out_file)."""
    d = Path(job_dir)
    assets_dir = d / "assets"
    clips_dir = d / "clips"
    assets_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    rec = router.recommend_for_layer("thumbnail")
    sel = rec.get("selected") or {}
    cfg = rec.get("override") or {}
    use_overlay = cfg.get("overlay_text", True) if overlay_text is None else bool(overlay_text)
    eng = engine if (engine and engine != "auto") else (sel.get("engine") or "pollinations")
    mod = sel.get("model") or "" if eng == sel.get("engine") else ""

    thumb_aspect = "16:9" if aspect == "16:9" else aspect
    size = SIZES.get(thumb_aspect, (1280, 720))
    raw_file = assets_dir / "thumb_raw.png"
    actual_eng = eng
    actual_mod = mod or eng

    if from_video and _grab_video_frame(clips_dir / "final.mp4", raw_file):
        actual_eng = "video_frame"
        actual_mod = "video-frame"
    elif not (reuse_raw and raw_file.is_file()):
        raw_file.unlink(missing_ok=True)
        art_prompt = (
            f"YouTube high-CTR viral thumbnail key art: {(prompt or title or 'dramatic cinematic concept').strip()}, "
            "bold central subject, dramatic rim lighting, vivid high contrast, clean dark composition, zero text, zero watermark"
        )
        m = dict(providers.current())
        # Build explicit image provider attempt chain avoiding silent broken attribution
        if eng == "skill_2d":
            if _render_skill_key_art(prompt, title, thumb_aspect, raw_file, video_skill=video_skill):
                actual_eng, actual_mod = "skill_2d", f"skill-2d:{skills.normalize_skill_id(video_skill) or 'mythology_cosmos_2d'}"
        elif eng == "hyperframes":
            pass
        else:
            chain = [eng]
            if engine == "auto":
                for fb in ("pollinations", "gemini_banana"):
                    if fb not in chain and (fb != "gemini_banana" or providers.gemini_key()):
                        chain.append(fb)
            for cand in chain:
                try:
                    if cand == "gemini_banana":
                        res = videogen._gemini_banana(m.get("image_key", ""), art_prompt, assets_dir, "scene-99", 4.0, thumb_aspect, model=mod)
                        _save_clean_raw(Path(res["path"]), raw_file, crop_bottom=False)
                        Path(res["path"]).unlink(missing_ok=True)
                        actual_eng, actual_mod = "gemini_banana", mod or "gemini-nano-banana-2.1"
                        break
                    if cand == "pollinations":
                        res = videogen._call_image_provider(m, "pollinations", art_prompt, assets_dir, "scene-99", 4.0, thumb_aspect, size[0], size[1], 99)
                        _save_clean_raw(Path(res["path"]), raw_file, crop_bottom=True)
                        Path(res["path"]).unlink(missing_ok=True)
                        actual_eng, actual_mod = "pollinations", "flux"
                        break
                    if cand in providers.IMAGE_PROVIDERS:
                        res = videogen._call_image_provider(m, cand, art_prompt, assets_dir, "scene-99", 4.0, thumb_aspect, size[0], size[1], 99)
                        _save_clean_raw(Path(res["path"]), raw_file, crop_bottom=False)
                        Path(res["path"]).unlink(missing_ok=True)
                        actual_eng, actual_mod = cand, m.get("image_model") or cand
                        break
                except Exception as e:  # noqa: BLE001
                    print(f"[leviathon:thumbnail] {cand} failed ({e})", flush=True)

        if not raw_file.is_file():
            # Deterministic rich fallback (Skill 2D key art -> HyperFrames -> studio card)
            if eng != "hyperframes" and _render_skill_key_art(prompt, title, thumb_aspect, raw_file, video_skill=video_skill):
                actual_eng, actual_mod = "skill_2d", "skill-2d-fallback"
            else:
                try:
                    from .. import hyperframes_engine
                    hf_still = hyperframes_engine.render_still(
                        prompt or title, assets_dir / "thumb_raw.png",
                        aspect=thumb_aspect, idx=1, chapter=headline or title, style_preset="3d_animation",
                    )
                    raw_file = Path(hf_still["path"])
                    actual_eng, actual_mod = "hyperframes", "hyperframes-snapshot"
                except Exception:  # noqa: BLE001
                    fallback = videogen._styled_card(assets_dir, "thumb_raw", 4.0, size, idx=1)
                    raw_file = Path(fallback["path"])
                    actual_eng, actual_mod = "studio_card", "studio-card"
    elif reuse_raw:
        actual_eng = "cached"
        actual_mod = "cached-raw"

    out_jpg = Path(out_file) if out_file else (clips_dir / "final.jpg")
    head_txt = headline or " ".join(str(title or "").split()[:4])
    _draw_high_ctr_overlay(raw_file, out_jpg, size, headline=head_txt, overlay_text=use_overlay,
                           accent_color=accent_color, text_pos=text_pos, font_scale=font_scale)
    return {
        "path": str(out_jpg),
        "raw": str(raw_file),
        "engine": actual_eng,
        "model": actual_mod,
        "headline": head_txt,
        "overlay_text": use_overlay,
        "accent_color": accent_color,
        "text_pos": text_pos,
        "font_scale": font_scale,
    }
