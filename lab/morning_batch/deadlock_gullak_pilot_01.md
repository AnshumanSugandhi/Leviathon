# Deadlock.2D — Gullak Horror Pilot 01: The Last Bench

| Field | Value |
|---|---|
| **Episode ID** | `deadlock_gullak_pilot_01` |
| **Variant** | `deadlock_gullak_horror` (pure 2D Gullak-style cutout horror) |
| **Aspect / Engine** | `9:16` · 1080×1920 · 30 fps · `Gullak2DShort` prototype |
| **Narrator** | Omniscient Kabir (charcoal hoodie, deadpan Gullak framing turning sinister) |
| **Target duration** | ~50–55 s (blueprint estimate: **52.5 s**, 1576 frames, 132 spoken words) |
| **Blueprint** | `lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json` (validated `gullak_2d/v1`) |
| **L1 source JSON** | `lab/morning_batch/deadlock_gullak_pilot_01_script.json` |
| **Hook type** | `unfinished_loop` — overheard attendance call at 2 AM |

---

## 1. L1 Spoken-Only Script (8 beats)

> Romanized Hinglish for captions. Spoken lines only — no engine/visual instructions mixed in.

```text
Kabir: Raat ke do baje school ki last bench par dheere se ek awaaz aayi — Masterji, attendance lijiye.
Kabir: Master ji ne register khola, toh aaj ki date par sirf ek naam likha tha — Kabir.
Kabir: Class mein koi bhi nahi tha, phir bhi ek kursi ki awaaz aayi jaise koi uth ke khada hua ho.
Kabir: Kabir ne dheere se kaha — jo yahan roz aata hai, woh kabhi class mein nahi jaata.
Kabir: Tabhi blackboard par chalk se apne aap likha gaya — aaj raat tumhari baari hai.
Kabir: Andhera saaya corridor se nikal kar seedha darwaze par khada ho gaya.
Kabir: Kabir ne register band kiya aur peeche mudke halke se muskuraya — main bhi isi bench se hoon.
Kabir: Agli raat terrace se school ki building mein ek bhi awaaz aaye, toh peeche mat dekhna — bas follow karo, Deadlock.
```

## 2. Devanagari Hinglish TTS Script — Google AI Studio (copy-ready)

> Voice: Hindi/Hinglish male narrator (deep, unhurried, slight whisper on lines 4 & 8). Speed `1.0`, pure Devanagari input, target **~50–55 s**. **HARD STOP** — drop `voice.mp3` before L2.

```text
रात के दो बजे स्कूल की लास्ट बेंच पर धीरे से एक आवाज़ आई — मास्टरजी, अटेंडेंस लीजिए।
मास्टर जी ने रजिस्टर खोला, तो आज की डेट पर सिर्फ एक नाम लिखा था — कबीर।
क्लास में कोई भी नहीं था, फिर भी एक कुर्सी की आवाज़ आई जैसे कोई उठ के खड़ा हुआ हो।
कबीर ने धीरे से कहा — जो यहाँ रोज़ आता है, वो कभी क्लास में नहीं जाता।
तभी ब्लैकबोर्ड पर चॉक से अपने आप लिखा गया — आज रात तुम्हारी बारी है।
अंधेरा साया कोरिडोर से निकल कर सीधा दरवाज़े पर खड़ा हो गया।
कबीर ने रजिस्टर बंद किया और पीछे मुड़के हल्के से मुस्कुराया — मैं भी इसी बेंच से हूँ।
अगली रात टेरेस से स्कूल की बिल्डिंग में एक भी आवाज़ आए, तो पीछे मत देखना — बस फॉलो करो, डेडलॉक।
```

---

## 3. Per-Shot `ShotDirectorStrip` Cheat Sheet

Preview only (`showDirectorStrip: true`); the strip is hidden in final renders. Overlay stack stays decoupled: `topCardConfig` (top 8%) → `captionConfig` (bottom 18%, 3 words/line) → `fxConfig` (vignette, grain, fog, dust, flash on cut, zoom punch, impact shake). TopCard receipts are strictly spoken words, ≤ 6 words, no jargon.

| Shot | Window | Set / Light | Camera preset | Expression sequence | TopCard receipt (≤ 6 spoken words) | FX badges |
|---:|---|---|---|---|---|---|
| 1 | 0.0–5.5 s | `deserted_classroom_night` / `sodium_lamp_night` | `establishing_hold` | `calm` | `Last bench par ek awaaz` | vignette · grain · fog · dust · flash · punch |
| 2 | 5.5–11.2 s | `deserted_classroom_night` / `sodium_lamp_night` | `slow_dread_push` | `dread` | — | vignette · grain · fog · dust |
| 3 | 11.2–18.7 s | `deserted_classroom_night` / `sodium_lamp_night` | `handheld_tension` | `dread` | `Kursi ki awaaz aayi` | vignette · grain · fog · dust |
| 4 | 18.7–25.0 s | `chawl_corridor_night` / `cold_tube_flicker` | `parallax_pan` | `whisper` | — | vignette · grain · fog · dust |
| 5 | 25.0–30.8 s | `deserted_classroom_night` / `sodium_lamp_night` | `whip_cut` | `shocked` | `Aaj tumhari baari hai` | vignette · grain · fog · dust · flash · kick · punch |
| 6 | 30.8–36.2 s | `chawl_corridor_night` / `cold_tube_flicker` | `slow_dread_push` | `dread` | — | vignette · grain · fog · dust · punch |
| 7 | 36.2–44.5 s | `terrace_night` / `moonlit_teal` | `handheld_tension` | `smug` | `Main bhi isi bench se hoon` | vignette · grain · fog · dust |
| 8 | 44.5–52.5 s | `terrace_night` / `moonlit_teal` | `slow_dread_push` | `whisper` | `Peeche mat dekhna` | vignette · grain · fog · dust |

**Acting notes (2D rig):**
- Beat 1 `calm`: deadpan Gullak stare before the turn — neutral brows, soft closed smile.
- Beat 4 `whisper`: head tilt + finger-to-lips + whisper lines; corridor tube-flicker light.
- Beat 5 `shocked`: wide eyes, O gasp, sweat drop + radial speed lines; `whip_cut` smoky slide-in (8 frames) with flash + impact kick.
- Beat 7 `smug`: half-lid eyes + crooked smirk, moonlit terrace reveal.
- Beat 8 `whisper`: final warning into lens; CTA line ends with `follow karo, Deadlock.`

---

## 4. Visual Continuity & Style Locks

- **Reference:** `lab/styles/2D-chaipter/refs/` (4 Gullak Tales clips; see `docs/MORNING_BRIEFING.md` for the `chater` folder path note).
- **Palette:** ink `#15111C`, night indigo `#1D2748`, midnight blue `#2B3566`, sodium amber `#F0A33C`, lamp gold `#FFC857`, sickly teal `#2E6F68`, brick rust `#A9412F`, dried blood `#7A1E1E`, bone cream `#EFE3C8`.
- **Parallax ladder:** sky `0.06` → far backdrop `0.16` → mid architecture `0.34` → floor `0.52` → character `0.66` → foreground frame `0.88` (foreground renders in front of the character; overlays stay locked outside the camera rig).
- **Typography:** TopCard `Anton` 56 px, captions `Poppins ExtraBold` 54 px, 3 words/line, active word `#FFC857`.
- **Micro-beats:** reference clips 1–3 cut every 1.1–2.0 s; the 8-beat L1 map keeps one engine shot per spoken line (~5–7 s) while camera motion, expression swaps, and FX supply internal beats (~1.6 s cadence).

## 5. Reproduce / Validate

```powershell
$env:PYTHONUTF8="1"; uv run python lab/engines/gullak_2d/director.py --script lab/morning_batch/deadlock_gullak_pilot_01_script.json --out lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json
uv run python lab/engines/gullak_2d/director.py --validate lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json
cd lab/engines/gullak_2d; npx tsc --noEmit
```

No local Remotion/Chromium render and no Colab dispatch were run for this pilot; L2 (`voice.mp3` → `voice_clean.mp3` + `words.json`) is the next human gate.
