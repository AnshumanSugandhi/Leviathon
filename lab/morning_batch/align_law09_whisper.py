"""Step 1: Groq whisper-large-v3-turbo word-level timestamps for Law #9.

Groq's whisper-large-v3-turbo endpoint truncates audio beyond ~14s per call,
so the source mp3 is sliced at silence midpoints into ~9-11s chunks. Each
chunk is transcribed with word timestamps and strictly clipped to its span.

Reads GROQ_API_KEY from repo .env (read-only). Writes:
  lab/morning_batch/chupchaap_law09_whisper_raw.json
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import httpx

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "lab" / "morning_batch" / "chupchaap_law09_viraj.mp3"
OUT = ROOT / "lab" / "morning_batch" / "chupchaap_law09_whisper_raw.json"
TMP = ROOT / "lab" / "morning_batch" / "_align_tmp"

PROMPT = (
    "30 मिनट में क्लाइंट पिच थी, और बॉस ने सबके सामने बंटी की दो हफ्ते की फाइल "
    "डस्टबिन में फेंक दी। या तो आज बंटी का अप्रेजल गया, या उसकी इज़्ज़त।"
)


def load_groq_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*GROQ_API_KEY\s*=\s*(.+?)\s*$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    raise RuntimeError("GROQ_API_KEY not found in .env")


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def find_silences(path: Path) -> list[tuple[float, float]]:
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path),
         "-af", "silencedetect=noise=-32dB:d=0.08", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", r.stderr)]
    return [(s, ends[i] if i < len(ends) else s + 0.2) for i, s in enumerate(starts)]


def pick_cuts(dur: float, silences: list[tuple[float, float]]) -> list[float]:
    """~9-11s chunks cut at the midpoint of a detected silence."""
    mids = sorted({round((s + e) / 2, 3) for s, e in silences if 0.2 < (s + e) / 2 < dur - 0.2})
    cuts = [0.0]
    cur = 0.0
    while dur - cur > 12.0:
        cands = [m for m in mids if cur + 7.0 <= m <= cur + 11.5]
        if not cands:
            cands = [m for m in mids if cur + 5.0 <= m <= cur + 12.0]
        nxt = cands[-1] if cands else cur + 9.0
        cuts.append(round(nxt, 3))
        cur = nxt
    cuts.append(round(dur, 3))
    return cuts


def transcribe_chunk(wav: Path, key: str) -> dict:
    with wav.open("rb") as fh:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (wav.name, fh, "audio/wav")},
            data={
                "model": "whisper-large-v3-turbo",
                "response_format": "verbose_json",
                "timestamp_granularities[]": "word",
                "language": "hi",
                "prompt": PROMPT,
            },
            timeout=180.0,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:400]}")
    return resp.json()


def cut_wav(a: float, b: float, wav: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(AUDIO),
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
        check=True,
    )


def transcribe_span(key: str, a: float, b: float, depth: int = 0) -> tuple[list[dict], list[dict]]:
    wav = TMP / f"span_{a:.2f}_{b:.2f}.wav"
    cut_wav(a, b, wav)
    payload = transcribe_chunk(wav, key)
    span_len = b - a
    raw = []
    for item in payload.get("words") or []:
        tok = str(item.get("word") or "").strip()
        if not tok:
            continue
        ws = max(0.0, float(item.get("start") or 0.0))
        we = max(ws + 0.04, float(item.get("end") or (ws + 0.08)))
        if ws >= span_len - 0.05 or we > span_len + 0.9:
            continue  # hallucinated tail beyond span
        raw.append({"w": tok, "s": round(a + ws, 3), "e": round(min(span_len, we) + a, 3)})

    last_end = raw[-1]["e"] - a if raw else 0.0
    dropped = span_len - last_end
    segs = [{
        "a": a, "b": b, "depth": depth,
        "text": payload.get("text", ""),
        "last_word_end_rel": round(last_end, 2),
        "words": len(raw),
        "clipped_tail_words": len(payload.get("words") or []) - len(raw),
    }]
    if dropped > 1.6 and span_len > 4.0 and depth < 3:
        mid = (a + b) / 2
        print(f"  retry split [{a:.2f}-{b:.2f}] dropped {dropped:.2f}s", flush=True)
        w1, s1 = transcribe_span(key, a, mid, depth + 1)
        w2, s2 = transcribe_span(key, mid, b, depth + 1)
        return w1 + w2, segs + s1 + s2
    return raw, segs


def main() -> None:
    key = load_groq_key()
    dur = probe_duration(AUDIO)
    silences = find_silences(AUDIO)
    cuts = pick_cuts(dur, silences)
    TMP.mkdir(parents=True, exist_ok=True)
    print(f"duration={dur:.3f}s chunks={len(cuts) - 1} cuts={cuts}", flush=True)

    all_words: list[dict] = []
    all_segs: list[dict] = []
    for i in range(len(cuts) - 1):
        a, b = cuts[i], cuts[i + 1]
        words, segs = transcribe_span(key, a, b)
        all_words.extend(words)
        all_segs.extend(segs)
        print(f"chunk {i} [{a:.2f}-{b:.2f}] words={len(words)} last_rel={segs[-1]['last_word_end_rel']} clipped={segs[-1]['clipped_tail_words']} :: {segs[0]['text'][:46]}", flush=True)

    all_words.sort(key=lambda w: (w["s"], w["e"]))
    OUT.write_text(json.dumps({"duration": dur, "cuts": cuts, "segments": all_segs, "words": all_words}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT.name} words={len(all_words)} last_e={all_words[-1]['e'] if all_words else None}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
