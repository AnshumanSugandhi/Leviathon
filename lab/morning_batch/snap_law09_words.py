"""Step 2: snap raw Groq Whisper timestamps to the exact Law #9 script.

- Drops 2 chunk-boundary hallucination tokens (raw indices 87, 115).
- Merges split compounds: सब+को -> sabko, चुप+चाप -> chupchaap.
- Zips the exact Roman Hinglish script tokens 1:1 with real timestamps.
Writes:
  lab/morning_batch/chupchaap_law09_script.txt   (exact Roman Hinglish script)
  lab/morning_batch/chupchaap_law09_words.json   (snapped word timings)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "lab" / "morning_batch"
RAW = json.loads((BATCH / "chupchaap_law09_whisper_raw.json").read_text(encoding="utf-8"))

SCRIPT = (
    "30 minute mein client pitch thi, aur boss ne sabke saamne bunty ki do hafte ki file "
    "dustbin mein phenk di. ya to aaj bunty ka appraisal gaya, ya uski izzat. sabko laga "
    "bunty wahin lad padega. kya usne apni naukri bachane ke liye boss se maafi maangi? "
    "ulta hua. bunty ne bas halki si smile di, bola theek hai sir, aur bina ek shabd bole "
    "chupchaap bahar nikal gaya. boss hasne laga. par usne ek cheez notice nahi ki. bunty "
    "us dustbin se ek single page nikal kar apne saath le gaya tha. agle 72 ghante bunty ne "
    "kisi se baat nahi ki. na shikayat, na behas, bas raat din us ek page ka working "
    "prototype ready kar diya. client meeting mein boss ko laga bunty ka khel khatam. par "
    "client ne boss ki slide band karwa di, bunty ka live demo dekha, aur wahin deal sign "
    "kar di. teen din pehle mazaak udane wale boss ke paas bolne ko ek shabd nahi tha. yahi "
    "hai robert greene ka law number 9, behas mein sirf ego ladta hai, jeet sirf action se "
    "milti hai. ab tum batao, aisi situation mein ladoge ya chupchaap game palat doge? "
    "comment mein law 9 likho, aur agle episode mein dekho kaise ek toxic friend se bachne "
    "ka law 10 bunty ko phir bachata hai. abhi follow kar lo, chupchaap."
)

DROP = {87, 115}
MERGES = {(31, 32): "sabko", (196, 197): "chupchaap", (229, 230): "chupchaap"}

def clean_token(tok: str) -> str:
    return tok.strip().strip(",.;:?!")

def main() -> None:
    raw_words = RAW["words"]
    merged_starts = {a: (b, w) for (a, b), w in MERGES.items()}
    merged_skip = {b for (a, b) in MERGES}

    projected: list[dict] = []
    i = 0
    while i < len(raw_words):
        if i in DROP:
            i += 1
            continue
        if i in merged_starts:
            b, label = merged_starts[i]
            projected.append({"w": label, "s": raw_words[i]["s"], "e": raw_words[b]["e"], "raw_span": f"{i}-{b}"})
            i = b + 1
            continue
        rw = raw_words[i]
        projected.append({"w": rw["w"], "s": rw["s"], "e": rw["e"], "raw_span": str(i)})
        i += 1

    script_tokens = [clean_token(t) for t in SCRIPT.split() if clean_token(t)]
    print(f"raw={len(raw_words)} projected={len(projected)} script={len(script_tokens)}")
    if len(projected) != len(script_tokens):
        print("LENGTH MISMATCH — showing divergent tail pairs:")
        for k in range(max(len(projected), len(script_tokens))):
            rw = projected[k] if k < len(projected) else None
            sw = script_tokens[k] if k < len(script_tokens) else None
            print(f"{k:3d} | raw={rw['w'] if rw else '-':12s} | script={sw or '-':14s}")
        sys.exit(1)

    if "--show" in sys.argv:
        for k, (rw, sw) in enumerate(zip(projected, script_tokens)):
            print(f"{k:3d} {rw['s']:6.2f}-{rw['e']:6.2f} | {rw['w']:14s} -> {sw}")

    words = []
    prev_e = 0.0
    for rw, sw in zip(projected, script_tokens):
        s = max(round(rw["s"], 3), round(prev_e, 3))
        e = max(round(rw["e"], 3), round(s + 0.04, 3))
        words.append({"w": sw, "s": s, "e": e})
        prev_e = e

    (BATCH / "chupchaap_law09_script.txt").write_text(SCRIPT + "\n", encoding="utf-8")
    (BATCH / "chupchaap_law09_words.json").write_text(
        json.dumps({
            "episode_id": "chupchaap_law09",
            "source_audio": "chupchaap_law09_viraj.mp3",
            "duration_sec": RAW["duration"],
            "timing_source": "groq whisper-large-v3-turbo (word timestamps) snapped to exact script",
            "script": SCRIPT,
            "words": words,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {len(words)} words | first={words[0]} | last={words[-1]}")


if __name__ == "__main__":
    main()
