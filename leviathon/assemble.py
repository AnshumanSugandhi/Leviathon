"""Assemble generated scene visuals, voiceover audio, and PeakCut ASS captions into a final MP4."""
from pathlib import Path

from studio import render


def assemble(assets, voiceovers, words, out_path: Path, style="bounce",
             hook="", duration=None, aspect="9:16", captions=True, sfx_preset="cinematic_sfx") -> dict:
    return render.assemble_short(
        assets,
        voiceovers,
        words,
        Path(out_path),
        style=style,
        hook=hook,
        duration=duration,
        aspect=aspect,
        captions=captions,
        sfx_preset=sfx_preset,
    )
