"""Cel-anime (Valmiki Ramayan) engine wrapper for Leviathon Studio."""
from __future__ import annotations

import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Callable, Dict, List, Any, Optional
import uuid
import math

BASE = Path(__file__).resolve().parent.parent / "aansh-cel-anime"
PROMPTS = BASE / "ramayan-prompts.json"
FONTS_DIR = BASE / "fonts"

SHOT_DURATION = 4.0
XFADE_DURATION = 0.4
FPS = 30


# Kaand mapping for each scene based on Valmiki Ramayan structure
SCENE_KAAND_MAP = {
    "R1": "Aranya",      # The golden deer
    "R2": "Ayodhya",     # Kevat's boat (crossing Ganga at exile start)
    "R3": "Aranya",      # Shabari's berries
    "R4": "Kishkindha",  # Hanuman's leap
    "R5": "Sundara",     # The ring in Ashok Vatika
    "R6": "Yuddha",      # Ram Setu
    "R7": "Uttara",      # Return to Ayodhya
}


def load_prompts() -> Dict[str, Any]:
    with open(PROMPTS, encoding="utf-8") as f:
        return json.load(f)


def kaands() -> List[Dict[str, Any]]:
    data = load_prompts()
    scenes = data.get("scenes", [])
    
    # Group episodes by kaand
    kaand_episodes: Dict[str, List[Dict[str, Any]]] = {}
    for s in scenes:
        scene_id = s.get("id", "")
        kaand = SCENE_KAAND_MAP.get(scene_id, "Unknown")
        ep = {
            "id": scene_id,
            "title": s.get("title", ""),
            "cast": s.get("cast", []),
            "place": s.get("place", ""),
            "emotion": s.get("emotion", ""),
            "shots": s.get("shots", []),
        }
        if kaand not in kaand_episodes:
            kaand_episodes[kaand] = []
        kaand_episodes[kaand].append(ep)
    
    # Build kaands list in canonical order
    kaand_order = ["Bala", "Ayodhya", "Aranya", "Kishkindha", "Sundara", "Yuddha", "Uttara"]
    result_kaands = []
    for kaand_name in kaand_order:
        if kaand_name in kaand_episodes:
            result_kaands.append({
                "id": kaand_name.lower(),
                "name": f"Valmiki Ramayan — {kaand_name} Kaand",
                "kaand": kaand_name,
                "episodes": kaand_episodes[kaand_name],
            })
    
    return result_kaands


ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def _center_crop_filter(width: int, height: int) -> str:
    """Return FFmpeg filter to scale and center-crop input to target resolution with zero stretching."""
    return f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"


def _ken_burns_filter(width: int, height: int, shot_idx: int, duration: float = SHOT_DURATION) -> str:
    """
    Return FFmpeg filter for Ken Burns effect using scale+crop with animated params.
    Alternates between slow zoom-in and gentle pan per shot.
    Uses eval=frame for per-frame evaluation of time expressions.
    """
    fps = FPS
    # Zoom from 1.0 to 1.12 over the duration
    zoom_expr = f"1+0.12*t/{duration}"
    
    if shot_idx % 2 == 0:
        # Even shots: slow zoom-in from center
        # Scale up then crop to center - use eval=frame for time expressions
        return (
            f"scale=w='iw*{zoom_expr}':h='ih*{zoom_expr}':flags=lanczos:eval=frame,"
            f"crop=w={width}:h={height}:x='(ow-{width})/2':y='(oh-{height})/2',"
            f"fps={fps}"
        )
    else:
        # Odd shots: gentle diagonal pan (top-left to bottom-right) with slight zoom
        pan_x = f"(ow-{width})/2*(1+0.04*sin(2*PI*t/{duration}))"
        pan_y = f"(oh-{height})/2*(1+0.04*cos(2*PI*t/{duration}))"
        return (
            f"scale=w='iw*{zoom_expr}':h='ih*{zoom_expr}':flags=lanczos:eval=frame,"
            f"crop=w={width}:h={height}:x={pan_x}:y={pan_y},"
            f"fps={fps}"
        )


import textwrap as _textwrap

def _caption_filter(text: str, width: int, height: int, font_path: str) -> str:
    """Return FFmpeg drawtext filter for lower-third caption."""
    # Wrap caption cleanly so it never overflows left/right edges.
    wrap_width = 32 if height > width else 52
    wrapped = _textwrap.fill(text, width=wrap_width)
    # Convert Windows path to forward slashes and escape colons for FFmpeg filter graph
    font_path_ffmpeg = font_path.replace("\\", "/").replace(":", r"\:")
    # Escape text for FFmpeg - use minimal escaping
    escaped = wrapped.replace(":", r"\:").replace("%", r"\%").replace(",", r"\,").replace("'", r"'\''").replace("\n", r"\n")
    font_size = max(28, min(width, height) // 45)
    # Lock caption box inside lower-third safe zone (~0.78 * H)
    y_pos = str(int(height * 0.78))
    box_border = max(12, width // 90)
    # Use fontfile with escaped colons, text with escaped chars
    return (
        f"drawtext=fontfile='{font_path_ffmpeg}':text='{escaped}':"
        f"fontsize={font_size}:fontcolor=white:"
        f"box=1:boxcolor=0x000000AA:boxborderw={box_border}:"
        f"x=(w-text_w)/2:y={y_pos}"
    )


def _vignette_filter(width: int, height: int) -> str:
    """Return FFmpeg vignette filter for warm film look."""
    # Warm vignette with subtle intensity
    return "vignette=PI/4:angle=0:mode=backward"


def _generate_ambient_audio(output_path: Path, duration: float) -> None:
    """
    Generate a gentle devotional ambient audio track using FFmpeg.
    Creates a soft flute-like drone with fade in/out using sine waves and filters.
    """
    # Create a soft ambient drone: low fundamental + gentle harmonics, with slow modulation
    # Using FFmpeg's sine, volumedetect, and filters to create a meditative flute-like sound
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi",
        "-i", f"sine=frequency=220:duration={duration}:sample_rate=48000",  # A3 fundamental
        "-f", "lavfi",
        "-i", f"sine=frequency=330:duration={duration}:sample_rate=48000",  # E4 fifth
        "-f", "lavfi",
        "-i", f"sine=frequency=440:duration={duration}:sample_rate=48000",  # A4 octave
        "-f", "lavfi",
        "-i", f"sine=frequency=165:duration={duration}:sample_rate=48000",  # E3 sub
        "-filter_complex",
        (
            # Mix harmonics at low levels for flute-like timbre
            "[0:a]volume=0.15[a0];"
            "[1:a]volume=0.08[a1];"
            "[2:a]volume=0.05[a2];"
            "[3:a]volume=0.1[a3];"
            "[a0][a1][a2][a3]amix=inputs=4:duration=first:dropout_transition=0[mixed];"
            # Slow tremolo for breathing quality
            "[mixed]tremolo=f=0.3:d=0.4[trem];"
            # Gentle low-pass for warmth
            "[trem]lowpass=f=2500:poles=2[warm];"
            # Fade in/out (2s each)
            f"[warm]afade=t=in:st=0:d=2,afade=t=out:st={duration-2}:d=2[out]"
        ),
        "-map", "[out]",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ambient audio generation failed: {result.stderr}")


def generate_storyboard_card(
    shot_prompt: str,
    shot_idx: int,
    total_shots: int,
    width: int,
    height: int,
    output_path: Path,
) -> None:
    """Generate a cel-anime style storyboard card as PNG using Pillow."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    
    # Create base image with cel-anime style background
    img = Image.new("RGB", (width, height), (25, 20, 35))
    draw = ImageDraw.Draw(img)
    
    # Add subtle gradient background (airbrushed sky gradient style)
    for y in range(height):
        ratio = y / height
        r = int(25 + ratio * 30)
        g = int(20 + ratio * 25)
        b = int(35 + ratio * 40)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    
    # Add decorative elements (lotus pond suggestion, soft clouds)
    # Soft glow at top (divine light)
    for i in range(min(200, height // 3)):
        alpha = int(30 * (1 - i / min(200, height // 3)))
        draw.line([(0, i), (width, i)], fill=(255, 200, 100, alpha))
    
    # Load font
    font_path = FONTS_DIR / "RockSalt-Regular.ttf"
    try:
        title_font = ImageFont.truetype(str(font_path), max(24, min(width, height) // 25))
        prompt_font = ImageFont.truetype(str(font_path), max(16, min(width, height) // 40))
        meta_font = ImageFont.truetype(str(font_path), max(14, min(width, height) // 50))
    except Exception:
        title_font = ImageFont.load_default()
        prompt_font = ImageFont.load_default()
        meta_font = ImageFont.load_default()
    
    # Draw shot number
    shot_text = f"SHOT {shot_idx + 1} / {total_shots}"
    shot_bbox = draw.textbbox((0, 0), shot_text, font=meta_font)
    shot_w = shot_bbox[2] - shot_bbox[0]
    draw.text(
        ((width - shot_w) // 2, height // 10),
        shot_text,
        font=meta_font,
        fill=(255, 224, 72, 200),
        stroke_width=2,
        stroke_fill=(120, 70, 0),
    )
    
    # Draw title "Valmiki Ramayan"
    title_text = "Valmiki Ramayan"
    title_bbox = draw.textbbox((0, 0), title_text, font=title_font)
    title_w = title_bbox[2] - title_bbox[0]
    draw.text(
        ((width - title_w) // 2, height // 6),
        title_text,
        font=title_font,
        fill=(255, 224, 72),
        stroke_width=3,
        stroke_fill=(120, 70, 0),
    )
    
    # Draw prompt text (wrapped)
    max_width = width - 80
    words = shot_prompt.split()
    lines = []
    current_line = []
    
    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=prompt_font)
        if bbox[2] - bbox[0] <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))
    
    # Draw prompt lines centered
    line_height = prompt_font.size * 1.4
    total_text_height = len(lines) * line_height
    start_y = height // 2 - total_text_height // 2
    
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=prompt_font)
        line_w = bbox[2] - bbox[0]
        y = start_y + i * line_height
        # Draw halo first
        draw.text(
            ((width - line_w) // 2, y),
            line,
            font=prompt_font,
            fill=(255, 224, 72, 60),
            stroke_width=6,
            stroke_fill=(0, 0, 0, 180),
        )
        # Draw main text
        draw.text(
            ((width - line_w) // 2, y),
            line,
            font=prompt_font,
            fill=(255, 236, 150),
            stroke_width=2,
            stroke_fill=(120, 70, 0),
        )
    
    # Add decorative bottom element
    draw.line(
        [(width // 4, height - height // 8), (3 * width // 4, height - height // 8)],
        fill=(255, 224, 72, 100),
        width=2,
    )
    
    # Add film grain overlay
    import numpy as np
    import random
    rng = np.random.default_rng(42 + shot_idx)
    grain = rng.normal(0, 3, (height, width, 3)).astype(np.int16)
    img_array = np.array(img, dtype=np.int16)
    img_array = np.clip(img_array + grain, 0, 255).astype(np.uint8)
    img = Image.fromarray(img_array, "RGB")
    
    img.save(output_path, "PNG")


def run_render(
    job_id: str,
    shots: List[Dict[str, Any]],
    aspect: str,
    progress: Optional[Callable[[str], None]] = None,
    out_dir: Optional[str] = None,
) -> Dict[str, str]:
    """Render Cel-Anime video from shots with Ken Burns motion, captions, vignette, and audio."""
    if aspect not in ASPECTS:
        aspect = "9:16"
    width, height = ASPECTS[aspect]

    # Output directory: backend/output/<job_id>/
    if out_dir:
        out = Path(out_dir)
    else:
        backend_root = Path(__file__).resolve().parents[2] / "backend"
        out = backend_root / "output" / job_id
    out.mkdir(parents=True, exist_ok=True)

    font_path = str(FONTS_DIR / "RockSalt-Regular.ttf").replace("\\", "/")

    total_shots = max(1, len(shots))
    shot_duration = SHOT_DURATION
    xfade_duration = XFADE_DURATION

    # Total video duration: sum of shot durations minus overlaps from xfades
    total_duration = shot_duration + (total_shots - 1) * (shot_duration - xfade_duration)

    with tempfile.TemporaryDirectory(prefix=f"cel_anime_{job_id}_") as tmpdir:
        tmpdir_path = Path(tmpdir)
        shot_inputs = []  # List of (input_path, prompt_text) for each shot
        first_frame_path = None

        # Step 1: Prepare each shot as a video segment with Ken Burns, caption, vignette
        for i, sh in enumerate(shots):
            if progress:
                progress(f"Preparing shot {i+1}/{total_shots}")

            frame_url = sh.get("frame_path", "")
            prompt = sh.get("prompt", f"Shot {i+1}")
            shot_video = tmpdir_path / f"shot_{i:04d}.mp4"

            # Resolve uploaded shot image: explicit path first, then conventional upload slots.
            if not frame_url:
                for candidate_name in (f"shot_{i+1}", f"shot_{i}"):
                    for ext in (".png", ".jpg", ".jpeg", ".webp"):
                        cand = out / "uploads" / (candidate_name + ext)
                        if cand.exists():
                            frame_url = str(cand)
                            break
                    if frame_url:
                        break

            # Determine input image source
            used_fallback = False
            if frame_url and frame_url.startswith("http"):
                input_img = tmpdir_path / f"input_{i:04d}.png"
                try:
                    import urllib.request
                    urllib.request.urlretrieve(frame_url, input_img)
                except Exception:
                    used_fallback = True
                    generate_storyboard_card(prompt, i, total_shots, width, height, input_img)
            elif frame_url and Path(frame_url).exists():
                input_img = tmpdir_path / f"input_{i:04d}.png"
                try:
                    shutil.copy2(frame_url, input_img)
                except Exception:
                    used_fallback = True
                    generate_storyboard_card(prompt, i, total_shots, width, height, input_img)
            else:
                used_fallback = True
                input_img = tmpdir_path / f"input_{i:04d}.png"
                generate_storyboard_card(prompt, i, total_shots, width, height, input_img)

            print(f"[cel-anime] shot {i+1}: frame_path={frame_url!r} -> {'FALLBACK card' if used_fallback else 'uploaded image'} ({input_img})")

            # Save first frame for thumbnail
            if i == 0:
                first_frame_path = input_img

            # Build filter chain for this shot:
            # 1. center-crop to target resolution
            # 2. Ken Burns scale+crop
            # 3. Caption overlay
            # 4. Vignette
            # 5. Format for encoding
            crop_filter = _center_crop_filter(width, height)
            kb_filter = _ken_burns_filter(width, height, i, shot_duration)
            caption_filter = _caption_filter(prompt, width, height, font_path)
            vignette_filter = _vignette_filter(width, height)

            filter_chain = f"{crop_filter},{kb_filter},{caption_filter},{vignette_filter},format=yuv420p"

            cmd = [
                "ffmpeg", "-v", "error", "-y",
                "-loop", "1", "-t", str(shot_duration), "-i", str(input_img),
                "-filter_complex", filter_chain,
                "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                "-r", str(FPS), "-pix_fmt", "yuv420p",
                str(shot_video),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg shot {i} failed: {result.stderr}")

            shot_inputs.append((shot_video, prompt))

        if progress:
            progress("Assembling video with crossfades")

        # Step 2: Concatenate shots with xfade crossfades
        final_mp4 = out / "final.mp4"
        thumbnail_png = out / "thumbnail.png"

        if total_shots == 1:
            # Single shot: just copy with audio
            shutil.copy2(shot_inputs[0][0], final_mp4)
        else:
            # Multiple shots: build xfade filter graph
            filter_parts = []
            input_args = []
            
            for idx, (vid_path, _) in enumerate(shot_inputs):
                input_args.extend(["-i", str(vid_path)])
            
            # Build xfade chain
            last_label = "v0"
            for idx in range(1, total_shots):
                curr_label = f"v{idx}"
                offset = idx * (shot_duration - xfade_duration)
                filter_parts.append(
                    f"[{last_label}][{idx}:v]xfade=transition=fade:duration={xfade_duration}:offset={offset:.3f}[{curr_label}]"
                )
                last_label = curr_label
            
            filter_complex = ";".join(filter_parts) + f";[{last_label}]format=yuv420p[outv]"

            cmd = [
                "ffmpeg", "-v", "error", "-y",
                *input_args,
                "-filter_complex", filter_complex,
                "-map", "[outv]",
                "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-r", str(FPS),
                str(final_mp4),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg xfade assembly failed: {result.stderr}")

        # Step 3: Generate ambient audio track
        if progress:
            progress("Generating ambient audio")
        
        audio_path = tmpdir_path / "ambient.m4a"
        _generate_ambient_audio(audio_path, total_duration)

        # Step 4: Mux audio with video
        if progress:
            progress("Muxing audio")
        
        final_with_audio = out / "final_with_audio.mp4"
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(final_mp4),
            "-i", str(audio_path),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(final_with_audio),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg audio mux failed: {result.stderr}")
        
        # Replace final with muxed version
        shutil.move(str(final_with_audio), str(final_mp4))

        # Step 5: Generate thumbnail from first frame (clean art + episode title)
        if first_frame_path and first_frame_path.exists():
            from PIL import Image, ImageDraw, ImageFont
            thumb_img = Image.open(first_frame_path)
            thumb_img = thumb_img.resize((width, height), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(thumb_img)
            try:
                title_font = ImageFont.truetype(str(FONTS_DIR / "RockSalt-Regular.ttf"), max(32, min(width, height) // 30))
            except Exception:
                title_font = ImageFont.load_default()
            
            episode_title = shots[0].get("title", "Valmiki Ramayan") if shots else "Valmiki Ramayan"
            if len(episode_title) > 50:
                episode_title = episode_title[:47] + "..."
            
            bbox = draw.textbbox((0, 0), episode_title, font=title_font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
            padding = 20
            box_x1 = (width - text_w) // 2 - padding
            box_y1 = height - text_h - padding * 3
            box_x2 = (width + text_w) // 2 + padding
            box_y2 = height - padding * 2
            
            draw.rectangle([box_x1, box_y1, box_x2, box_y2], fill=(0, 0, 0, 180))
            draw.text(
                ((width - text_w) // 2, height - text_h - padding * 3),
                episode_title,
                font=title_font,
                fill=(255, 224, 72),
                stroke_width=2,
                stroke_fill=(120, 70, 0),
            )
            
            thumb_img.save(thumbnail_png, "PNG")
        elif shot_inputs:
            cmd = [
                "ffmpeg", "-v", "error", "-y",
                "-i", str(shot_inputs[0][0]),
                "-frames:v", "1",
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                str(thumbnail_png),
            ]
            subprocess.run(cmd, capture_output=True)

        # Verify outputs
        if not final_mp4.exists() or final_mp4.stat().st_size == 0:
            raise RuntimeError("Video file was not created or is empty")
        if not thumbnail_png.exists() or thumbnail_png.stat().st_size == 0:
            raise RuntimeError("Thumbnail file was not created or is empty")

        if progress:
            progress("Done")

    return {
        "final": str(final_mp4),
        "thumbnail": str(thumbnail_png),
    }
