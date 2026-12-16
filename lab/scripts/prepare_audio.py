"""lab/scripts/prepare_audio.py — Voice & Alignment (Layer 02).

Reads <episode-dir>/script.json and <episode-dir>/voice.mp3,
reuses backend/app/layers/voice.py silence trim & Groq Whisper alignment,
writes <episode-dir>/voice_clean.mp3 and word-level <episode-dir>/words.json.
Prints {duration_s, word_count, max_gap_s, missing_words_count} as compact JSON.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

# Add repo root and backend to sys.path to import Layer 2 without modifying voice.py
REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.layers.voice import (
    align_audio_groq_whisper,
    _polish_clip,
    _probe_audio_duration,
)


def process_audio(episode_dir: str, voice_file: str | None = None) -> dict[str, Any]:
    ep_dir = Path(episode_dir)
    script_path = ep_dir / "script.json"
    if not script_path.is_file():
        raise FileNotFoundError(f"script.json missing in {episode_dir}")

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    target_audio = ep_dir / "voice.mp3"
    if voice_file:
        shutil.copy2(voice_file, target_audio)

    if not target_audio.is_file():
        raise FileNotFoundError("voice.mp3 not found in episode directory")

    clean_audio = ep_dir / "voice_clean.mp3"
    _polish_clip(target_audio, clean_audio)

    # Alignment with Groq Whisper
    vo_entries, tagged_words = align_audio_groq_whisper(clean_audio, scenes)

    words_path = ep_dir / "words.json"
    with open(words_path, "w", encoding="utf-8") as f:
        json.dump(tagged_words, f, indent=2)

    # Metrics
    duration = _probe_audio_duration(clean_audio)
    max_gap = 0.0
    for vo in vo_entries:
        gap = vo.get("gap_before_s", 0.0)
        if gap > max_gap:
            max_gap = gap

    # Calculate missing words (script tokens not in Whisper output)
    script_tokens = sum(len(str(s.get("voiceover", "")).split()) for s in scenes)
    missing = max(0, script_tokens - len(tagged_words))

    return {
        "duration_s": round(duration, 3),
        "word_count": len(tagged_words),
        "max_gap_s": round(max_gap, 3),
        "missing_words_count": missing,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract voice & alignment metrics (Layer 02)")
    parser.add_argument("--episode-dir", required=True, help="Path to episode directory")
    parser.add_argument("--voice-file", help="Optional path to voice.mp3 to copy in")
    args = parser.parse_args()

    try:
        metrics = process_audio(args.episode_dir, args.voice_file)
        print(json.dumps(metrics, separators=(",", ":")))
    except Exception as e:
        print(json.dumps({"error": str(e)}, separators=(",", ":")))
        sys.exit(1)


if __name__ == "__main__":
    main()
