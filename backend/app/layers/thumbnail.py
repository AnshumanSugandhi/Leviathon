"""Layer 4: extract a frame and burn a bold, high-CTR headline onto it with Pillow."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from ..core.media import extract_frame

FONT_BOLD = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

# Devanagari headlines need a font with the right glyph coverage; a Latin font renders tofu.
FONT_DEVA = [
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\NirmalaB.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
]


def _is_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _font(size: int, text: str) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_DEVA if _is_devanagari(text) else FONT_BOLD
    for candidate in candidates:
        try:
            if Path(candidate).is_file():
                return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: float) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > 3:
        lines = lines[:3]
        lines[-1] = lines[-1].rstrip(" .…") + "…"
    return lines


def _line_height(draw: ImageDraw.ImageDraw, font: Any) -> int:
    box = draw.textbbox((0, 0), "Ag", font=font)
    return max(1, int(box[3] - box[1]))


def render_thumbnail(
    video: Path,
    out_jpg: Path,
    text: str = "",
    at_sec: float = 0.0,
    width: int = 1080,
) -> dict[str, Any]:
    """Extract one frame and draw `text` over its lower third as a high-contrast headline."""
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    base = out_jpg.with_suffix(".base.png")
    if not extract_frame(Path(video), base, at_sec=max(0.0, float(at_sec)), width=width):
        raise RuntimeError("Could not extract a frame for the thumbnail.")

    try:
        img = Image.open(base).convert("RGB")
        headline = " ".join(str(text or "").split())
        if headline and not _is_devanagari(headline):
            headline = headline.upper()

        if headline:
            draw = ImageDraw.Draw(img, "RGBA")
            w, h = img.size
            margin = int(w * 0.055)
            max_text_w = w - margin * 2

            # Start big and shrink until the wrapped block fits the lower third.
            size = max(34, int(w * 0.092))
            while True:
                font = _font(size, headline)
                lines = _wrap(draw, headline, font, max_text_w)
                line_h = _line_height(draw, font)
                block_h = int(line_h * 1.12 * max(1, len(lines)))
                if block_h <= int(h * 0.34) or size <= 34:
                    break
                size -= 4

            if lines:
                bottom = int(h * 0.905)
                y = bottom - block_h
                # Tangerine accent bar above the headline.
                bar_h = max(6, int(w * 0.012))
                draw.rectangle(
                    [margin, y - int(w * 0.03), margin + int(w * 0.11), y - int(w * 0.03) + bar_h],
                    fill=(255, 139, 51, 255),
                )
                stroke = max(2, int(size * 0.06))
                for i, line in enumerate(lines):
                    tw = draw.textlength(line, font=font)
                    x = (w - tw) / 2
                    yy = y + i * line_h * 1.12
                    draw.text(
                        (x, yy),
                        line,
                        font=font,
                        fill=(255, 255, 255, 255),
                        stroke_width=stroke,
                        stroke_fill=(20, 14, 10, 235),
                    )

        img.save(out_jpg, "JPEG", quality=92, optimize=True)
        return {
            "width": img.size[0],
            "height": img.size[1],
            "text": headline,
            "at_sec": round(float(at_sec), 3),
        }
    finally:
        base.unlink(missing_ok=True)
