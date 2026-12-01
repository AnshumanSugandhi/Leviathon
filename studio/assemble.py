"""Assembles a finished 9:16 short from generated assets + voiceover + captions.

Orchestrates render.assemble_short: scales each asset to 9:16, attaches its voiceover,
concatenates all scenes, and burns word-by-word captions with the chosen caption style.

Returns {"file": <mp4>, "cover": <jpg>}.
"""
from pathlib import Path

from . import render


def assemble(assets, voiceovers, words, out_path: Path, style="bounce",
             hook="", duration=None, aspect="9:16", captions=True) -> dict:
    """Build the final short or long video.

    assets: [{"kind": "video"|"image", "path": <file>, "duration": seconds}, ...]
    voiceovers: [{"path": <mp3>, "duration": seconds}, ...] (one per scene)
    words: [{"w": word, "s": start_sec, "e": end_sec}, ...] across the whole video
    out_path: where the final MP4 goes
    style: caption style name (bounce, hype, clean)
    hook: big heading text for the start of the video
    duration: target total seconds
    aspect: "9:16", "16:9", or "1:1"
    captions: whether to burn captions
    """
    return render.assemble_short(assets, voiceovers, words, Path(out_path), style=style,
                                 hook=hook, duration=duration, aspect=aspect, captions=captions)
