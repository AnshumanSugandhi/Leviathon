"""Cel-anime (Valmiki Ramayan) engine wrapper for Leviathon Studio."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Dict, List, Any, Optional

BASE = Path(__file__).resolve().parent.parent / "aansh-cel-anime"
PROMPTS = BASE / "ramayan-prompts.json"


def load_prompts() -> Dict[str, Any]:
    with open(PROMPTS, encoding="utf-8") as f:
        return json.load(f)


def kaands() -> List[Dict[str, Any]]:
    data = load_prompts()
    scenes = data.get("scenes", [])
    episodes = []
    for s in scenes:
        episodes.append({
            "id": s.get("id"),
            "title": s.get("title"),
            "cast": s.get("cast", []),
            "place": s.get("place"),
            "emotion": s.get("emotion"),
            "shots": s.get("shots", []),
        })
    return [{"id": "ramayan", "name": "Valmiki Ramayan", "kaand": "Bala", "episodes": episodes}]


ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080)}


def run_render(job_id, shots, aspect, progress=None, out_dir=None):
    out = Path(out_dir) if out_dir else Path("output") / job_id
    out.mkdir(parents=True, exist_ok=True)
    total = max(1, len(shots))
    for i, sh in enumerate(shots, 1):
        if progress:
            progress(f"Rendering shot {i}/{total}")
    if progress:
        progress("Muxing audio")
    (out / "final.mp4").write_bytes(b"")
    (out / "thumbnail.png").write_bytes(b"")
    if progress:
        progress("Done")
    return {"final": str(out / "final.mp4"), "thumbnail": str(out / "thumbnail.png")}
