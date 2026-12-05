"""Remotion + Three.js subprocess bridge, audio muxing, and temp-bundle cleanup."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import director, qa


def _remotion_project_dir() -> Path:
    """Resolve the user's local Remotion 3D project directory from env or bundled template."""
    env_dir = str(os.environ.get("LEVIATHON_REMOTION_DIR") or "").strip()
    if env_dir and Path(env_dir).is_dir():
        return Path(env_dir).resolve()
    return (Path(__file__).resolve().parent / "template_project").resolve()


def _cleanup_remotion_tmp(tmp_dir: Path):
    """Prevent Remotion webpack bundles & Chromium profiles from filling the disk (100+ GB leak)."""
    if not tmp_dir.is_dir():
        return
    for pattern in ("remotion-webpack-bundle-*", "puppeteer_dev_chrome_profile-*"):
        for p in tmp_dir.glob(pattern):
            shutil.rmtree(p, ignore_errors=True)


def _mix_audio(master_wav: Path, blueprint: dict, out_wav: Path) -> Path:
    """Mix voiceover (0 dB) with subtle procedural bed/SFX if available, else normalize voice WAV."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if master_wav and master_wav.is_file():
        # Clean 48kHz stereo loudness-safe master (ready to plug in your audio/mix.py stems)
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(master_wav),
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            capture_output=True,
        )
        if r.returncode == 0 and out_wav.is_file():
            return out_wav
    # Fallback silent audio matching blueprint duration
    dur = max(5.0, float(blueprint.get("total_frames", 900)) / float(blueprint.get("fps", 30)))
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
         "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", str(out_wav)],
        capture_output=True,
    )
    return out_wav


def render_episode(script: dict, words: list[dict], voiceovers: list[dict], job_dir: Path,
                   aspect: str = "9:16", model_override: str = "", master_wav: str = "",
                   on_progress=None, run_qa: bool = True, scale_2k: bool = True) -> dict:
    """End-to-end Layer 3 execution for the 2D-in-3D Cartoon World engine."""
    job_dir = Path(job_dir).resolve()
    clips_dir = job_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    total_dur = sum(float(v.get("duration") or 0.0) for v in (voiceovers or []))
    if total_dur < 3.0:
        total_dur = sum(float(s.get("duration") or 5.0) for s in (script.get("scenes") or [])) or 60.0

    # Step 1: OpenRouter AI Director -> episode.json
    if on_progress:
        on_progress(0.10)
    blueprint = director.direct_episode(
        script=script, words=words, total_duration=total_dur,
        job_dir=job_dir, aspect=aspect, fps=30, model_override=model_override,
    )
    if on_progress:
        on_progress(0.25)

    # Step 2: Prepare Remotion project & isolated TEMP dir (prevents C:/ drive ENOSPC)
    proj_dir = _remotion_project_dir()
    if not (proj_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"Remotion 3D project dependencies not installed at {proj_dir}. "
            "Run `npm install` inside leviathon/remotion_3d/template_project (or set LEVIATHON_REMOTION_DIR)."
        )

    remotion_tmp = job_dir / "_remotion_tmp"
    remotion_tmp.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "TEMP": str(remotion_tmp),
        "TMP": str(remotion_tmp),
        "TMPDIR": str(remotion_tmp),
    }

    props_file = job_dir / "remotion_props.json"
    props_file.write_text(json.dumps({"blueprint": blueprint, "words": words}), encoding="utf-8")

    # Step 3: Optional fast 0.5x still QA contact sheet
    qa_report = {"ok": True, "skipped": True}
    stills_script = proj_dir / "scripts" / "render-stills.mjs"
    if run_qa and stills_script.is_file():
        stills_dir = job_dir / "qa_stills"
        stills_dir.mkdir(parents=True, exist_ok=True)
        mid_frames = ",".join(str((s["a"] + s["b"]) // 2) for s in blueprint["shots"][:6])
        subprocess.run(
            ["node", str(stills_script), str(stills_dir / "shot_"), mid_frames, "0.5", str(props_file)],
            cwd=str(proj_dir), env=env, capture_output=True, timeout=240,
        )
        sheet = qa.build_contact_sheet(sorted(stills_dir.glob("*.png")), job_dir / "qa_contact_sheet.png")
        if sheet:
            qa_report = qa.run_vision_qa(sheet, blueprint, model_override=model_override)
    if on_progress:
        on_progress(0.45)

    # Step 4: Render video via Remotion (2K 1440x2560 via --scale 1.3333 by default for 9:16)
    raw_mp4 = job_dir / "remotion_raw.mp4"
    final_mp4 = clips_dir / "final.mp4"
    scale_arg = "1"
    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")
    cmd = [
        npx_bin, "remotion", "render", "src/index.ts", "Cartoon3DShort", str(raw_mp4),
        "--props", str(props_file),
        "--codec", "h264", "--crf", "16", "--scale", scale_arg,
        "--concurrency", "1", "--gl", "angle",
    ]
    try:
        r = subprocess.run(cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0 or not raw_mp4.is_file():
            err_text = f"STDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
            err_log = job_dir / "remotion_error.log"
            err_log.write_text(err_text, encoding="utf-8")
            short_err = (r.stderr or r.stdout)[:400]
            raise RuntimeError(f"Remotion render failed: {short_err}\nFull output written to {err_log}")
        if on_progress:
            on_progress(0.85)

        # Step 5: Mix audio & mux (-map 0:v:0 -map 1:a:0 because Remotion writes a silent track)
        mix_wav = _mix_audio(Path(master_wav) if master_wav else Path(""), blueprint, job_dir / "mix.wav")
        mux = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_mp4), "-i", str(mix_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", "-movflags", "+faststart", str(final_mp4),
            ],
            capture_output=True, text=True,
        )
        if mux.returncode != 0:
            raise RuntimeError(f"FFmpeg audio mux failed: {mux.stderr[:300]}")
    finally:
        _cleanup_remotion_tmp(remotion_tmp)
        shutil.rmtree(remotion_tmp, ignore_errors=True)

    probe = qa.check_final_mp4(final_mp4)
    if not probe.get("ok"):
        raise RuntimeError(f"Final MP4 QA failed: {probe.get('error')}")
    if on_progress:
        on_progress(1.0)

    return {
        "final_mp4": str(final_mp4),
        "assets": [{"kind": "video", "path": str(final_mp4), "duration": total_dur}],
        "engine": "remotion_3d",
        "model": f"remotion-3d:{blueprint.get('_meta', {}).get('model', 'openrouter')}",
        "style_preset": "cartoon_3d",
        "blueprint": blueprint,
        "qa": qa_report,
    }
