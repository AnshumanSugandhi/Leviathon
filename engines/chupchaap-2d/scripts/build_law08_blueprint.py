"""
build_law08_blueprint.py — one-shot generator for src/law08_fast_blueprint.json.

Re-cuts the Law #8 story (172 Whisper word timestamps reused verbatim from
lab/morning_batch/chupchaap_law08_gullak_demo.json) into 28 fast 1.5-3.0s
beats across frames 0..1871 @ 30fps. Rerunning is deterministic; the output
is committed, this script exists for auditability only.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
DEMO = os.path.join(ROOT, "lab", "morning_batch", "chupchaap_law08_gullak_demo.json")
OUT = os.path.join(HERE, "..", "src", "law08_fast_blueprint.json")

FPS = 30

with open(DEMO, encoding="utf-8") as f:
    demo = json.load(f)

# Reuse all 172 word timestamps verbatim (shot_index dropped: beats replace shots).
words = [{"w": w["w"], "s": w["s"], "e": w["e"], "speaker": w.get("speaker", "narrator")} for w in demo["words"]]
assert len(words) == 172, len(words)

cast = demo["cast"]

# QA polish: sharp corporate wardrobe (engine renders these styles).
CAST_OVERRIDES = {
    "boss": {
        "outfit_style": "suit",
        "outfit_color": "#2B3242",  # charcoal-navy executive blazer
        "accent_color": "#D9A86A",
        "hair_style": "side_part",
    },
    "bunty": {
        "outfit_style": "shirt_smart",
        "outfit_color": "#CFE0EE",  # crisp light-blue corporate shirt
        "accent_color": "#2C7A7B",  # ID lanyard teal
        "hair_style": "textured",
    },
    "kabir": {
        "outfit_style": "mandarin",
        "outfit_color": "#2B2320",  # dark espresso Mandarin-collar jacket
        "accent_color": "#C9A86A",
        "hair_style": "side_swept",
    },
}
for member in cast:
    member.update(CAST_OVERRIDES.get(member["id"], {}))

def actor(cast_id, expression, x, facing, pose="rest", prop=None, talk=False, look_at=None, scale=None):
    a = {
        "cast_id": cast_id,
        "expression": expression,
        "pose": pose,
        "facing": facing,
        "anchor": {"x": x, "y": 0.87},
        "talk": talk,
        "look_at": look_at,
    }
    if prop:
        a["prop"] = prop
    if scale is not None:
        a["scale"] = scale
    return {k: v for k, v in a.items() if v is not None}

B = []  # beats

def beat(a, b, kind, **kw):
    B.append({"a": a, "b": b, "kind": kind, **kw})

BUNTY_X = 0.30
BOSS_X = 0.72

# 0  0.0-3.0   "Do saal overtime ke baad appraisal aaya"
beat(0, 90, "scene", set="boss_cabin", camera="push_in",
     actors=[actor("boss", "smug", BOSS_X, "left", "present_prop", prop="appraisal_paper", look_at="bunty"),
             actor("bunty", "composed", BUNTY_X, "right", look_at="boss")],
     callout_tag={"text": "2 SAAL OVERTIME", "theme": "yellow", "at_pct": 0.15},
     punch_text="APPRAISAL AAYA")
# 1  3.0-4.9   "aur Boss ne hanste hue Bunty ko"
beat(90, 147, "scene", set="boss_cabin", camera="tight_right",
     actors=[actor("boss", "smug", BOSS_X, "left", "present_prop", prop="appraisal_paper", look_at="bunty"),
             actor("bunty", "composed", BUNTY_X, "right", look_at="boss")],
     callout_tag={"text": "SIRF 5%?", "theme": "red", "variant": "stat", "at_pct": 0.25, "side": "left"})
# 2  4.9-6.8   "sirf 5 percent hike thama di"
beat(147, 204, "prop_macro", prop_macro="appraisal_5pct", backdrop="slate")
# 3  6.8-8.4   "Bunty ki jeb mein"
beat(204, 252, "scene", set="boss_cabin", camera="tight_left",
     actors=[actor("bunty", "calm", BUNTY_X, "right", "hands_on_hips", look_at="camera"),
             actor("boss", "stern", BOSS_X, "left")],
     callout_tag={"text": "EK LIFAFA", "theme": "white", "at_pct": 0.2})
# 4  8.4-10.0  "ek safed lifafa tha"
beat(252, 300, "prop_macro", prop_macro="white_envelope_drop", backdrop="teal")
# 5  10.0-12.63 "kya usne Boss se 15 percent ki bheekh maangi"
beat(300, 379, "scene", set="boss_cabin", camera="hold",
     actors=[actor("bunty", "composed", BUNTY_X, "right", look_at="boss"),
             actor("boss", "stern", BOSS_X, "left", "hands_on_hips", look_at="bunty")],
     callout_tag={"text": "15% MANGA?", "theme": "red", "variant": "stat", "at_pct": 0.25})
# 6  12.63-14.53 "Ulta hua. Bunty muskura kar"
beat(379, 436, "scene", set="boss_cabin", camera="tight_left",
     actors=[actor("bunty", "smug", BUNTY_X, "right", look_at="camera"),
             actor("boss", "stern", BOSS_X, "left")],
     callout_tag={"text": "ULTA HUA!", "theme": "green", "at_pct": 0.12, "side": "left"})
# 7  14.53-17.13 "bola 5 percent bhi rehne dijiye sir"
beat(436, 514, "scene", set="boss_cabin", camera="tight_left",
     actors=[actor("bunty", "smug", BUNTY_X, "right", "point_out", look_at="boss"),
             actor("boss", "stern", BOSS_X, "left")],
     speech_bubble={"cast_id": "bunty", "text": "5% BHI NAHI, SIR!", "at_pct": 0.18})
# 8  17.13-19.43 "mujhe zero percent chahiye"
beat(514, 583, "scene", set="boss_cabin", camera="tight_left",
     actors=[actor("bunty", "smug", BUNTY_X, "right", "hands_on_hips", look_at="boss"),
             actor("boss", "stern", BOSS_X, "left")],
     stamp={"text": "0% CHAHIYE", "theme": "red", "at_pct": 0.4, "rotate": -6},
     punch_text="ZERO PERCENT")
# 9  19.43-22.17 "Boss khush hokar bola Good boy"
beat(583, 665, "scene", set="boss_cabin", camera="tight_right",
     actors=[actor("boss", "warm", BOSS_X, "left", "present_prop", look_at="bunty"),
             actor("bunty", "smug", BUNTY_X, "right")],
     speech_bubble={"cast_id": "boss", "text": "GOOD BOY!", "at_pct": 0.3})
# 10 22.17-24.02 "par tabhi Bunty ne wahi safed"
beat(665, 721, "scene", set="boss_cabin", camera="whip_left",
     actors=[actor("bunty", "smug", BUNTY_X, "right", "present_prop", prop="white_envelope", look_at="camera"),
             actor("boss", "composed", BOSS_X, "left")])
# 11 24.02-26.9 "lifafa desk par rakh diya"
beat(721, 807, "prop_macro", prop_macro="white_envelope_drop", backdrop="mustard")
# 12 26.9-29.3 "Andar tha Bunty ka resignation" — 2-document reveal, no VS
beat(807, 879, "info_card", layout="split_compare", backdrop="crimson",
     card={"title": "LIFAFA KE ANDAR",
           "left": {"label": "RESIGNATION LETTER", "value": "BUNTY", "theme": "white", "icon": "resignation"},
           "right": {"label": "RIVAL OFFER LETTER", "value": "+40% HIKE", "theme": "red", "icon": "offer_letter"},
           "center_badge": "+"})
# 13 29.3-31.0 "aur sabse badi rival company ka"
beat(879, 930, "scene", set="boss_cabin", camera="tight_right",
     actors=[actor("boss", "shocked", BOSS_X, "left", "arms_up_shock", look_at="camera"),
             actor("bunty", "smug", BUNTY_X, "right")],
     callout_tag={"text": "RIVAL COMPANY", "theme": "red", "at_pct": 0.2, "side": "left"})
# 14 31.0-33.3 "40 percent hike wala offer letter"
beat(930, 999, "prop_macro", prop_macro="offer_letter_40pct", backdrop="slate")
# 15 33.3-35.57 "Client deadline 3 din door thi"
beat(999, 1067, "prop_macro", prop_macro="calendar_3days", backdrop="teal")
# 16 35.57-38.03 "5 percent par akadne wala Boss khud"
beat(1067, 1141, "scene", set="boss_cabin", camera="tight_right",
     actors=[actor("boss", "stern", BOSS_X, "left", "hands_on_hips", look_at="bunty"),
             actor("bunty", "smug", BUNTY_X, "right")],
     callout_tag={"text": "5% PAR AKAD", "theme": "white", "at_pct": 0.2, "side": "left"})
# 17 38.03-39.9 "Bunty ke peeche bhaaga"
beat(1141, 1197, "scene", set="boss_cabin", camera="whip_left",
     actors=[actor("bunty", "smug", 0.34, "right", look_at="camera"),
             actor("boss", "shocked", 0.75, "left", "point_out", look_at="bunty")])
# 18 39.9-41.74 "aur 35 percent hike par maan gaya"
beat(1197, 1252, "scene", set="boss_cabin", camera="tight_right",
     actors=[actor("boss", "shocked", BOSS_X, "left", "arms_up_shock", look_at="camera"),
             actor("bunty", "smug", BUNTY_X, "right")],
     stamp={"text": "35% HIKE", "theme": "green", "at_pct": 0.35, "rotate": -6})
# 19 41.74-44.2 "Yahi hai Robert Greene ka" — Kabir on the Worli rooftop
beat(1252, 1326, "scene", set="worli_rooftop", camera="push_in",
     actors=[actor("kabir", "calm", 0.5, "camera", "present_prop", talk=True, look_at="camera")],
     callout_tag={"text": "ROBERT GREENE", "theme": "white", "at_pct": 0.2})
# 20 44.2-47.03 "Law number aath..."
beat(1326, 1411, "info_card", layout="law_title", backdrop="mustard",
     card={"title": "LAW #8", "subtitle": "KABHI KISI KE PEECHHE MAT BHAAGO"})
# 21 47.03-48.97 "sahi bait daalo"
beat(1411, 1469, "scene", set="worli_rooftop", camera="hold",
     actors=[actor("kabir", "calm", 0.5, "camera", "point_out", talk=True, look_at="camera")],
     speech_bubble={"cast_id": "kabir", "text": "SAHI BAIT DALO", "at_pct": 0.15},
     punch_text="BAIT > BHAGAO")
# 22 48.97-51.03 "ki saamne wala khud tumhare paas aaye"
beat(1469, 1531, "scene", set="worli_rooftop", camera="push_in",
     actors=[actor("kabir", "composed", 0.5, "camera", "rest", talk=True, look_at="camera")])
# 23 51.03-53.1 "Ab batao ye smart move tha ya risky bluff"
beat(1531, 1593, "scene", set="worli_rooftop", camera="hold",
     actors=[actor("kabir", "smug", 0.5, "camera", "hands_on_hips", talk=True, look_at="camera")],
     callout_tag={"text": "SMART YA BLUFF?", "theme": "yellow", "at_pct": 0.15})
# 24 53.1-55.4 "Comment mein Law 8 likho" — no background stamp (QA: muddy)
beat(1593, 1662, "info_card", layout="stamp_verdict", backdrop="crimson",
     card={"verdict": "COMMENT: LAW 8", "subtitle": "AAJ HI LIKHO"})
# 25 55.4-57.0 "aur agle episode mein dekho" — calm knowing smug (QA: no wide laugh)
beat(1662, 1710, "scene", set="worli_rooftop", camera="pull_out",
     actors=[actor("kabir", "smug", 0.5, "camera", "present_prop", talk=True, look_at="camera")],
     punch_text="AGLE EPISODE")
# 26 57.0-59.43 "jab Boss ne Bunty ki file dustbin mein fenki"
beat(1710, 1783, "prop_macro", prop_macro="dustbin_teaser", backdrop="slate")
# 27 59.43-62.37 "Law 9 ke liye abhi follow kar lo Chupchaap"
beat(1783, 1871, "info_card", layout="law_title", backdrop="teal",
     card={"title": "LAW #9", "subtitle": "BOSS NE FILE PHEK DI — FOLLOW KARO"})

beats = []
for i, b in enumerate(B):
    beats.append({
        "id": f"beat_{i+1:02d}",
        "index": i,
        "a": b["a"],
        "b": b["b"],
        "start_sec": round(b["a"] / FPS, 3),
        "end_sec": round(b["b"] / FPS, 3),
        "kind": b["kind"],
        **{k: v for k, v in b.items() if k not in ("a", "b", "kind")},
    })

blueprint = {
    "schema_version": "chupchaap_2d/v1",
    "engine": "chupchaap_2d",
    "title": "ChupChaap Law #8 — Use Bait (Fast 2D v3)",
    "episode_id": "chupchaap_law08_v3",
    "channel": "chupchaap",
    "aspect": "9:16",
    "width": 1080,
    "height": 1920,
    "fps": FPS,
    "total_frames": 1871,
    "duration_sec": 62.367,
    "audio": "chupchaap_law08_viraj.mp3",
    "sfx_audio": "law08_sfx.wav",
    "cast": cast,
    "beats": beats,
    "words": words,
    "meta": {
        "timing_source": "lab/morning_batch/chupchaap_law08_gullak_demo.json (words reused verbatim)",
        "audio_file": "lab/morning_batch/chupchaap_law08_viraj.mp3",
        "beat_style": "icks-inspired 1.5-3.0s beats, camera shifts, callout tags, speech bubbles, prop macros, info cards",
        "render_note": "Pure SVG/CSS 2D — no WebGL, no blur filters; target Colab free CPU render ~2-3 min",
    },
}

out_path = os.path.normpath(OUT)
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(blueprint, f, ensure_ascii=False, indent=1)

# Self-check: contiguous coverage + duration bounds.
prev = 0
for b in beats:
    assert b["a"] == prev, f"gap at {b['id']}"
    dur = b["b"] - b["a"]
    assert 45 <= dur <= 90, f"{b['id']} duration {dur}"
    prev = b["b"]
assert prev == 1871, prev
print(f"OK: {len(beats)} beats, {prev} frames, avg {1871/len(beats)/30:.2f}s, words {len(words)}")
