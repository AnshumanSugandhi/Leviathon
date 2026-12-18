# ChupChaap Morning Batch — Days 9, 10 & 11 (Gullak 2D Film)

> **Style family:** `gullak_2d` · **Variant:** `chupchaap_2d_film` (9:16 Shorts + 16:9 long-cut safe) · **Engine prototype:** `lab/engines/gullak_2d/` (`Gullak2DShort`)
> **Source of truth:** `lab/style_bibles/gullak_2d_spec.json` + `lab/style_bibles/gullak_2d_style_bible.md`
> **Narrator:** Omniscient Kabir (warm slice-of-life Kurta look, moustache, ink outline, paper grain).
> **L1 contract:** each day has exactly **8 spoken-only `Kabir` lines** (Romanized Hinglish for captions) + a pure-Devanagari Google AI Studio TTS block with CTA (~50–55 s). **HARD STOP** after L1: wait for human `voice.mp3`, then run L2 (`prepare_audio.py`) and L3 (`director.py`).
> **Overlay stack:** decoupled `topCardConfig` (top 8%, ≤ 6 words spoken-only receipt) → `captionConfig` (bottom 18%, 3 words/line, Poppins ExtraBold 54 px, `#FFD166` active word) → `fxConfig` (vignette ✔, film grain ✔, dust motes ✔; no flash/impact/zoom-punch/fog by default). 16:9 safe zones: top 7%, captions bottom 12%, 46 px type.

---

## Day 9 — Law #9: Kaam Bolta Hai, Bahas Nahi

*Theme:* Win through your actions, never through argument — the office slice-of-life `chupchaap_2d_film` cut.
**Episode ID suggestion:** `chupchaap-2d-day-09` · **Hook type:** `counter_intuitive` · **TTS target:** ~51 s (~126 words)
**Primary sets:** `office_evening`, `chai_stall_evening`, `balcony_evening`, `courtyard_morning`

### L1 Spoken-Only Script (8 lines)

```text
Kabir: Meeting mein jo banda sabse zyada argue karta hai, wahi sabse kam kaam karta hai.
Kabir: Log argument se nahi, result se impress hote hain — yeh baat yaad rakhna.
Kabir: Aap apna point prove karne mein energy waste karte ho, aur asli kaam peeche reh jaata hai.
Kabir: Boss ne aapka idea reject kiya? Chup rehna, agla report khud bol dega.
Kabir: Jab log bahas mein uljhe hote hain, aap chupchaap kaam karke poori game palat dete ho.
Kabir: Ghar par bhi wahi rule chalta hai — taunts ka jawab shabdon se nahi, apne results se do.
Kabir: Isliye smart log meeting mein kam bolte hain, aur deadline ke baad sabko chup kara dete hain.
Kabir: Law 9 yaad rakhna — action bolta hai, argument nahi. Law 9 ke liye follow karo aur Law 10 ke liye ready raho... chupchaap!
```

### Devanagari Hinglish TTS — Google AI Studio

> Voice: Hindi/Hinglish male narrator, warm conversational pace, speed `1.0`. Input is pure Devanagari. Target ~50–55 s.

```text
मीटिंग में जो बंदा सबसे ज़्यादा आर्ग्यू करता है, वही सबसे कम काम करता है।
लोग आर्ग्युमेंट से नहीं, रिज़ल्ट से इम्प्रेस होते हैं — ये बात याद रखना।
आप अपना पॉइंट प्रूव करने में एनर्जी वेस्ट करते हो, और असली काम पीछे रह जाता है।
बॉस ने आपका आइडिया रिजेक्ट किया? चुप रहना, अगला रिपोर्ट खुद बोल देगा।
जब लोग बहस में उलझे होते हैं, आप चुपचाप काम करके पूरी गेम पलट देते हो।
घर पर भी वही रूल चलता है — टॉन्ट्स का जवाब शब्दों से नहीं, अपने रिज़ल्ट्स से दो।
इसलिए स्मार्ट लोग मीटिंग में कम बोलते हैं, और डेडलाइन के बाद सबको चुप करा देते हैं।
लॉ 9 याद रखना — एक्शन बोलता है, आर्ग्युमेंट नहीं। लॉ 9 के लिए फॉलो करो और लॉ 10 के लिए रेडी रहो... चुपचाप!
```

### Per-Shot `ShotDirectorStrip` Expression Cheat Sheet (8 shots)

| Shot | Scene / Set | Camera preset | Expression sequence | TopCard receipt (≤ 6 spoken words) | FX badges |
|---:|---|---|---|---|---|
| 1 | `office_evening` · conference desk | `establishing_hold` | `smug` | `Sabse zyada argue karta hai` | vignette · grain · dust |
| 2 | `office_evening` · lamp-lit glass wall | `parallax_pan` | `calm` | — | vignette · grain · dust |
| 3 | `office_evening` · stack of files | `slow_dread_push` | `calm → dread` | `Asli kaam peeche reh jaata hai` | vignette · grain · dust |
| 4 | `office_evening` · rejected report desk | `handheld_tension` | `smug` | — | vignette · grain · dust |
| 5 | `office_evening` · team huddle corner | `parallax_pan` | `calm → smug` | `Kaam karke game palat dete ho` | vignette · grain · dust |
| 6 | `balcony_evening` · mohalla railing | `slow_dread_push` | `warm` | — | vignette · grain · dust |
| 7 | `courtyard_morning` · quiet office courtyard | `establishing_hold` | `smug` | `Deadline ke baad sabko chup` | vignette · grain · dust |
| 8 | `office_evening` · warm lamp close-up | `slow_dread_push` | `whisper → warm` | `Action bolta hai argument nahi` | vignette · grain · dust |

**Preview strip fields (`showDirectorStrip=true`, off in final render):** shot index, time window, camera preset, active expression, TopCard text, FX badges.

---

## Day 10 — Law #10: Negative Log Se Door Raho

*Theme:* Avoid the unhappy and unlucky — protect your energy in office, chai stall and mohalla.
**Episode ID suggestion:** `chupchaap-2d-day-10` · **Hook type:** `stakes_reveal` · **TTS target:** ~53 s (~131 words)
**Primary sets:** `office_evening`, `chai_stall_evening`, `balcony_evening`

### L1 Spoken-Only Script (8 lines)

```text
Kabir: Office ho ya mohalla, ek aisa banda hamesha hota hai jise har cheez mein problem dikhti hai.
Kabir: Shuru mein lagta hai woh bas baat kar raha hai, lekin dheere dheere aapki energy bhi kheenchne lagta hai.
Kabir: Jo banda roz complain karta hai, woh aapko bhi wahi kahani sunane ka aadi bana deta hai.
Kabir: Chai stall par gossip, balcony se taane — inhe sunne se sirf tension milti hai, solution nahi.
Kabir: Aapka time limited hai, aur unki list of problems unlimited rehti hai.
Kabir: Isliye politely door raho, na argument karo, na unka mood theek karne ki duty lo.
Kabir: Jo log khud apni life mein phanse hain, woh aapko bhi apne saath ghere mein rakhna chahte hain.
Kabir: Law 10 yaad rakhna — apna circle clean rakho. Law 10 ke liye follow karo aur Law 11 ke liye ready raho... chupchaap!
```

### Devanagari Hinglish TTS — Google AI Studio

> Voice: Hindi/Hinglish male narrator, calm but firm, speed `1.0`. Input is pure Devanagari. Target ~50–55 s.

```text
ऑफिस हो या मोहल्ला, एक ऐसा बंदा हमेशा होता है जिसे हर चीज़ में प्रॉब्लम दिखती है।
शुरू में लगता है वो बस बात कर रहा है, लेकिन धीरे-धीरे आपकी एनर्जी भी खींचने लगता है।
जो बंदा रोज़ कंप्लेन करता है, वो आपको भी वही कहानी सुनाने का आदी बना देता है।
चाय स्टॉल पर गॉसिप, बालकनी से ताने — इन्हें सुनने से सिर्फ टेंशन मिलती है, सॉल्यूशन नहीं।
आपका टाइम लिमिटेड है, और उनकी लिस्ट ऑफ प्रॉब्लम्स अनलिमिटेड रहती है।
इसलिए पोलाइटली दूर रहो, ना आर्ग्युमेंट करो, ना उनका मूड ठीक करने की ड्यूटी लो।
जो लोग खुद अपनी लाइफ में फंसे हैं, वो आपको भी अपने साथ घेरे में रखना चाहते हैं।
लॉ 10 याद रखना — अपना सर्कल क्लीन रखो। लॉ 10 के लिए फॉलो करो और लॉ 11 के लिए रेडी रहो... चुपचाप!
```

### Per-Shot `ShotDirectorStrip` Expression Cheat Sheet (8 shots)

| Shot | Scene / Set | Camera preset | Expression sequence | TopCard receipt (≤ 6 spoken words) | FX badges |
|---:|---|---|---|---|---|
| 1 | `office_evening` · tea-break corner | `establishing_hold` | `calm → dread` | `Har cheez mein problem dikhti hai` | vignette · grain · dust |
| 2 | `office_evening` · pantry gossip | `parallax_pan` | `dread` | — | vignette · grain · dust |
| 3 | `chai_stall_evening` · tapri table | `slow_dread_push` | `smug → dread` | `Wahi kahani sunane ka aadi` | vignette · grain · dust |
| 4 | `chai_stall_evening` · chai glass steam | `handheld_tension` | `calm` | — | vignette · grain · dust |
| 5 | `office_evening` · overloaded desk | `parallax_pan` | `smug` | `Unki list of problems unlimited` | vignette · grain · dust |
| 6 | `balcony_evening` · evening railing | `slow_dread_push` | `calm → warm` | — | vignette · grain · dust |
| 7 | `balcony_evening` · mohalla rooftop | `establishing_hold` | `dread → warm` | `Aapko saath ghere mein rakhna` | vignette · grain · dust |
| 8 | `office_evening` · window lamp close-up | `slow_dread_push` | `warm` | `Apna circle clean rakho` | vignette · grain · dust |

**Preview strip fields (`showDirectorStrip=true`, off in final render):** shot index, time window, camera preset, active expression, TopCard text, FX badges.

---

## Day 11 — Law #11: Indispensable Bano, Sirf Mehnat Mat Becho

*Theme:* Learn to keep people dependent on you — turn raw effort into irreplaceable skill (ethical, skill-based value).
**Episode ID suggestion:** `chupchaap-2d-day-11` · **Hook type:** `stakes_reveal` · **TTS target:** ~54 s (~135 words)
**Primary sets:** `office_evening`, `courtyard_morning`, `balcony_evening`

### L1 Spoken-Only Script (8 lines)

```text
Kabir: Office mein sabse zyada mehnat karne wala nahi, sabse zaroori banda sabse zyada yaad rakha jaata hai.
Kabir: Agar aapka kaam koi bhi do minute mein kar sakta hai, toh aap sirf ek resource ho.
Kabir: Lekin jo problem aap solve karte ho, woh kisi aur ki samajh mein hi nahi aati, toh aap yaad rahoge.
Kabir: Boss ko result chahiye, aur woh result aapke bina ruk jaata hai — yahi aapki asli value hai.
Kabir: Isliye apna core kaam chhupao mat, usse aur sharp karo, aur sirf duplicate mat bano.
Kabir: Dost ho ya colleague, jab tak aap add value karte ho, respect khud ban jaata hai.
Kabir: Par caution — dependency sirf skill se banao, pyaar ya dar se nahi.
Kabir: Law 11 yaad rakhna — indispensable bano, par woh sirf aapki skill se ho. Law 11 ke liye follow karo aur naye laws ke liye ready raho... chupchaap!
```

### Devanagari Hinglish TTS — Google AI Studio

> Voice: Hindi/Hinglish male narrator, confident mentor tone, speed `1.0`. Input is pure Devanagari. Target ~50–56 s.

```text
ऑफिस में सबसे ज़्यादा मेहनत करने वाला नहीं, सबसे ज़रूरी बंदा सबसे ज़्यादा याद रखा जाता है।
अगर आपका काम कोई भी दो मिनट में कर सकता है, तो आप सिर्फ एक रिसोर्स हो।
लेकिन जो प्रॉब्लम आप सॉल्व करते हो, वो किसी और की समझ में ही नहीं आती, तो आप याद रहोगे।
बॉस को रिज़ल्ट चाहिए, और वो रिज़ल्ट आपके बिना रुक जाता है — यही आपकी असली वैल्यू है।
इसलिए अपना कोर काम छुपाओ मत, उसे और शार्प करो, और सिर्फ डुप्लिकेट मत बनो।
दोस्त हो या कलीग, जब तक आप एड वैल्यू करते हो, रिस्पेक्ट खुद बन जाता है।
पर कॉशन — डिपेंडेंसी सिर्फ स्किल से बनाओ, प्यार या डर से नहीं।
लॉ 11 याद रखना — इंडिस्पेंसबल बनो, पर वो सिर्फ आपकी स्किल से हो। लॉ 11 के लिए फॉलो करो और नए लॉज़ के लिए रेडी रहो... चुपचाप!
```

### Per-Shot `ShotDirectorStrip` Expression Cheat Sheet (8 shots)

| Shot | Scene / Set | Camera preset | Expression sequence | TopCard receipt (≤ 6 spoken words) | FX badges |
|---:|---|---|---|---|---|
| 1 | `office_evening` · late desk glow | `establishing_hold` | `calm → smug` | `Sabse zaroori banda yaad rakha` | vignette · grain · dust |
| 2 | `office_evening` · crowded desk comparison | `parallax_pan` | `smug` | — | vignette · grain · dust |
| 3 | `office_evening` · laptop and ledger | `slow_dread_push` | `smug → calm` | `Kisi aur ki samajh mein nahi` | vignette · grain · dust |
| 4 | `office_evening` · boss doorway | `handheld_tension` | `calm` | — | vignette · grain · dust |
| 5 | `courtyard_morning` · morning skill practice | `parallax_pan` | `smug` | `Apna core kaam sharp karo` | vignette · grain · dust |
| 6 | `balcony_evening` · chai with colleague | `slow_dread_push` | `warm` | — | vignette · grain · dust |
| 7 | `balcony_evening` · quiet reflection | `establishing_hold` | `calm` | `Dependency sirf skill se banao` | vignette · grain · dust |
| 8 | `office_evening` · lamp close-up CTA | `slow_dread_push` | `whisper → warm` | `Indispensable bano sirf skill se` | vignette · grain · dust |

**Preview strip fields (`showDirectorStrip=true`, off in final render):** shot index, time window, camera preset, active expression, TopCard text, FX badges.

---

## Next Steps After L1 (Per Day)

1. **Human gate:** copy the day's Devanagari block into Google AI Studio TTS, render `voice.mp3`, drop it into `lab/episodes/gullak-2d/<episode_id>/voice.mp3`.
2. **L2:** `uv run python lab/scripts/prepare_audio.py --episode-dir lab/episodes/gullak-2d/<episode_id>` → `voice_clean.mp3` + `words.json`.
3. **L3:** write the day's `script.json`, then run:
   ```powershell
   $env:PYTHONUTF8="1"; uv run python lab/engines/gullak_2d/director.py --script <script.json> --words <words.json> --out <blueprint.json> --variant chupchaap_2d_film --aspect 9:16
   ```
4. **L4:** remote Colab T4 render via `lab/scripts/dispatch_gpu.py` (never local render); QA 5-band tile-flicker + ffprobe.
5. **L5:** `publish_pack.md` + `log_experiment.py register` after render.
