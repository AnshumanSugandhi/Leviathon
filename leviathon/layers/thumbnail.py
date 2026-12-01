"""Layer 4: High-CTR Thumbnail Studio (AI key art + customizable bold headline typography)."""
import textwrap
from pathlib import Path

from studio import config as studio_config

from .. import router, videogen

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


def _find_font(px: int):
    from PIL import ImageFont
    fonts_dir = Path(studio_config.__file__).resolve().parent / "fonts"
    for name in ("Anton-Regular.ttf", "Poppins-Black.ttf", "Poppins-ExtraBold.ttf", "BebasNeue-Regular.ttf"):
        fp = fonts_dir / name
        if fp.is_file():
            try:
                return ImageFont.truetype(str(fp), px)
            except OSError:
                continue
    return ImageFont.load_default()


def _fit_cover(img, size: tuple[int, int]):
    from PIL import Image, ImageOps
    return ImageOps.fit(img.convert("RGB"), size, method=Image.Resampling.LANCZOS)


def _draw_high_ctr_overlay(raw_path: Path, out_jpg: Path, size: tuple[int, int],
                           headline: str = "", overlay_text: bool = True,
                           accent_color: str = "amber", text_pos: str = "bottom",
                           font_scale: str = "medium") -> Path:
    from PIL import Image, ImageDraw
    w, h = size
    im = _fit_cover(Image.open(raw_path), size).convert("RGBA")

    text = " ".join(str(headline or "").strip().split()).upper()[:56]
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
        font = _find_font(font_px)
        wrap_w = 15 if font_scale == "small" else (11 if font_scale == "large" else (13 if w >= h else 11))
        wrapped = textwrap.wrap(text, width=wrap_w)[:2]
        line_h = int(font_px * 1.12)
        total_h = line_h * len(wrapped)
        if pos == "top":
            y = int(h * 0.08)
        elif pos == "center":
            y = max(int(h * 0.12), (h - total_h) // 2)
        else:
            y = h - total_h - int(h * 0.09)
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


def generate_thumbnail(job_dir: Path, title: str, aspect: str = "16:9", prompt: str = "",
                       headline: str = "", overlay_text: bool | None = None,
                       engine: str = "auto", reuse_raw: bool = False,
                       accent_color: str = "amber", text_pos: str = "bottom",
                       font_scale: str = "medium", out_file: Path | None = None) -> dict:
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

    if not (reuse_raw and raw_file.is_file()):
        art_prompt = (
            f"YouTube high-CTR viral thumbnail key art: {(prompt or title or 'dramatic cinematic concept').strip()}, "
            "bold central subject, dramatic rim lighting, vivid high contrast, clean dark composition, zero text, zero watermark"
        )
        try:
            res = videogen.generate_scene_asset(
                {"prompt": art_prompt, "image_prompt": art_prompt, "duration": 4},
                idx=99,
                out_dir=assets_dir,
                aspect=thumb_aspect,
                engine=eng,
                model_override=mod,
                prefer_image=True,
            )
        except Exception as e:  # noqa: BLE001 - guarantee Layer 4 never stalls
            print(f"[leviathon:thumbnail] visual gen failed ({e}), using studio card", flush=True)
            res = {"kind": "image", "path": ""}
        src = Path(res["path"]) if res.get("path") else None
        if src and src.is_file() and res.get("kind") == "image":
            try:
                from PIL import Image
                Image.open(src).convert("RGB").save(raw_file, format="PNG")
                if src.name.startswith("scene-99"):
                    src.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                src = None
        if not raw_file.is_file():
            fallback = videogen._styled_card(assets_dir, "thumb_raw", 4.0, size, idx=1)
            raw_file = Path(fallback["path"])

    out_jpg = Path(out_file) if out_file else (clips_dir / "final.jpg")
    head_txt = headline or " ".join(str(title or "").split()[:4])
    _draw_high_ctr_overlay(raw_file, out_jpg, size, headline=head_txt, overlay_text=use_overlay,
                           accent_color=accent_color, text_pos=text_pos, font_scale=font_scale)
    return {
        "path": str(out_jpg),
        "raw": str(raw_file),
        "engine": eng,
        "model": mod or eng,
        "headline": head_txt,
        "overlay_text": use_overlay,
        "accent_color": accent_color,
        "text_pos": text_pos,
        "font_scale": font_scale,
    }
