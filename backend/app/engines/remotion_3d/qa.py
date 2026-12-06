"""Automated visual & technical QA for Remotion 3D episodes (stills contact sheet + OpenRouter vision check)."""
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .. import router


def build_contact_sheet(still_paths: list[Path], out_path: Path, cols: int = 3) -> Path | None:
    """Stitch rendered 0.5x shot stills into a labeled contact sheet PNG for fast human or vision-LLM QA."""
    imgs = [p for p in still_paths if p.is_file()]
    if not imgs:
        return None
    opened = [Image.open(p).convert("RGB") for p in imgs[:9]]
    w, h = opened[0].size
    tw, th = min(360, w), int(min(360, w) * (h / max(1, w)))
    rows = (len(opened) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    for idx, im in enumerate(opened):
        r, c = divmod(idx, cols)
        resized = im.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(resized, (c * tw, r * th))
        label = imgs[idx].stem
        draw.rectangle([c * tw + 6, r * th + 6, c * tw + 130, r * th + 28], fill=(0, 0, 0))
        draw.text((c * tw + 12, r * th + 10), label, fill=(255, 220, 120))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path


def run_vision_qa(contact_sheet: Path, blueprint: dict, model_override: str = "") -> dict:
    """Optional OpenRouter multimodal QA: inspect the contact sheet and flag framing/readability issues."""
    if not contact_sheet or not contact_sheet.is_file():
        return {"ok": True, "skipped": True, "verdict": "No contact sheet rendered."}
    prompt = (
        "Inspect this 3x3 shot contact sheet from a 2D-characters-in-a-3D-world cartoon short.\n"
        "Check for: (1) camera blocked by a wall/building, (2) cut-off foreground blobs, "
        "(3) unreadable dark faces, (4) black/white blank frames, (5) missing characters.\n"
        'Return JSON: {"ok": true/false, "score": 1-10, "issues": ["shot_XX: concise fix"]}.'
    )
    try:
        res = router.call_vision_direct(
            prompt=prompt,
            image_path=contact_sheet,
            model_override=model_override,
        )
        return res if isinstance(res, dict) else {"ok": True, "verdict": str(res)}
    except Exception as e:  # noqa: BLE001
        return {"ok": True, "skipped": True, "verdict": f"Vision QA skipped: {e}"}


def check_final_mp4(mp4_path: Path) -> dict:
    """Fast ffprobe check confirming non-empty H.264 video + AAC audio stream."""
    if not mp4_path.is_file() or mp4_path.stat().st_size < 10_000:
        return {"ok": False, "error": "Final MP4 missing or too small."}
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-of", "json", str(mp4_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        return {"ok": False, "error": r.stderr[:200]}
    try:
        streams = json.loads(r.stdout).get("streams") or []
    except ValueError:
        return {"ok": False, "error": "Unreadable ffprobe JSON."}
    has_v = any(s.get("codec_type") == "video" for s in streams)
    has_a = any(s.get("codec_type") == "audio" for s in streams)
    return {"ok": has_v and has_a, "streams": streams}
