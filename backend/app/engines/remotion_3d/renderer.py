"""Layer 3 Remotion 3D Renderer: local CPU/ANGLE or remote GPU worker (Kaggle T4 x2 / Colab T4).

Two entry points:
- `render_episode()` — full path: AI director -> props -> render (used by the pipeline).
- `render_from_props()` — render an existing `remotion_props.json` (used by Draft/HD quality
  upgrades, caption/FX restyles and AI edit re-renders that must NOT touch Layer 1 or Layer 2).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ...core.config import settings
from ...core.jobs import normalize_visual_render_mode
from ...core.media import (
    detect_music_beats,
    probe,
    run_ffmpeg,
    snap_blueprint_to_beats,
    synthesize_shot_sfx_track,
)
from .. import worker_client
from . import director
from . import qa
from .schema import (
    DEFAULT_ASPECT_RATIO,
    lint_and_repair_storyboard,
    merge_cast_roster,
    normalize_aspect_ratio,
    normalize_blueprint_shot_text,
    normalize_episode_aspect_ratio,
    normalize_shot_props,
    normalize_shot_text_fields,
)
from ...layers.story import sanitize_romanized_line

QUALITY_SCALES = {"draft": settings.draft_scale, "hd": settings.hd_scale}


# Mirrors engines/remotion-3d/src/types.ts so a fresh render and a restyle agree on the defaults.
DEFAULT_CAPTION_CONFIG: dict[str, Any] = {
    "enabled": True,
    "position": "bottom",
    "bottomPct": 15,
    "style": "pill",
    "fontSize": 52,
    "highlightColor": "#FACC15",
    "fontFamily": "Poppins ExtraBold",
    "wordsPerLine": 3,
    "uppercase": True,
    "outlineWidth": 4,
}

DEFAULT_FX_CONFIG: dict[str, Any] = {
    "vignette": False,
    "filmGrain": False,
    "zoomPunch": False,
    "flashOnCuts": False,
    "impactShake": True,
    "showHudBadges": True,
    "showStyleOverlay": True,
    "showVisualInserts": True,
}

# Mirrors engines/remotion-3d/src/types.ts TopCardConfig defaults
DEFAULT_TOP_CARD_CONFIG: dict[str, Any] = {
    "enabled": True,
    "topPct": 9,
    "widthPct": 88,
    "opacity": 1.0,
}

COMPOSITION_3D = "Cartoon3DShort"
COMPOSITION_2D = "Deadlock2DShort"
FRAME_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
BED_AUDIO_EXTENSIONS = (".wav", ".mp3", ".m4a", ".ogg", ".flac")
BED_VOLUME_DB = -18
# The narration owns the timeline: every shot starts ~0.12s before its first spoken word so the
# lead-in breath/pickup is visible, and the episode keeps a 0.8s tail after the final word.
SHOT_LEAD_IN_SEC = 0.12
EPISODE_TAIL_SEC = 0.8


def composition_for_visual_mode(visual_render_mode: Any = None, blueprint: dict[str, Any] | None = None) -> str:
    candidate = visual_render_mode
    if candidate is None and isinstance(blueprint, dict):
        candidate = blueprint.get("visual_render_mode") or blueprint.get("visualRenderMode")
    return COMPOSITION_2D if normalize_visual_render_mode(candidate) == "2d_frames" else COMPOSITION_3D


def _natural_frame_key(name: str) -> tuple[tuple[int, int, str], ...]:
    # Tag each chunk so digit/text chunks never compare int-vs-str across filenames
    # (e.g. "01.png" vs "shot_01.webp").
    parts: list[tuple[int, int, str]] = []
    buf = ""
    digit: bool | None = None

    def _flush() -> None:
        if not buf:
            return
        if digit:
            parts.append((0, int(buf), ""))
        else:
            parts.append((1, 0, buf.lower()))

    for ch in str(name):
        is_digit = ch.isdigit()
        if digit is None or is_digit == digit:
            buf += ch
            digit = is_digit
        else:
            _flush()
            buf = ch
            digit = is_digit
    _flush()
    return tuple(parts)


def sorted_frame_files(job_dir: Path) -> list[Path]:
    frames_dir = Path(job_dir) / "frames"
    if not frames_dir.is_dir():
        return []
    files = [p for p in frames_dir.iterdir() if p.is_file() and p.suffix.lower() in FRAME_EXTENSIONS]
    return sorted(files, key=lambda p: _natural_frame_key(p.name))


def map_frames_to_shots(filenames: list[str], shot_ids: list[str]) -> dict[str, str]:
    ordered = sorted({str(f) for f in filenames if str(f).strip()}, key=_natural_frame_key)
    return {str(shot_id): name for shot_id, name in zip(shot_ids, ordered) if str(shot_id).strip()}


def detect_bed_audio(job_dir: Path) -> Path | None:
    for base in (Path(job_dir), Path(job_dir) / "assets"):
        for ext in BED_AUDIO_EXTENSIONS:
            candidate = base / f"bed{ext}"
            if candidate.is_file():
                return candidate
    return None


def stamp_frame_sources(props: dict[str, Any], job_dir: Path) -> dict[str, Any]:
    blueprint = props.get("blueprint") or {}
    shots = blueprint.get("shots") or []
    if not shots:
        return props
    files = sorted_frame_files(job_dir)
    order = sorted(range(len(shots)), key=lambda i: (shots[i].get("a") or 0, shots[i].get("b") or 0))
    for pos, idx in enumerate(order):
        if pos < len(files):
            shots[idx]["frame_src"] = f"jobs/{Path(job_dir).name}/frames/{files[pos].name}"
        else:
            shots[idx].pop("frame_src", None)
    props["jobId"] = Path(job_dir).name
    return props


def sync_frames_to_public(job_dir: Path) -> Path | None:
    files = sorted_frame_files(job_dir)
    if not files:
        return None
    dest = settings.remotion_dir / "public" / "jobs" / Path(job_dir).name / "frames"
    dest.mkdir(parents=True, exist_ok=True)
    wanted = {p.name for p in files}
    for existing in dest.iterdir():
        if existing.is_file() and existing.name not in wanted:
            existing.unlink(missing_ok=True)
    for src in files:
        target = dest / src.name
        if not target.is_file() or target.stat().st_size != src.stat().st_size:
            shutil.copy2(src, target)
    return dest


def _with_persisted_cast(blueprint: dict[str, Any]) -> dict[str, Any]:
    """Overlay the saved Cast Roster before any full render so custom wardrobe actually ships."""
    try:
        from ...api.routes.assets import get_persisted_cast_map

        return merge_cast_roster(blueprint, get_persisted_cast_map())
    except Exception:
        return blueprint


def scale_for(quality: str) -> float:
    return QUALITY_SCALES.get(str(quality or "hd").lower(), settings.hd_scale)


def _ensure_sfx_assets(sfx_dir: Path) -> tuple[Path | None, Path | None]:
    """Synthesize cached 48kHz stereo whoosh & pop SFX WAVs via FFmpeg."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    whoosh_wav = sfx_dir / "_sfx_whoosh.wav"
    pop_wav = sfx_dir / "_sfx_pop.wav"

    if not whoosh_wav.is_file():
        r = run_ffmpeg([
            "-f", "lavfi", "-i",
            "anoisesrc=d=0.14:r=48000:c=pink:s=42",
            "-af", "bandpass=f=900:w=650,afade=t=in:d=0.02,afade=t=out:st=0.04:d=0.10,aformat=channel_layouts=stereo",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(whoosh_wav),
        ])
        if r.returncode != 0 or not whoosh_wav.is_file():
            whoosh_wav = None

    if not pop_wav.is_file():
        r = run_ffmpeg([
            "-f", "lavfi", "-i",
            "aevalsrc=0.7*sin(2*PI*(520+680*t/0.09)*t)*exp(-28*t):d=0.09:s=48000",
            "-af", "aformat=channel_layouts=stereo",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pop_wav),
        ])
        if r.returncode != 0 or not pop_wav.is_file():
            pop_wav = None

    return whoosh_wav if (whoosh_wav and whoosh_wav.is_file()) else None, pop_wav if (pop_wav and pop_wav.is_file()) else None


def _collect_sfx_cues(blueprint: dict[str, Any], total_dur: float) -> list[tuple[str, float]]:
    """Collect subtle cut whooshes and HUD-badge pops from blueprint shots."""
    fps = max(1, int(blueprint.get("fps") or 30))
    cues: list[tuple[str, float]] = []
    for idx, sh in enumerate(blueprint.get("shots") or []):
        if not isinstance(sh, dict):
            continue
        t_s = round(float(sh.get("a") or 0) / fps, 3)
        if idx > 0 and 0.05 < t_s < total_dur - 0.16:
            cues.append(("whoosh", t_s))
        if sh.get("hud_badge"):
            pop_t = round(max(0.02, t_s + 0.03), 3)
            if pop_t < total_dur - 0.12:
                cues.append(("pop", pop_t))
        if len(cues) >= 24:
            break
    return cues


def _infer_room_tone(blueprint: dict[str, Any]) -> str:
    set_id = str(blueprint.get("set_id") or "").lower()
    if any(k in set_id for k in ("street", "plaza", "river", "road", "market")):
        return "street"
    if any(k in set_id for k in ("night", "alley", "roof")):
        return "night"
    return "office"


def _ensure_bgm_wav(job_dir: Path, dur: float, bgm_path: str = "") -> Path | None:
    """Resolve custom BGM or synthesize a subtle rhythmic backing track for beat-snapping & mixing."""
    bgm_wav = job_dir / "bgm_track.wav"
    if bgm_path and Path(bgm_path).is_file():
        r = run_ffmpeg([
            "-stream_loop", "-1", "-i", str(bgm_path),
            "-t", f"{dur:.3f}",
            "-af", f"afade=t=in:d=0.25,afade=t=out:st={max(0.0, dur - 0.45):.3f}:d=0.45",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(bgm_wav),
        ])
        if r.returncode == 0 and bgm_wav.is_file():
            return bgm_wav

    if bgm_wav.is_file() and float(probe(bgm_wav).get("duration") or 0.0) >= dur - 0.2:
        return bgm_wav

    # Gentle 120 BPM pulse + warm pad chord so beat detection & ducked mixing align.
    pulse = "0.22*pow(sin(2*PI*1.0*t),4)"
    bgm_expr = (
        f"(0.24*(sin(2*PI*110*t)+0.75*sin(2*PI*164.81*t)+0.6*sin(2*PI*196*t)+0.4*sin(2*PI*261.63*t))"
        f"*(0.78+0.22*sin(2*PI*1.6*t))+{pulse}*sin(2*PI*82.4*t)):d={dur:.3f}:s=48000"
    )
    fade_out_st = max(0.0, dur - 0.45)
    r = run_ffmpeg([
        "-f", "lavfi", "-i", f"aevalsrc={bgm_expr}",
        "-af", f"lowpass=f=620,afade=t=in:d=0.25,afade=t=out:st={fade_out_st:.3f}:d=0.45,aformat=channel_layouts=stereo",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(bgm_wav),
    ])
    return bgm_wav if (r.returncode == 0 and bgm_wav.is_file()) else None


def _mix_audio(
    master_wav: Path | None,
    blueprint: dict[str, Any],
    out_wav: Path,
    add_sfx: bool = True,
    bgm: bool = True,
    bgm_wav: Path | None = None,
    bed_wav: Path | None = None,
) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    fps = max(1, int(blueprint.get("fps") or 30))
    dur = max(5.0, float(blueprint.get("total_frames", 900)) / float(fps))
    base_wav = out_wav.with_name(f"{out_wav.stem}.base.wav")

    if master_wav and master_wav.is_file():
        # The frame ceiling may never clip the narration: if the voice master is longer than the
        # (possibly stale) blueprint length, grow the audio bus instead of `-t`-trimming the voice.
        master_dur = float(probe(master_wav).get("duration") or 0.0)
        if master_dur > 0.0:
            dur = max(dur, round(master_dur + 0.05, 3))
        # Pad voiceover cleanly to full `dur` (with tail padding) so mux `-shortest` never clips final frames.
        r = run_ffmpeg([
            "-i", str(master_wav),
            "-af", f"apad=whole_dur={dur:.3f}",
            "-t", f"{dur:.3f}",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(base_wav),
        ])
        if r.returncode != 0 or not base_wav.is_file():
            run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(base_wav)])
    else:
        run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(base_wav)])

    proc_sfx_wav: Path | None = None
    if add_sfx:
        shots = list(blueprint.get("shots") or [])
        sfx_target = out_wav.with_name(f"{out_wav.stem}.sfx.wav")
        synthesize_shot_sfx_track(shots, dur, sfx_target, room_tone=_infer_room_tone(blueprint), fps=fps)
        if sfx_target.is_file():
            proc_sfx_wav = sfx_target

    resolved_bgm: Path | None = bgm_wav if (bgm_wav and bgm_wav.is_file()) else (
        _ensure_bgm_wav(out_wav.parent, dur) if bgm else None
    )
    resolved_bed: Path | None = bed_wav if (bed_wav and Path(bed_wav).is_file()) else None

    if proc_sfx_wav or resolved_bgm or resolved_bed:
        def _build_mix_cmd(duck_bgm: bool) -> list[str]:
            cmd = ["-i", str(base_wav)]
            filter_parts: list[str] = []
            ducking = bool(duck_bgm and resolved_bgm)
            bus_inputs = ["[vo]"] if ducking else ["[0:a]"]
            if ducking:
                filter_parts.append("[0:a]asplit=2[vo][sc]")
            next_idx = 1

            if proc_sfx_wav:
                cmd += ["-i", str(proc_sfx_wav)]
                filter_parts.append(f"[{next_idx}:a]volume=-11dB[sfxgain]")
                bus_inputs.append("[sfxgain]")
                next_idx += 1

            if resolved_bgm:
                cmd += ["-i", str(resolved_bgm)]
                fade_out_st = max(0.0, dur - 0.45)
                bgm_chain = (
                    f"[{next_idx}:a]atrim=duration={dur:.3f},afade=t=out:st={fade_out_st:.3f}:d=0.45,"
                    "aformat=channel_layouts=stereo"
                )
                if ducking:
                    filter_parts.append(
                        bgm_chain
                        + ",volume=-10dB[bgmpre];[bgmpre][sc]sidechaincompress="
                        "threshold=0.02:ratio=12:attack=20:release=300[bgmgain]"
                    )
                else:
                    filter_parts.append(bgm_chain + ",volume=-20dB[bgmgain]")
                bus_inputs.append("[bgmgain]")
                next_idx += 1

            if resolved_bed:
                cmd += ["-stream_loop", "-1", "-i", str(resolved_bed)]
                filter_parts.append(
                    f"[{next_idx}:a]atrim=duration={dur:.3f},asetpts=PTS-STARTPTS,"
                    f"aformat=channel_layouts=stereo,volume={BED_VOLUME_DB}dB[bedgain]"
                )
                bus_inputs.append("[bedgain]")
                next_idx += 1

            filter_parts.append(
                f"{''.join(bus_inputs)}amix=inputs={len(bus_inputs)}:duration=first:normalize=0[aout]"
            )
            cmd += ["-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)]
            return cmd

        mix_res = run_ffmpeg(_build_mix_cmd(duck_bgm=True))
        if mix_res.returncode != 0 or not out_wav.is_file():
            mix_res = run_ffmpeg(_build_mix_cmd(duck_bgm=False))
        if proc_sfx_wav:
            proc_sfx_wav.unlink(missing_ok=True)
        if mix_res.returncode == 0 and out_wav.is_file():
            base_wav.unlink(missing_ok=True)
            return out_wav

    base_wav.replace(out_wav)
    return out_wav


def mix_bed_under_voice(master_wav: Path, bed_wav: Path, out_wav: Path, duration: float | None = None) -> Path:
    dur = float(duration or probe(master_wav).get("duration") or 5.0)
    blueprint = {"fps": 30, "total_frames": int(round(max(1.0, dur) * 30)), "shots": []}
    return _mix_audio(Path(master_wav), blueprint, Path(out_wav), add_sfx=False, bgm=False, bed_wav=Path(bed_wav))


def _local_render(props_file: Path, job_dir: Path, raw_mp4: Path, scale: float, composition_id: str = COMPOSITION_3D) -> None:
    proj_dir = settings.remotion_dir.resolve()
    if not (proj_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"Remotion dependencies missing in {proj_dir}. Run `npm install` there or switch Layer 3 to the GPU worker."
        )

    remotion_tmp = Path(job_dir) / "_remotion_tmp"
    remotion_tmp.mkdir(parents=True, exist_ok=True)
    if composition_id == COMPOSITION_2D:
        sync_frames_to_public(Path(job_dir))
    env = {**os.environ, "TEMP": str(remotion_tmp), "TMP": str(remotion_tmp), "TMPDIR": str(remotion_tmp)}
    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")

    # 3D rendering is raster-bound CPU work (three.js draw calls + x264), so a few parallel Chrome
    # tabs is ~3x faster than --concurrency 1 on an 8-thread laptop.
    concurrency = max(1, min(4, (os.cpu_count() or 2) // 2))
    cmd = [
        npx_bin, "remotion", "render", "src/index.ts", composition_id or COMPOSITION_3D, str(raw_mp4),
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


def _safe_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _shot_window_sec(shot: dict[str, Any], fps: int) -> tuple[float, float]:
    if shot.get("start_sec") is not None:
        start = _safe_float(shot.get("start_sec"), 0.0)
    else:
        start = _safe_float(shot.get("a"), 0.0) / max(1, fps)
    if shot.get("end_sec") is not None:
        end = _safe_float(shot.get("end_sec"), start)
    else:
        end = _safe_float(shot.get("b"), 0.0) / max(1, fps)
    return start, end


def _char_weighted_words(
    texts: list[str],
    start: float,
    end: float,
    shot: dict[str, Any] | None = None,
    bases: list[dict[str, Any]] | None = None,
    shot_index: int | None = None,
) -> list[dict[str, Any]]:
    inner_start, inner_end = start + 0.05, end - 0.05
    if inner_end <= inner_start:
        inner_start, inner_end = start, end
    span = max(0.05, inner_end - inner_start)
    weights = [max(1, len(str(t or ""))) for t in texts]
    total = max(1, sum(weights))
    out: list[dict[str, Any]] = []
    cursor = 0
    for j, text in enumerate(texts):
        word = dict(bases[j]) if bases and j < len(bases) else {}
        seg_s = inner_start + span * (cursor / total)
        cursor += weights[j]
        seg_e = inner_start + span * (cursor / total)
        word["w"] = str(text)
        word["s"] = round(seg_s, 3)
        word["e"] = round(max(seg_s + 0.02, seg_e), 3)
        if shot is not None:
            if not word.get("speaker"):
                word["speaker"] = str(shot.get("speaker") or "narrator")
            if word.get("scene_index") is None and shot.get("scene_index") is not None:
                word["scene_index"] = shot.get("scene_index")
        if shot_index is not None and word.get("shot_index") is None:
            word["shot_index"] = shot_index
        if bases and j < len(bases):
            b = bases[j]
            if isinstance(b, dict) and b.get("shot_index") is not None and word.get("shot_index") is None:
                word["shot_index"] = b.get("shot_index")
        out.append(word)
    return out


def _clamp_words_to_window(words: list[dict[str, Any]], start: float, end: float) -> list[dict[str, Any]]:
    for word in words:
        s = min(max(_safe_float(word.get("s"), start), start), end)
        e = min(max(_safe_float(word.get("e"), s), start), end)
        if e <= s:
            e = min(end, s + 0.02)
        if e <= s:
            s = max(start, e - 0.02)
        word["s"] = round(s, 3)
        word["e"] = round(e, 3)
        if word["e"] <= word["s"]:
            word["e"] = round(min(end, word["s"] + 0.02), 3)
        if word["e"] <= word["s"]:
            word["s"] = round(max(start, word["e"] - 0.02), 3)
    return words


# Em/en dashes (and the other dash glyphs a Layer 01 "LENE — YEH" beat marker can use) are
# never rendered in burned-in captions: they become a space, and a token left with no
# alphanumeric character is dropped entirely.
_DASH_GLYPHS_RE = re.compile(r"[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
# A caption track that leaves a hole longer than this inside a shot is treated as broken and
# re-synthesized across the shot window (Day 8 rendered 0:27-0:40 with no captions at all).
CAPTION_GAP_TOLERANCE_SEC = 2.0


def _strip_dash_glyphs(text: Any) -> str:
    """Remove dash glyphs; ``""`` when the token is left with no alphanumeric character."""
    raw = str(text or "")
    if not raw:
        return ""
    cleaned = re.sub(r"\s+", " ", _DASH_GLYPHS_RE.sub(" ", raw)).strip()
    if not any(ch.isalnum() for ch in cleaned):
        return ""
    return cleaned


def _caption_token(text: Any) -> str:
    """Whisper-derived caption token: Romanized, dash glyphs stripped."""
    raw = str(text or "")
    if not raw:
        return ""
    return _strip_dash_glyphs(sanitize_romanized_line(raw)) or _strip_dash_glyphs(raw)


def _shot_expected_text(
    shot: dict[str, Any] | None,
    scene_texts: list[str] | None = None,
    shot_index: int | None = None,
) -> str:
    """The exact Romanized line a shot is supposed to speak.

    Production director blueprints frequently carry no ``dialogue`` field at all (only
    ``on_screen_text`` / ``ui_card``), which is how Whisper's partial transcript used to become
    the caption track: any phrase Whisper missed simply never rendered. The Layer-01 script line
    (``scene_texts``, aligned to shots) is the authoritative wording and is used as the fallback.
    """
    shot = shot if isinstance(shot, dict) else {}
    for key in ("dialogue", "voiceover", "_win_voiceover", "narration", "line"):
        value = shot.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    scene = shot.get("scene_index")
    if scene_texts:
        candidates: list[int] = []
        try:
            scene_idx = int(scene) - 1 if scene is not None else -1
        except (TypeError, ValueError):
            scene_idx = -1
        if 0 <= scene_idx < len(scene_texts):
            candidates.append(scene_idx)
        if shot_index is not None and 0 <= shot_index < len(scene_texts) and shot_index not in candidates:
            candidates.append(shot_index)
        for idx in candidates:
            text = str(scene_texts[idx] or "").strip()
            if text:
                return text
    return ""


def _dialogue_tokens(shot: dict[str, Any], text: str | None = None) -> list[str]:
    """Caption tokens for a shot: its dialogue verbatim, only dash markers removed."""
    raw = text if text is not None else str(shot.get("dialogue") or shot.get("voiceover") or "")
    out: list[str] = []
    for tok in raw.split():
        cleaned = _strip_dash_glyphs(tok)
        if cleaned:
            out.append(cleaned)
    return out


def _caption_hole_sec(words: list[dict[str, Any]], start: float, end: float) -> float:
    """Longest stretch of a shot window with no caption word on screen."""
    span = max(0.0, end - start)
    if not words:
        return span
    cursor = start
    hole = 0.0
    for word in sorted(words, key=lambda w: _safe_float(w.get("s"), start)):
        ws = min(max(_safe_float(word.get("s"), start), start), end)
        hole = max(hole, ws - cursor)
        cursor = max(cursor, min(end, _safe_float(word.get("e"), ws)))
    return max(hole, end - cursor)


def _caption_repeats(words: list[dict[str, Any]]) -> bool:
    """True when the same run of caption words renders twice back-to-back.

    The rendered "Salary Negotiation" Short showed ``NAHI SIR NOTICE``, blank, then the exact
    same chunk again: Whisper never transcribed the rest of the line, so the caption track looped
    over the only words it had. A repeated mass is always a broken track.
    """
    texts = [_caption_token(str(w.get("w") or "")) for w in (words or [])]
    texts = [t for t in texts if t]
    n = len(texts)
    for size in range(2, n // 2 + 1):
        for i in range(0, n - 2 * size + 1):
            if texts[i:i + size] == texts[i + size:i + 2 * size]:
                return True
    return False


def _sync_words_to_shots(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]] | None,
    scene_texts: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Fit caption words strictly inside their blueprint shot windows.

    Per shot with dialogue: Whisper words are accepted only when every word lies inside
    [start_sec - 0.15, end_sec + 0.15] and their count matches the dialogue token count
    within 35%. Otherwise those timestamps are discarded and character-weighted timings are
    synthesized from the dialogue inside [start_sec + 0.05, end_sec - 0.05]. A final pass
    clamps every word to [start_sec, end_sec], so a word can never bleed into a neighbouring
    shot, and re-synthesizes any shot whose captions are missing or leave a hole longer than
    ``CAPTION_GAP_TOLERANCE_SEC`` — the Day 8 failure where Shots 4-7 crammed their words
    into 19s-26s and 27s-40s rendered with no captions and no lip-sync at all.

    `scene_texts` supplies the Layer-01 script line for every shot (aligned to shot order /
    ``scene_index``) for blueprints that carry no per-shot ``dialogue``. Without it the caption
    track could only ever reproduce Whisper's partial transcript: the rendered "Salary
    Negotiation" Short dropped ``ki halat samajhta hoon, ek rupiya`` from Shot 2 and re-flashed
    ``NAHI SIR NOTICE`` twice in Shot 4 because the rest of that line was never transcribed.
    """
    shots = [
        s for s in ((blueprint or {}).get("shots") or [])
        if isinstance(s, dict)
    ]
    pool = [dict(w) for w in (words or []) if isinstance(w, dict)]
    if not shots:
        return pool
    fps = max(1, int(_safe_float((blueprint or {}).get("fps"), 30) or 30))
    pool.sort(key=lambda w: _safe_float(w.get("s"), 0.0))
    any_dialogue = any(_shot_expected_text(s, scene_texts, i) for i, s in enumerate(shots))
    per_shot: list[list[dict[str, Any]]] = [[] for _ in shots]
    for idx, shot in enumerate(shots):
        start, end = _shot_window_sec(shot, fps)
        if end <= start:
            continue
        effective_scene = shot.get("scene_index") if shot.get("scene_index") is not None else idx + 1
        shot_id = shot.get("id")

        def _is_owned(w: dict[str, Any]) -> bool:
            if w.get("scene_index") is not None and w.get("scene_index") == effective_scene:
                return True
            wid = w.get("shot_id")
            if wid is not None and shot_id is not None and str(wid) == str(shot_id):
                return True
            if isinstance(wid, int) and wid == effective_scene:
                return True
            return False

        def _has_other_owner(w: dict[str, Any]) -> bool:
            return (w.get("scene_index") is not None or w.get("shot_id") is not None) and not _is_owned(w)

        candidates = [w for w in pool if _is_owned(w)]
        if not candidates:
            is_last = idx == len(shots) - 1
            candidates = [
                w for w in pool
                if not _has_other_owner(w)
                and (
                    start <= _safe_float(w.get("s"), -1.0) < end
                    or (is_last and start <= _safe_float(w.get("s"), -1.0) <= end)
                )
            ]
        inside_expanded = bool(candidates) and all(
            start - 0.15 <= _safe_float(w.get("s"), start) and _safe_float(w.get("e"), start) <= end + 0.15
            for w in candidates
        )
        tokens = _dialogue_tokens(shot, _shot_expected_text(shot, scene_texts, idx))
        use_candidates = False
        shot_words: list[dict[str, Any]] = []
        if tokens:
            count_ok = abs(len(candidates) - len(tokens)) <= 0.35 * len(tokens)
            if inside_expanded and count_ok and candidates:
                use_candidates = True
                # Subtitles ALWAYS show the Layer 01 Romanized Hinglish wording from the
                # storyboard shot — Whisper may transcribe Hindi audio in Devanagari, and
                # its word TEXT must never leak into captions. Keep Whisper timestamps,
                # replace the text with the shot's own dialogue tokens.
                if len(candidates) == len(tokens):
                    for w, tok in zip(candidates, tokens):
                        nw = dict(w)
                        nw["w"] = tok
                        if nw.get("scene_index") is None and shot.get("scene_index") is not None:
                            nw["scene_index"] = shot.get("scene_index")
                        if nw.get("shot_index") is None:
                            nw["shot_index"] = idx
                        shot_words.append(nw)
                else:
                    cand_start = max(start, min(_safe_float(w.get("s"), start) for w in candidates))
                    cand_end = min(end, max(_safe_float(w.get("e"), end) for w in candidates))
                    if cand_end <= cand_start:
                        cand_start, cand_end = start, end
                    shot_words = _char_weighted_words(tokens, cand_start, cand_end, shot=shot, bases=candidates, shot_index=idx)
            else:
                shot_words = _char_weighted_words(tokens, start, end, shot=shot, shot_index=idx)
        elif candidates:
            if inside_expanded:
                use_candidates = True
                for w in candidates:
                    text = _caption_token(str(w.get("w") or ""))
                    if not text:
                        continue
                    nw = dict(w)
                    nw["w"] = text
                    shot_words.append(nw)
            else:
                texts = [t for t in (_caption_token(str(w.get("w") or "")) for w in candidates) if t]
                shot_words = _char_weighted_words(texts, start, end, shot=shot, bases=candidates)
        else:
            shot_words = []

        # Only drop candidate words from the pool when they are actually consumed,
        # so a failed count/window check never starves later shots of their words.
        if use_candidates:
            candidate_ids = {id(w) for w in candidates}
            pool = [w for w in pool if id(w) not in candidate_ids]
        per_shot[idx] = _clamp_words_to_window(shot_words, start, end)

    # Hard guarantee: a shot whose dialogue produced no captions, or whose captions leave a
    # hole longer than the tolerance — or that would render the same chunk twice — is
    # re-synthesized from its FULL script line across its whole window. A shot with dialogue can
    # therefore never render caption-less / lip-sync-less frames or re-flash a partial line again.
    repaired: list[str] = []
    for idx, shot in enumerate(shots):
        start, end = _shot_window_sec(shot, fps)
        if end <= start:
            continue
        tokens = _dialogue_tokens(shot, _shot_expected_text(shot, scene_texts, idx))
        if not tokens:
            continue
        ws = per_shot[idx]
        hole = _caption_hole_sec(ws, start, end)
        if ws and hole <= CAPTION_GAP_TOLERANCE_SEC and not _caption_repeats(ws) and len(ws) >= len(tokens):
            continue
        per_shot[idx] = _clamp_words_to_window(
            _char_weighted_words(tokens, start, end, shot=shot, shot_index=idx), start, end
        )
        repaired.append(f"{idx}({len(tokens)}w/{end - start:.1f}s, hole {hole:.1f}s)")

    out: list[dict[str, Any]] = [w for ws in per_shot for w in ws]
    if pool and not any_dialogue:
        seen_pool: set[tuple[str, float]] = set()
        for w in pool:
            text = _caption_token(str(w.get("w") or ""))
            if not text:
                continue
            nw = dict(w)
            nw["w"] = text
            key = (text.lower(), round(_safe_float(nw.get("s"), 0.0), 2))
            if key in seen_pool:
                continue
            seen_pool.add(key)
            out.append(nw)
    out.sort(key=lambda w: (_safe_float(w.get("s"), 0.0), _safe_float(w.get("e"), 0.0)))
    # No caption word may render twice at the same moment (a duplicated pool word used to show
    # the same chunk in two consecutive frames of a shot).
    deduped: list[dict[str, Any]] = []
    seen_out: set[tuple[str, float]] = set()
    for word in out:
        key = (
            _caption_token(str(word.get("w") or "")).lower(),
            round(_safe_float(word.get("s"), 0.0), 2),
        )
        if key[0] and key in seen_out:
            continue
        seen_out.add(key)
        deduped.append(word)
    out = deduped
    # Every exported caption word must carry the exact index of the shot it renders in, so the
    # player can break caption chunks and resolve the speaker even for words that straddle a cut.
    shot_windows = [_shot_window_sec(s, fps) for s in shots]
    for word in out:
        idx = _shot_index_at(_safe_float(word.get("s"), 0.0), shot_windows)
        if idx is not None:
            word["shot_index"] = idx
    if repaired:
        print(f"[captions] re-synthesized for shots {', '.join(repaired)}", flush=True)
    worst = 0.0
    worst_shot = -1
    for idx, shot in enumerate(shots):
        start, end = _shot_window_sec(shot, fps)
        if end <= start:
            continue
        hole = _caption_hole_sec(per_shot[idx], start, end)
        if hole > worst:
            worst, worst_shot = hole, idx
    if worst > CAPTION_GAP_TOLERANCE_SEC:
        print(
            f"[captions] WARNING shot {worst_shot} still has a {worst:.2f}s caption hole "
            f"(no dialogue text to synthesize from)",
            flush=True,
        )
    return out



def _script_scene_texts(job_dir: Path | str | None) -> list[str]:
    """Layer-01 script lines (one per scene) from a job directory, or ``[]`` when unknown.

    Director blueprints frequently carry no per-shot ``dialogue`` at all, so a Whisper
    transcription miss silently deleted that phrase from the burned-in captions (Shots 2 and 4
    of the "Salary Negotiation" Short). The Layer-01 script is the authoritative Romanized
    wording and it is always on disk next to the props/audio, so it is used to rebuild the
    caption track whenever the blueprint itself no longer knows what the shot says.
    """
    if not job_dir:
        return []
    try:
        raw = (Path(job_dir) / "script.json").read_text(encoding="utf-8")
        script = json.loads(raw)
    except Exception:
        return []
    scenes = script.get("scenes") if isinstance(script, dict) else None
    if not isinstance(scenes, list):
        return []
    texts: list[str] = []
    for scene in scenes:
        if not isinstance(scene, dict):
            texts.append("")
            continue
        texts.append(
            str(
                scene.get("voiceover")
                or scene.get("dialogue")
                or scene.get("line")
                or scene.get("text")
                or ""
            ).strip()
        )
    return texts


def _write_props(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    master_wav: str = "",
    reset_style: bool = False,
    caption_config: dict[str, Any] | None = None,
    top_card_config: dict[str, Any] | None = None,
    fx_config: dict[str, Any] | None = None,
    add_sfx: bool = True,
    bgm: bool = True,
    bgm_wav: Path | None = None,
    aspect_ratio: str | None = None,
    visual_render_mode: str | None = None,
) -> Path:
    """Write remotion_props.json + mix.wav from a validated blueprint and word timeline."""
    blueprint = _with_persisted_cast(blueprint)
    import copy as _copy

    blueprint = lint_and_repair_storyboard(_copy.deepcopy(blueprint))
    # Guarantee per-shot kinetic text fields are present/clean in props even for
    # hand-edited blueprints that bypassed validate_blueprint.
    blueprint = normalize_blueprint_shot_text(blueprint)
    # aspectRatio is authoritative for Root.calculateMetadata; keep blueprint.aspect in sync.
    resolved_aspect = normalize_aspect_ratio(
        aspect_ratio or blueprint.get("aspectRatio") or blueprint.get("aspect"),
        fallback=DEFAULT_ASPECT_RATIO,
    )
    blueprint = {**blueprint, "aspect": resolved_aspect}
    job_dir = Path(job_dir)
    props_file = job_dir / "remotion_props.json"
    caption = dict(DEFAULT_CAPTION_CONFIG)
    fx = dict(DEFAULT_FX_CONFIG)
    top_card = dict(DEFAULT_TOP_CARD_CONFIG)
    # A blueprint re-render from the Studio stepper must not wipe captions/FX the user already
    # restyled in the Frame Editor; a fresh full-pipeline render starts from the defaults.
    if not reset_style and props_file.is_file():
        try:
            old = json.loads(props_file.read_text(encoding="utf-8"))
            if isinstance(old.get("captionConfig"), dict):
                caption = old["captionConfig"]
            if isinstance(old.get("fxConfig"), dict):
                fx = old["fxConfig"]
            if isinstance(old.get("topCardConfig"), dict):
                top_card = old["topCardConfig"]
            if visual_render_mode is None and old.get("visualRenderMode"):
                visual_render_mode = str(old.get("visualRenderMode"))
        except Exception:
            pass
    vrm = normalize_visual_render_mode(
        visual_render_mode or blueprint.get("visual_render_mode") or blueprint.get("visualRenderMode")
    )
    if isinstance(caption_config, dict) and caption_config:
        caption = {**caption, **{k: v for k, v in caption_config.items() if v is not None}}
    if isinstance(top_card_config, dict) and top_card_config:
        top_card = {**top_card, **{k: v for k, v in top_card_config.items() if v is not None}}
    if isinstance(fx_config, dict) and fx_config:
        fx = {**fx, **{k: v for k, v in fx_config.items() if v is not None}}
    # Re-attach the Layer-01 Roman line to shots that lost it, so the caption track (and any
    # later re-sync / reprobe) is rebuilt from the full spoken line instead of Whisper's partial
    # transcript. Without this, `dialogue`-less director blueprints render whatever Whisper heard.
    scene_texts = _script_scene_texts(job_dir)
    if scene_texts:
        for idx, shot in enumerate(blueprint.get("shots") or []):
            if isinstance(shot, dict) and not _shot_expected_text(shot):
                text = _shot_expected_text(shot, scene_texts, idx)
                if text:
                    shot["dialogue"] = text
    words = _sync_words_to_shots(blueprint, words, scene_texts=scene_texts)
    props_payload: dict[str, Any] = {
        "blueprint": blueprint,
        "aspectRatio": resolved_aspect,
        "words": words,
        "captionConfig": caption,
        "fxConfig": fx,
        "topCardConfig": top_card,
        "visualRenderMode": vrm,
        "jobId": Path(job_dir).name,
    }
    if vrm == "2d_frames":
        stamp_frame_sources(props_payload, Path(job_dir))
    props_file.write_text(
        json.dumps(props_payload, indent=2),
        encoding="utf-8",
    )
    _mix_audio(
        Path(master_wav) if master_wav else None,
        blueprint,
        job_dir / "mix.wav",
        add_sfx=add_sfx,
        bgm=bgm,
        bgm_wav=bgm_wav,
        bed_wav=detect_bed_audio(Path(job_dir)),
    )
    return props_file


def voice_master_path(job_dir: Path) -> Path | None:
    """The narration track itself (uploaded or synthesized) - never the derived `mix.wav`."""
    job_dir = Path(job_dir)
    for cand in (job_dir / "assets" / "voice_master.wav", job_dir / "voice_master.wav"):
        if cand.is_file():
            return cand
    return None


def probe_voice_duration(job_dir: Path, master_wav: str = "") -> float:
    """Re-probe the real narrated length. The voice track wins over any derived mix."""
    job_dir = Path(job_dir)
    duration = 0.0
    explicit = Path(master_wav) if master_wav else None
    if explicit is not None and explicit.is_file():
        duration = max(duration, float(probe(explicit).get("duration") or 0.0))
    found = voice_master_path(job_dir)
    if found is not None:
        duration = max(duration, float(probe(found).get("duration") or 0.0))
    if duration > 0.0:
        return duration
    mix = job_dir / "mix.wav"
    return float(probe(mix).get("duration") or 0.0) if mix.is_file() else 0.0


def reprobe_episode_audio(job_dir: Path, master_wav: str = "") -> dict[str, Any]:
    """Re-probe `voice_master.wav` and re-snap episode.json/remotion_props.json to it.

    Runs on every Layer-3 pass (fresh render, Draft->HD upgrade, restyle, AI edit) so a stale
    short `total_frames` baked into the props can never be re-applied to a full-length voiceover.

    Returns `{"voice_duration", "total_frames", "changed", "voice_wav"}`.
    """
    job_dir = Path(job_dir)
    info: dict[str, Any] = {"voice_duration": 0.0, "total_frames": 0, "changed": False, "voice_wav": ""}
    voice_wav = voice_master_path(job_dir)
    info["voice_wav"] = str(voice_wav or "")
    audio_dur = probe_voice_duration(job_dir, master_wav)
    if audio_dur <= 0.0:
        return info
    info["voice_duration"] = round(audio_dur, 3)

    props_file = job_dir / "remotion_props.json"
    ep_file = job_dir / "episode.json"
    props: dict[str, Any] = {}
    if props_file.is_file():
        try:
            loaded = json.loads(props_file.read_text(encoding="utf-8"))
            props = loaded if isinstance(loaded, dict) else {}
        except Exception:
            props = {}

    blueprint: dict[str, Any] | None = None
    if ep_file.is_file():
        try:
            loaded = json.loads(ep_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("shots"):
                blueprint = loaded
        except Exception:
            blueprint = None
    if blueprint is None and isinstance(props.get("blueprint"), dict) and props["blueprint"].get("shots"):
        blueprint = props["blueprint"]
    if not blueprint:
        return info

    words = [w for w in (props.get("words") or []) if isinstance(w, dict)]
    synced = sync_episode_to_voiceovers(blueprint, [], audio_dur, aligner="reprobe", words=words)
    info["total_frames"] = int(synced.get("total_frames") or 0)
    changed = (
        int(blueprint.get("total_frames") or 0) != info["total_frames"]
        or blueprint.get("shots") != synced.get("shots")
    )
    if not changed:
        return info

    ep_file.write_text(json.dumps(synced, indent=2, ensure_ascii=False), encoding="utf-8")
    if props:
        props["blueprint"] = synced
        if words:
            props["words"] = _sync_words_to_shots(
                synced, words, scene_texts=_script_scene_texts(job_dir)
            )
        props_file.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    info["changed"] = True
    print(
        f"[reprobe] re-synced episode to {audio_dur:.2f}s narration ({info['total_frames']} frames)",
        flush=True,
    )
    return info


def resolve_episode_duration(
    job_dir: Path,
    script: dict[str, Any],
    voiceovers: list[dict[str, Any]] | None = None,
    master_wav: str = "",
) -> float:
    """Probe the synthesized master WAV and sum voiceover clips so video never cuts off before the final word."""
    job_dir = Path(job_dir)
    # Take the longest real audio candidate (a stale shorter `mix.wav` must never win over the master).
    probed_audio_dur = probe_voice_duration(job_dir, master_wav)

    sum_voiceovers = sum(float(v.get("duration") or 0.0) for v in (voiceovers or []))
    if sum_voiceovers <= 0.0 and (job_dir / "assets").is_dir():
        scene_wavs = sorted((job_dir / "assets").glob("scene_*_norm.wav"))
        if not scene_wavs:
            scene_wavs = sorted(
                p for p in (job_dir / "assets").glob("line_*.wav")
                if "_raw" not in p.name and "_with_bgm" not in p.name
            )
        if scene_wavs:
            sum_voiceovers = sum(float(probe(p).get("duration") or 0.0) for p in scene_wavs)

    if probed_audio_dur > 0.0 or sum_voiceovers > 0.0:
        return round(max(probed_audio_dur, sum_voiceovers) + 0.6, 3)

    fallback = sum(float(s.get("duration") or 5.0) for s in (script.get("scenes") or [])) or 60.0
    return round(fallback + 0.6, 3)


def _voiceover_windows(voiceovers: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """(start_s, end_s) per voiceover, falling back to cumulative clip durations."""
    windows: list[tuple[float, float]] = []
    cursor = 0.0
    for vo in voiceovers or []:
        dur = float(vo.get("duration") or 0.0)
        start = vo.get("start_s")
        end = vo.get("end_s")
        s = float(start) if start is not None else cursor
        e = float(end) if end is not None else (s + (dur or 1.0))
        windows.append((max(0.0, s), max(s + 0.05, e)))
        cursor = windows[-1][1]
    return windows


def _word_belongs_to_shot(word: dict[str, Any], idx: int, shot: dict[str, Any], window: tuple[float, float]) -> bool:
    """Ownership of a word: shot_index > scene_index > falling inside the shot's current window."""
    shot_index = word.get("shot_index")
    if shot_index is not None:
        try:
            return int(shot_index) == idx
        except (TypeError, ValueError):
            return False
    word_scene = word.get("scene_index")
    shot_scene = shot.get("scene_index")
    if word_scene is not None and shot_scene is not None:
        try:
            return int(word_scene) == int(shot_scene)
        except (TypeError, ValueError):
            return False
    start, end = window
    return start - 0.05 <= _safe_float(word.get("s"), -1.0) < end


def _first_word_sec(words: list[dict[str, Any]], idx: int, shot: dict[str, Any], window: tuple[float, float]) -> float | None:
    """First aligned word timestamp for a shot, or None when the shot has no transcription."""
    starts = [
        _safe_float(w.get("s"), 0.0)
        for w in words
        if _word_belongs_to_shot(w, idx, shot, window)
    ]
    return min(starts) if starts else None


def _shot_index_at(sec: float, windows: list[tuple[float, float]]) -> int | None:
    """Index of the shot that owns `sec` on a contiguous timeline."""
    if not windows:
        return None
    for idx, (start, end) in enumerate(windows):
        if start <= sec < end:
            return idx
    return len(windows) - 1 if sec >= windows[-1][1] else 0


def sync_episode_to_voiceovers(
    blueprint: dict[str, Any],
    voiceovers: list[dict[str, Any]],
    audio_dur: float,
    aligner: str = "voiceovers",
    fps: int | None = None,
    words: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Re-snap every shot's [a, b] frames directly to the aligned narration timeline.

    The voiceover timeline is authoritative: a shorter/longer custom VO must shrink or grow
    `total_frames` and every shot's cut points instead of staying stuck on stale TTS timings.
    When `words` are supplied each shot starts ~0.12s before its first spoken word (clamped so the
    timeline stays ordered and contiguous), and the final shot absorbs the 0.35s episode tail.
    """
    fps = max(1, int(fps or blueprint.get("fps") or 30))
    audio_dur = max(0.0, float(audio_dur or 0.0))
    # ceil() so the last narrated word can never fall a fraction of a frame past the video.
    total_frames = max(fps, int(math.ceil((audio_dur + EPISODE_TAIL_SEC) * fps)))
    ep = dict(blueprint)
    shots = [dict(s) for s in (blueprint.get("shots") or [])]
    # Voiceover entries carry the Layer-01 line; keep it on the shot. Blueprints rebuilt from a
    # director payload hold no `dialogue`, and the caption track is only complete when the shot
    # knows the full Romanized line it speaks (Whisper drops phrases it fails to transcribe).
    for idx, shot in enumerate(shots):
        if _shot_expected_text(shot):
            continue
        if idx < len(voiceovers) and isinstance(voiceovers[idx], dict):
            text = str(voiceovers[idx].get("text") or "").strip()
            if text:
                shot["dialogue"] = text
    windows = _voiceover_windows(voiceovers)
    word_list = [w for w in (words or []) if isinstance(w, dict)]
    if shots and (windows or word_list):
        starts: list[float] = []
        cursor = 0.0
        for idx, shot in enumerate(shots):
            window = windows[idx] if idx < len(windows) else (cursor, cursor + 1.0)
            raw = _first_word_sec(word_list, idx, shot, window) if word_list else None
            if raw is None and idx < len(windows):
                raw = windows[idx][0]
            if idx == 0:
                start = 0.0
            elif raw is None:
                # No transcription for this shot: park it right after the previous cut.
                start = cursor + SHOT_LEAD_IN_SEC
            else:
                start = max(cursor + 0.05, raw - SHOT_LEAD_IN_SEC)
            start = max(0.0, min(start, max(cursor, audio_dur - 0.02)))
            starts.append(start)
            cursor = start
        ends = starts[1:] + [round(audio_dur + EPISODE_TAIL_SEC, 3)]
        prev_b = 0
        for idx, shot in enumerate(shots):
            a = max(0, min(total_frames - 1, int(round(starts[idx] * fps))))
            a = max(prev_b, a)
            b = max(a + 1, min(total_frames, int(round(ends[idx] * fps))))
            shot["a"] = a
            shot["b"] = b
            shot["start_sec"] = round(a / fps, 3)
            shot["end_sec"] = round(b / fps, 3)
            prev_b = b
        shots[0]["a"] = 0
        shots[0]["start_sec"] = 0.0
        shots[-1]["b"] = total_frames
        shots[-1]["end_sec"] = round(audio_dur + EPISODE_TAIL_SEC, 3)
    elif shots:
        # No aligned windows (older jobs): still keep every shot inside the real audio length.
        for shot in shots:
            shot["a"] = max(0, min(int(shot.get("a") or 0), total_frames - 1))
            shot["b"] = max(shot["a"] + 1, min(int(shot.get("b") or total_frames), total_frames))
        shots[-1]["b"] = total_frames
        shots[-1]["end_sec"] = round(audio_dur + EPISODE_TAIL_SEC, 3)
    ep["shots"] = shots
    ep["total_frames"] = total_frames
    print(f"[sync] aligned {len(shots)} shots to {float(audio_dur):.2f}s via {aligner}", flush=True)
    return ep


def save_episode_blueprint(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    master_wav: str = "",
    caption_config: dict[str, Any] | None = None,
    top_card_config: dict[str, Any] | None = None,
    aspect_ratio: str | None = None,
    visual_render_mode: str | None = None,
) -> Path:
    """Persist a re-synced blueprint to episode.json + remotion_props.json (keeps caption/FX styles)."""
    job_dir = Path(job_dir)
    blueprint = lint_and_repair_storyboard(blueprint)
    blueprint = normalize_blueprint_shot_text(blueprint)
    if aspect_ratio:
        blueprint = {**blueprint, "aspect": normalize_aspect_ratio(aspect_ratio or blueprint.get("aspect"))}
    (job_dir / "episode.json").write_text(
        json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return _write_props(
        blueprint, words, job_dir, master_wav=master_wav, reset_style=False,
        caption_config=caption_config, top_card_config=top_card_config, aspect_ratio=aspect_ratio, visual_render_mode=visual_render_mode,
    )


def render_blueprint(
    blueprint: dict[str, Any],
    words: list[dict[str, Any]],
    job_dir: Path,
    master_wav: str = "",
    render_mode: str = "auto",
    quality: str = "hd",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
    voiceovers: list[dict[str, Any]] | None = None,
    aligner: str = "custom-vo",
    caption_config: dict[str, Any] | None = None,
    top_card_config: dict[str, Any] | None = None,
    fx_config: dict[str, Any] | None = None,
    snap_to_beat: bool = False,
    add_sfx: bool = True,
    bgm_path: str = "",
    strict_gpu: bool | None = None,
    aspect_ratio: str | None = None,
    visual_render_mode: str | None = None,
) -> dict[str, Any]:
    """Render an already-directed (optionally hand-edited) episode.json without re-running the LLM."""
    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)
    audio_path = Path(master_wav) if master_wav else (job_dir / "assets" / "voice_master.wav")
    probed_dur = float(probe(audio_path).get("duration") or 0.0) if audio_path.is_file() else 0.0
    if probed_dur > 0.0:
        # Always re-snap an existing episode.json to the real voiceover length, never only grow it.
        blueprint = sync_episode_to_voiceovers(
            blueprint, list(voiceovers or []), probed_dur, aligner=aligner, words=words,
        )
    blueprint = _with_persisted_cast(blueprint)
    blueprint = lint_and_repair_storyboard(blueprint, visual_render_mode=visual_render_mode)
    blueprint = normalize_blueprint_shot_text(blueprint)
    if aspect_ratio:
        blueprint = {**blueprint, "aspect": normalize_aspect_ratio(aspect_ratio or blueprint.get("aspect"))}
    fps = max(1, int(blueprint.get("fps") or 30))
    dur_for_audio = max(probed_dur, float(blueprint.get("total_frames") or 900) / float(fps))
    bgm_wav = _ensure_bgm_wav(job_dir, dur_for_audio, bgm_path)
    if snap_to_beat and bgm_wav and bgm_wav.is_file():
        beats = detect_music_beats(bgm_wav)
        if beats:
            blueprint, snapped = snap_blueprint_to_beats(blueprint, beats, tolerance_s=0.35)
            if snapped:
                print(f"[beats] snapped {snapped} shot cuts to music beats", flush=True)
    (job_dir / "episode.json").write_text(
        json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_props(
        blueprint, words, job_dir, master_wav=master_wav, reset_style=False,
        caption_config=caption_config, top_card_config=top_card_config, fx_config=fx_config,
        add_sfx=add_sfx, bgm=True, bgm_wav=bgm_wav,
        aspect_ratio=aspect_ratio, visual_render_mode=visual_render_mode,
    )
    return render_from_props(
        job_dir=job_dir,
        quality=quality,
        render_mode=render_mode,
        on_progress=on_progress,
        on_stage=on_stage,
        strict_gpu=strict_gpu,
        visual_render_mode=visual_render_mode,
    )


def render_from_props(
    job_dir: Path,
    quality: str = "hd",
    render_mode: str = "auto",
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
    strict_gpu: bool | None = None,
    visual_render_mode: str | None = None,
) -> dict[str, Any]:
    """Render `remotion_props.json` + `mix.wav` in `job_dir`. Keeps Layer 1 script & Layer 2 voice."""
    job_dir = Path(job_dir).resolve()
    clips_dir = job_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    props_file = job_dir / "remotion_props.json"
    if not props_file.is_file():
        raise RuntimeError("remotion_props.json is missing for this job; run Layer 3 once first.")
    # Re-probe `voice_master.wav` BEFORE reading the props so a stale short total_frames (Draft->HD,
    # restyle, AI edit, farm) can never survive, then reload whatever the re-sync persisted.
    reprobe = reprobe_episode_audio(job_dir)
    props = json.loads(props_file.read_text(encoding="utf-8"))
    # `--scale` only changes the output pixel grid; Remotion still reports the composition size, so
    # the player needs the quality label in props to dial shadow-map cost down for draft renders.
    quality_tag = str(quality or "hd").lower()
    quality_changed = props.get("render_quality") != quality_tag
    props["render_quality"] = quality_tag
    blueprint = props.get("blueprint") or {}
    # Stamp aspectRatio before both local and GPU-worker renders so Remotion sizes the
    # composition from the job's chosen format (default 9:16 for legacy props files).
    resolved_aspect = normalize_aspect_ratio(
        props.get("aspectRatio") or blueprint.get("aspectRatio") or blueprint.get("aspect")
    )
    aspect_changed = props.get("aspectRatio") != resolved_aspect or blueprint.get("aspect") != resolved_aspect
    if aspect_changed:
        props["aspectRatio"] = resolved_aspect
        blueprint = {**blueprint, "aspect": resolved_aspect}
    resolved_vrm = normalize_visual_render_mode(
        visual_render_mode or props.get("visualRenderMode") or blueprint.get("visual_render_mode") or blueprint.get("visualRenderMode")
    )
    composition_id = composition_for_visual_mode(resolved_vrm)
    vrm_changed = props.get("visualRenderMode") != resolved_vrm or props.get("jobId") != job_dir.name
    if vrm_changed:
        props["visualRenderMode"] = resolved_vrm
        props["jobId"] = job_dir.name
    if resolved_vrm == "2d_frames":
        stamp_frame_sources(props, job_dir)
        blueprint = props.get("blueprint") or blueprint
    merged_blueprint = normalize_blueprint_shot_text(_with_persisted_cast(blueprint))
    kinetic_changed = merged_blueprint.get("shots") != blueprint.get("shots")
    if merged_blueprint is not blueprint or kinetic_changed or quality_changed or aspect_changed or vrm_changed or resolved_vrm == "2d_frames":
        blueprint = merged_blueprint
        if blueprint.get("aspect") != resolved_aspect:
            blueprint = {**blueprint, "aspect": resolved_aspect}
        props["blueprint"] = blueprint
        props_file.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    raw_mp4 = job_dir / "remotion_raw.mp4"
    final_mp4 = clips_dir / "final.mp4"
    mix_file = job_dir / "mix.wav"
    has_mix = mix_file.is_file()
    voice_wav = voice_master_path(job_dir)
    voice_dur = float(reprobe.get("voice_duration") or 0.0)
    mix_dur = float(probe(mix_file).get("duration") or 0.0) if has_mix else 0.0
    if voice_wav is not None and voice_dur > mix_dur + 0.05:
        # The saved mix was cut to a stale (shorter) timeline: rebuild it from the full narration so
        # the voice track is never shorter than `voice_master.wav`.
        mix_wav = _mix_audio(
            voice_wav,
            blueprint,
            mix_file,
            add_sfx=True,
            bgm=(job_dir / "bgm_track.wav").is_file(),
            bed_wav=detect_bed_audio(job_dir),
        )
    else:
        mix_wav = _mix_audio(
            mix_file,
            blueprint,
            job_dir / "mix_render.wav",
            add_sfx=not has_mix,
            bgm=not has_mix,
            bed_wav=None if has_mix else detect_bed_audio(job_dir),
        )
    scale = scale_for(quality)

    def _render_on_this_pc() -> dict[str, Any]:
        """Remotion on the local machine (ANGLE/CPU), then mux the saved mix.wav back on."""
        if on_progress:
            on_progress(0.10)
        _local_render(props_file, job_dir, raw_mp4, scale, composition_id=composition_id)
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
        # --- Post-render QA gate (3-part) ---
        if on_stage:
            on_stage("Running post-render QA...")
        voice_wav = voice_master_path(job_dir)
        qa_results = qa.run_full_qa(final_mp4, voice_wav)
        if not qa_results.get("ok"):
            failures = qa_results.get("hard_failures", [])
            error_msg = " | ".join(failures)
            raise RuntimeError(f"Post-render QA failed: {error_msg}")
        if on_stage:
            on_stage("QA passed")
        if on_progress:
            on_progress(1.0)
        return {
            "final_mp4": str(final_mp4),
            "engine": "remotion_3d",
            "render_mode": "local",
            "composition_id": composition_id,
            "visual_render_mode": resolved_vrm,
            "quality": quality,
            "scale": scale,
            "voice_duration": voice_dur,
            "blueprint": blueprint,
        }

    worker_url = worker_client.resolve()["url"]
    use_worker = (render_mode == "colab") or (render_mode == "kaggle") or (render_mode == "auto" and bool(worker_url))
    # A configured GPU worker means the user expects GPU-quality output. Fail fast with the exact
    # remote error by default instead of silently dropping to a slow local CPU render.
    fail_fast = bool(worker_url) if strict_gpu is None else bool(strict_gpu)
    # CPU-only remote workers (swangle) must connect and render without GPU availability
    # assertions, so never fail fast on them.
    if worker_client.worker_compute_mode() == "cpu":
        fail_fast = False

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
                composition_id=composition_id,
                frames=sorted_frame_files(job_dir) if resolved_vrm == "2d_frames" else None,
            )
            # --- Post-render QA gate (3-part) ---
            if on_stage:
                on_stage("Running post-render QA...")
            voice_wav = voice_master_path(job_dir)
            qa_results = qa.run_full_qa(final_mp4, voice_wav)
            if not qa_results.get("ok"):
                failures = qa_results.get("hard_failures", [])
                error_msg = " | ".join(failures)
                raise RuntimeError(f"Post-render QA failed: {error_msg}")
            if on_stage:
                on_stage("QA passed")
        except Exception as exc:
            # Explicit colab/kaggle always surfaces the remote error. `auto` may fall back to this
            # PC only when the caller opted out of strict GPU mode.
            final_mp4.unlink(missing_ok=True)
            (job_dir / "worker_fallback.log").write_text(
                f"{datetime.now().isoformat(timespec='seconds')} worker={worker_url}\n"
                f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}",
                encoding="utf-8",
            )
            if render_mode != "auto" or fail_fast:
                raise
            if on_stage:
                on_stage(f"GPU unreachable ({exc}) — falling back to this PC")
            return _render_on_this_pc()
        if on_progress:
            on_progress(1.0)
        return {
            "final_mp4": str(final_mp4),
            "engine": "remotion_3d",
            "render_mode": f"gpu_{worker_client.resolve()['kind'] or 'worker'}",
            "composition_id": composition_id,
            "visual_render_mode": resolved_vrm,
            "quality": quality,
            "scale": scale,
            "voice_duration": voice_dur,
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
    aligner: str = "custom-vo",
    caption_config: dict[str, Any] | None = None,
    top_card_config: dict[str, Any] | None = None,
    fx_config: dict[str, Any] | None = None,
    snap_to_beat: bool = False,
    add_sfx: bool = True,
    bgm_path: str = "",
    strict_gpu: bool | None = None,
    aspect_ratio: str | None = None,
    visual_render_mode: str | None = None,
) -> dict[str, Any]:
    job_dir = Path(job_dir).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)
    # aspect_ratio (new) wins over legacy aspect; both default to 9:16 Shorts.
    aspect = normalize_episode_aspect_ratio(aspect_ratio or aspect)

    total_dur = resolve_episode_duration(job_dir, script, voiceovers=voiceovers, master_wav=master_wav)

    if on_progress:
        on_progress(0.10)

    # Reuse an existing (possibly hand-edited) episode.json so a re-render keeps its edits, but never
    # its stale timings. Read it before the director runs, because direct_episode overwrites it.
    ep_file = job_dir / "episode.json"
    existing: dict[str, Any] | None = None
    if ep_file.is_file():
        try:
            candidate = json.loads(ep_file.read_text(encoding="utf-8"))
            if isinstance(candidate, dict) and candidate.get("shots"):
                existing = candidate
        except Exception:
            existing = None

    if existing is not None:
        blueprint = {**existing, "aspect": aspect}
    else:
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
    # ALWAYS re-snap shot frames + total_frames to the actual voiceover duration (never the padded
    # director budget, so total_frames == ceil((real_vo + 0.35) * fps)).
    audio_dur = probe_voice_duration(job_dir, master_wav)
    if audio_dur <= 0.0:
        audio_dur = max(1.0, total_dur - 0.6)
    blueprint = sync_episode_to_voiceovers(
        blueprint, list(voiceovers or []), audio_dur, aligner=aligner, words=words,
    )
    blueprint = lint_and_repair_storyboard(blueprint, visual_render_mode=visual_render_mode)
    blueprint = _with_persisted_cast(blueprint)
    bgm_wav = _ensure_bgm_wav(job_dir, total_dur, bgm_path)
    if snap_to_beat and bgm_wav and bgm_wav.is_file():
        beats = detect_music_beats(bgm_wav)
        if beats:
            blueprint, snapped = snap_blueprint_to_beats(blueprint, beats, tolerance_s=0.35)
            if snapped:
                print(f"[beats] snapped {snapped} shot cuts to music beats", flush=True)
    ep_file.write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
    if on_progress:
        on_progress(0.28)

    _write_props(
        blueprint,
        words,
        job_dir,
        master_wav=master_wav,
        reset_style=True,
        caption_config=caption_config,
        top_card_config=top_card_config,
        fx_config=fx_config,
        add_sfx=add_sfx,
        bgm=True,
        bgm_wav=bgm_wav,
        aspect_ratio=aspect,
        visual_render_mode=visual_render_mode,
    )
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
        strict_gpu=strict_gpu,
        visual_render_mode=visual_render_mode,
    )


def render_still_frame(
    blueprint: dict[str, Any],
    frame_index: int,
    output_path: Path,
    words: list[dict[str, Any]] | None = None,
    caption_config: dict[str, Any] | None = None,
    fx_config: dict[str, Any] | None = None,
    scale: float = 0.6,
    concurrency: int = 1,
) -> Path:
    """Render a single frame PNG of any episode/shot blueprint via `npx remotion still`."""
    blueprint = normalize_blueprint_shot_text(_with_persisted_cast(blueprint))
    proj_dir = settings.remotion_dir.resolve()
    if not (proj_dir / "node_modules").is_dir():
        raise RuntimeError(
            f"Remotion dependencies missing in {proj_dir}. Run `npm install` there first."
        )

    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    remotion_tmp = Path(tempfile.mkdtemp(prefix="leviathon_still_"))
    props_file = remotion_tmp / f"{output_path.stem}.props.json"

    cap = {**DEFAULT_CAPTION_CONFIG, **(caption_config or {})}
    fx = {**DEFAULT_FX_CONFIG, **(fx_config or {})}
    props_file.write_text(
        json.dumps(
            {
                "blueprint": blueprint,
                "aspectRatio": normalize_aspect_ratio(blueprint.get("aspectRatio") or blueprint.get("aspect")),
                "words": words or [],
                "captionConfig": cap,
                "fxConfig": fx,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    total_frames = max(1, int(blueprint.get("total_frames") or 90))
    clamped_frame = max(0, min(total_frames - 1, int(frame_index)))
    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")
    env = {**os.environ, "TEMP": str(remotion_tmp), "TMP": str(remotion_tmp), "TMPDIR": str(remotion_tmp)}
    cmd = [
        npx_bin,
        "remotion",
        "still",
        "src/index.ts",
        "Cartoon3DShort",
        str(output_path),
        "--frame",
        str(clamped_frame),
        "--props",
        str(props_file),
        "--scale",
        str(max(0.25, min(1.0, float(scale or 0.6)))),
        "--concurrency",
        str(max(1, int(concurrency))),
        "--gl",
        "angle",
    ]
    try:
        r = subprocess.run(cmd, cwd=str(proj_dir), env=env, capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not output_path.is_file():
            raise RuntimeError(f"Remotion still failed: {(r.stderr or r.stdout)[:350]}")
        return output_path
    finally:
        props_file.unlink(missing_ok=True)
        shutil.rmtree(remotion_tmp, ignore_errors=True)


# --- Built-in procedural prop previews ------------------------------------------------
# Procedural props have no uploaded file to thumbnail, so the library renders one cheap
# still per key into public/props/previews/. 1280x800 at --scale 0.25 is exactly 320x200.
PROP_PREVIEW_SCALE = 0.25
PROP_PREVIEW_FRAME = 45
PROP_PREVIEW_ASPECT = "16:10"
PROP_PREVIEW_STREET_KEYS = frozenset({"road", "car", "scooter", "auto_rickshaw"})
PROP_PREVIEW_FX = {
    "vignette": False,
    "filmGrain": False,
    "zoomPunch": False,
    "flashOnCuts": False,
    "impactShake": False,
}


def prop_previews_dir() -> Path:
    return settings.remotion_dir / "public" / "props" / "previews"


def prop_preview_blueprint(key: str) -> dict[str, Any]:
    """Minimal one-prop scene used only for library thumbnails."""
    prop_key = str(key or "").strip().lower()
    street = prop_key in PROP_PREVIEW_STREET_KEYS
    set_id = "indian_street_view" if street else "office_interior"
    anchor = "crosswalk_center" if street else "conference_table"
    shot = {
        "id": "prop_preview",
        "a": 0,
        "b": 90,
        "set_id": set_id,
        "visual_style": "roundfolk_3d",
        "light": "day",
        "camera_preset": "medium_two_shot",
        "camera_roll_deg": 0.0,
        "dof_blur_px": 0.0,
        "xfade": False,
        "flash_at_start": False,
        "impact_kick": False,
        "foreground_prop": "",
        "props": [prop_key],
        "crowd_mode": "none",
        "actors": [
            {
                "cast_id": "bunty",
                "anchor": anchor,
                "expression": "neutral",
                "action": "idle",
                "facing": "camera",
            }
        ],
        "sfx": [],
        "beat_note": f"prop preview: {prop_key}",
        "hud_badge": None,
        **normalize_shot_text_fields(),
    }
    return {
        "title": f"Prop: {prop_key}",
        "set_id": set_id,
        "style": "roundfolk_3d",
        "visual_style": "roundfolk_3d",
        "fps": 30,
        "total_frames": 90,
        "aspect": PROP_PREVIEW_ASPECT,
        "show_character_labels": False,
        "cast": [{"id": "bunty", "role": "protagonist"}],
        "shots": [shot],
    }


def render_prop_previews(
    keys: list[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Render 320x200 thumbnails for built-in procedural props (skips existing files)."""
    from .schema import BUILTIN_PROPS

    targets = [str(k).strip().lower() for k in (keys or BUILTIN_PROPS) if str(k).strip()]
    out_dir = prop_previews_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered: list[str] = []
    skipped: list[str] = []
    failed: dict[str, str] = {}
    for key in targets:
        target = out_dir / f"{key}.png"
        if target.is_file() and not force:
            skipped.append(key)
            continue
        try:
            render_still_frame(
                blueprint=prop_preview_blueprint(key),
                frame_index=PROP_PREVIEW_FRAME,
                output_path=target,
                caption_config={"enabled": False},
                fx_config=PROP_PREVIEW_FX,
                scale=PROP_PREVIEW_SCALE,
                concurrency=1,
            )
            rendered.append(key)
        except Exception as exc:  # keep going: one bad key must not block the rest
            failed[key] = str(exc)[:300]
    return {
        "ok": not failed,
        "rendered": rendered,
        "skipped": skipped,
        "failed": failed,
        "previews": [f"/api/assets/props/preview/{k}" for k in (*rendered, *skipped)],
    }
