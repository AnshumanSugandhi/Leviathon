"""Groq Whisper transcription (with >24MB chunking) and Stream Clips AI viral moment ranking."""
from __future__ import annotations

import math
import re
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any, Callable

import httpx
import numpy as np

from ...core.config import get_channel_api_key
from ...core.llm import call_json_llm
from ...core.media import run_ffmpeg
from ...layers.story import strip_ai_slop

GROQ_CHUNK_SEC = 600.0  # 10 min @ 32kbps MP3 ~= 2.4 MB (safely < 24 MB limit)
GROQ_MAX_BYTES = 23 * 1024 * 1024
WINDOW_SEC = 900.0
OVERLAP_SEC = 60.0

ALLOWED_LAYOUTS = ("facecam_top", "podcast_split", "blur", "crop", "stack_split")

_STOP_WORDS = {
    "about", "after", "again", "all", "also", "and", "are", "because", "been", "being", "but", "came",
    "can", "could", "did", "does", "doing", "done", "dont", "down", "even", "ever", "for", "from", "gave",
    "get", "gets", "getting", "give", "going", "gonna", "got", "great", "guys", "had", "has", "have",
    "here", "him", "his", "how", "into", "its", "just", "keep", "know", "last", "let", "like", "little",
    "look", "made", "make", "many", "may", "maybe", "mean", "more", "most", "much", "must", "need", "never",
    "not", "nothing", "now", "off", "okay", "once", "one", "only", "our", "out", "over", "people", "really",
    "right", "said", "same", "say", "says", "see", "she", "should", "since", "some", "someone", "something",
    "still", "such", "sure", "take", "than", "that", "the", "their", "them", "then", "there", "these", "they",
    "thing", "things", "think", "this", "those", "though", "time", "too", "took", "under", "until", "very",
    "want", "wanna", "was", "way", "well", "went", "were", "what", "when", "where", "which", "while", "who",
    "why", "will", "with", "would", "yeah", "yes", "you", "your", "bhai", "yaar", "kya", "nahi", "mein",
    "hai", "tha", "karo", "toh", "aur", "hum", "tum", "aap", "kuch", "bahut", "matlab", "accha", "theek",
    "lekin", "kaise", "kyun", "bro", "dude", "chat", "stream", "video",
}


def _wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        return float(n) / float(sr) if sr > 0 else 0.0


def _transcribe_chunk_groq(mp3_path: Path, groq_key: str) -> tuple[list[dict[str, Any]], str]:
    with mp3_path.open("rb") as f:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {groq_key}"},
            data={
                "model": "whisper-large-v3-turbo",
                "response_format": "verbose_json",
                "timestamp_granularities[]": "word",
            },
            files={"file": (mp3_path.name, f, "audio/mpeg")},
            timeout=180,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Groq Whisper HTTP {resp.status_code}: {resp.text[:250]}")
    payload = resp.json()
    lang = str(payload.get("language") or "en")
    words_out: list[dict[str, Any]] = []
    for item in payload.get("words") or []:
        tok = str(item.get("word") or "").strip()
        if not tok:
            continue
        s = float(item.get("start") or 0.0)
        e = max(s + 0.05, float(item.get("end") or (s + 0.2)))
        words_out.append({"w": tok, "s": s, "e": e})
    if not words_out:
        # Fallback to segment-level interpolation if word array is absent on silent/music segments.
        for seg in payload.get("segments") or []:
            text = str(seg.get("text") or "").strip()
            toks = text.split()
            if not toks:
                continue
            sa = float(seg.get("start") or 0.0)
            sb = max(sa + 0.1 * len(toks), float(seg.get("end") or sa + 0.2 * len(toks)))
            step = (sb - sa) / len(toks)
            for idx, tok in enumerate(toks):
                words_out.append({"w": tok, "s": sa + idx * step, "e": sa + (idx + 1) * step})
    return words_out, lang


def transcribe_audio_groq(
    wav_path: Path,
    channel_id: str | None = None,
    on_progress: Callable[[float, str], None] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Transcribe long audio via Groq `whisper-large-v3-turbo` in <=10m / <24MB MP3 chunks."""
    total_dur = _wav_duration(wav_path)
    if total_dur <= 0.1:
        return [], "en"

    groq_key = get_channel_api_key(channel_id, "groq") or get_channel_api_key(None, "groq")
    if not groq_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Add it in Settings to transcribe videos.")

    chunk_count = max(1, int(math.ceil(total_dur / GROQ_CHUNK_SEC)))
    all_words: list[dict[str, Any]] = []
    detected_lang = "en"

    work_dir = Path(tempfile.mkdtemp(prefix="gwhisp_"))
    try:
        for i in range(chunk_count):
            start_s = i * GROQ_CHUNK_SEC
            dur_s = min(GROQ_CHUNK_SEC, total_dur - start_s)
            if dur_s <= 0.1:
                continue
            chunk_mp3 = work_dir / f"chunk_{i:03d}.mp3"
            enc = run_ffmpeg(
                [
                    "-ss",
                    f"{start_s:.3f}",
                    "-t",
                    f"{dur_s:.3f}",
                    "-i",
                    str(wav_path),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-b:a",
                    "32k",
                    str(chunk_mp3),
                ],
                timeout=300,
            )
            if enc.returncode != 0 or not chunk_mp3.is_file():
                raise RuntimeError(f"Failed encoding audio chunk {i + 1}: {(enc.stderr or '')[:200]}")

            if chunk_mp3.stat().st_size > GROQ_MAX_BYTES:
                # Re-encode tighter bitrate if unexpectedly dense.
                tight = work_dir / f"chunk_{i:03d}_24k.mp3"
                run_ffmpeg(["-i", str(chunk_mp3), "-ac", "1", "-ar", "16000", "-b:a", "24k", str(tight)], timeout=240)
                if tight.is_file():
                    chunk_mp3 = tight

            chunk_words, lang = _transcribe_chunk_groq(chunk_mp3, groq_key)
            if i == 0 and lang:
                detected_lang = lang
            for w in chunk_words:
                s = round(start_s + w["s"], 2)
                e = round(max(s + 0.05, start_s + w["e"]), 2)
                if all_words and all_words[-1]["w"] == w["w"] and abs(all_words[-1]["s"] - s) < 0.05:
                    continue
                all_words.append({"w": w["w"], "s": s, "e": e})

            if on_progress:
                frac = (i + 1) / chunk_count
                on_progress(frac, f"Groq Whisper transcribed chunk {i + 1}/{chunk_count}")
    finally:
        for p in work_dir.glob("*"):
            p.unlink(missing_ok=True)
        work_dir.rmdir()

    return all_words, detected_lang


def _build_transcript_lines(words: list[dict[str, Any]], loudness: np.ndarray | None = None) -> list[tuple[float, float, str]]:
    """Group words into sentence-like lines tagged with (LOUD) on energy peaks (from PeakCut brain.py)."""
    if not words:
        return []
    loud_threshold = -15.0
    if loudness is not None and len(loudness) >= 5:
        loud_threshold = float(np.median(loudness)) + 6.0

    lines: list[tuple[float, float, str]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        gap = (w["s"] - cur[-1]["e"]) if cur else 0.0
        ends_sent = bool(cur and cur[-1]["w"][-1:] in ".?!")
        if cur and (gap > 0.9 or ends_sent or len(cur) >= 18):
            sa, sb = cur[0]["s"], cur[-1]["e"]
            txt = " ".join(x["w"] for x in cur)
            tag = ""
            if loudness is not None and len(loudness) > 0:
                ia = max(0, min(len(loudness) - 1, int(sa)))
                ib = max(ia + 1, min(len(loudness), int(math.ceil(sb))))
                if float(np.max(loudness[ia:ib])) >= loud_threshold:
                    tag = " (LOUD)"
            lines.append((sa, sb, f"[{int(round(sa))}s]{tag} {txt}"))
            cur = []
        cur.append(w)
    if cur:
        sa, sb = cur[0]["s"], cur[-1]["e"]
        txt = " ".join(x["w"] for x in cur)
        lines.append((sa, sb, f"[{int(round(sa))}s] {txt}"))
    return lines


def _clean_tag(raw: str) -> str:
    t = re.sub(r"[^A-Za-z0-9]", "", str(raw or "")).lower()[:28]
    return "" if len(t) < 3 or t.isdigit() or t in _STOP_WORDS else t


def _curate_hashtags(text: str, title: str, ai_tags: list[str], limit: int = 5) -> list[str]:
    out: list[str] = []

    def add(tag: str) -> None:
        c = _clean_tag(tag)
        if c and c not in out and len(out) < limit:
            out.append(c)

    for t in ai_tags or []:
        add(t)
    freq: dict[str, int] = {}
    in_title = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", title or "")}
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9]{3,18}", text or ""):
        low = tok.lower()
        if low in _STOP_WORDS:
            continue
        freq[low] = freq.get(low, 0) + 1 + (2 if low in in_title else 0)
    for w, _score in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0])):
        if len(out) >= limit:
            break
        add(w)
    for fallback in ("shorts", "clips", "viral"):
        if len(out) < 3:
            add(fallback)
    return out


def _snap_to_words(start_s: float, end_s: float, words: list[dict[str, Any]], total_dur: float, min_sec: float, max_sec: float) -> tuple[float, float]:
    s = max(0.0, float(start_s))
    e = min(total_dur, float(end_s))
    if e - s < min_sec:
        e = min(total_dur, s + min_sec)
    if e - s > max_sec:
        e = s + max_sec
    if words:
        first = min(words, key=lambda w: abs(w["s"] - s))
        if abs(first["s"] - s) <= 2.5:
            s = max(0.0, first["s"] - 0.15)
        after = [w for w in words if s <= w["s"] <= e + 2.0]
        if after:
            e = min(total_dur, max(s + min_sec, after[-1]["e"] + 0.2))
            if e - s > max_sec:
                e = min(total_dur, s + max_sec)
    return round(s, 2), round(max(s + 3.0, e), 2)


def _overlap_ratio(a0: float, b0: float, a1: float, b1: float) -> float:
    inter = max(0.0, min(b0, b1) - max(a0, a1))
    union = max(0.1, min(b0 - a0, b1 - a1))
    return inter / union


def rank_viral_moments(
    words: list[dict[str, Any]],
    source_meta: dict[str, Any],
    loudness: np.ndarray | None = None,
    max_clips: int = 5,
    min_sec: int = 18,
    max_sec: int = 58,
    channel_id: str = "clipper",
) -> list[dict[str, Any]]:
    """Analyze transcript + loudness marks and return top ranked 15–60s viral moments."""
    total_dur = float(source_meta.get("duration") or (words[-1]["e"] if words else 60.0))
    width = int(source_meta.get("width") or 1920)
    height = int(source_meta.get("height") or 1080)
    default_layout = "crop" if height >= width else "facecam_top"

    lines = _build_transcript_lines(words, loudness)
    if not lines:
        # Fallback: single center highlight window if silent/music source.
        end_t = min(total_dur, float(max_sec))
        return [
            {
                "id": f"clip_{uuid.uuid4().hex[:6]}",
                "title": str(source_meta.get("title") or "Viral Highlight")[:70],
                "hook_banner": "Wait till the end!",
                "start_sec": 0.0,
                "end_sec": round(max(5.0, end_t), 2),
                "virality_score": 78,
                "reason": "Opening segment highlight.",
                "suggested_layout": default_layout,
                "highlight_words": [],
                "hashtags": ["shorts", "viral", "clips"],
                "youtube_caption": str(source_meta.get("title") or "Viral Highlight #shorts"),
                "instagram_caption": "Wait till the end! #reels #clips",
            }
        ]

    # Partition into overlapping windows so 1–3h VODs stay clean within LLM token budgets.
    windows: list[tuple[float, float]] = []
    if total_dur <= WINDOW_SEC + 120:
        windows.append((0.0, total_dur))
    else:
        cursor = 0.0
        while cursor < total_dur:
            windows.append((cursor, min(total_dur, cursor + WINDOW_SEC)))
            if cursor + WINDOW_SEC >= total_dur:
                break
            cursor += WINDOW_SEC - OVERLAP_SEC

    raw_moments: list[dict[str, Any]] = []
    title = str(source_meta.get("title") or "Source Video")
    uploader = str(source_meta.get("uploader") or "")
    per_win_n = max(max_clips, 5)

    for w_start, w_end in windows:
        chunk_lines = [txt for sa, sb, txt in lines if sb >= w_start and sa <= w_end]
        if not chunk_lines:
            continue
        transcript_block = "\n".join(chunk_lines[:420])
        prompt = f"""You are a senior short-form clip scout (YouTube Shorts, Instagram Reels, PeakCut).
Analyze this timestamped transcript (tags `(LOUD)` indicate sudden energy/laughter/reaction peaks).

Video Title: {title}
Channel / Creator: {uploader or 'Unknown'}
Channel Target: {channel_id}
Source Dimensions: {width}x{height}

Find up to {per_win_n} standalone viral moments between {min_sec} and {max_sec} seconds long.
Rules:
1. Each clip must contain a complete setup -> payoff/twist -> immediate reaction arc. Never cut mid-sentence.
2. Skip sponsor reads, channel intros, or "like and subscribe" asks.
3. Return strict JSON object: {{"moments": [...]}}.
Each item inside "moments" MUST have:
- "start_sec": number (exact timestamp in seconds matching the [Ns] transcript markers)
- "end_sec": number (end timestamp, duration {min_sec}..{max_sec}s)
- "virality_score": integer 0-100 (honest retention/hook potential)
- "title": string (<= 70 chars punchy Shorts title)
- "hook_banner": string (short punchy 4-6 word top on-screen banner, <= 40 chars, normal sentence case, curiosity gap, NO ALL CAPS, NO em-dashes)
- "reason": string (1 short sentence explaining why this hooks cold viewers)
- "suggested_layout": one of ["facecam_top", "podcast_split", "blur", "crop", "stack_split"]
- "highlight_words": array of 3-5 single punch words spoken inside this clip
- "hashtags": array of 3-5 clean lowercase tags without "#"
- "youtube_caption": string (1-2 sentences SEO description)
- "instagram_caption": string (natural engaging caption + comment question)

Transcript:
{transcript_block}
"""
        try:
            res, _m, _p, _t = call_json_llm("story", prompt, temperature=0.35, max_tokens=2600)
            items = res.get("moments") if isinstance(res.get("moments"), list) else []
        except Exception:
            items = []

        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                sa = float(item.get("start_sec") if item.get("start_sec") is not None else item.get("start") or 0)
                sb = float(item.get("end_sec") if item.get("end_sec") is not None else item.get("end") or (sa + min_sec))
            except (TypeError, ValueError):
                continue
            if sb <= sa:
                continue
            sa, sb = _snap_to_words(sa, sb, words, total_dur, float(min_sec), float(max_sec))
            clip_txt = " ".join(w["w"] for w in words if sa <= w["s"] <= sb)
            hook = strip_ai_slop(str(item.get("hook_banner") or item.get("hook") or item.get("title") or "Watch what happens next"))[:44]
            clip_title = strip_ai_slop(str(item.get("title") or hook))[:70]
            layout = str(item.get("suggested_layout") or default_layout)
            if layout not in ALLOWED_LAYOUTS:
                layout = default_layout
            ai_tags = [str(x) for x in (item.get("hashtags") or [])]
            tags = _curate_hashtags(clip_txt, clip_title, ai_tags, limit=5)
            score = max(1, min(100, int(round(float(item.get("virality_score") or item.get("score") or 75)))))

            raw_moments.append(
                {
                    "id": f"clip_{uuid.uuid4().hex[:6]}",
                    "title": clip_title,
                    "hook_banner": hook,
                    "start_sec": sa,
                    "end_sec": sb,
                    "virality_score": score,
                    "reason": strip_ai_slop(str(item.get("reason") or "High-retention hook and payoff."))[:180],
                    "suggested_layout": layout,
                    "highlight_words": [str(x) for x in (item.get("highlight_words") or [])][:6],
                    "hashtags": tags,
                    "youtube_caption": strip_ai_slop(str(item.get("youtube_caption") or clip_title))[:300],
                    "instagram_caption": strip_ai_slop(str(item.get("instagram_caption") or f"{hook}, thoughts?"))[:300],
                }
            )

    # Deduplicate overlapping picks cleanly, keeping highest score first.
    raw_moments.sort(key=lambda m: (-m["virality_score"], m["start_sec"]))
    picked: list[dict[str, Any]] = []
    for cand in raw_moments:
        if any(_overlap_ratio(cand["start_sec"], cand["end_sec"], p["start_sec"], p["end_sec"]) > 0.45 for p in picked):
            continue
        picked.append(cand)
        if len(picked) >= max(1, min(8, int(max_clips))):
            break

    if not picked and total_dur > 4.0:
        # Heuristic peak fallback using audio loudness if LLM returned nothing.
        peak_sec = float(np.argmax(loudness)) if loudness is not None and len(loudness) else max(0.0, total_dur * 0.25)
        sa = max(0.0, peak_sec - min_sec * 0.4)
        sb = min(total_dur, sa + min(max_sec, max(min_sec, 35)))
        sa, sb = _snap_to_words(sa, sb, words, total_dur, float(min_sec), float(max_sec))
        picked.append(
            {
                "id": f"clip_{uuid.uuid4().hex[:6]}",
                "title": title[:70],
                "hook_banner": "Wait for the loud reaction",
                "start_sec": sa,
                "end_sec": sb,
                "virality_score": 76,
                "reason": "Peak audio energy moment detected in stream.",
                "suggested_layout": default_layout,
                "highlight_words": [],
                "hashtags": _curate_hashtags(title, title, [], limit=5),
                "youtube_caption": title[:160],
                "instagram_caption": "Wait till you hear this reaction!",
            }
        )

    return picked
