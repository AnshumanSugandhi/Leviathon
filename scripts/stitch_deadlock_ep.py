#!/usr/bin/env python3
"""Stitch pre-normalized clips + a 60s+ voiceover into a final vertical Short (1080x1920).

Usage:
    python scripts/stitch_deadlock_ep.py [--input-dir DIR] [--voice WAV] [--bgm FILE]
                                         [--srt FILE] [--output MP4]
                                         [--clip-vol 0.15] [--vo-vol 1.0] [--bgm-vol 0.12]
                                         [--dry-run]

What it does:
  1. Normalizes each `norm_*.mp4` clip to 1080x1920, 30 fps, yuv420p, 48000 Hz stereo
     (a silent track is added when a clip has no audio), then concatenates them in order.
  2. Probes the exact `voice.wav` duration with ffprobe and loops the concatenated
     sequence (`-stream_loop -1`) trimmed to that duration — there is intentionally
     NO `-shortest`, so the voiceover is never cut off when it outlives the clips.
  3. Mixes ducked clip/SFX audio + full-clarity voice (+ optional BGM) with
     `amix=duration=first:normalize=0`, burns in an `.srt` when present, and encodes
     a browser/upload-ready MP4 (libx264, CRF 20, preset fast, AAC 192k, +faststart).

Paths with spaces are safe throughout: everything goes through list-form subprocess
calls plus ffmpeg-specific quoting for the concat list and the subtitles filter.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

TARGET_W, TARGET_H, TARGET_FPS, TARGET_SR = 1080, 1920, 30, 48000
DEFAULT_SUB_STYLE = (
    "FontName=Arial,Bold=-1,FontSize=18,PrimaryColour=&HFFFFFF,"
    "OutlineColour=&H000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=48"
)


class StitchError(Exception):
    """User-facing stitching failure (missing tools/files, ffmpeg errors)."""


def log(message: str) -> None:
    print(f"[stitch] {message}", flush=True)


def require_tools() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    missing = [name for name, found in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)) if not found]
    if missing:
        raise StitchError(
            f"missing required tool(s) on PATH: {', '.join(missing)} — install FFmpeg and retry"
        )
    return ffmpeg, ffprobe


def probe_media(ffprobe: str, path: Path) -> dict:
    """Return duration/has_audio/width/height for a media file via ffprobe JSON."""
    r = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW,
    )
    if r.returncode != 0:
        raise StitchError(f"ffprobe failed for {path}: {(r.stderr or '').strip()[-300:]}")
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        raise StitchError(f"could not parse ffprobe output for {path}: {exc}") from exc
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    return {
        "duration": float(fmt.get("duration") or 0.0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "path": path,
    }


def run_command(cmd: list[str], label: str, *, dry_run: bool, timeout: int = 900) -> None:
    """Run one ffmpeg step (or just print it during --dry-run)."""
    if dry_run:
        display = subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)
        log(f"DRY-RUN {label}:\n  {display}")
        return
    log(label)
    r = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW
    )
    if r.returncode != 0:
        tail = "\n".join((r.stderr or "").strip().splitlines()[-15:])
        raise StitchError(f"{label} failed (exit {r.returncode}):\n{tail}")


def _natural_key(path: Path) -> list[tuple[int, int | str]]:
    """Sort key so norm_shot2 sorts before norm_shot10 (numeric-aware, type-safe)."""
    return [
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in re.split(r"(\d+)", path.name)
        if part
    ]


def _first_existing(*paths: Path) -> Path | None:
    for candidate in paths:
        if candidate.is_file():
            return candidate
    return None


def _concat_entry(path: Path) -> str:
    """One concat-demuxer list line; single-quote escaped so spaces/quotes survive."""
    escaped = str(path.resolve()).replace("\\", "/").replace("'", "'\\''")
    return f"file '{escaped}'"


def _subtitle_path(path: Path) -> str:
    """Escape a path for ffmpeg's subtitles filter (Windows drive colons, spaces, quotes)."""
    text = str(path.resolve()).replace("\\", "/")
    return text.replace("'", "\\'").replace(":", "\\:")


def default_input_dir() -> Path:
    repo_root = Path(__file__).resolve().parent.parent
    for name in ("deadlock_ep", "deadlock_ ep"):
        candidate = repo_root / name
        if candidate.is_dir():
            return candidate
    return repo_root / "deadlock_ep"


def resolve_inputs(args: argparse.Namespace) -> dict:
    """Resolve CLI args + on-disk defaults into concrete clip/voice/bgm/srt/output paths."""
    if args.input_dir:
        input_dir = Path(args.input_dir).expanduser().resolve()
    else:
        input_dir = default_input_dir()
    if not input_dir.is_dir():
        raise StitchError(f"input directory not found: {input_dir} (pass --input-dir)")

    clips = sorted(input_dir.glob("norm_*.mp4"), key=_natural_key)
    if not clips:
        raise StitchError(f"no norm_*.mp4 clips found in {input_dir}")

    if args.voice:
        voice = Path(args.voice).expanduser().resolve()
        if not voice.is_file():
            raise StitchError(f"--voice file not found: {voice}")
    else:
        voice = _first_existing(input_dir / "voice.wav", input_dir / "vo.wav")
        if voice is None:
            raise StitchError(f"no voice.wav or vo.wav in {input_dir}; pass --voice PATH")

    if args.bgm:
        bgm: Path | None = Path(args.bgm).expanduser().resolve()
        if not bgm.is_file():
            raise StitchError(f"--bgm file not found: {bgm}")
    else:
        bgm = _first_existing(input_dir / "bgm.wav", input_dir / "bgm.mp3")

    if args.srt:
        srt: Path | None = Path(args.srt).expanduser().resolve()
        if not srt.is_file():
            raise StitchError(f"--srt file not found: {srt}")
    else:
        srt = _first_existing(input_dir / "captions.srt", input_dir / "subtitles.srt")

    output = (
        Path(args.output).expanduser().resolve()
        if args.output
        else input_dir / "final_short.mp4"
    )
    return {"input_dir": input_dir, "clips": clips, "voice": voice, "bgm": bgm, "srt": srt, "output": output}


def normalize_clip(ffmpeg: str, clip: Path, info: dict, out_path: Path, *, dry_run: bool) -> None:
    """Normalize one clip to 1080x1920/30fps/yuv420p + 48kHz stereo PCM (silence if no audio)."""
    vf = (
        f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H},fps={TARGET_FPS},setsar=1,format=yuv420p"
    )
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(clip)]
    if info["has_audio"]:
        cmd += ["-map", "0:v:0", "-map", "0:a:0"]
    else:
        cmd += [
            "-f", "lavfi",
            "-i", f"anullsrc=channel_layout=stereo:sample_rate={TARGET_SR}",
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{info['duration']:.3f}",
        ]
    cmd += [
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
        "-c:a", "pcm_s16le", "-ar", str(TARGET_SR), "-ac", "2",
        str(out_path),
    ]
    run_command(cmd, f"normalize {clip.name}", dry_run=dry_run, timeout=600)


def concat_sequence(ffmpeg: str, parts: list[Path], work_dir: Path, out_path: Path, *, dry_run: bool) -> None:
    """Concatenate normalized parts (identical codecs/params) via the concat demuxer."""
    list_path = work_dir / "concat_list.txt"
    list_path.write_text("\n".join(_concat_entry(p) for p in parts) + "\n", encoding="utf-8")
    run_command(
        [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(list_path),
         "-c", "copy", str(out_path)],
        "concatenate normalized clips",
        dry_run=dry_run, timeout=600,
    )


def build_final_command(
    ffmpeg: str,
    sequence: Path,
    voice: Path,
    bgm: Path | None,
    srt: Path | None,
    voice_dur: float,
    args: argparse.Namespace,
    output: Path,
) -> list[str]:
    """Final assembly: looped sequence trimmed to voice duration + VO/clip/BGM mix + subs."""
    vd = f"{voice_dur:.3f}"
    sub_filter = ""
    if srt is not None:
        sub_filter = f",subtitles='{_subtitle_path(srt)}':force_style='{args.sub_style}'"
    audio_fmt = f"aresample={TARGET_SR},aformat=sample_fmts=s16:channel_layouts=stereo"
    graph = [
        f"[0:v]trim=end={vd},setpts=PTS-STARTPTS,fps={TARGET_FPS},format=yuv420p{sub_filter}[vout]",
        f"[0:a]{audio_fmt},asetpts=PTS-STARTPTS,atrim=end={vd},asetpts=PTS-STARTPTS,"
        f"volume={args.clip_vol:g}[clip]",
        f"[1:a]{audio_fmt},asetpts=PTS-STARTPTS,volume={args.vo_vol:g}[vov]",
    ]
    mix_inputs = ["[vov]", "[clip]"]
    if bgm is not None:
        graph.append(
            f"[2:a]{audio_fmt},asetpts=PTS-STARTPTS,atrim=end={vd},asetpts=PTS-STARTPTS,"
            f"volume={args.bgm_vol:g}[bgm]"
        )
        mix_inputs.append("[bgm]")
    graph.append(
        "".join(mix_inputs)
        + f"amix=inputs={len(mix_inputs)}:duration=first:normalize=0:dropout_transition=0[aout]"
    )

    cmd = [
        ffmpeg, "-y", "-v", "error",
        "-stream_loop", "-1", "-i", str(sequence),
        "-i", str(voice),
    ]
    if bgm is not None:
        cmd += ["-stream_loop", "-1", "-i", str(bgm)]
    cmd += [
        "-filter_complex", ";".join(graph),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(TARGET_SR), "-ac", "2",
        "-movflags", "+faststart",
        "-t", vd,
        str(output),
    ]
    return cmd


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="stitch_deadlock_ep.py",
        description="Stitch norm_*.mp4 clips under a 60s+ voiceover into a vertical Short.",
    )
    parser.add_argument("--input-dir", help="dir with norm_*.mp4 clips (default: <repo>/deadlock_ep)")
    parser.add_argument("--voice", help="voiceover audio (default: <input-dir>/voice.wav, else vo.wav)")
    parser.add_argument("--bgm", help="optional BGM (default: <input-dir>/bgm.wav or bgm.mp3 if present)")
    parser.add_argument("--srt", help="optional subtitles (default: <input-dir>/captions.srt or subtitles.srt)")
    parser.add_argument("--output", help="output MP4 (default: <input-dir>/final_short.mp4)")
    parser.add_argument("--clip-vol", type=float, default=0.15, help="clip/SFX audio volume (default: 0.15)")
    parser.add_argument("--vo-vol", type=float, default=1.0, help="voiceover volume (default: 1.0)")
    parser.add_argument("--bgm-vol", type=float, default=0.12, help="BGM volume (default: 0.12)")
    parser.add_argument("--crf", type=int, default=20, help="x264 CRF for final encode (default: 20)")
    parser.add_argument("--preset", default="fast", help="x264 preset for final encode (default: fast)")
    parser.add_argument("--sub-style", default=DEFAULT_SUB_STYLE, help="libass force_style for burned subtitles")
    parser.add_argument("--dry-run", action="store_true", help="print ffmpeg commands without running them")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        ffmpeg, ffprobe = require_tools()
        resolved = resolve_inputs(args)
        input_dir: Path = resolved["input_dir"]
        clips: list[Path] = resolved["clips"]
        voice: Path = resolved["voice"]
        bgm: Path | None = resolved["bgm"]
        srt: Path | None = resolved["srt"]
        output: Path = resolved["output"]

        clip_infos = [probe_media(ffprobe, clip) for clip in clips]
        for clip, info in zip(clips, clip_infos):
            if info["width"] <= 0:
                raise StitchError(f"clip has no video stream: {clip}")
        clips_total = sum(info["duration"] for info in clip_infos)
        voice_dur = probe_media(ffprobe, voice)["duration"]
        if voice_dur <= 0:
            raise StitchError(f"could not probe a positive duration for voice file: {voice}")

        log(f"input dir : {input_dir}")
        log(f"clips     : {len(clips)} file(s), total {clips_total:.2f}s")
        log(f"voice     : {voice.name} ({voice_dur:.2f}s)")
        if clips_total < voice_dur:
            log(f"clips ({clips_total:.2f}s) are shorter than voice ({voice_dur:.2f}s); "
                "looping the sequence to cover the full voiceover (no -shortest)")
        else:
            log(f"clips ({clips_total:.2f}s) cover the voice ({voice_dur:.2f}s); "
                "video will be trimmed to the voice duration")
        log(f"bgm       : {bgm if bgm is not None else '(none)'}")
        log(f"subtitles : {srt if srt is not None else '(none)'}")
        log(f"output    : {output}")

        with tempfile.TemporaryDirectory(prefix="stitch_deadlock_") as tmp:
            work_dir = Path(tmp)
            parts: list[Path] = []
            for index, (clip, info) in enumerate(zip(clips, clip_infos), start=1):
                part = work_dir / f"part_{index:03d}.mov"
                normalize_clip(ffmpeg, clip, info, part, dry_run=args.dry_run)
                parts.append(part)

            sequence = work_dir / "sequence.mov"
            concat_sequence(ffmpeg, parts, work_dir, sequence, dry_run=args.dry_run)

            final_cmd = build_final_command(ffmpeg, sequence, voice, bgm, srt, voice_dur, args, output)
            if not args.dry_run:
                output.parent.mkdir(parents=True, exist_ok=True)
            run_command(final_cmd, "final assembly (loop + trim to voice, mix audio, encode)",
                        dry_run=args.dry_run, timeout=1800)

        if args.dry_run:
            log("dry-run complete; no files were rendered")
            return 0

        final_info = probe_media(ffprobe, output)
        log(f"done: {output} ({final_info['duration']:.2f}s, "
            f"{final_info['width']}x{final_info['height']})")
        return 0
    except StitchError as exc:
        print(f"[stitch] error: {exc}", file=sys.stderr, flush=True)
        return 2
    except subprocess.TimeoutExpired as exc:
        print(f"[stitch] error: command timed out: {exc.cmd}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
