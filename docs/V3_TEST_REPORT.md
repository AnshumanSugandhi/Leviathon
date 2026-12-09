# Leviathon Studio v3.0 — Release Readiness Report

**Branch:** `feat/leviathon-studio-v3`  
**Audit Date:** 2026-12-09  
**Test Suite:** [`backend/tests/test_v3_e2e.py`](../backend/tests/test_v3_e2e.py)  
**Verdict:** **GO** for merging `feat/leviathon-studio-v3` into `main` as `v3.0.0` (conditional on completing the manual external-OAuth/live-API checks below and approving commit of the 2 bug fixes found during this audit).

---

## 1. Automated Verification Summary

All 9 pipeline stages passed inside an isolated `tmp_path` filesystem (`settings.data_dir` patched, in-memory stores isolated, `data/` untouched) using real FFmpeg/FFprobe media synthesis & QA checks alongside mocked external LLM/ASR/Social network calls.

| Stage / Check | Scope Verified | Status | Notes |
| --- | --- | --- | --- |
| **Stage 1 · Channels & v3 Hygiene** | `GET /api/channels` (`chupchaap`, `deadlock`, `clipper`), removal of `/api/voices`, intact `colab.py` + `colab_client.py` | **PASS** | `/api/voices` returns `404` |
| **Stage 2 · Verbatim Storyboard & Hook Dedupe** | 12-line `[Viraj]/[Bunty]/[Rohan]/[Boss]` `parse_raw_script_to_storyboard` with partial mocked LLM | **PASS** | 100% word preservation, zero `—`, `Rohan` → `coworker` name, duplicate hook skipped |
| **Stage 3 · Custom VO & Overwrite Guard** | Synthetic WAV `POST /layer2-upload-vo` + `POST /layer2-voice` block | **PASS** | Returns `409` on Edge-TTS overwrite attempt; `voice_master.wav` preserved |
| **Stage 4 · Catalog, Cast Wardrobe & Director** | `GET /api/assets/catalog`, `POST/PUT/DELETE /api/assets/cast`, 6-cue `director_score`, multi-set variety, `<=7.0s` shots | **PASS** | Fixed `>7.0s` shot splitting in `schema.py` during audit |
| **Stage 5 · Beats, SFX, Still Gate & QA** | FFmpeg WAV/MP4, `detect_music_beats`, `synthesize_shot_sfx_track`, `check_rendered_animation`, `POST /api/render/still` | **PASS** | Valid 48kHz SFX WAV, QA `ok: True`, `404` on invalid `job_id`, `visual_style` forwarded |
| **Stage 6 · Frame Editor & Library Delete** | Per-channel `GET /api/jobs?channel_id=...`, `PUT /blueprint`, `DELETE /api/jobs/{id}` (`409` when `running`) | **PASS** | Clean folder deletion & isolation across all 3 channels |
| **Stage 7 · Viral Clipper & Persistence** | `GET /layouts`, `build_clip_ass` + PeakCut `.ttf` font check, `POST /analyze`, `GET /sessions` reload, `DELETE` | **PASS** | Fixed critical local-upload bug in `clipper/ingest.py` during audit |
| **Stage 8 · Upload Scheduler & OAuth Redirect** | OAuth `:5173/settings` redirect, `use_native_schedule=True` (`private` + `publishAt`), `_next_slot` `+4h`, `PUT/DELETE` | **PASS** | Redirects to `:5173`, never `:8765` |
| **Stage 9 · Skills Cap & Anti-Slop Copy** | `animation-director/SKILL.md` load, `compose_layer_instructions` `<=2800` chars, `strip_ai_slop` + `sanitize_publish_pack` | **PASS** | Composed prompt stays under `2,800` chars (`<3,000` target); em-dashes & clichés stripped |
| **Backend Compile Check** | `uv run python -m compileall backend` | **PASS** | Exit code `0` after all edits |
| **Remotion 3D Typecheck** | `Set-Location engines/remotion-3d; npm run typecheck` (`tsc --noEmit`) | **PASS** | Exit code `0` |
| **Frontend Build** | `Set-Location frontend; npm run build` (`tsc && vite build`) | **PASS** | `70` modules transformed, built in `3.33s` |

---

## 2. Bugs Caught & Fixed During Audit

1. **Viral Clipper Local Video Upload Failure (`backend/app/engines/clipper/ingest.py`):**
   - `ingest_local_video()` and `download_source_url()` previously called `probe()`, which returns only `duration`, `size`, and `streams` — not `has_audio`, `width`, or `height`.
   - As a result, `if ... not meta.get("has_audio")` rejected every valid uploaded `.mp4`/`.mkv`/`.mov` with `"Source video must contain valid video and audio tracks."`, and URL downloads fell back to hardcoded `1920x1080`.
   - **Fix:** Switched both functions to `media_info()` (from `backend/app/core/media.py`), validating `duration > 0.5`, `has_audio`, and `width > 0`.

2. **Shots Exceeding 7.0s Pacing Limit on Long Scenes (`backend/app/engines/remotion_3d/schema.py`):**
   - When a Layer 2 voiceover scene lasted `>7.0s` (e.g., `9.5s`), `validate_blueprint()` preserved a single contiguous shot longer than `7.0s` instead of splitting it.
   - **Fix:** Added an automatic pacing splitter in `validate_blueprint()` right after boundary snapping so any shot exceeding `7.0 * fps` frames is divided into balanced sub-shots (`<= 7.0s`) with varied cut camera presets (`dramatic_push`, `closeup_eyes`, `tracking_side`).

3. **Documentation Note on Anti-Slop Helper Symbol:**
   - The implemented copy-cleaning helper in `backend/app/layers/story.py` and `backend/app/layers/publish.py` is `strip_ai_slop()` (and `sanitize_publish_pack()`), rather than a function literally named `clean_human_copy`. Behavior matches the anti-slop spec (strips `—`, `–`, `--`, and AI cliché openers).

---

## 3. Manual Checks Recommended Before / After Merge

1. **Live Social OAuth & Tunnel Verification:**
   - Trigger live YouTube OAuth (`GET /api/publish/connect/youtube`) from `:5173/settings` and verify redirect back to `http://localhost:5173/settings?connected=youtube` populates `data/social/accounts.json`.
   - Trigger a live `Schedule for Later` YouTube Short (`use_native_schedule=True`) to confirm YouTube Studio reflects `Scheduled` visibility cleanly.
   - For Instagram Reels uploads (`local_queue` or immediate), verify a public HTTPS `PUBLIC_BASE_URL` tunnel (e.g., Cloudflare/ngrok) serves `/api/publish/pub/{token}` to Meta's Graph API crawler.
2. **Live Media / GPU End-to-End Smoke:**
   - Run one real end-to-end 3D render + 1 real Viral Clipper URL/MP4 render using `.env` keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `ELEVENLABS_API_KEY`) and confirm Chromium/Remotion rendering finishes cleanly.
   - Restart the running `:8765` backend process so the `clipper/ingest.py` and `remotion_3d/schema.py` fixes are active in the live daemon.

---

## 4. Verdict: **GO** (Pending Review & Commit)

- **Automated Backend E2E (`pytest`):** `9 passed in 8.75s` (zero failures, completely isolated in `tmp_path`).
- **Build & Type Checks:** `compileall backend`, `engines/remotion-3d` `tsc --noEmit`, and `frontend` `tsc && vite build` all exit `0`.
- Ready to commit `backend/app/engines/clipper/ingest.py`, `backend/app/engines/remotion_3d/schema.py`, `backend/tests/test_v3_e2e.py`, and `docs/V3_TEST_REPORT.md` once approved.
