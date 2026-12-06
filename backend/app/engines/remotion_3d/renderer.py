"""Layer 3 Remotion 3D Renderer supporting BOTH Local CPU/GPU and Google Colab T4 GPU offloading."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from ...core.config import get_colab_url, settings
from ...core.media import run_ffmpeg
from .. import colab_client
from . import director


def _mix_audio(master_wav: Path | None, blueprint: dict[str, Any], out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if master_wav and master_wav.is_file():
        r = run_ffmpeg(["-i", str(master_wav), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)])
        if r.returncode == 0 and out_wav.is_file():
            return out_wav
    dur = max(5.0, float(blueprint.get("total_frames", 900)) / float(blueprint.get("fps", 30)))
    run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", str(out_wav)])
    return out_wav


def render_episode(
    script: dict[str, Any],
    words: list[dict[str, Any]],
    voiceovers: list[dict[str, Any]],
    job_dir: Path,
    aspect: str = "9:16",
    skill_ids: list[str] | None = None,
    render_mode: str = "auto",
    model_override: str = "",
    master_wav: str = "",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    job_dir = Path(job_dir).resolve()
    clips_dir = job_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    total_dur = sum(float(v.get("duration") or 0.0) for v in (voiceovers or []))
    if total_dur < 3.0:
        total_dur = sum(float(s.get("duration") or 5.0) for s in (script.get("scenes") or [])) or 60.0

    if on_progress:
        on_progress(0.10)

    blueprint = director.direct_episode(
        script=script,
        words=words,
        total_duration=total_dur,
        job_dir=job_dir,
        aspect=aspect,
        fps=30,
        skill_ids=skill_ids,
        model_override=model_override,
    )
    if on_progress:
        on_progress(0.28)

    props_file = job_dir / "remotion_props.json"
    props_file.write_text(json.dumps({"blueprint": blueprint, "words": words}), encoding="utf-8")
    mix_wav = _mix_audio(Path(master_wav) if master_wav else None, blueprint, job_dir / "mix.wav")
    final_mp4 = clips_dir / "final.mp4"

    # Decide Local vs Google Colab GPU
    colab_url = get_colab_url()
    use_colab = (render_mode == "colab") or (render_mode == "auto" and bool(colab_url))

    if use_colab:
        if on_progress:
            on_progress(0.40)
        colab_client.render_on_colab(
            props_file=props_file,
            audio_wav=mix_wav,
            out_mp4=final_mp4,
            scale=1.0,
            url=colab_url,
            on_progress=on_progress,
            on_stage=on_stage,
        )
        if on_progress:
            on_progress(1.0)
        return {
            "final_mp4": str(final_mp4),
            "engine": "remotion_3d",
            "render_mode": "colab_gpu",
            "blueprint": blueprint,
        }

    # Local Remotion render fallback
    proj_dir = settings.remotion_dir.resolve()
    if not (proj_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"Remotion dependencies missing in {proj_dir}. Run `npm install` there or switch Layer 3 to Google Colab GPU mode."
        )

    remotion_tmp = job_dir / "_remotion_tmp"
    remotion_tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TEMP": str(remotion_tmp), "TMP": str(remotion_tmp), "TMPDIR": str(remotion_tmp)}
    raw_mp4 = job_dir / "remotion_raw.mp4"
    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")

    cmd = [
        npx_bin, "remotion", "render", "src/index.ts", "Cartoon3DShort", str(raw_mp4),
        "--props", str(props_file),
        "--codec", "h264", "--crf", "16", "--scale", "1",
        "--concurrency", "1", "--gl", "angle",
    ]
    try:
        r = subprocess.run(cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0 or not raw_mp4.is_file():
            (job_dir / "remotion_error.log").write_text(f"STDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}", encoding="utf-8")
            raise RuntimeError(f"Local Remotion render failed: {(r.stderr or r.stdout)[:350]}")
        if on_progress:
            on_progress(0.85)
        mux = run_ffmpeg([
            "-i", str(raw_mp4), "-i", str(mix_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(final_mp4),
        ])
        if mux.returncode != 0:
            raise RuntimeError(f"Audio mux failed: {mux.stderr[:300]}")
    finally:
        shutil.rmtree(remotion_tmp, ignore_errors=True)

    if on_progress:
        on_progress(1.0)
    return {
        "final_mp4": str(final_mp4),
        "engine": "remotion_3d",
        "render_mode": "local",
        "blueprint": blueprint,
    }
