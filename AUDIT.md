# Leviathon Studio v3 - Read-Only Audit

**Branch:** `feat/leviathon-studio-v3`
**Scope:** backend studio/voice/render layers, Studio frontend, Remotion 3D engine
**Mode:** read-only. No source files were modified.

Legend: every finding cites `path:line`. Findings are ranked by user impact inside each section.

## TL;DR

| Question | Answer |
|---|---|
| Why does a 51.1s custom VO cut off at 0:43? | The uploaded file is **physically shortened before it is ever measured**: `trim_pauses` defaults to `True` and runs `silenceremove ... stop_periods=-1:stop_duration=0.30:stop_threshold=-42dB` (`studio.py:1334`, `:1367-1381`), and the duration is probed from the *trimmed* `voice_master.wav` (`:1391`). Everything downstream is then correctly built for ~42 s. A second, independent path exists: `render_from_props` / `pipeline.py:258` never re-probe the audio, so a stale `total_frames` is re-applied on every Draft->HD / restyle render, and `-t` (`renderer.py:285`) + `-shortest` (`:915`) make the cut permanent. See 1.1 |
| Why is 43 s the magic number? | `video = audio + 1.06 s` (`renderer.py:693` +`:727`), so a 43.0 s output means the audio timeline the backend saw was ~41.9 s. 1290 frames @30 fps |
| Broken tags / string leaks | `story.py:299` injects a literal `{next_num}` into a prompt that says the CTA must be exact; `script_quality.py:889` returns the *unresolved* template when no episode number parses; no sanitizer anywhere strips `{...}`, `<...>`, `[Bracket]` or Devanagari. See 2 |
| Duplicate UI | "Paste My Script" tab (`StudioWorkspace.tsx:3875`/`:4008`) and "Import Custom Script" modal (`:4289`/`:4430`) write the same `scenes` with opposite `scenesDirty` semantics and incompatible input formats. Channel snap-back is `:1134` re-firing every 3 s from `StudioContext.tsx:271`. See 3 |
| Dead code / build | `backend/tmpdbg/` does not exist and never did. `npx tsc --noEmit` fails with exactly 3 errors, all in `engines/cartoon3d` (missing `@react-three/drei`, two **0-byte** modules). See 4 |


---

## 1. Runtime / audio-sync / 3D render bugs

### 1.1 Why a 51.1s custom VO renders as 0:43 (ranked chain)

The whole pipeline treats **`blueprint.total_frames` as the single source of truth for length** and
then force-fits the voiceover to it. Nothing anywhere grows the video to match the audio.

| # | Where | What it does |
|---|---|---|
| 1 | `backend/app/api/routes/studio.py:1334` | `trim_pauses: bool = Form(True)` - pause trimming is **on by default** |
| 2 | `backend/app/api/routes/studio.py:1367-1381` | Applies `silenceremove=start_periods=1:start_duration=0.04:start_silence=0.12:start_threshold=-42dB:stop_periods=-1:stop_duration=0.30:stop_threshold=-42dB:stop_silence=0.22,areverse,...` to the uploaded file. `stop_periods=-1` collapses **every** span below -42 dB lasting >= 0.30 s down to 0.22 s - including quiet speech and any soft/musical tail |
| 3 | `backend/app/api/routes/studio.py:1391` | `total_dur` is probed from **`voice_master.wav` after the trim** - so 51.1 s is measured as ~42 s |
| 4 | `backend/app/engines/remotion_3d/renderer.py:693` + `:727` | `resolve_episode_duration` returns `audio + 0.6`; `sync_episode_to_voiceovers` sets `total_frames = round((audio_dur + 0.4) * fps)` -> video = `audio + 1.06 s` |
| 5 | `backend/app/engines/remotion_3d/renderer.py:284-285` | `-af apad=whole_dur={dur} -t {dur}` where `dur = total_frames/fps` (`:277`). One-way ratchet: **audio longer than the video is silently truncated** at line 285 |
| 6 | `backend/app/engines/remotion_3d/renderer.py:911-916` | Final mux uses `-shortest`. `EpisodePlayer` renders **no `<Audio>`** (verified: no `Audio` import/usage in `engines/remotion-3d/src/EpisodePlayer.tsx`), so the only length the composition knows is `Root.tsx:62 durationInFrames: Math.max(30, bp.total_frames || 180)` |
| 7 | `backend/app/engines/remotion_3d/renderer.py:674-679` | `resolve_episode_duration` **`break`s on the first non-zero candidate** (`master_wav` -> `assets/voice_master.wav` -> `mix.wav`). A leftover shorter `mix.wav` at 42 s can win over a 51.1 s master, then `+0.6` |
| 8 | `backend/app/engines/remotion_3d/renderer.py:290-291` | If `master_wav` is falsy, `_mix_audio` writes **pure silence** to the master bus (`anullsrc`). Any caller that forgets `master_wav` silently ships a mute video |

**Second, independent cause (stale timeline ratchet).** Layer-3-only re-renders never re-probe the audio:

- `backend/app/pipeline.py:258-266` (`_rerender_worker`: Draft->HD upgrade, caption/FX restyle, AI edit) calls `render_from_props` directly.
- `backend/app/engines/remotion_3d/renderer.py:893-901` re-uses the on-disk `mix.wav` as the "voice master" and the props-file `blueprint` as the length, with **no** `probe()` and **no** `sync_episode_to_voiceovers()`.
- `backend/app/services/render_queue.py:769` and `:745-752` do the same.

So once a short `total_frames` is baked into `episode.json` / `remotion_props.json` / `mix.wav`, **every** subsequent Draft->HD / restyle / AI-edit render reproduces the same 0:43 cut. 1290 frames @30fps = 43.0 s.

**Third cause (swallowed failure that leaves stale props + fresh duration).**
`backend/app/api/routes/studio.py:1425-1426` - the post-upload re-sync (`sync_episode_to_voiceovers` + `save_episode_blueprint` at `:1418-1424`) is wrapped in a bare `except Exception: traceback.print_exc()`, yet the endpoint still returns `ok: true, duration: <new>` at `:1430-1440`. The UI shows 51.1 s while `episode.json` and `mix.wav` still hold 43 s. Same swallow at `:1490-1494`.

**Fourth cause (custom VO replaced by TTS).**
`backend/app/pipeline.py:136-145` - "Run All" re-runs `voice.synthesize(...)`, which **overwrites `voice_master.wav` with Edge/Google TTS clips**, destroying the custom VO. Guarded only in `layer2-voice` (`studio.py:1178-1183`), not in the full-pipeline run.

**Confirm which one happened (read-only, inside the job folder):**
```powershell
ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "data\jobs\<id>\assets\voice_master.wav"
```
- ~42 s -> cause 1-3 (pause trim shortened it).
- 51.1 s -> cause 4-6 (stale `total_frames` ratchet); then compare `episode.json total_frames/fps` with `remotion_props.json` and `ffprobe mix.wav`.

**No guard exists:** `backend/app/engines/remotion_3d/qa.py:122,201` only *reports* `duration_s`; it never compares the final MP4 length to the VO length, so a 8 s loss passes QA silently.

### 1.2 Other runtime / sync bugs

- `backend/app/api/routes/studio.py:853` - `total_dur = max(10, int(round(sum(scene durations))))` **truncates** the pasted-script duration to whole seconds and writes it to `job["options"]["duration"]` (`:865`, `:877`), which later drives `_enforce_max_scene_duration` and the LLM scene budget. Any fractional precision is lost before the VO exists.
- `backend/app/api/routes/studio.py:2976` - `max(15, min(90, int(req.duration or 45)))` silently clamps auto-batch runs to 90 s.
- `backend/app/api/routes/studio.py:2904-2932` - `PUT /jobs/{id}/blueprint` persists the client-supplied `total_frames` into `episode.json` and `props["blueprint"]` verbatim, with no probe and no `mix.wav` re-mix. A Frame-Editor save can shorten the episode without touching the audio.
- `backend/app/engines/remotion_3d/renderer.py:350` (`amix=...:duration=first`) plus `:326`/`:343` (`atrim=duration={dur}`) - all mix buses are clamped to `dur`, so BGM/bed/SFX are also cut to the (possibly stale) video length.
- `backend/app/engines/remotion_3d/renderer.py:812` - `dur_for_audio = max(probed_dur, total_frames/fps)` is computed but only used for BGM length; it does not feed back into `total_frames`. Naming implies a repair that never happens.
- `backend/app/engines/remotion_3d/schema.py:741-746` - when voiceover windows are missing, per-scene seconds fall back to a words-per-second estimate (`wc / 2.6`, clamped `1.8-10.0 s`); `story.py:516` `WORDS_PER_SECOND = 2.6`. This is where a storyboard silently acquires a duration unrelated to real speech.
- `backend/app/engines/remotion_3d/renderer.py:727` - `total_frames` is `int(round(...))`; a per-render +/-0.5 frame drift accumulates across `episode.json` -> props -> re-sync round trips.
- `backend/app/layers/voice.py:1511-1516` - if `probe()` fails, scene duration falls back to `sc["duration"]` (a guess). `probe()` returns `{}` on any ffprobe error (`backend/app/core/media.py:33-39`), so a transient ffprobe failure quietly fabricates timing.
- `backend/app/layers/voice.py:2004` - Whisper tail-continuation only fires when `raw_words[-1]["e"] < total_dur - 3.0`; a 2.9 s untranscribed tail is accepted and its scene collapses onto the previous word.
- `backend/app/engines/remotion_3d/director.py:430-434` - `patch_blueprint` derives `total_duration` from the **old** blueprint's `total_frames`, never from the audio, then re-validates against it (`:546`).

### 1.3 Remotion 3D render bugs (`engines/remotion-3d/src`)

Ranked by cost during a real 51 s render (~1530 frames).

| # | Where | Bug |
|---|---|---|
| 1 | `roundfolk.ts:1104-1135` | `props.frame` (`:1125`) and `props.localFrame` (`:1126`) are in the `useMemo` dependency list, so **the entire roundfolk rig (~40 meshes + canvas textures per actor) is rebuilt on every single frame**. This directly contradicts the "no per-tick allocation" comment at `:355-358`. Biggest render-cost bug in the engine |
| 2 | `roundfolk.ts:1097-1100` + `:1137` | `dispose: () => undefined` is a **no-op**, and the `useEffect(..., [dispose])` at `:1137` gets a fresh closure every frame, so cleanup runs 1530x doing nothing. Combined with #1, every frame abandons a full `THREE.Group` |
| 3 | `EpisodePlayer.tsx:1708-1808` | `propPlacements` memo (deps `[shot.id, effectiveSetId, cast]` at `:1808`) builds `THREE.Group`s at `:1748`/`:1799` and mounts them at `:1890` with **no `dispose()`** for the outgoing value -> prop geometries/materials leak on every shot cut. Only disposes in the file are `:300` (`cardMat`) and `:1700` (`spotLight`) |
| 4 | `EpisodePlayer.tsx:975-982` | Panel fade-out feeds an **absolute** frame index into `spring({frame: fadeOutStart, ...})`. `fadeOutStart` grows with `localInsertFrame`, so the spring is already converged -> `fadeOut ~= 0` -> `opacity <= 0.01` -> `return null`. Every `visual_insert` (WhatsApp chat, law card, checklist) vanishes after ~0.5 s instead of `duration_s` |
| 5 | `EpisodePlayer.tsx:1702-1706` + `:1661-1667` | `scene_direction.lighting === "dramatic_dim"` sets `gl.toneMappingExposure = 0.7` and **never restores it**; the only reset to `1.0` is in the mount-only effect at `:1663`. Every later shot stays dimmed until the canvas remounts |
| 6 | `EpisodePlayer.tsx:2005-2011` | Lip-sync/speaker lookup requires the word to be **fully inside** the shot (`w.s >= shotStartSec && w.e <= shotEndSec`). Words straddling a cut match nothing -> `activeSpeaker = ""` -> `isSpeaking` false -> mouth/nod/emotion stop on the first word of every shot |
| 7 | `EpisodePlayer.tsx:1399-1403` vs `:162-166` | `blocking: "foreground_bg_blur"` rewrites the 2nd actor's anchor to `anchor + "_bg"`, but `resolveAnchor` has no `_bg` keys and falls back to `Object.values(setAnchors)[0]` -> **the second actor teleports to the first anchor** |
| 8 | `EpisodePlayer.tsx:1748`, `:1799-1802` + `sets.ts:930-979` | GLB props are loaded by `GLTFLoader.load` inside the render body with **no `delayRender`/`continueRender`**, and the container is mutated later from the async callback (`sets.ts:967-968`). Remotion can capture frames before the model exists -> non-deterministic props across renders |
| 9 | `EpisodePlayer.tsx:1811-1819` and `:1821-1831` | The identical camera transform is written twice (render body **and** effect), both doing `camera.rotation.z += degToRad(...)`. `+=` is not idempotent; the duplication is only masked because `lookAt` resets the quaternion between them |
| 10 | `engines/remotion-3d/src/Root.tsx:74`, `:84` | `<Composition durationInFrames={DEFAULT_PROPS.blueprint.total_frames}>` where `DEFAULT_PROPS.blueprint.total_frames = 180` (`:13`) -> a blueprint missing `total_frames` silently renders a **6 s** composition, and `renderer.py:285/915` then truncates the audio to it |
| 11 | `EpisodePlayer.tsx:1989-1996` | `activeShot` falls back to `orderedShots[0]`, then `:1998` dereferences `.a`. An empty `blueprint.shots` array is a hard `TypeError` |
| 12 | `actors.ts:106,115,139`; `EpisodePlayer.tsx:308,2016-2027`; `roundfolk.ts:600-680` | All motion constants are **frames**, not seconds (`Math.sin(frame * 0.28)`, `localFrame < 9`, `frame / 30`). Any blueprint with `fps != 30` (Root.tsx:63 passes `bp.fps`) changes the speed of every animation, punch, bob and blink by the fps ratio |
| 13 | `EpisodePlayer.tsx:2133` vs `:994`, `:1023` | `CaptionBar` has no `zIndex`, while the visual-insert backdrop/card use `zIndex: 25/26` -> burned-in captions and character labels render **under** the 35% black insert backdrop |
| 14 | `EpisodePlayer.tsx:88-99` (`staticFileNames`), `sets.ts:658-666` (`setGroupCache`), `roundfolk.ts:60,68,150,511,517` (five module-level caches) | Manifests/caches are never invalidated or evicted. `staticFileNames` is read once per page load (`:91-95`), so frames/GLBs added after mount 404 for the rest of the session |
| 15 | `sets.ts:659-666` | `buildSet` deep-`clone(true)`s the whole set graph (floor, ~6 shop facades, sky dome, ~150 meshes) on every set/light change and never disposes the previous clone |
| 16 | `EpisodePlayer.tsx:1524` vs `roundfolk.ts:873-885` | Character height is `2.65 * scale` in the card path (`:309`) and `2.48 * scale` for name tags (`:1524`), while the roundfolk head tops out at ~`2.11 * scale` -> name tags float 0.2-0.4 units above heads and cast scale differs ~25% between render paths |

Note: there is **no `useFrame`** in the engine (grep returns zero hits) - animation is frame-index driven, which is the correct Remotion pattern. There is also **no `<Sequence>`/`<Series>`**; `EpisodePlayer` uses a single continuous timeline with an `activeShot` lookup, and coverage is correct (`:1977-1987` clamps shot 0 to frame 0 and extends the last shot to `total_frames`), so there is no tail gap *inside* the player. The truncation lives entirely in the backend (section 1.1).

---

## 2. Broken tags & string leaks

### 2.1 `{next_num}` and other brace placeholders

- `backend/app/layers/story.py:299` - **the primary leak.** An f-string containing `({{next_num}}={...})` renders as the literal text `{next_num}` inside a prompt line that says "MUST end with this exact resolved CTA line". The model is handed a raw placeholder and told it is exact.
- `backend/app/layers/story.py:305` - a plain string injecting `{next_num}` again ("Do NOT print a literal {next_num} placeholder").
- `backend/app/layers/script_quality.py:889` - `resolved = template.replace("{next_num}", str(next_number)) if next_number is not None else template`. Two defects: (a) it is the **only** substitution in the repo - no `{nextnum}`, `{next_num }`, `{N}`, `{ep}`, `{law_no}`; (b) when no episode number parses, it returns the template **still containing `{next_num}`** and every consumer stores it as "resolved".
- Consumers of that unresolved value: `backend/app/layers/story.py:261`, `:453`, `:1041`, `backend/app/layers/tts_export.py:529`.
- `backend/app/layers/script_quality.py:586` - the CTA template is injected into the **hooks** prompt unresolved, so `{next_num}` is guaranteed in prompts on the default channel.
- `backend/app/layers/story.py:117,131` - the guard only recognises the exact token `"{next_num}"` and only on the **final** scene. Scene 1 (via `chosen_hook`, injected at `:319`) and any mid-scene placeholder pass through untouched.
- `backend/app/api/routes/studio.py:1140-1166` - `GET .../tts-script` returns `resolved_cta`, so a literal `{next_num}` is rendered in the Layer 02 UI.
- Stray comment syntax inside a JSON example given to the model: `backend/app/layers/story.py:364`, `:387` (`/* ... */` in JSON) - produces malformed JSON replies.
- Unescaped interpolation into JSON string literals: `backend/app/layers/story.py:932-950` - a `"` in the hook breaks the example payload.

### 2.2 Devanagari leaking into Romanized Hinglish

There is **no** Devanagari gate anywhere in Layer 01. The only Devanagari-aware code is a font choice and a TTS-only prefix strip.

- `backend/app/layers/story.py:74` - `_ANCHOR_LABEL_RE` **matches Devanagari** (`लॉ`/`दिन`/`एपिसोड`), and `:87` returns it as `anchor_label`.
- `backend/app/layers/story.py:119-127` - that label is concatenated onto a Romanized line: `f"{anchor_label} ka yahi sach hai."` -> `"लॉ 8 ka yahi sach hai."` in the final scene's voiceover.
- `backend/app/layers/story.py:90-99` - `_anchor_present` explicitly **accepts** Devanagari forms, so the leak is treated as valid and never repaired.
- `backend/app/layers/script_quality.py:850-857` - `_EPISODE_NUMBER_RE` is ASCII-only while its own docstring (`:857`) claims Devanagari support. Same topic -> `episode_number=None` -> CTA silently dropped (`story.py:118`). The two regexes disagree about identical input.
- `backend/app/layers/script_quality.py:646-693`, `:1125-1162` - `humanize_text` is a Devanagari **producer**: `_BOOKISH_REPLACEMENTS` maps Devanagari->Devanagari. Asserted by `backend/tests/test_script_quality.py:211`. That text is the normal input to `/api/script/from-raw`, which does not check script.
- Devanagari survives into **captions**: `backend/app/engines/remotion_3d/renderer.py:567-574` (`shot_words = [dict(w) for w in candidates]`) and `:578-579` (`out.extend(pool)`) extend the word list with raw Whisper text. The comment at `:545-548` says Devanagari "must never leak into captions" - true only on the `len(candidates) == len(tokens)` branch (`:549`).
- Devanagari survives into the **thumbnail**: `backend/app/layers/thumbnail.py:28-33` detects it and swaps in a Devanagari font (renders instead of rejecting) with no warning.
- Devanagari survives into **social captions**: `backend/app/layers/publish.py:16-75` applies only `strip_ai_slop` to every caption field.

### 2.3 Stray JSX / speaker tags

- `backend/app/layers/story.py:144-147` - `_SPEAKER_PREFIX_RE` is a **colon-only** alternation of `narrator|boss|bunty|coworker|manager|colleague|character N`. It cannot match `<Speaker1>`, `[Boss]`, `<Narrator>` or `<Scene>`; names like `Rahul:` / `Priya:` also survive.
- `backend/app/layers/story.py:342` - the prompt bans only the `Boss:` colon form; no rule against `<...>`/`[...]`.
- `backend/app/layers/story.py:463-470`, `:708` - bracket/colon regexes are ASCII-only (`[A-Za-z]`), so `[बॉस]` or `<Speaker1>` fails to match and the whole line is appended verbatim to the voiceover.
- `backend/app/layers/story.py:172-217` - `_clean_voiceover` / `strip_ai_slop` do em-dash, quote and cliche cleanup only. **No** `{...}` strip, **no** `<...>`/`[...]` strip, **no** Devanagari strip. This is the last line of defence and it covers none of the four leak classes.
- `backend/app/layers/story.py:435-438` - `_clean_voiceover` is called in exactly one place (`generate_storyboard`). It is never called from `parse_raw_script_to_storyboard` (`:852-1046`) or from `studio.py`.
- `backend/app/layers/script_quality.py:1122`, `:1161` - `humanize_text` re-attaches `[Bracket]`/`Word:` prefixes verbatim; there is no `<Tag>` branch.
- `backend/app/api/routes/studio.py:1093-1107` - `/jobs/{id}/import-script` is the worst funnel: one raw line = one scene, `"voiceover": line` verbatim, `"speaker": "narrator"` hardcoded, `"chapter": f"SCENE {i+1}"` (a generic label its own prompt forbids at `story.py:347`). `[Boss]`, `<Speaker1>`, `{next_num}` and Devanagari all reach `script.json` untouched.
- `backend/app/api/routes/studio.py:338-363` - `_normalize_scenes` is the single funnel for **every** scene write (defaults + duration only). No sanitization at all.
- `backend/app/api/routes/studio.py` imports `story` but never imports or calls `strip_ai_slop` / `_clean_voiceover` anywhere in the module.
- `backend/app/layers/story.py:498-503` - an unrecognised speaker label is coerced to `coworker` with the raw label kept as the display name; `re.sub(r"[^a-z]", "", ...)` deletes all Devanagari, so `key == ""`.
- `backend/app/engines/remotion_3d/schema.py:1084-1131` - `lint_and_repair_storyboard` is the last hook before props are written and has **no** language/placeholder/tag lint; its `_warn` list (`:1128-1130`) covers only 3D staging.

### 2.4 Em dash contradiction

- `backend/app/layers/laws_of_power.py:21,33,73,77,85,110,134,170,194` - law titles/principles contain em dashes, injected verbatim at `:224`, in the same prompt that bans em dashes (`story.py:253`, `:341`) and that `strip_ai_slop` (`story.py:207`) rewrites.
- `backend/app/layers/laws_of_power.py:222-228` - the constraint wrapper itself uses em dashes.
- `backend/app/layers/laws_of_power.py:219-220` - an out-of-range law returns `""`, and `story.py:289-291` injects it silently, so the "HARD CONSTRAINT" block disappears with no warning.

---

## 3. Duplicate / overlapping UI controls

### 3.1 "Paste My Script" tab vs "Import Custom Script" modal (the headline duplicate)

Two independent front doors to the same `scenes` state, with **opposite** dirty semantics and **incompatible** input formats.

**Tab:**
- Toggle + button: `frontend/src/components/StudioWorkspace.tsx:3861-3876` (`setStoryMode("paste")`)
- State: `:520` `storyMode`, `:524` `rawScript`
- Textarea: `:4004-4015` (hint at `:4006` says `Narrator: / Boss: / Bunty: / Coworker:`)
- Handler: `handleParseRawScript` `:1628-1678` -> `api.parseRawScript` `:1641-1652` -> `POST /api/script/from-raw` (`frontend/src/api/client.ts:1356-1365`)
- Writes: `setScenes` `:1654`, `setScriptTitle` `:1655`, `setTopic` `:1656`, `setScenesDirty(false)` `:1662`
- CTA button: `:4169` "Break Into Storyboard"

**Modal:**
- Trigger: `:4289-4291` (rendered in the always-visible storyboard card header, so it is reachable in **both** story modes)
- State: `:549-551` `showImportScriptModal` / `importScriptText` / `importScriptBusy`
- Modal body: `:4377-4458`; tag syntax sample `:4423-4429` (`[narrator] ...`), textarea `:4430-4447`
- Handler: `handleImportScript` `:1832-1856` -> `api.importScript` `:1837-1841` -> `POST /api/studio/jobs/{jobId}/import-script` (`client.ts:1372-1377`)
- Writes: `setScenes` `:1843`, `setScriptTitle` `:1844`, `setThumbnailText` `:1845`, `setScenesDirty(true)` `:1846`

**Why this is a real bug, not just redundancy**
1. Same target state, two writers (`setScenes` at `:1654` and `:1843`).
2. `:1662` marks clean, `:1846` marks dirty for a script the server already persisted -> the Modal leaves the app permanently "dirty", so `persistScriptIfNeeded` re-PUTs and the Layer-02 refresh effect gated on `!scenesDirty` (`:1407-1412`) never fires.
3. Input grammars disagree: `Narrator:` (`:4006`) vs `[narrator]` (`:4424-4428`). The backend importer at `backend/app/api/routes/studio.py:1093-1107` splits **one line = one scene** and hardcodes `speaker: "narrator"`, so `[Boss]` tags are *not* parsed as speakers - they become literal text in the voiceover (see 2.3).
4. `handleImportScript` calls `ensureDraftJob()` at `:1834`, **before** `setImportScriptBusy(true)` at `:1835` and **outside** the `try` (`:1835-1856`) -> a rejected job creation is an unhandled promise rejection and the modal silently does nothing.
5. Three separate close affordances in one small modal: backdrop `:4388`, `✕` `:4406-4418`, `Cancel` `:4449`.

### 3.2 Channel-switch polling snap-back

The channel selector reverts within one poll tick because the 3 s job poll replaces `activeJob` identity and a hydration effect unconditionally rewrites `channelId`.

| Step | Location |
|---|---|
| Poll | `frontend/src/context/StudioContext.tsx:271` `setInterval(refreshJobs, 3000)` |
| Poll replaces array + objects | `frontend/src/context/StudioContext.tsx:180-182` (`setJobs(list)`) |
| Derived object | `frontend/src/components/StudioWorkspace.tsx:954-957` (`activeJob` useMemo) |
| **Snap-back setter** | `frontend/src/components/StudioWorkspace.tsx:1131-1134` -> `if (activeJob.channel_id) setChannelId(activeJob.channel_id)` with deps `[activeJob]` at `:1198` |
| Topbar switch | `:3356-3365` (`setChannelId(next)`) |
| Sidebar switch | `:1016-1026` (`setChannelId(activeChannel)`, `eslint-disable` at `:1025`) |
| Job channel PATCH | `:3181-3182` (response discarded) |

Mechanism: switch (`:3363` or `:1019`) -> user sees new channel briefly -> <=3 s later `setJobs` gives `activeJob` a new identity -> `:1134` overwrites `channelId` from the job -> UI snaps back. There is no optimistic/pending guard, and `:1018` and `:1134` both write `channelId` in the same commit, so `:1134` always wins while a job is loaded.

Aggravators:
- `frontend/src/api/client.ts:1227-1241` - `req()` has no timeout, no `AbortController`, no sequence guard, so overlapping 3 s polls can resolve out of order and re-apply stale data.
- `:3181` throws away the updated job returned by `client.ts:1307`; correctness relies entirely on the next poll.
- Same effect clobbers `scriptStyle` (`:1137-1138`) and `ctaTemplate` (`:1139-1140`) every 3 s, so the Layer-01 "Script Style" (`:4022-4032`) and "Custom CTA" (`:4035-4040`) inputs reset under the user.
- Second snap-back: `:1124-1128` auto-adopts `latestJob` (`jobs[0]`) when `studioJobId` is empty, so "New Draft" (`resetDraft` `:1265-1309`) is immediately replaced by any running job.
- Channel option lists omit `chitraverse`: `:3214` and `:3367` are hardcoded `["chupchaap","deadlock","clipper"]` while `ChannelId` (`client.ts:1`) and `CHANNEL_LIST` (`frontend/src/context/ChannelContext.tsx:41-47`) include it -> chitraverse is unreachable from Studio.
- Two independent "current job" pointers: `studioJobId` (`:514`, persisted at `:989-995`) vs `activeJobId` (`frontend/src/context/StudioContext.tsx:86`, persisted at `:282-292`). Toast actions update the context pointer (`StudioContext.tsx:161`) which StudioWorkspace ignores.

### 3.3 Other duplicated controls / fields / state

- **`SceneCard` declared inside `StudioWorkspace`** at `:1858-2094` -> new component type every render -> every scene editor remounts on each keystroke, losing focus. Rendered at `:4329-4346`.
- **Duplicate SEO buttons, same handler + same disabled expr:** `:5907-5913` ("Regenerate SEO") and `:5915-5920` ("Generate SEO & Captions"), both `onClick={handleGenerateSeo}`.
- **Duplicate `quality` toggle, same state:** `:3458-3459` and `:5754-5755`. **Duplicate render CTA:** `:5786` ("Queue Render 2D/3D Video") vs `:5795` ("Queue Render - Farm").
- **Two hooks systems with different score scales:** `hooks` (`:539`, card `:4177-4210`, `/100`) vs `scoredHooks` (`:540`, card `:4212-4242`, `/10`, buttons at `:3912-3914` and `:3994-3996`). `lockScoredHook` (`:1572-1581`) rewrites scene 1; the plain hook card only sets `chosenHook` (`:4196`).
- **Hook/humanize button blocks rendered twice**, identical: `:3911-3920` and `:3993-4002`.
- **Per-scene fields duplicated across Layer 01 and Layer 02**, all through the same `updateScene` (`:1697-1726`): voiceover `:2054-2072` vs `:4677-4681`; speaker `:1955-1965` vs `:4685-4694`; emotion `:1967-1977` vs `:4698-4707`.
- **Two voice-engine pickers with mismatched enums:** `ttsEngine` (`:567`, options `:4484-4501` = `edge|elevenlabs|sarvam|google_ai_studio`) vs `autoVoiceEngine` (`:697`, options `:3615-3625` = `edge_tts|...`). Payloads diverge (`:851` `voice_engine` vs `:2109` `tts_engine`); `client.ts:898` accepts both.
- **Two caption-style pickers:** `autoCaptionFont`/`autoCaptionAnim` (`:3626-3651`) vs `caption.fontFamily`/`caption.style` (`:5690-5715`), with `:1006` force-writing the channel font.
- **Two duration controls + two derived values:** target slider `:3938-3947` (`duration` `:532`), per-scene number `:1992-2000` (`sc.duration`), `voiceDuration` pill `:4543-4546`. `ensureDraftJob` uses `duration` (`:1348`) but `Math.max(4, scenes.length || sceneCount)` (`:1349`) ignores `sceneCount`.
- **Two custom-video dropzones + two file inputs, same handler:** `:4786-4809` vs `:5943-5968` (refs `:636-639`).
- **Three places preview "the final video":** `:4814-4821`, `:5608-5631`, `:5972-5979`.
- **`thumbnailText` edited in three places:** `:4316-4323`, `:5820-5828`, plus server writes at `:1607-1610`, `:1845`, `:3059`.
- **Duplicate clipboard helpers:** `copyTextToClipboard` `:1414-1437` and `copyText` `:3267-3276`.
- **Duplicate `CHAPTER_PRESETS`:** `:553-562` and an inline copy in `getSmartDefaults` `:1738-1747`.
- **Duplicate hydration paths with divergent coverage:** effect `:1131-1198` vs `loadJobIntoStudio` `:1200-1263`. Neither resets `ytShortsTitle/Desc/Tags/Hashtags` (`:653-656`) or `igReelsFirstLine/Caption/Hashtags/AudioName/CoverText` (`:661-665`), so Layer 05 shows the previous episode's copy which `currentPack()` (`:3112-3155`) then publishes.
- **`manualDurationOverrides` (`:548`) keyed by array index**, never remapped by `insertSceneBelow` (`:1778-1801`), `moveSceneUp/Down` (`:1803-1821`), `deleteScene` (`:1823-1830`) -> overrides attach to the wrong scene after reordering. `:1714-1715` also calls a setter from inside a `setScenes` updater (impure, double-invoked under StrictMode).
- **Duplicate client methods:** `uploadCustomVideo` (`client.ts:1512-1517`) and `uploadJobVideo` (`client.ts:1927-1937`) both `POST /video/upload`; `uploadJobVideo` has no caller.
- **Leaky polling / no cleanup:**
  - `:778-802` - the `if (batchStatus.running === 0) return;` early-return (`:795`) leaves the 2.5 s interval alive forever after completion.
  - `:3514-3542` - the Cel-Anime render loop lives inside an `onClick`, polls every 400 ms with no cancellation and no unmount guard.
  - `:2899-2908` - optimistic render-queue append immediately overwritten by `refreshRenderQueue()`.
  - `:1797` and `:3272` - `setTimeout` with no cleanup (the former also uses `document.querySelector` instead of a ref).
  - `:820-829` - re-initialises `celShots` and clears `celJobId` whenever `celKaands` identity changes, destroying uploaded shot frames.
  - `:1407-1412` and `:1016-1026` - `eslint-disable`d dep arrays with omitted dependencies.
- **Dead UI code in the same file:** `handleRenderVideo` `:2798-2839` (never referenced; the only `api.layer3Render` caller), `CaptionSample` `:168-258`, `captionPlacement` `:161-165`, `DEFAULT_ON_AGENT_NAMES` `:364-370`, `CARTOON_3D_SET_OPTIONS` `:394-397`, `words` state `:573` (write-only), `isCartoon3DActive` prop `:952`/`:1861` (never used in the card body), `SceneCard` props `defaultSet` `:1879` and `setScenesDirty` `:1889` (never used), `localSkills` `:538` (dead whenever `selectedSkills` is passed at `:906`), `handleRenderQueueItemAction` `:756-767` ("Remove" at `:6470` hits the cancel endpoint).

---

## 4. Dead code & build errors

### 4.1 `backend/tmpdbg/` - already absent

`backend/tmpdbg/` **does not exist** in the working tree and has **no git history** (`git log --all -- backend/tmpdbg` returns nothing), so there is nothing to delete. `backend/` contains only `app/`, `tests/`, `output/`, `requirements.txt`, `__pycache__`, `.pytest_cache`.

Debug leftovers that *are* still in the tree (all untracked, `git status`):
- `scripts/fix_vo.py` - one-off Groq keyterm/loop-tail repair script (`detect_cuts_with_groq`, hardcoded timestamps); superseded by the `voice.py` alignment path
- `scripts/vo.wav` (202.65 s), `scripts/chitraverse_ep1_vo.wav` (63.98 s), `scripts/bed.wav` (65.00 s) - stray media
- `deadlock_ep/` - full episode artifact dump (`final.mp4`, `final (1..3).mp4`, `final_short.mp4`, `final_mix.wav`, Gemini PNGs, an `ElevenLabs_...mp3`)
- `colab/leviathon_final_t4_gpu_worker.ipynb` (adds to the deleted `colab/leviathon_unified_colab_gpu_worker (1).ipynb` already staged as `D`)

### 4.2 Unused / duplicate routes in `backend/app/api/routes/studio.py`

Three routes are registered twice under two prefixes; only the `/studio/...` variant is called by the UI:

| Duplicate pair | Line | Callers |
|---|---|---|
| `POST /studio/scripts/hooks` | `:750` | `frontend/src/api/client.ts:1342` |
| `POST /scripts/hooks` | `:751` | **none** (no frontend, no test) |
| `POST /studio/scripts/humanize` | `:767` | `client.ts:1346` |
| `POST /scripts/humanize` | `:768` | **none** |
| `GET /studio/jobs/{job_id}/tts-script` | `:1140` | `client.ts:1379` |
| `GET /jobs/{job_id}/tts-script` | `:1141` | only `backend/tests/test_tts_export_and_styles.py:379` |

`POST /hooks` (`:734`) vs `POST /studio/scripts/hooks` (`:750`) are two different hook engines with different score scales surfaced side by side in the UI (see 3.3).

`GET /render/stills/{filename}` (`:2852`) and `GET /jobs/{job_id}/stills/{filename}` (`:2862`) are **not** dead - their URLs are generated at `:2737` and `:2829` and consumed as `<img src>`.

`backend/app/api/routes/studio.py` also contains no `DELETE /jobs/{id}/frames`; the client method `clearFrames` (`frontend/src/api/client.ts:1591`) targets `DELETE /api/jobs/{id}/frames`, which is served by `backend/app/api/routes/editor.py:261` instead - fine, but it means the "frames" API surface is split across two route modules with no shared owner.

### 4.3 The 3 pre-existing TypeScript errors in `engines/remotion-3d`

`cd engines/remotion-3d; npx tsc --noEmit` -> **3 errors** (tsc exits 2):

```
src/engines/cartoon3d/props/glb/PropGLB.tsx(3,25): error TS2307: Cannot find module '@react-three/drei' or its corresponding type declarations.
src/engines/cartoon3d/sets/index.ts(2,35): error TS2306: File 'src/engines/cartoon3d/sets/DesertedClassroom.tsx' is not a module.
src/engines/cartoon3d/sets/TrainCoach.tsx(3,41): error TS2306: File 'src/engines/cartoon3d/props/procedural/index.tsx' is not a module.
```

Root causes:

| # | File:line | Cause |
|---|---|---|
| 1 | `engines/remotion-3d/src/engines/cartoon3d/props/glb/PropGLB.tsx:3` | `import { useGLTF } from "@react-three/drei"` but `@react-three/drei` is **not** in `engines/remotion-3d/package.json` (deps are only `@remotion/cli`, `@remotion/three`, `@react-three/fiber`, `@react-three/postprocessing`, `remotion`, `three`). `PropGLB.tsx` is also an **orphan module** - nothing imports it - so it is pure dead code that only exists to break the typecheck |
| 2 | `engines/remotion-3d/src/engines/cartoon3d/sets/index.ts:2` | `DesertedClassroom.tsx` is a **0-byte file**. No export exists, so `SET_REGISTRY["deserted-classroom"]` (`:8`) is `undefined` |
| 3 | `engines/remotion-3d/src/engines/cartoon3d/sets/TrainCoach.tsx:3` | imports `OverheadPipe, TrainSeat` from `props/procedural/index.tsx`, also a **0-byte file** |

Both empty files are the two members of `SET_REGISTRY` (`sets/index.ts:7-10`), and that registry is reachable code - `EpisodePlayer.tsx:39` imports `getSetComponent` and calls it at `:1675`. Because the registry has no entry for any real set id, `getSetComponent` returns `null` and the shot silently falls back to `buildSet(...)` (`:1676-1677`). These are truncated/unfinished writes, not lint noise.

Note: `docs/V3_TEST_REPORT.md` ("Remotion 3D Typecheck ... PASS, Exit code 0") no longer holds on this checkout.

### 4.4 Dead code inside `engines/remotion-3d`

- `engines/remotion-3d/src/engines/cartoon3d/props/glb/PropGLB.tsx:15` - `PropGLB` exported, imported by nobody. It is also the only consumer of the missing `@react-three/drei`.
- `engines/remotion-3d/src/engines/cartoon3d/sets/index.ts:7-14` - `SET_REGISTRY` only contains `"deserted-classroom"` and `"train-coach"` (both backed by 0-byte modules), while every real blueprint set id is one of `office_interior | indian_street_view | town_river | city_street | park_hill | lab_interior | stage_plaza` (`sets.ts:10-60`). `getSetComponent` therefore returns `null` for every actual shot, so the whole `RegistrySet` branch in `EpisodePlayer.tsx:1675-1679` is unreachable.
- `engines/remotion-3d/src/EpisodePlayer.tsx:262-331` - the whole `ActorCard` / `flat_card` render path. It is only reachable when `blueprint.style === "flat_card"` (`:1843`), a value no backend code emits (`backend/**/*.py` only produces `roundfolk_3d` and clipper styles). This orphans most of `actors.ts`.
- `engines/remotion-3d/src/EpisodePlayer.tsx:352` - `FONT_FAMILIES` exported, never imported.
- `engines/remotion-3d/src/actors.ts:40-51` - `WARDROBE_OUTFIT_STYLES`, `WARDROBE_HAIR_STYLES`, `WARDROBE_ACCESSORIES` declared, zero importers. `:32` `blinkAt` exported but only used at `:107`.
- `engines/remotion-3d/src/sets.ts:674-687` - `PROP_KEYS` / `PropKey` declared, zero importers. `:274` `buildSkyDome`, `:732` `buildProceduralProp`, `:693` `SPRITE_PROP_RE` are exported but only used inside the same file.
- `engines/remotion-3d/src/types.ts:174` - `normalizeAspectRatio` declared, never called (`dimensionsForAspect` at `:178` is the one used).
- `engines/remotion-3d/src/types.ts:56-82,195` - the whole HUD block (`HudStatusPill`, `OpeningVoteCard`, `EndingPollCard`, `HudConfig`) plus `blueprint.hud_config` (`:195`) are typed but never read by the engine (`EpisodePlayer` only renders `shot.hud_badge`), and the backend never produces `hud_config`. Feature declared, unimplemented.
- `engines/remotion-3d/src/types.ts` - `ShotSpec` fields accepted by the backend validator but ignored by the player: `dof_blur_px` (`:117`), `xfade` (`:118`), `foreground_prop` (`:121`), `crowd_mode` (`:123`), `lighting_mode` (`:134`), `pov_action` (`:135`), `camera_shake` (`:136`, the player uses `fxConfig.impactShake`), `speaker_role` (`:137`), `set_sign_text` (`:138`). `backend/app/engines/remotion_3d/schema.py:34-38` validates all of them, so the API accepts values that can never render.
- `engines/remotion-3d/src/types.ts:131` - `text_position?: TextPosition | "top" | "center"` is redundant: `TextPosition` (`:97`) is already `"top" | "center"`.
- `engines/remotion-3d/src/types.ts:36-38` - `"card_3d"` and `"pov_toon_3d"` are members of `VisualStyle` and accepted by `schema.py:29-32`, but `EpisodePlayer` branches on `"flat_card"` (not a member of `VisualStyle`) and has no POV path -> both silently render roundfolk.

### 4.5 Cross-reference

The 3D/uniform/runtime bugs that matter at render time (per-frame rig rebuild, no-op dispose, prop leak on cut, `visual_insert` early unmount, `dramatic_dim` exposure leak, GLB without `delayRender`, fps-coupled constants) are itemised with line numbers in **section 1.3** instead of being repeated here. The remaining structural 3D issues:

- `engines/remotion-3d/src/sets.ts:658-666` - `buildSet` caches a base graph and returns `base.clone(true)` on every call; the previous clone is never disposed when `EpisodePlayer.tsx:1676-1679` recomputes.
- `engines/remotion-3d/src/sets.ts:641-653` - the final `else` of `buildSetUncached` renders a plaza. An unknown or typo'd `set_id` silently renders the wrong world instead of erroring.
- `engines/remotion-3d/src/sets.ts:221-222` - `addStreetLamp` uses `light === "golden" ? "#ffd27a" : "#fff8e8"`, so a `night` scene gets the same warm-white bulb as `day`.
- `engines/remotion-3d/src/sets.ts:463` vs `:471` - asphalt at `y=0` and the cross-road at `y=0.008` overlap over `x in [-4.8, 4.8], z in [-13.3, -5.7]` -> the only coplanar z-fighting candidate found (zebra/dash planes at 0.016/0.018 do not overlap).
- `engines/remotion-3d/src/roundfolk.ts:643-680` - layered arm actions (`point`/`wave`/`shrug`/`crossed_arms`/`typing`) are overwritten by the `isSpeaking` talk branch because it runs last, so a character who is both pointing and talking never points.
- `engines/remotion-3d/src/roundfolk.ts:84-109` - `hat: "none"` is a valid `VALID_HAIR_STYLES` entry, so it returns `"none"` and the `ROLE_HAIR` / `ROLE_HAIR_COLORS` tables (`:22-36`) are unreachable; the backend always writes `hair_style` (`schema.py:503-505`).
- `engines/remotion-3d/src/actors.ts:52-58` vs `:82` - `makeOutfit` accepts `hairColor`/`accentColor` but the only caller (`EpisodePlayer.tsx:278`) passes three args, so the card path ignores them while `roundfolk.ts:105-129` honours them -> wardrobe drift between the two render paths.
- `engines/remotion-3d/src/actors.ts:60` vs `roundfolk.ts:96-98` - `hat` is a hat whitelist in one file and a `HairStyle` in the other. A cast with `hat: "curly"` is rejected by `actors.ts` and accepted by `roundfolk.ts`.

---

## 5. Suggested fix order (not applied)

**Length / audio sync (the 0:43 bug)**
1. `backend/app/api/routes/studio.py:1334` - default `trim_pauses` to `False`, or make it a visible opt-in; never trim by default on a narrated master.
2. `backend/app/engines/remotion_3d/renderer.py:277,285` - stop using `total_frames/fps` as the audio ceiling: probe the master, and if it exceeds the blueprint, grow `total_frames` instead of `-t`-trimming.
3. `backend/app/engines/remotion_3d/renderer.py:678-679` - take the `max()` across all audio candidates instead of `break`ing on the first.
4. `backend/app/engines/remotion_3d/renderer.py:893-901` + `backend/app/pipeline.py:258` - make `render_from_props` re-probe and re-sync, or refuse to render when `mix.wav` and `voice_master.wav` disagree.
5. `backend/app/engines/remotion_3d/qa.py:122` - hard-fail when `|mp4_duration - master_wav_duration| > 0.75 s`.
6. `backend/app/api/routes/studio.py:1425-1426` - stop swallowing the re-sync exception while returning `ok: true`.

**Strings / tags**
7. `backend/app/layers/story.py:299,305` + `backend/app/layers/script_quality.py:889` - remove the literal `{next_num}` from prompts and scrub all `\{...\}` placeholders before persisting.
8. Add one shared sanitizer (placeholder + `<tag>`/`[tag]` + Devanagari) called from `story.py:438`, `studio.py:338`, and `renderer.py:604`.

**UI**
9. `frontend/src/components/StudioWorkspace.tsx:1131-1134` - hydrate `channelId` only when `activeJob.id` changes, not on every poll.
10. Collapse the two script-import entry points (`:3875`/`:4008` vs `:4289`/`:4430`) into one.
11. Move `SceneCard` (`:1858-2094`) out of `StudioWorkspace` so it stops remounting on every keystroke.

**Remotion 3D (render cost first)**
12. `engines/remotion-3d/src/roundfolk.ts:1125-1126` - drop `frame`/`localFrame` from the rig `useMemo` deps and animate the existing objects instead of rebuilding them.
13. `engines/remotion-3d/src/EpisodePlayer.tsx:1708-1808` - add `dispose()` for the outgoing `propPlacements`.
14. `engines/remotion-3d/src/EpisodePlayer.tsx:975-982` - fix the `visual_insert` fade-out (feed elapsed frames since fade start, not the absolute index).

**Build**
15. Delete `engines/remotion-3d/src/engines/cartoon3d/props/glb/PropGLB.tsx`, fill in or delete the two 0-byte modules (`sets/DesertedClassroom.tsx`, `props/procedural/index.tsx`).

---

*No source file was edited during this audit. Only this `AUDIT.md` was created, and no git write command was run.*
