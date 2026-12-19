"""Build ChupChaap Law #9 beat blueprint (`chupchaap_2d/v1`).

32 hand-directed beats (45-90f each) across 0..2353 frames (78.433s @ 30fps),
mapped to the snapped Groq Whisper word timestamps in
lab/morning_batch/chupchaap_law09_words.json.

Law #9 sequel direction:
  01-03  Boss cabin + thick_file ("2 WKS") -> dustbin_file macro
  04-11  appraisal/izzat split card + cabin acting (Bunty speaks "THEEK HAI SIR.",
         Boss laughs speaking on beat 11)
  12-13  Bunty grips single_page -> dustbin_pull_page whisper macro (sfx silent)
  14-17  late_night_desk solo Bunty + 72 HOURS 3-day tracker + laptop_prototype
  18-23  boardroom set (Boss + Client, slides vs live demo, Client speaks warm,
         document_sheet CLIENT DEAL SIGNED + stamp, tight Boss shocked -> Bunty composed)
  24-32  worli_rooftop Kabir speaking on every rooftop beat + CTA cards with
         varied eyebrows (YOUR TURN / NEXT EPISODE / CHUPCHAAP)

Zero Unicode emoji anywhere: all check/cross cues use crisp inline SVG icons.

Writes: lab/morning_batch/chupchaap_law09_blueprint.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "lab" / "morning_batch"
WORDS = json.loads((BATCH / "chupchaap_law09_words.json").read_text(encoding="utf-8"))
TOTAL_FRAMES = 2353  # round(78.445688 * 30)
FPS = 30

CAST = [
    {
        "id": "bunty", "name": "Bunty", "role": "protagonist",
        "outfit_style": "shirt_smart", "outfit_color": "#CFE0EE", "accent_color": "#2C7A7B",
        "hair_style": "textured", "hair_color": "#1B1725", "accessories": [],
        "skin_color": "#E3A35D", "voice_id": "", "scale": 0.96,
    },
    {
        "id": "boss", "name": "Boss", "role": "authority",
        "outfit_style": "suit", "outfit_color": "#2B3242", "accent_color": "#D9A86A",
        "hair_style": "side_part", "hair_color": "#1B1725", "accessories": ["moustache"],
        "skin_color": "#D9954A", "voice_id": "", "scale": 1.04,
    },
    {
        "id": "kabir", "name": "Kabir", "role": "narrator",
        "outfit_style": "mandarin", "outfit_color": "#2B2320", "accent_color": "#C9A86A",
        "hair_style": "side_swept", "hair_color": "#1B1725", "accessories": ["glasses", "stubble"],
        "skin_color": "#E3A35D", "voice_id": "", "scale": 1.0,
    },
    {
        "id": "client", "name": "Client", "role": "client",
        "outfit_style": "client_suit", "outfit_color": "#4A5568", "accent_color": "#1F7A7A",
        "hair_style": "combed_silver", "hair_color": "#2A2D36", "accessories": ["glasses", "beard"],
        "skin_color": "#C98950", "voice_id": "", "scale": 1.02,
    },
]

ANCHOR = {
    "bunty": {"x": 0.3, "y": 0.87},
    "boss": {"x": 0.72, "y": 0.87},
    "kabir": {"x": 0.5, "y": 0.87},
    "client": {"x": 0.74, "y": 0.87},
}


def actor(cast_id: str, expression: str, pose: str = "rest", facing: str = "right",
          look_at: str | None = None, prop: str | None = None,
          anchor: dict | None = None, speaking: bool = False) -> dict:
    a: dict = {
        "cast_id": cast_id,
        "expression": expression,
        "pose": pose,
        "facing": facing,
        "anchor": anchor or dict(ANCHOR[cast_id]),
        "speaking": bool(speaking),
    }
    if look_at:
        a["look_at"] = look_at
    if prop is not None:
        a["prop"] = prop  # explicit held prop only — never inferred
    return a


# Screen-direction-locked cast blocks (Bunty left, Boss right).
def pair(bunty_expr: str, bunty_pose: str = "rest", bunty_prop: str | None = None,
         boss_expr: str = "smug", boss_pose: str = "rest", boss_prop: str | None = None,
         bunty_anchor: dict | None = None, boss_anchor: dict | None = None,
         bunty_speaking: bool = False, boss_speaking: bool = False) -> list[dict]:
    return [
        actor("bunty", bunty_expr, bunty_pose, "right", "boss", bunty_prop,
              bunty_anchor, bunty_speaking),
        actor("boss", boss_expr, boss_pose, "left", "bunty", boss_prop,
              boss_anchor, boss_speaking),
    ]


def kabir(expression: str, pose: str = "rest", speaking: bool = False) -> list[dict]:
    return [actor("kabir", expression, pose, "camera", "camera", speaking=speaking)]


def solo_bunty(expression: str = "stern", pose: str = "rest") -> list[dict]:
    return [actor("bunty", expression, pose, "camera", "camera")]


def tag(text: str, theme: str, variant: str = "pill", at_pct: float = 0.15,
        side: str = "right", y: float | None = None) -> dict:
    t: dict = {"text": text, "theme": theme, "variant": variant, "at_pct": at_pct, "side": side}
    if y is not None:
        t["y"] = y
    return t


def stamp(text: str, theme: str = "red", at_pct: float = 0.35) -> dict:
    return {"text": text, "theme": theme, "at_pct": at_pct, "rotate": -6}


# (id, a, b, beat-dict-fields) — 32 beats summing to 2353 frames.
BEATS: list[dict] = [
    # ---- 1-3: HOOK (Boss holds the thick 2-week file -> dustbin) ----
    dict(id="beat_01_hook_pitch", a=0, b=57, kind="scene", set="boss_cabin", camera="push_in",
         actors=pair("composed", "rest", None, "smug", "present_prop", "thick_file"),
         callout_tag=tag("30 MIN LEFT", "yellow", "stat", 0.1, "right"),
         punch_text="30 MIN PITCH"),
    dict(id="beat_02_hook_file", a=57, b=129, kind="scene", set="boss_cabin", camera="hold",
         actors=pair("composed", "rest", None, "smug", "present_prop", "thick_file"),
         callout_tag=tag("2 HAFTE KI FILE", "red", "pill", 0.4, "left"),
         punch_text="SABKE SAAMNE"),
    dict(id="beat_03_hook_dustbin", a=129, b=194, kind="prop_macro", prop_macro="dustbin_file",
         backdrop="slate",
         prop_macro_spec={"file_label": "2 WEEKS WORK", "caption": "DUSTBIN MEIN",
                          "caption_top_pct": 12, "caption_color": "#FFD166"}),

    # ---- 4-11: STAKES -> CALM EXIT (Bunty speaks, Boss laughs) ----
    dict(id="beat_04_stakes_appraisal_izzat", a=194, b=266, kind="info_card",
         layout="split_compare", backdrop="crimson",
         card={"title": "APPRAISAL YA IZZAT",
               "left": {"label": "APPRAISAL", "value": "GAYA", "theme": "red"},
               "right": {"label": "IZZAT", "value": "GAYI", "theme": "yellow"},
               "center_badge": "YA"}),
    dict(id="beat_05_lad_padega", a=266, b=350, kind="scene", set="boss_cabin", camera="tight_left",
         actors=pair("composed", "rest", None, "smug", "rest", None),
         callout_tag=tag("LAD PADEGA?", "yellow", "pill", 0.55, "left", 0.22),
         punch_text="SABKO LAGA"),
    dict(id="beat_06_maafi_maangi", a=350, b=435, kind="scene", set="boss_cabin", camera="tight_right",
         actors=pair("composed", "rest", None, "smug", "rest", None),
         callout_tag=tag("MAAFI MANGI?", "red", "pill", 0.5, "right", 0.22),
         punch_text="NAUKRI BACHANE"),
    dict(id="beat_07_ulta_hua", a=435, b=519, kind="scene", set="boss_cabin", camera="tight_left",
         actors=pair("composed", "rest", None, "smug", "rest", None),
         callout_tag=tag("ULTA HUA!", "green", "pill", 0.42, "left", 0.22),
         punch_text=None),
    dict(id="beat_08_halki_smile", a=519, b=590, kind="scene", set="boss_cabin", camera="tight_left",
         actors=pair("warm", "rest", None, "smug", "rest", None),
         callout_tag=tag("HALKI SI SMILE", "white", "pill", 0.2, "left", 0.22),
         punch_text="HALKI SMILE"),
    dict(id="beat_09_theek_hai_sir", a=590, b=665, kind="scene", set="boss_cabin", camera="tight_left",
         actors=pair("composed", "rest", None, "smug", "rest", None, bunty_speaking=True),
         speech_bubble={"cast_id": "bunty", "text": "THEEK HAI SIR.", "at_pct": 0.06}),
    dict(id="beat_10_calm_exit", a=665, b=750, kind="scene", set="boss_cabin", camera="pull_out",
         actors=pair("composed", "rest", None, "smug", "rest", None,
                     bunty_anchor={"x": 0.26, "y": 0.87}, boss_anchor={"x": 0.74, "y": 0.87}),
         callout_tag=tag("BINA EK SHABD", "white", "pill", 0.12, "left"),
         punch_text="CALM EXIT"),
    dict(id="beat_11_boss_laughs", a=750, b=838, kind="scene", set="boss_cabin", camera="tight_right",
         actors=pair("composed", "rest", None, "smug", "hands_on_hips", None,
                     boss_speaking=True),
         callout_tag=tag("EK CHEEZ MISS KI", "yellow", "pill", 0.48, "right", 0.22),
         punch_text="BOSS HASNE LAGA"),

    # ---- 12-13: THE WHISPER TWIST (1 SINGLE PAGE pulled from the dustbin) ----
    dict(id="beat_12_page_pulled", a=838, b=883, kind="scene", set="boss_cabin", camera="whip_left",
         actors=pair("composed", "present_prop", "single_page", "smug", "rest", None,
                     bunty_anchor={"x": 0.32, "y": 0.87}, boss_anchor={"x": 0.74, "y": 0.87}),
         callout_tag=tag("DUSTBIN SE?", "white", "pill", 0.15, "left"),
         punch_text="1 SINGLE PAGE"),
    dict(id="beat_13_whisper_single_page", a=883, b=971, kind="prop_macro",
         prop_macro="dustbin_pull_page", backdrop="slate", sfx="silent",
         prop_macro_spec={"title": "1 PAGE · KEY IDEA",
                          "lines": ["EK PAGE · EK IDEA", "BAKI SAB NOISE"],
                          "caption": "DUSTBIN SE NIKALA", "caption_top_pct": 12,
                          "caption_color": "#FFD166"}),

    # ---- 14-17: 72-HOUR GRIND (late-night solo Bunty -> laptop prototype) ----
    dict(id="beat_14_72_hours", a=971, b=1034, kind="prop_macro", prop_macro="calendar_grid",
         backdrop="teal",
         prop_macro_spec={"header": "72 HOURS", "today": 1, "ticked": [1, 2], "deadline": 3,
                          "caption": "NO COMPLAINT · ONLY BUILD", "caption_top_pct": 84,
                          "caption_color": "#FFD166"}),
    dict(id="beat_15_no_shikayat", a=1034, b=1099, kind="scene", set="late_night_desk", camera="hold",
         actors=solo_bunty("stern", "rest"),
         callout_tag=tag("NA SHIKAYAT", "white", "pill", 0.2, "left", 0.22),
         punch_text="NA BEHAS"),
    dict(id="beat_16_sirf_build", a=1099, b=1174, kind="scene", set="late_night_desk", camera="push_in",
         actors=solo_bunty("stern", "rest"),
         callout_tag=tag("RAAT DIN", "yellow", "pill", 0.25, "left"),
         punch_text="SIRF BUILD"),
    dict(id="beat_17_live_prototype", a=1174, b=1254, kind="prop_macro",
         prop_macro="laptop_prototype", backdrop="slate",
         prop_macro_spec={"title": "LIVE DEMO", "badge": "100% WORKING",
                          "caption": "LIVE DEMO · 100% WORKING", "caption_top_pct": 12,
                          "caption_color": "#5CE09A",
                          "lines": ["RAAT DIN · ZERO BREAK"]}),

    # ---- 18-23: BOARDROOM TURNAROUND (Boss + Client, live demo wins deal) ----
    dict(id="beat_18_khel_khatam", a=1254, b=1344, kind="scene", set="boardroom",
         screen="boss_slides_x", camera="push_in",
         actors=[
             actor("boss", "smug", "rest", "right", "client", anchor={"x": 0.34, "y": 0.87}),
             actor("client", "stern", "rest", "left", "boss", anchor={"x": 0.72, "y": 0.87}),
         ],
         callout_tag=tag("KHEL KHATAM?", "red", "pill", 0.46, "right", 0.2),
         punch_text="CLIENT MEETING"),
    dict(id="beat_19_slides_vs_demo", a=1344, b=1410, kind="info_card", layout="split_compare",
         backdrop="slate",
         card={"title": "CLIENT MEETING",
               "left": {"label": "BOSS SLIDES", "value": "BAND", "theme": "red", "icon": "cross"},
               "right": {"label": "BUNTY DEMO", "value": "LIVE", "theme": "green", "icon": "check"},
               "center_badge": "VS"}),
    dict(id="beat_20_client_deal", a=1410, b=1472, kind="scene", set="boardroom",
         screen="bunty_live_demo", camera="hold",
         actors=[
             actor("bunty", "composed", "present_prop", "right", "client", "tablet_demo",
                   anchor={"x": 0.26, "y": 0.87}),
             actor("client", "warm", "present_prop", "left", "bunty", "signed_contract",
                   anchor={"x": 0.74, "y": 0.87}, speaking=True),
         ],
         callout_tag=tag("CLIENT IMPRESSED", "green", "pill", 0.2, "left", 0.2),
         punch_text="BUNTY LIVE DEMO"),
    dict(id="beat_21_deal_signed", a=1472, b=1534, kind="prop_macro", prop_macro="document_sheet",
         backdrop="mustard",
         prop_macro_spec={"title": "CLIENT DEAL", "badge": "SIGNED", "badge_icon": "check",
                          "badge_color": "#2E7D4F", "highlight_color": "#2E7D4F", "pen": True,
                          "caption": "CLIENT APPROVED", "caption_top_pct": 12,
                          "caption_color": "#1A161A",
                          "lines": ["LIVE DEMO WON", "DEAL FINAL"]},
         stamp=stamp("DEAL SIGNED", "green", 0.56)),
    dict(id="beat_22_boss_shocked", a=1534, b=1604, kind="scene", set="boardroom",
         screen="bunty_live_demo", camera="tight_right",
         actors=[actor("boss", "shocked", "arms_up_shock", "left", "left",
                       anchor={"x": 0.62, "y": 0.87})],
         callout_tag=tag("MAZAAK UDANE WALE", "white", "pill", 0.15, "right", 0.2),
         punch_text="BOSS SHOCKED"),
    dict(id="beat_23_ek_shabd_nahi", a=1604, b=1682, kind="scene", set="boardroom",
         screen="bunty_live_demo", camera="tight_left",
         actors=[actor("bunty", "composed", "rest", "right", "right",
                       anchor={"x": 0.34, "y": 0.87})],
         callout_tag=tag("EK SHABD NAHI THA", "yellow", "pill", 0.28, "left", 0.2),
         punch_text="SIRF SMILE"),

    # ---- 24-28: LAW #9 OUTRO (rooftop Kabir speaks on every beat) ----
    dict(id="beat_24_robert_greene", a=1682, b=1754, kind="scene", set="worli_rooftop", camera="push_in",
         actors=kabir("calm", "present_prop", speaking=True),
         callout_tag=tag("ROBERT GREENE", "white", "pill", 0.32, "right"),
         stamp=stamp("LAW #9", "red", 0.68)),
    dict(id="beat_25_ego_vs_action", a=1754, b=1841, kind="info_card", layout="split_compare",
         backdrop="crimson",
         card={"title": "LAW #9",
               "left": {"label": "EGO -> BEHAS", "value": "", "theme": "red", "icon": "cross"},
               "right": {"label": "ACTION -> JEET", "value": "", "theme": "green", "icon": "check"},
               "center_badge": "VS"}),
    dict(id="beat_26_action_jeet", a=1841, b=1895, kind="scene", set="worli_rooftop", camera="push_in",
         actors=kabir("smug", "point_out", speaking=True),
         callout_tag=tag("ACTION = JEET", "green", "pill", 0.15, "right"),
         punch_text="ACTION JEET"),
    dict(id="beat_27_ladoge_ya_game", a=1895, b=1965, kind="scene", set="worli_rooftop", camera="push_in",
         actors=kabir("smug", "point_out", speaking=True),
         callout_tag=tag("LADOGE YA GAME PALTOGE?", "yellow", "pill", 0.12, "right"),
         punch_text="TUM BATAO"),
    dict(id="beat_28_game_palat_doge", a=1965, b=2032, kind="scene", set="worli_rooftop", camera="push_in",
         actors=kabir("smug", "hands_on_hips", speaking=True),
         punch_text="GAME PALAT DOGE"),

    # ---- 29: CLEAN CTA CARD (varied eyebrow) ----
    dict(id="beat_29_cta_comment_law9", a=2032, b=2096, kind="info_card", layout="stamp_verdict",
         backdrop="crimson",
         card={"eyebrow": "YOUR TURN", "verdict": "COMMENT: LAW 9", "subtitle": "AAJ HI LIKHO"}),

    # ---- 30-32: LAW #10 TEASER + FOLLOW ----
    dict(id="beat_30_next_law10_pill", a=2096, b=2182, kind="scene", set="worli_rooftop", camera="push_in",
         actors=kabir("smug", "present_prop", speaking=True),
         callout_tag=tag("NEXT: LAW #10", "red", "pill", 0.35, "right"),
         punch_text="TOXIC FRIEND"),
    dict(id="beat_31_teaser_law10", a=2182, b=2269, kind="info_card", layout="stamp_verdict",
         backdrop="teal",
         card={"eyebrow": "NEXT EPISODE", "verdict": "NEXT: LAW #10",
               "subtitle": "TOXIC FRIEND SE KAISE BACHE?"}),
    dict(id="beat_32_follow_chupchaap", a=2269, b=2353, kind="info_card", layout="stamp_verdict",
         backdrop="mustard",
         card={"eyebrow": "CHUPCHAAP", "verdict": "FOLLOW KARO", "subtitle": "AAJ HI"}),
]


def main() -> None:
    beats = []
    prev = 0
    for i, raw in enumerate(BEATS):
        a, b = raw["a"], raw["b"]
        assert a == prev, f"{raw['id']}: a={a} != prev={prev}"
        assert 45 <= b - a <= 90, f"{raw['id']}: {b - a}f outside 45-90"
        prev = b
        beat = {
            "id": raw["id"],
            "index": i,
            "a": a,
            "b": b,
            "start_sec": round(a / FPS, 3),
            "end_sec": round(b / FPS, 3),
            "kind": raw["kind"],
        }
        for k in ("set", "screen", "camera", "actors", "callout_tag", "speech_bubble", "stamp",
                  "punch_text", "prop_macro", "prop_macro_spec", "layout", "card",
                  "backdrop", "sfx"):
            if k in raw:
                beat[k] = raw[k]
        beats.append(beat)
    assert prev == TOTAL_FRAMES, f"last b={prev} != total_frames={TOTAL_FRAMES}"
    assert 28 <= len(beats) <= 32, f"beat count {len(beats)} outside 28-32"

    # Fail fast: zero Unicode emoji/checkmark glyphs anywhere in the payload.
    banned = ["\u274c", "\u2705", "\u2713", "\u2714", "\u2717", "\u2718", "\U0001f525"]
    blob = json.dumps({"beats": beats, "cast": CAST}, ensure_ascii=False)
    for ch in banned:
        assert ch not in blob, f"forbidden Unicode glyph {ch!r} in blueprint payload"

    bp = {
        "schema_version": "chupchaap_2d/v1",
        "engine": "chupchaap_2d",
        "title": "ChupChaap Law #9 — Win Through Actions, Never Through Argument (Fast 2D)",
        "episode_id": "chupchaap_law09",
        "channel": "chupchaap",
        "aspect": "9:16",
        "width": 1080,
        "height": 1920,
        "fps": FPS,
        "total_frames": TOTAL_FRAMES,
        "duration_sec": round(TOTAL_FRAMES / FPS, 3),
        "audio": "chupchaap_law09_viraj.mp3",
        "sfx_audio": "chupchaap_law09_sfx.wav",
        "cast": CAST,
        "beats": beats,
        "words": WORDS["words"],
        "meta": {
            "timing_source": "lab/morning_batch/chupchaap_law09_words.json (groq whisper-large-v3-turbo word timestamps snapped to exact script)",
            "words_source": "lab/morning_batch/chupchaap_law09_words.json",
            "audio_file": "lab/morning_batch/chupchaap_law09_viraj.mp3",
            "audio_duration_sec": 78.445688,
            "beat_style": "hand-directed fast 2D sequel: 32 beats (1.5-3.0s), boardroom + late_night_desk sets, client actor, prop macros, crisp SVG icon cards, fixed lip sync (speaking)",
            "render_note": "Pure SVG/CSS 2D — no WebGL, no blur filters, zero Unicode emoji (inline SVG icons only); whisper twist beat sfx=silent",
            "caption_style": "punch_pills",
        },
    }
    out = BATCH / "chupchaap_law09_blueprint.json"
    out.write_text(json.dumps(bp, ensure_ascii=False, indent=2), encoding="utf-8")
    kind_counts: dict[str, int] = {}
    for b in beats:
        kind_counts[b["kind"]] = kind_counts.get(b["kind"], 0) + 1
    print(f"wrote {out.name}: {len(beats)} beats {kind_counts}, frames 0..{prev}, avg {prev / len(beats) / FPS:.3f}s, words {len(bp['words'])}")


if __name__ == "__main__":
    main()
