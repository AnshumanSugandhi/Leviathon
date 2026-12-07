"""Layer 3 Remotion 3D Renderer: local CPU/ANGLE or remote GPU worker (Kaggle T4 x2 / Colab T4).

Two entry points:
- `render_episode()` — full path: AI director -> props -> render (used by the pipeline).
- `render_from_props()` — render an existing `remotion_props.json` (used by Draft/HD quality
  upgrades, caption/FX restyles and AI edit re-renders that must NOT touch Layer 1 or Layer 2).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ...core.config import settings
from ...core.media import probe, run_ffmpeg
from .. import worker_client
from . import director

QUALITY_SCALES = {"draft": settings.draft_scale, "hd": settings.hd_scale}


# Mirrors engines/remotion-3d/src/types.ts so a fresh render and a restyle agree on the defaults.
DEFAULT_CAPTION_CONFIG: dict[str, Any] = {
    "enabled": True,
    "position": "bottom",
    "bottomPct": 15,
    "style": "pill",
    "fontSize": 52,
    "highlightColor": "#FACC15",
}

DEFAULT_FX_CONFIG: dict[str, Any] = {
    "vignette": False,
    "filmGrain": False,
    "zoomPunch": False,
    "flashOnCuts": False,
    "impactShake": True,
}


def scale_for(quality: str) -> float:
    return QUALITY_SCALES.get(str(quality or "hd").lower(), settings.hd_scale)


def _mix_audio(master_wav: Path | None, blueprint: dict[str, Any], out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if master_wav and master_wav.is_file():
        # Never transcode a file onto itself: ffmpeg truncates the output while it is still reading
        # the input, which yields a perfectly valid but completely silent WAV.
        src = Path(master_wav)
        target = src.with_name(f"{src.stem}.normalized.wav") if src.resolve() == out_wav.resolve() else out_wav
        r = run_ffmpeg(["-i", str(src), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(target)])
        if r.returncode == 0 and target.is_file():
            if target != out_wav:
                target.replace(out_wav)
            return out_wav
    dur = max(5.0, float(blueprint.get("total_frames", 900)) / float(blueprint.get("fps", 30)))
    run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", str(out_wav)])
    return out_wav


def _local_render(props_file: Path, job_dir: Path, raw_mp4: Path, scale: float) -> None:
    proj_dir = settings.remotion_dir.resolve()
    if not (proj_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"Remotion dependencies missing in {proj_dir}. Run `npm install` there or switch Layer 3 to the GPU worker."
        )

    remotion_tmp = Path(job_dir) / "_remotion_tmp"
    remotion_tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TEMP": str(remotion_tmp), "TMP": str(remotion_tmp), "TMPDIR": str(remotion_tmp)}
    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")

    # 3D rendering is raster-bound CPU work (three.js draw calls + x264), so a few parallel Chrome
    # tabs is ~3x faster than --concurrency 1 on an 8-thread laptop.
    concurrency = max(1, min(4, (os.cpu_count() or 2) // 2))
    cmd = [
        npx_bin, "remotion", "render", "src/index.ts", "Cartoon3DShort", str(raw_mp4),
        "--props", str(props_file),
        "--codec", "h264", "--crf", "16" if scale >= 1.0 else "20", "--scale", str(scale),
        "--concurrency", str(concurrency), "--gl", "angle",
    ]
    try:
        r = subprocess.run(cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=3600)
        if r.returncode != 0 or not raw_mp4.is_file():
            (Path(job_dir) / "remotion_error.log").write_text(
                f"STDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}", encoding="utf-8"
            )
            raise RuntimeError(f"Local Remotion render failed: {(r.stderr or r.stdout)[:350]}")
    finally:
        shutil.rmtree(remotion_tmp, ignore_errors=True)


def _write_props(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    master_wav: str = "",
    reset_style: bool = False,
) -> Path:
    """Write remotion_props.json + mix.wav from a validated blueprint and word timeline."""
    job_dir = Path(job_dir)
    props_file = job_dir / "remotion_props.json"
    caption = dict(DEFAULT_CAPTION_CONFIG)
    fx = dict(DEFAULT_FX_CONFIG)
    # A blueprint re-render from the Studio stepper must not wipe captions/FX the user already
    # restyled in the Frame Editor; a fresh full-pipeline render starts from the defaults.
    if not reset_style and props_file.is_file():
        try:
            old = json.loads(props_file.read_text(encoding="utf-8"))
            if isinstance(old.get("captionConfig"), dict):
                caption = old["captionConfig"]
            if isinstance(old.get("fxConfig"), dict):
                fx = old["fxConfig"]
        except Exception:
            pass
    props_file.write_text(
        json.dumps(
            {
                "blueprint": blueprint,
                "words": words,
                "captionConfig": caption,
                "fxConfig": fx,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _mix_audio(Path(master_wav) if master_wav else None, blueprint, job_dir / "mix.wav")
    return props_file


def resolve_episode_duration(
    job_dir: Path,
    script: dict[str, Any],
    voiceovers: list[dict[str, Any]] | None = None,
    master_wav: str = "",
) -> float:
    """Probe the synthesized master WAV and sum voiceover clips so video never cuts off before the final word."""
    job_dir = Path(job_dir)
    audio_candidates = [
        Path(master_wav) if master_wav else None,
        job_dir / "assets" / "voice_master.wav",
        job_dir / "mix.wav",
    ]
    probed_audio_dur = 0.0
    for cand in audio_candidates:
        if cand and cand.is_file():
            probed_audio_dur = max(probed_audio_dur, float(probe(cand).get("duration") or 0.0))
            if probed_audio_dur > 0.0:
                break

    sum_voiceovers = sum(float(v.get("duration") or 0.0) for v in (voiceovers or []))
    if sum_voiceovers <= 0.0 and (job_dir / "assets").is_dir():
        scene_wavs = sorted((job_dir / "assets").glob("scene_*_norm.wav"))
        if scene_wavs:
            sum_voiceovers = sum(float(probe(p).get("duration") or 0.0) for p in scene_wavs)

    if probed_audio_dur > 0.0 or sum_voiceovers > 0.0:
        return round(max(probed_audio_dur, sum_voiceovers) + 0.5, 3)

    fallback = sum(float(s.get("duration") or 5.0) for s in (script.get("scenes") or [])) or 60.0
    return round(fallback + 0.5, 3)


def render_blueprint(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    master_wav: str = "",
    render_mode: str = "auto",
    quality: str = "hd",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Render an already-directed (optionally hand-edited) episode.json without re-running the LLM."""
    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)
    audio_path = Path(master_wav) if master_wav else (job_dir / "assets" / "voice_master.wav")
    if audio_path.is_file():
        probed_dur = float(probe(audio_path).get("duration") or 0.0)
        if probed_dur > 0.0:
            fps = int(blueprint.get("fps") or 30)
            min_frames = int(round((probed_dur + 0.5) * fps))
            if min_frames > int(blueprint.get("total_frames") or 0):
                blueprint = dict(blueprint)
                blueprint["total_frames"] = min_frames
                shots = list(blueprint.get("shots") or [])
                if shots:
                    shots[-1] = {**shots[-1], "b": min_frames}
                    blueprint["shots"] = shots
                (job_dir / "episode.json").write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
    _write_props(blueprint, words, job_dir, master_wav=master_wav, reset_style=False)
    return render_from_props(
        job_dir=job_dir,
        quality=quality,
        render_mode=render_mode,
        on_progress=on_progress,
        on_stage=on_stage,
    )


def render_from_props(
    job_dir: Path,
    quality: str = "hd",
    render_mode: str = "auto",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Render `remotion_props.json` + `mix.wav` in `job_dir`. Keeps Layer 1 script & Layer 2 voice."""
    job_dir = Path(job_dir).resolve()
    clips_dir = job_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    props_file = job_dir / "remotion_props.json"
    if not props_file.is_file():
        raise RuntimeError("remotion_props.json is missing for this job; run Layer 3 once first.")
    props = json.loads(props_file.read_text(encoding="utf-8"))
    blueprint = props.get("blueprint") or {}
    raw_mp4 = job_dir / "remotion_raw.mp4"
    final_mp4 = clips_dir / "final.mp4"
    mix_wav = _mix_audio(job_dir / "mix.wav", blueprint, job_dir / "mix_render.wav")
    scale = scale_for(quality)

    def _render_on_this_pc() -> dict[str, Any]:
        """Remotion on the local machine (ANGLE/CPU), then mux the saved mix.wav back on."""
        if on_progress:
            on_progress(0.10)
        _local_render(props_file, job_dir, raw_mp4, scale)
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
        if on_progress:
            on_progress(1.0)
        return {
            "final_mp4": str(final_mp4),
            "engine": "remotion_3d",
            "render_mode": "local",
            "quality": quality,
            "scale": scale,
            "blueprint": blueprint,
        }

    worker_url = worker_client.resolve()["url"]
    use_worker = (render_mode == "colab") or (render_mode == "kaggle") or (render_mode == "auto" and bool(worker_url))

    if use_worker:
        if on_progress:
            on_progress(0.10)
        try:
            worker_client.render(
                props_file=props_file,
                audio_wav=mix_wav,
                out_mp4=final_mp4,
                scale=scale,
                url=worker_url,
                on_progress=on_progress,
                on_stage=on_stage,
            )
        except Exception as exc:
            # `auto` means "GPU if it answers, otherwise this PC". A stale tunnel URL must never
            # fail the job: drop the half-written MP4, log why, and render locally instead.
            if render_mode != "auto":
                raise
            final_mp4.unlink(missing_ok=True)
            (job_dir / "worker_fallback.log").write_text(
                f"{datetime.now().isoformat(timespec='seconds')} worker={worker_url}\n"
                f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}",
                encoding="utf-8",
            )
            if on_stage:
                on_stage(f"GPU unreachable ({str(exc)[:80]}) — falling back to this PC")
            return _render_on_this_pc()
        if on_progress:
            on_progress(1.0)
        return {
            "final_mp4": str(final_mp4),
            "engine": "remotion_3d",
            "render_mode": f"gpu_{worker_client.resolve()['kind'] or 'worker'}",
            "quality": quality,
            "scale": scale,
            "blueprint": blueprint,
        }

    return _render_on_this_pc()


def render_episode(
    script: dict[str, Any],
    words: list[dict[str, Any]],
    voiceovers: list[dict[str, Any]],
    job_dir: Path,
    aspect: str = "9:16",
    skill_ids: list[str] | None = None,
    render_mode: str = "auto",
    quality: str = "hd",
    model_override: str = "",
    master_wav: str = "",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)

    total_dur = resolve_episode_duration(job_dir, script, voiceovers=voiceovers, master_wav=master_wav)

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
        voiceovers=voiceovers,
    )
    if on_progress:
        on_progress(0.28)

    _write_props(blueprint, words, job_dir, master_wav=master_wav, reset_style=True)
    def _scaled(f: float) -> None:
        # Re-map render progress (0..1) into the Layer 3 slice of the job progress bar.
        if on_progress:
            on_progress(0.28 + 0.72 * f)

    return render_from_props(
        job_dir=job_dir,
        quality=quality,
        render_mode=render_mode,
        on_progress=_scaled,
        on_stage=on_stage,
    )
