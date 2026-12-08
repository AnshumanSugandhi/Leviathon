"""Feature #5: Viral Clipper Engine (PeakCut 9:16 layouts/captions + Stream Clips AI ranking)."""
from __future__ import annotations

from .ingest import compute_loudness_per_second, download_source_url, extract_audio_16k, ingest_local_video
from .layouts_and_render import LAYOUT_SPECS, detect_facecam_box, list_layouts, render_viral_clip
from .transcribe_and_rank import rank_viral_moments, transcribe_audio_groq

__all__ = [
    "LAYOUT_SPECS",
    "compute_loudness_per_second",
    "detect_facecam_box",
    "download_source_url",
    "extract_audio_16k",
    "ingest_local_video",
    "list_layouts",
    "rank_viral_moments",
    "render_viral_clip",
    "transcribe_audio_groq",
]
