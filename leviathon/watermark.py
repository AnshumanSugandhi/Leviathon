"""Watermark detector and remover for uploaded and generated videos and images (Genie / Gemini / Veo / custom)."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from studio import media

VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".m4v")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif")
ALL_EXTS = VIDEO_EXTS + IMAGE_EXTS

PRESETS = [
    {
        "id": "genie_br",
        "label": "Genie / Gemini / Veo (Bottom-Right)",
        "desc": "Targets the corner watermark badge on Genie, Gemini & Veo AI videos",
        "box": {"x": 0.78, "y": 0.89, "w": 0.20, "h": 0.095},
    },
    {
        "id": "bottom_right",
        "label": "Bottom-Right Corner",
        "desc": "Standard bottom-right logo or handle area",
        "box": {"x": 0.74, "y": 0.88, "w": 0.24, "h": 0.10},
    },
    {
        "id": "bottom_left",
        "label": "Bottom-Left Corner",
        "desc": "Standard bottom-left logo or handle area",
        "box": {"x": 0.02, "y": 0.88, "w": 0.24, "h": 0.10},
    },
    {
        "id": "top_right",
        "label": "Top-Right Corner",
        "desc": "Standard top-right channel or app watermark",
        "box": {"x": 0.74, "y": 0.02, "w": 0.24, "h": 0.10},
    },
    {
        "id": "top_left",
        "label": "Top-Left Corner",
        "desc": "Standard top-left channel or app watermark",
        "box": {"x": 0.02, "y": 0.02, "w": 0.24, "h": 0.10},
    },
    {
        "id": "bottom_bar",
        "label": "Bottom Strip (Full Width)",
        "desc": "Removes a watermark banner across the bottom edge",
        "box": {"x": 0.0, "y": 0.92, "w": 1.0, "h": 0.08},
    },
    {
        "id": "custom",
        "label": "Custom Box (Drag on Frame)",
        "desc": "Position and resize the box directly over the watermark",
        "box": {"x": 0.78, "y": 0.89, "w": 0.20, "h": 0.095},
    },
]

PRESET_MAP = {p["id"]: p for p in PRESETS}

METHODS = [
    {
        "id": "smart",
        "label": "Smart Clean (Auto-Mask + Inpaint)",
        "desc": "Isolates the exact watermark glyph/text across frames and inpaints only those pixels",
    },
    {
        "id": "inpaint",
        "label": "Deep Box Inpaint (OpenCV)",
        "desc": "Inpaints the full selected box frame-by-frame; best for animated or pulsing logos",
    },
    {
        "id": "delogo",
        "label": "Fast Smooth Delogo (FFmpeg)",
        "desc": "Ultra-fast border interpolation using FFmpeg delogo",
    },
    {
        "id": "crop",
        "label": "Clean Edge Crop & Reframe",
        "desc": "Trims the watermarked edge strip and reframes cleanly without stretching",
    },
]

METHOD_IDS = {m["id"] for m in METHODS}


def _clamp_norm_box(raw: dict) -> dict:
    try:
        x = float(raw.get("x", 0.76))
        y = float(raw.get("y", 0.91))
        w = float(raw.get("w", 0.22))
        h = float(raw.get("h", 0.075))
    except (TypeError, ValueError):
        return dict(PRESET_MAP["genie_br"]["box"])
    x = max(0.0, min(0.98, x))
    y = max(0.0, min(0.98, y))
    w = max(0.02, min(1.0 - x, w))
    h = max(0.02, min(1.0 - y, h))
    return {"x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4)}


def normalize_boxes(preset: str = "genie_br", box: dict | None = None, boxes: list | None = None) -> list[dict]:
    """Return a clean non-empty list of normalized {x, y, w, h} boxes."""
    if isinstance(boxes, list) and boxes:
        out = [_clamp_norm_box(b) for b in boxes if isinstance(b, dict)]
        if out:
            return out[:4]
    if isinstance(box, dict) and any(k in box for k in ("x", "y", "w", "h")):
        return [_clamp_norm_box(box)]
    p = PRESET_MAP.get(str(preset or "genie_br").strip(), PRESET_MAP["genie_br"])
    return [dict(p["box"])]


def resolve_pixel_boxes(width: int, height: int, preset: str = "genie_br",
                        box: dict | None = None, boxes: list | None = None) -> list[tuple[int, int, int, int]]:
    """Convert normalized boxes to clamped pixel (x, y, w, h) tuples."""
    norm = normalize_boxes(preset=preset, box=box, boxes=boxes)
    out = []
    for b in norm:
        px = max(0, min(width - 4, int(round(b["x"] * width))))
        py = max(0, min(height - 4, int(round(b["y"] * height))))
        pw = max(4, min(width - px, int(round(b["w"] * width))))
        ph = max(4, min(height - py, int(round(b["h"] * height))))
        out.append((px, py, pw, ph))
    return out


def _is_image(src: Path) -> bool:
    return src.suffix.lower() in IMAGE_EXTS


def _image_info(src: Path) -> dict:
    info = {"width": 1080, "height": 1920}
    try:
        frame = cv2.imread(str(src))
        if frame is not None:
            h, w = frame.shape[:2]
            info["width"] = int(w)
            info["height"] = int(h)
    except Exception:  # noqa: BLE001
        pass
    return info


def _video_info(src: Path) -> dict:
    info = {"width": 1080, "height": 1920, "duration": 0.0, "fps": 30.0, "has_audio": False, "audio_codec": ""}
    try:
        pr = media.probe(src)
        info["width"] = int(pr.get("width") or 1080)
        info["height"] = int(pr.get("height") or 1920)
        info["duration"] = float(pr.get("duration") or 0.0)
        info["has_audio"] = bool(pr.get("has_audio"))
    except Exception:  # noqa: BLE001
        pass
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,r_frame_rate,nb_frames",
             "-of", "json", str(src)],
            capture_output=True, text=True, timeout=15,
        )
        if r.returncode == 0 and r.stdout:
            streams = json.loads(r.stdout).get("streams") or []
            for st in streams:
                if st.get("codec_type") == "video":
                    rate = str(st.get("r_frame_rate") or "30/1")
                    if "/" in rate:
                        a, b = rate.split("/", 1)
                        if float(b) > 0:
                            fps = float(a) / float(b)
                            if 1.0 <= fps <= 120.0:
                                info["fps"] = fps
                elif st.get("codec_type") == "audio":
                    info["has_audio"] = True
                    info["audio_codec"] = str(st.get("codec_name") or "").lower()
    except Exception:  # noqa: BLE001
        pass
    return info


def extract_frame(src: Path, t: float = 1.0) -> tuple[bytes, int, int, float]:
    """Extract a single frame at timestamp t (seconds) as JPEG bytes + (width, height, duration).
    For images, t is ignored and the image itself is returned.
    """
    src = Path(src)
    if _is_image(src):
        info = _image_info(src)
        frame = cv2.imread(str(src))
        if frame is None:
            raise RuntimeError("Could not read image file.")
        h, w = frame.shape[:2]
        ok_enc, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok_enc:
            raise RuntimeError("Failed to encode image.")
        return buf.tobytes(), w, h, 0.0

    info = _video_info(src)
    dur = float(info["duration"] or 0.0)
    target_t = max(0.0, min(max(0.0, dur - 0.05), float(t or 0.0)))
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError("Could not open video file.")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or info["fps"] or 30.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if dur <= 0 and total_frames > 0 and fps > 0:
            dur = total_frames / fps
        frame_idx = int(round(target_t * fps))
        if total_frames > 0:
            frame_idx = max(0, min(total_frames - 1, frame_idx))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok or frame is None:
            raise RuntimeError("Could not read a frame from the video.")
        h, w = frame.shape[:2]
        ok_enc, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok_enc:
            raise RuntimeError("Failed to encode video frame.")
        return buf.tobytes(), w, h, round(dur, 2)
    finally:
        cap.release()


def _detect_static_mask(patches: list[np.ndarray]) -> tuple[np.ndarray, bool]:
    """Identify the static watermark glyph mask inside a cropped box across sampled frames.

    Returns (mask_uint8_0_or_255, used_smart_glyph). Falls back to full-box mask when the
    region is completely uniform or static so watermarks are never skipped.
    """
    bh, bw = patches[0].shape[:2]
    if bh < 4 or bw < 4:
        return np.full((bh, bw), 255, dtype=np.uint8), False

    stack = np.stack([p.astype(np.float32) for p in patches], axis=0)
    med = np.median(stack, axis=0)

    blur_k = max(15, (min(bw, bh) // 2) | 1)
    bg = cv2.GaussianBlur(med, (blur_k, blur_k), 0)
    diff = np.linalg.norm(med - bg, axis=2)

    gray = cv2.cvtColor(np.clip(med, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)

    if float(diff.max()) < 9.0 and float(grad.max()) < 18.0:
        return np.full((bh, bw), 255, dtype=np.uint8), False

    diff_thr = max(9.0, float(np.percentile(diff, 72)))
    grad_thr = max(20.0, float(np.percentile(grad, 75)))
    raw = ((diff >= diff_thr) | (grad >= grad_thr)).astype(np.uint8) * 255

    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k_dilate = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    closed = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, k_close)
    dilated = cv2.dilate(closed, k_dilate, iterations=1)

    cov = float(np.count_nonzero(dilated)) / float(bh * bw)
    if cov < 0.02 or cov > 0.80:
        return np.full((bh, bw), 255, dtype=np.uint8), False
    return dilated, True


def _sample_box_masks(src: Path, px_boxes: list[tuple[int, int, int, int]], smart: bool) -> tuple[list[np.ndarray], bool]:
    """Build per-box masks (either smart glyph masks or full-box masks)."""
    if not smart:
        return [np.full((bh, bw), 255, dtype=np.uint8) for (_x, _y, bw, bh) in px_boxes], False

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        return [np.full((bh, bw), 255, dtype=np.uint8) for (_x, _y, bw, bh) in px_boxes], False
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        n_samp = min(16, max(1, total)) if total > 0 else 8
        indices = np.linspace(0, max(0, total - 1), n_samp, dtype=int).tolist() if total > 0 else [0]
        per_box_patches: list[list[np.ndarray]] = [[] for _ in px_boxes]
        for idx in indices:
            if total > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            for bi, (bx, by, bw, bh) in enumerate(px_boxes):
                per_box_patches[bi].append(frame[by:by + bh, bx:bx + bw].copy())
        masks = []
        any_smart = False
        for bi, (_bx, _by, bw, bh) in enumerate(px_boxes):
            if per_box_patches[bi]:
                m, used = _detect_static_mask(per_box_patches[bi])
                masks.append(m)
                any_smart = any_smart or used
            else:
                masks.append(np.full((bh, bw), 255, dtype=np.uint8))
        return masks, any_smart
    finally:
        cap.release()


def _prepare_roi_specs(width: int, height: int, px_boxes: list[tuple[int, int, int, int]], masks: list[np.ndarray]) -> list[dict]:
    """Precompute padded ROI coordinates and feathered alpha blend weights for fast per-frame inpainting."""
    pad = 24
    specs = []
    for (bx, by, bw, bh), box_mask in zip(px_boxes, masks):
        px0 = max(0, bx - pad)
        py0 = max(0, by - pad)
        px1 = min(width, bx + bw + pad)
        py1 = min(height, by + bh + pad)
        rw, rh = px1 - px0, py1 - py0
        local_mask = np.zeros((rh, rw), dtype=np.uint8)
        ox, oy = bx - px0, by - py0
        local_mask[oy:oy + bh, ox:ox + bw] = box_mask
        soft = cv2.GaussianBlur(local_mask.astype(np.float32) / 255.0, (5, 5), 0)
        soft = np.clip(np.maximum(soft, (local_mask > 0).astype(np.float32) * 0.92), 0.0, 1.0)
        specs.append({
            "px0": px0, "py0": py0, "px1": px1, "py1": py1,
            "mask": local_mask,
            "alpha": soft[:, :, None],
        })
    return specs


def _apply_roi_inpaint(frame: np.ndarray, specs: list[dict]) -> np.ndarray:
    """Apply fast local ROI OpenCV Telea inpainting with feathered blending to a single frame."""
    out = frame.copy()
    for sp in specs:
        px0, py0, px1, py1 = sp["px0"], sp["py0"], sp["px1"], sp["py1"]
        patch = np.ascontiguousarray(out[py0:py1, px0:px1])
        cleaned = cv2.inpaint(patch, sp["mask"], 4, cv2.INPAINT_TELEA)
        alpha = sp["alpha"]
        blended = (cleaned.astype(np.float32) * alpha + patch.astype(np.float32) * (1.0 - alpha))
        out[py0:py1, px0:px1] = np.clip(blended, 0, 255).astype(np.uint8)
    return out


def _delogo_filter(width: int, height: int, px_boxes: list[tuple[int, int, int, int]]) -> str:
    """Build a safely clamped FFmpeg delogo filter chain (requires >= 1px border inside frame)."""
    parts = []
    for bx, by, bw, bh in px_boxes:
        x = max(1, min(width - 5, bx))
        y = max(1, min(height - 5, by))
        w = max(3, min(width - 1 - x, bw))
        h = max(3, min(height - 1 - y, bh))
        parts.append(f"delogo=x={x}:y={y}:w={w}:h={h}")
    return ",".join(parts)


def _crop_filter(width: int, height: int, px_boxes: list[tuple[int, int, int, int]]) -> str:
    """Build an edge-crop + aspect-preserving reframe filter removing the watermarked edge strip."""
    ux0 = min(b[0] for b in px_boxes)
    uy0 = min(b[1] for b in px_boxes)
    ux1 = max(b[0] + b[2] for b in px_boxes)
    uy1 = max(b[1] + b[3] for b in px_boxes)

    cx, cy, cw, ch = 0, 0, width, height
    top_dist = uy0
    bot_dist = height - uy1
    left_dist = ux0
    right_dist = width - ux1

    # Prefer trimming the closest edge strip cleanly
    if uy0 > height * 0.55 and bot_dist <= top_dist:
        ch = max(int(height * 0.5), uy0 - 2)
    elif uy1 < height * 0.45 and top_dist < bot_dist:
        cy = min(int(height * 0.5), uy1 + 2)
        ch = height - cy
    elif ux0 > width * 0.55 and right_dist <= left_dist:
        cw = max(int(width * 0.5), ux0 - 2)
    elif ux1 < width * 0.45 and left_dist < right_dist:
        cx = min(int(width * 0.5), ux1 + 2)
        cw = width - cx
    else:
        ch = max(int(height * 0.5), uy0 - 2)

    cw = max(16, cw - (cw % 2))
    ch = max(16, ch - (ch % 2))
    return f"crop={cw}:{ch}:{cx}:{cy},scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}"


def preview_frame(
    src: Path,
    t: float = 1.0,
    preset: str = "genie_br",
    method: str = "smart",
    box: dict | None = None,
    boxes: list | None = None,
    before_out: Path | None = None,
    after_out: Path | None = None,
) -> dict:
    """Render a fast before/after JPEG preview of watermark removal at timestamp t.
    For images, t is ignored and the image itself is processed.
    """
    src = Path(src)
    method = method if method in METHOD_IDS else "smart"

    if _is_image(src):
        info = _image_info(src)
        dur = 0.0
        frame = cv2.imread(str(src))
        if frame is None:
            raise RuntimeError("Could not read image file.")
        h, w = frame.shape[:2]
        px_boxes = resolve_pixel_boxes(w, h, preset=preset, box=box, boxes=boxes)
        norm_boxes = normalize_boxes(preset=preset, box=box, boxes=boxes)

        if before_out is not None:
            before_out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(before_out), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

        used_smart = False
        if method in ("delogo", "crop") and after_out is not None:
            after_out.parent.mkdir(parents=True, exist_ok=True)
            tmp_in = Path(tempfile.mkdtemp()) / "in.png"
            cv2.imwrite(str(tmp_in), frame)
            vf = _delogo_filter(w, h, px_boxes) if method == "delogo" else _crop_filter(w, h, px_boxes)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-vf", vf, "-q:v", "2", str(after_out)],
                check=True, capture_output=True,
            )
        else:
            # For single image, treat as one-sample frame for smart mask
            px_list = [(b[0], b[1], b[2], b[3]) for b in px_boxes]
            patches = [frame[by:by+bh, bx:bx+bw].copy() for bx, by, bw, bh in px_list]
            if patches:
                m, used = _detect_static_mask(patches)
                used_smart = used
            else:
                m = np.full((px_boxes[0][3], px_boxes[0][2]), 255, dtype=np.uint8)
                used_smart = False
            specs = _prepare_roi_specs(w, h, px_boxes, [m] if patches else [np.full((h, w), 255, dtype=np.uint8)])
            cleaned = _apply_roi_inpaint(frame, specs)
            if after_out is not None:
                after_out.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(after_out), cleaned, [cv2.IMWRITE_JPEG_QUALITY, 92])

        return {
            "width": w,
            "height": h,
            "duration": round(dur, 2),
            "t": 0.0,
            "preset": preset,
            "method": method,
            "smart_mask": used_smart,
            "boxes": norm_boxes,
            "pixel_boxes": [{"x": x, "y": y, "w": bw, "h": bh} for x, y, bw, bh in px_boxes],
        }

    info = _video_info(src)
    dur = float(info["duration"] or 0.0)
    target_t = max(0.0, min(max(0.0, dur - 0.05), float(t or 0.0)))

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError("Could not open video file.")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or info["fps"] or 30.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        frame_idx = int(round(target_t * fps))
        if total_frames > 0:
            frame_idx = max(0, min(total_frames - 1, frame_idx))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok or frame is None:
            raise RuntimeError("Could not extract video frame.")
    finally:
        cap.release()

    h, w = frame.shape[:2]
    px_boxes = resolve_pixel_boxes(w, h, preset=preset, box=box, boxes=boxes)
    norm_boxes = normalize_boxes(preset=preset, box=box, boxes=boxes)

    if before_out is not None:
        before_out.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(before_out), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

    used_smart = False
    if method in ("delogo", "crop") and after_out is not None:
        after_out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lev-wm-pv-") as td:
            tmp_in = Path(td) / "in.png"
            cv2.imwrite(str(tmp_in), frame)
            vf = _delogo_filter(w, h, px_boxes) if method == "delogo" else _crop_filter(w, h, px_boxes)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-vf", vf, "-q:v", "2", str(after_out)],
                check=True, capture_output=True,
            )
    else:
        masks, used_smart = _sample_box_masks(src, px_boxes, smart=(method == "smart"))
        specs = _prepare_roi_specs(w, h, px_boxes, masks)
        cleaned = _apply_roi_inpaint(frame, specs)
        if after_out is not None:
            after_out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(after_out), cleaned, [cv2.IMWRITE_JPEG_QUALITY, 92])

    return {
        "width": w,
        "height": h,
        "duration": round(dur, 2),
        "t": round(target_t, 2),
        "preset": preset,
        "method": method,
        "smart_mask": used_smart,
        "boxes": norm_boxes,
        "pixel_boxes": [{"x": x, "y": y, "w": bw, "h": bh} for x, y, bw, bh in px_boxes],
    }


def remove_watermark(
    src: Path,
    dst: Path,
    preset: str = "genie_br",
    method: str = "smart",
    box: dict | None = None,
    boxes: list | None = None,
    on_progress=None,
) -> dict:
    """Remove watermark(s) from src video or image and write clean output to dst.
    For images, dst should have an image extension (.jpg/.png/etc.).
    """
    src = Path(src)
    dst = Path(dst)
    if not src.is_file():
        raise FileNotFoundError(f"Source file not found: {src}")

    method = method if method in METHOD_IDS else "smart"

    if _is_image(src):
        info = _image_info(src)
        w, h = info["width"], info["height"]
        px_boxes = resolve_pixel_boxes(w, h, preset=preset, box=box, boxes=boxes)
        norm_boxes = normalize_boxes(preset=preset, box=box, boxes=boxes)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = dst.parent / f".wm_{os.urandom(6).hex()}{dst.suffix or '.jpg'}"

        try:
            frame = cv2.imread(str(src))
            if frame is None:
                raise RuntimeError("Could not read image file.")

            if method in ("delogo", "crop"):
                vf = _delogo_filter(w, h, px_boxes) if method == "delogo" else _crop_filter(w, h, px_boxes)
                with tempfile.TemporaryDirectory(prefix="lev-wm-img-") as td:
                    tmp_in = Path(td) / "in.png"
                    cv2.imwrite(str(tmp_in), frame)
                    subprocess.run(
                        ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-vf", vf, "-q:v", "2", str(tmp_out)],
                        check=True, capture_output=True,
                    )
            else:
                # Single image smart/inpaint: one-sample mask + ROI inpainting
                px_list = [(b[0], b[1], b[2], b[3]) for b in px_boxes]
                patches = [frame[by:by+bh, bx:bx+bw].copy() for bx, by, bw, bh in px_list]
                if patches:
                    m, used_smart = _detect_static_mask(patches)
                else:
                    m = np.full((px_boxes[0][3], px_boxes[0][2]), 255, dtype=np.uint8)
                    used_smart = False
                specs = _prepare_roi_specs(w, h, px_boxes, [m] if patches else [np.full((h, w), 255, dtype=np.uint8)])
                cleaned = _apply_roi_inpaint(frame, specs)
                cv2.imwrite(str(tmp_out), cleaned, [cv2.IMWRITE_JPEG_QUALITY, 92])

            if on_progress:
                on_progress(1.0)
            os.replace(str(tmp_out), str(dst))
            return {
                "width": w,
                "height": h,
                "preset": preset,
                "method": method,
                "smart_mask": used_smart if method == "smart" else False,
                "boxes": norm_boxes,
                "pixel_boxes": [{"x": x, "y": y, "w": bw, "h": bh} for x, y, bw, bh in px_boxes],
            }
        finally:
            if tmp_out.is_file():
                tmp_out.unlink(missing_ok=True)

    method = method if method in METHOD_IDS else "smart"
    info = _video_info(src)
    w, h = info["width"], info["height"]
    fps = info["fps"]
    has_audio = info["has_audio"]
    audio_copy = has_audio and info.get("audio_codec") == "aac"

    px_boxes = resolve_pixel_boxes(w, h, preset=preset, box=box, boxes=boxes)
    norm_boxes = normalize_boxes(preset=preset, box=box, boxes=boxes)

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dst.parent / f".wm_{os.urandom(6).hex()}.mp4"
    used_smart = False

    try:
        if method in ("delogo", "crop"):
            vf = _delogo_filter(w, h, px_boxes) if method == "delogo" else _crop_filter(w, h, px_boxes)
            cmd = [
                "ffmpeg", "-y", "-v", "error", "-i", str(src),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            ]
            if has_audio:
                cmd += ["-c:a", "copy" if audio_copy else "aac"]
                if not audio_copy:
                    cmd += ["-b:a", "160k"]
            cmd += ["-movflags", "+faststart", str(tmp_out)]
            if on_progress:
                on_progress(0.25)
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0 or not tmp_out.is_file():
                raise RuntimeError(f"FFmpeg watermark removal failed: {(r.stderr or '')[:300]}")
            if on_progress:
                on_progress(0.95)
        else:
            masks, used_smart = _sample_box_masks(src, px_boxes, smart=(method == "smart"))
            cap = cv2.VideoCapture(str(src))
            if not cap.isOpened():
                raise RuntimeError("Could not open source video for watermark removal.")
            try:
                cap_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or w)
                cap_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or h)
                cap_fps = float(cap.get(cv2.CAP_PROP_FPS) or fps or 30.0)
                if not (1.0 <= cap_fps <= 120.0):
                    cap_fps = fps or 30.0
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if cap_w != w or cap_h != h:
                    w, h = cap_w, cap_h
                    px_boxes = resolve_pixel_boxes(w, h, preset=preset, box=box, boxes=boxes)
                    masks, used_smart = _sample_box_masks(src, px_boxes, smart=(method == "smart"))
                specs = _prepare_roi_specs(w, h, px_boxes, masks)

                cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "rawvideo", "-pix_fmt", "bgr24",
                    "-s", f"{w}x{h}", "-r", f"{cap_fps:.6f}",
                    "-i", "pipe:0",
                ]
                if has_audio:
                    cmd += ["-i", str(src), "-map", "0:v:0", "-map", "1:a:0",
                            "-c:a", "copy" if audio_copy else "aac"]
                    if not audio_copy:
                        cmd += ["-b:a", "160k"]
                else:
                    cmd += ["-map", "0:v:0"]
                cmd += [
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(tmp_out),
                ]

                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                idx = 0
                try:
                    while True:
                        ok, frame = cap.read()
                        if not ok or frame is None:
                            break
                        cleaned = _apply_roi_inpaint(frame, specs)
                        proc.stdin.write(cleaned.tobytes())
                        idx += 1
                        if on_progress and total_frames > 0 and idx % 15 == 0:
                            on_progress(min(0.92, 0.05 + 0.87 * (idx / total_frames)))
                finally:
                    if proc.stdin:
                        proc.stdin.close()
                    stderr_bytes = proc.stderr.read() if proc.stderr else b""
                    rc = proc.wait()
                if rc != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 512:
                    msg = stderr_bytes.decode("utf-8", errors="ignore")[:300]
                    raise RuntimeError(f"Video encoding failed during watermark removal: {msg}")
            finally:
                cap.release()

        os.replace(str(tmp_out), str(dst))
        if on_progress:
            on_progress(1.0)
        return {
            "width": w,
            "height": h,
            "preset": preset,
            "method": method,
            "smart_mask": used_smart,
            "boxes": norm_boxes,
            "pixel_boxes": [{"x": x, "y": y, "w": bw, "h": bh} for x, y, bw, bh in px_boxes],
        }
    finally:
        if tmp_out.is_file():
            tmp_out.unlink(missing_ok=True)
