"""ChupChaap 2D render dispatch: props writer + SFX synthesis + local/worker.

The engine (`engines/chupchaap-2d`) embeds its own voice + synth SFX via the
Remotion `--props` JSON, so unlike the remotion-3d path there is NO ffmpeg
audio mux step here:

    props = { blueprint, audioFile, sfxFile, captionStyle, muteSfx? }

Worker command template (mirrored by the Colab notebook worker's
chupchaap-2d branch — fast CPU flags, NO --gl, NO NVIDIA EGL env vars, NO
--chromium-options):

    node scripts/make_sfx_track.mjs --blueprint <bp.json> --out public/<job>_sfx.wav
    npx remotion render src/index.ts ChupChaap2DShort out.mp4 --props <props.json> \
      --codec=h264 --crf=21 --scale=1 --x264-preset=ultrafast \
      --chrome-mode=headless-shell --image-format=jpeg --jpeg-quality=88 \
      --concurrency=2 --timeout=120000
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
from ...core.jobs import CHUPCHAAP_2D_MODE
from ...core.media import probe
from .blueprint import (
    DEFAULT_CAPTION_STYLE,
    normalize_caption_style,
    validate_chupchaap_blueprint,
)

CHUPCHAAP_COMPOSITION = "ChupChaap2DShort"
CHUPCHAAP_ENGINE_ID = "chupchaap-2d"
CHUPCHAAP_EPISODE_FILE = "chupchaap_episode.json"
CHUPCHAAP_PROPS_FILE = "chupchaap_props.json"

# Exact fast-CPU render flag set (single source of truth; the Colab worker
# notebook mirrors this list in its chupchaap-2d branch).
CHUPCHAAP_RENDER_FLAGS: list[str] = [
    "--codec=h264",
    "--crf=21",
    "--scale=1",
    "--x264-preset=ultrafast",
    "--chrome-mode=headless-shell",
    "--image-format=jpeg",
    "--jpeg-quality=88",
    "--concurrency=2",
    "--timeout=120000",
]


def chupchaap_engine_dir() -> Path:
    return Path(settings.chupchaap_dir)


def _npx_bin() -> str:
    return shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")


def build_chupchaap_render_command(
    props_path: Path | str,
    out_mp4: Path | str,
    *,
    composition_id: str = CHUPCHAAP_COMPOSITION,
) -> list[str]:
    """`npx remotion render ...` with the exact fast-CPU flag template."""
    return [
        _npx_bin(), "remotion", "render", "src/index.ts", str(composition_id), str(out_mp4),
        "--props", str(props_path),
        *CHUPCHAAP_RENDER_FLAGS,
    ]


def build_chupchaap_sfx_command(blueprint_path: Path | str, out_wav: Path | str) -> list[str]:
    """Episode SFX synthesis: sparse, blueprint-matched synth bed."""
    node = shutil.which("node") or "node"
    return [node, "scripts/make_sfx_track.mjs", "--blueprint", str(blueprint_path), "--out", str(out_wav)]


def voice_source(job_dir: Path, master_wav: str = "") -> Path | None:
    """The narration track itself (uploaded or synthesized) — never a derived mix."""
    if master_wav and Path(master_wav).is_file():
        return Path(master_wav)
    for cand in (job_dir / "assets" / "voice_master.wav", job_dir / "voice_master.wav", job_dir / "mix.wav"):
        if cand.is_file():
            return cand
    return None


def write_chupchaap_props(
    blueprint: dict[str, Any],
    job_dir: Path,
    *,
    caption_style: str = DEFAULT_CAPTION_STYLE,
    audio_rel: str = "",
    sfx_rel: str = "",
    mute_sfx: bool = False,
) -> Path:
    """Write the engine `--props` JSON: {blueprint, audioFile, sfxFile, captionStyle}."""
    job_dir = Path(job_dir)
    bp = json.loads(json.dumps(blueprint))  # deep copy — never mutate the caller's blueprint
    if audio_rel:
        bp["audio"] = audio_rel
    if sfx_rel:
        bp["sfx_audio"] = sfx_rel
    props: dict[str, Any] = {
        "blueprint": bp,
        "audioFile": audio_rel,
        "sfxFile": sfx_rel,
        "captionStyle": normalize_caption_style(caption_style),
        "muteSfx": bool(mute_sfx) or not sfx_rel,
        "jobId": job_dir.name,
        "engine": CHUPCHAAP_ENGINE_ID,
        "compositionId": CHUPCHAAP_COMPOSITION,
    }
    props_file = job_dir / CHUPCHAAP_PROPS_FILE
    props_file.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    return props_file


def _generate_sfx_locally(engine_dir: Path, job_dir: Path, blueprint: dict[str, Any], job_tag: str) -> str:
    """Run make_sfx_track.mjs into the engine public/ dir; return the public-relative name."""
    public_dir = engine_dir / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    bp_path = job_dir / "chupchaap_sfx_source.json"
    bp_path.write_text(json.dumps(blueprint, ensure_ascii=False), encoding="utf-8")
    out_wav = public_dir / f"{job_tag}_sfx.wav"
    cmd = build_chupchaap_sfx_command(bp_path, out_wav)
    try:
        proc = subprocess.run(cmd, cwd=str(engine_dir), capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and out_wav.is_file():
            return out_wav.name
        print(f"[chupchaap_2d] SFX synthesis failed: {(proc.stderr or proc.stdout)[-300:]}", flush=True)
    except Exception as e:  # node missing / timeout — render silently instead of failing
        print(f"[chupchaap_2d] SFX synthesis skipped ({type(e).__name__}: {e})", flush=True)
    return ""


def prepare_local_props(
    blueprint: dict[str, Any],
    job_dir: Path,
    *,
    caption_style: str,
    master_wav: str = "",
) -> tuple[Path, float]:
    """Copy VO + synth SFX into the engine public/ dir and write props for a local render."""
    engine_dir = chupchaap_engine_dir()
    if not (engine_dir / "src" / "index.ts").is_file():
        raise RuntimeError(f"ChupChaap 2D engine missing at {engine_dir}.")
    if not (engine_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"ChupChaap 2D dependencies missing in {engine_dir}. Run `npm install` there or switch Layer 3 to the GPU worker."
        )
    job_dir = Path(job_dir)
    job_tag = job_dir.name
    public_dir = engine_dir / "public"
    public_dir.mkdir(parents=True, exist_ok=True)

    voice = voice_source(job_dir, master_wav)
    audio_rel = ""
    voice_dur = 0.0
    if voice is not None:
        ext = voice.suffix.lower() if voice.suffix.lower() in (".wav", ".mp3", ".m4a", ".ogg", ".flac") else ".wav"
        audio_rel = f"{job_tag}{ext}"
        shutil.copy2(voice, public_dir / audio_rel)
        voice_dur = float(probe(voice).get("duration") or 0.0)

    sfx_rel = _generate_sfx_locally(engine_dir, job_dir, blueprint, job_tag)
    props_file = write_chupchaap_props(
        blueprint, job_dir,
        caption_style=caption_style,
        audio_rel=audio_rel,
        sfx_rel=sfx_rel,
    )
    return props_file, voice_dur


def _local_render(blueprint: dict[str, Any], job_dir: Path, props_file: Path,
                  on_progress: Callable[[float], None] | None,
                  on_stage: Callable[[str], None] | None) -> dict[str, Any]:
    """Render on this PC with the fast-CPU flag template (audio is embedded by the engine)."""
    engine_dir = chupchaap_engine_dir()
    job_dir = Path(job_dir)
    clips_dir = job_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    raw_mp4 = job_dir / "remotion_raw.mp4"
    final_mp4 = clips_dir / "final.mp4"

    if on_stage:
        on_stage("Rendering ChupChaap 2D (local CPU)")
    if on_progress:
        on_progress(0.15)
    cmd = build_chupchaap_render_command(props_file, raw_mp4)
    proc = subprocess.run(cmd, cwd=str(engine_dir), capture_output=True, text=True)
    if proc.returncode != 0 or not raw_mp4.is_file():
        tail = ((proc.stdout or "") + (proc.stderr or ""))[-1500:]
        raise RuntimeError(f"ChupChaap 2D render failed:\n{tail}")
    # The engine embeds VO + SFX via --props, so the raw render IS the final.
    shutil.copy2(raw_mp4, final_mp4)
    if on_progress:
        on_progress(1.0)
    return {
        "final_mp4": str(final_mp4),
        "engine": "chupchaap_2d",
        "render_mode": "local",
        "composition_id": CHUPCHAAP_COMPOSITION,
        "visual_render_mode": CHUPCHAAP_2D_MODE,
        "quality": "hd",
        "scale": 1.0,
        "blueprint": blueprint,
    }


def render_chupchaap_episode(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    *,
    master_wav: str = "",
    render_mode: str = "auto",
    quality: str = "hd",
    caption_style: str = DEFAULT_CAPTION_STYLE,
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
    worker_url: str | None = None,
    strict_gpu: bool | None = None,
) -> dict[str, Any]:
    """Validate + persist + render a `chupchaap_2d/v1` blueprint (local or worker).

    Worker path: uploads props + narration; the worker copies the VO into the
    engine public/ dir, synthesizes the episode SFX bed there
    (make_sfx_track.mjs) and renders with the fast-CPU flag template. The
    engine embeds both tracks, so the worker serves the raw render directly
    (no ffmpeg mux — that would double the VO).
    """
    from .. import worker_client

    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)

    errors = validate_chupchaap_blueprint(blueprint)
    if errors:
        raise RuntimeError("Invalid chupchaap_2d/v1 blueprint:\n- " + "\n- ".join(errors[:12]))

    caption_style = normalize_caption_style(caption_style)
    (job_dir / CHUPCHAAP_EPISODE_FILE).write_text(
        json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    voice = voice_source(job_dir, master_wav)
    voice_dur = float(probe(voice).get("duration") or 0.0) if voice is not None else 0.0

    if on_stage:
        on_stage("Preparing ChupChaap 2D props")
    if on_progress:
        on_progress(0.08)

    base = (worker_url or "").strip().rstrip("/")
    if not base:
        try:
            base = str(worker_client.resolve().get("url") or "").strip().rstrip("/")
        except Exception:
            base = ""
    use_worker = (render_mode in ("colab", "kaggle")) or (render_mode == "auto" and bool(base))
    if render_mode == "local":
        use_worker = False

    if use_worker and base:
        try:
            # Worker-style props: audioFile/sfxFile are filled in ON the worker
            # (it copies the uploaded VO + synthesizes SFX into the engine public/).
            props_file = write_chupchaap_props(
                blueprint, job_dir, caption_style=caption_style, audio_rel="", sfx_rel=""
            )
            audio_upload = voice or (job_dir / "mix.wav")
            if not audio_upload.is_file():
                raise RuntimeError("No narration audio (voice_master.wav/mix.wav) to upload for the worker render.")
            if on_progress:
                on_progress(0.15)
            return worker_client.render(
                props_file=props_file,
                audio_wav=audio_upload,
                out_mp4=job_dir / "clips" / "final.mp4",
                scale=1.0,
                url=base,
                on_progress=on_progress,
                on_stage=on_stage,
                composition_id=CHUPCHAAP_COMPOSITION,
                engine=CHUPCHAAP_ENGINE_ID,
            )
        except Exception as exc:
            (job_dir / "worker_fallback.log").write_text(
                f"{datetime.now().isoformat(timespec='seconds')} worker={base}\n"
                f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}",
                encoding="utf-8",
            )
            fail_fast = bool(base) if strict_gpu is None else bool(strict_gpu)
            if render_mode != "auto" or fail_fast:
                raise
            if on_stage:
                on_stage(f"Worker unreachable ({exc}) — falling back to this PC")

    props_file, _ = prepare_local_props(
        blueprint, job_dir, caption_style=caption_style, master_wav=master_wav
    )
    result = _local_render(blueprint, job_dir, props_file, on_progress, on_stage)
    result["voice_duration"] = voice_dur
    return result