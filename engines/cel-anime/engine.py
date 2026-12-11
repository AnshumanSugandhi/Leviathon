"""Cel-anime (Valmiki Ramayan) engine wrapper for Leviathon Studio."""
from __future__ import annotations

import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Callable, Dict, List, Any, Optional
import uuid

BASE = Path(__file__).resolve().parent.parent / "aansh-cel-anime"
PROMPTS = BASE / "ramayan-prompts.json"
FONTS_DIR = BASE / "fonts"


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
    """Render Cel-Anime video from shots."""
    if aspect not in ASPECTS:
        aspect = "9:16"
    width, height = ASPECTS[aspect]
    
    # Output directory: backend/output/<job_id>/
    if out_dir:
        out = Path(out_dir)
    else:
        # Find backend root by going up from engine.py location
        # engine.py is at engines/cel-anime/engine.py, so parents[2] is repo root (Leviation)
        backend_root = Path(__file__).resolve().parents[2] / "backend"
        out = backend_root / "output" / job_id
    out.mkdir(parents=True, exist_ok=True)
    
    # Temp directory for frames
    with tempfile.TemporaryDirectory(prefix=f"cel_anime_{job_id}_") as tmpdir:
        tmpdir_path = Path(tmpdir)
        frame_paths = []
        
        total = max(1, len(shots))
        for i, sh in enumerate(shots):
            if progress:
                progress(f"Rendering shot {i+1}/{total}")
            
            frame_path = tmpdir_path / f"frame_{i:04d}.png"
            frame_paths.append(frame_path)
            
            # Check if shot has an uploaded frame
            frame_url = sh.get("frame_path", "")
            prompt = sh.get("prompt", f"Shot {i+1}")
            
            if frame_url and frame_url.startswith("http"):
                # Download uploaded frame
                try:
                    import urllib.request
                    urllib.request.urlretrieve(frame_url, frame_path)
                    # Resize to target aspect ratio
                    from PIL import Image
                    img = Image.open(frame_path)
                    img = img.resize((width, height), Image.Resampling.LANCZOS)
                    img.save(frame_path)
                except Exception:
                    # Fallback to generated card
                    generate_storyboard_card(prompt, i, total, width, height, frame_path)
            elif frame_url and Path(frame_url).exists():
                # Local file path
                try:
                    from PIL import Image
                    img = Image.open(frame_url)
                    img = img.resize((width, height), Image.Resampling.LANCZOS)
                    img.save(frame_path)
                except Exception:
                    generate_storyboard_card(prompt, i, total, width, height, frame_path)
            else:
                # Generate storyboard card
                generate_storyboard_card(prompt, i, total, width, height, frame_path)
        
        if progress:
            progress("Encoding video")
        
        # Create concat file for ffmpeg
        concat_file = tmpdir_path / "concat.txt"
        # Each frame gets 3 seconds (adjustable)
        frame_duration = 3.0
        with open(concat_file, "w") as f:
            for fp in frame_paths:
                f.write(f"file '{fp}'\n")
                f.write(f"duration {frame_duration}\n")
            # Repeat last frame
            if frame_paths:
                f.write(f"file '{frame_paths[-1]}'\n")
        
        # Encode video with ffmpeg
        final_mp4 = out / "final.mp4"
        thumbnail_png = out / "thumbnail.png"
        
        # Use first frame as thumbnail
        if frame_paths:
            shutil.copy2(frame_paths[0], thumbnail_png)
        
        # FFmpeg command for high-quality H.264
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c:v", "libx264",
            "-crf", "16",
            "-preset", "medium",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-r", "30",
            str(final_mp4),
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg failed: {result.stderr}")
        
        # Verify output exists and has content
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
