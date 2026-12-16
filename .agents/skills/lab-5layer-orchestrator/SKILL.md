---
name: lab-5layer-orchestrator
description: Master state machine for producing one vertical 9:16 Short inside lab/episodes/<style>/<ep_id>/. Orchestrates the 5-layer pipeline: L1 (Story & Script) invokes insta-hook-lab to write script.json + tts_devanagari.txt and HARD STOPS waiting for human voice.mp3; L2 (Voice & Alignment) runs prepare_audio.py to produce voice_clean.mp3 + words.json; L3 (Direct & Blueprint) routes to selected style-* skill to generate render_props.json, validates JSON schema, runs npx tsc --noEmit; L4 (Remote GPU Render & QA) routes to gpu-render-bridge via dispatch_gpu.py, downloads final.mp4, verifies zero 5-band tile flicker + ffprobe pass; L5 (Publish Pack & Scorecard) generates publish_pack.md via insta-hook-lab and registers episode via log_experiment.py register. Enforces pinned model routing table.
---

# Lab 5-Layer Orchestrator

**Trigger**: User says "start episode" or "run 5-layer pipeline" for a new episode in `lab/episodes/<style>/<ep_id>/`.

**Negative triggers**: Do NOT use for reverse-engineering styles, GPU-only dispatches, or publish-only tasks — use `style-reverse-engineer`, `gpu-render-bridge`, or `insta-hook-lab` directly instead.

## Pinned Model Routing Table (Mandatory)

| Layer / Task | Model | Notes |
|---|---|---|
| L1: Hooks, Devanagari scripts, 3-clip vision (`contact_sheet.png`), planning | **Gemini 4 Hydrogen** | Medium model; required for visual analysis |
| L3: JSON/Python CLIs, directing, debugging, coding | **gemini-3.8-flash** | Fast, reliable structured output |
| L3 alt / TSX/React components | **glm-5.3-flash** | #2 coder for Remotion TSX |
| Heavy fallback / complex reasoning | **qwen3.5-397b** / **nemotron-3-ultra-550b** | Only when above fail |

**Banned**: `auto`, `kilo-auto`, `gpt-oss-safeguard-20b` — never route to these.

## Episode Folder Contract

Every episode lives at `lab/episodes/<style>/<ep_id>/` with:
```
script.json           # L1: Romanized Hinglish captions + visual beats
tts_devanagari.txt    # L1: Pure Devanagari Hinglish spoken script (COPY-READY)
voice.mp3             # L2: Human-dropped raw VO (pause gate)
voice_clean.mp3       # L2: FFmpeg silenceremove + loudnorm
words.json            # L2: Groq Whisper word-level timestamps
render_props.json     # L3: Engine-ready EpisodeBlueprint
final.mp4             # L4: Rendered 1080x1920 vertical short (QA'd)
publish_pack.md       # L5: Title, hooks, description, hashtags, comment bait
meta.json             # L1-L5: Episode state, style ID, job ID, QA, metrics
```

## Layer 01 — Story & Script (Hard Stop)

1. Invoke `insta-hook-lab` → generates 3 hooks, selects winner, writes `script.json` + `tts_devanagari.txt`.
2. **Print `tts_devanagari.txt` in a fenced code block** (copy-ready for human TTS).
3. **HARD STOP** — wait for user to drop `voice.mp3` or provide file path.

## Layer 02 — Voice & Alignment

On user confirmation:
```powershell
$env:PYTHONUTF8="1"; uv run python lab/scripts/prepare_audio.py --episode-dir lab/episodes/<style>/<ep_id>
```
Verify outputs: `voice_clean.mp3` exists, `words.json` has zero dropout (every script word aligned).

## Layer 03 — Direct & Blueprint

1. Route to style skill (`style-remotion-3d`, `style-2d-chaipter`, `style-cel-anime`) → generates `render_props.json`.
2. Validate `render_props.json` against `backend/app/engines/remotion_3d/schema.py` (EpisodeBlueprint).
3. Run TypeScript check:
```powershell
cd engines/remotion-3d; npx tsc --noEmit
```

## Layer 04 — Remote GPU Render & QA

Route to `gpu-render-bridge` (uses `dispatch_gpu.py`):
```powershell
$env:PYTHONUTF8="1"; uv run python lab/scripts/dispatch_gpu.py --episode-dir lab/episodes/<style>/<ep_id> --engine remotion-3d
```
- Checks `lab/.vm_url` or `COLAB_VM_URL`.
- Enforces zero-flicker flags: `--gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png`.
- Downloads `final.mp4`.
- Runs 5-band tile-flicker QA + `ffprobe` pass.
- Retries once on transient Cloudflare/DNS drops.

## Layer 05 — Publish Pack & Scorecard

1. Invoke `insta-hook-lab` → generates `publish_pack.md` (YouTube Shorts title, tags, description, IG Reels caption, comment bait).
2. Register experiment:
```powershell
$env:PYTHONUTF8="1"; uv run python lab/scripts/log_experiment.py register --episode-id <ep_id> --episode-dir lab/episodes/<style>/<ep_id> --channel chupchaap --style <style> --hook-type <hook_type>
```

## Usage

```text
User: "start episode chupchaap ep01"
Agent: Runs L1, prints tts_devanagari.txt, HARD STOPS
User: drops voice.mp3 or gives path
Agent: Runs L2 → L3 → L4 → L5, prints publish_pack.md
```