# Leviathon API Reference

Leviathon exposes a FastAPI server (`leviathon/server.py`) that shares auth, jobs, and data with PeakCut's `studio/server.py`. All routes require the session-based user context (`ctx.uid()`); with `PEAKCUT_ACCOUNTS=0` there is one built-in owner.

## Base URL

```
http://127.0.0.1:8765   # default
```

## Authentication

Routes under `/api/` require a valid session cookie (`session`). When accounts are off, every request belongs to the built-in owner. Background jobs set their own user context via `ctx.as_user()`.

## Script & Layers

### POST /api/script
Generate a script + storyboard from a topic (Layer 1 entry).

**Body:**
```json
{
  "topic": "string (required, max 500 chars)",
  "duration": 60,
  "scenes": 8,
  "lang": "en",
  "aspect": "9:16",
  "chosen_hook": "string (max 160 chars)",
  "ai_model": "string (optional model override)",
  "video_skill": "string (optional skill id)",
  "notes": "string (max 300 chars)"
}
```

**Response:** job object (see `jobs.public()` shape).

---

### POST /api/layers/hooks
Generate 10 viral opening hooks for a topic.

**Body:** `{topic, aspect, count, lang, model_override, video_skill, visual_style, notes}`

**Response:** `{hooks:[{hook, angle, visual_hook, score, why_it_works}], model, provider, tokens}`

---

### POST /api/layers/{layer_id}/test
Smoke-test any routed layer (`hooks`, `story`, `seo`, `voice`, `visuals`, `thumbnail`).

**Path:** `layer_id` — one of `hooks`, `story`, `seo`, `voice`, `visuals`, `thumbnail`

**Response:** `{"ok": true, "layer": "...", ...}`

---

### GET /api/layers/config
Get current per-layer routing configuration.

**Response:** `{"layers": {layer_id: {mode, provider_id, provider, model, engine, voice, voice_style, style_preset, overlay_text, fallback}}}`

---

### PUT /api/layers/config
Save per-layer routing overrides (auto/manual mode, pinned provider/model).

**Body:** `{"layers": {...}}` or direct `{layer_id: {...}}`

**Response:** updated layers config

---

### POST /api/videos
Create and queue a Leviathon video-generation job (runs all 5 layers).

**Body:** same as `/api/script` plus `visual_engine`, `tts_provider`, `voice`, `voice_style`, `sfx_preset`, `captions`, `style`, `hook_text`, `post_accounts`, `post_now`, `custom_voice`, `ai_model`, `script` (pre-edited, optional)

**Response:** `jobs.public(job)` — job id, status, stage, progress, title, etc.

---

### PATCH /api/videos/{jid}
Edit a finished video's metadata (title, description, hashtags, hook, privacy).

**Body:** any of `{title, tagline, description, hook, privacy, hashtags:[...]}`

**Response:** `jobs.public(job)`

---

### POST /api/videos/{jid}/rerender
Re-burn captions/style/hook on an existing video without regenerating scenes.

**Body:** `{style, hook, captions, duration}`

---

### GET /api/videos/{jid}/scenes
List scene breakdown + asset URLs for a finished video.

**Response:** `{scenes:[{index, duration, asset_kind, asset_url, prompt}]}`

---

### POST /api/videos/{jid}/scene/{idx}
Regenerate a single scene's visual with a new prompt/engine/style.

**Body:** `{prompt, engine, visual_style, reassemble}`

---

### POST /api/videos/{jid}/voice
Re-synthesize all voiceover tracks for an existing video.

**Body:** `{tts_provider, voice, voice_style, sfx_preset, lang}`

---

### POST /api/videos/{jid}/seo
Run AI SEO optimizer on an existing video's metadata.

**Response:** `{tagline, title, description, hashtags, model, provider, tokens}`

---

### POST /api/videos/{jid}/thumbnail
Regenerate/restyle a High-CTR thumbnail for an existing video.

**Body:** `{title, prompt, headline, aspect, engine, overlay_text, accent_color, text_pos, font_scale, video_skill, reuse_raw}`

---

### DELETE /api/videos/{jid}
Delete a video job and its files.

**Response:** `{"ok": true}`

---

## AI & Media Providers

### GET /api/ai
Current primary AI provider settings (provider, models, base_url, has_key, key_hint).

### PUT /api/ai
Save primary AI provider: `{provider, models, base_url, key}`.

### DELETE /api/ai/key
Remove the primary AI key.

### POST /api/ai/models
List available models for a provider: `{provider, base_url, key}`.

### POST /api/ai/test
Test the primary AI connection.

---

### GET /api/media-gen
Current media generator settings (video/image/TTS providers, keys masked, has_key flags).

### PUT /api/media-gen
Save media generator settings: `{video_provider, video_key, video_model, image_provider, image_key, image_model, tts_provider, tts_key, tts_voice, tts_model, ...}`.

### POST /api/media-gen/test
Smoke-test the configured image/voice generator.

---

## AI Provider Pool (multi-provider backup)

### GET /api/ai-pool
List pool entries (id, role, provider, label, models, discovered, base_url, has_key, key_hint, enabled).

### POST /api/ai-pool
Add a provider entry: `{provider, base_url, key, models, id, auto_discover}`.

### POST /api/ai-pool/{pid}/promote
Move an entry to position 0 (primary).

### DELETE /api/ai-pool/{pid}
Remove a pool entry.

### POST /api/ai-pool/{pid}/test
Test a specific pool entry.

### POST /api/ai-pool/{pid}/discover
Auto-discover models for one entry.

### POST /api/ai-pool/discover-all
Sync model catalogs for all entries concurrently.

---

## Custom Voice Upload

### POST /api/voices/upload
Upload a custom voice file (mp3/wav/m4a) to use as script voiceover instead of TTS.

**FormData:** `file` (audio file)

**Response:** `{"ok": true, "path": "/abs/path/to/file.mp3", "name": "original.mp3"}`

The returned `path` is passed as `custom_voice` in `/api/videos` or stored in `draft.custom_voice` on the frontend Layer 3 page.

---

### GET /api/voices/sample/{voice_id}
Instant preview audio for a voice + style. Query params: `lang`, `voice_style`, `tts_provider`.

---

## Custom Skill Upload

### GET /api/skills
List built-in skills plus uploaded custom skills.

**Response:** `{"built_in": [...], "uploaded": [...]}`

Each skill: `{id, name, badge, desc, visual_style, visual_engine, voice_style, sfx_preset, caption_style, hook_banner, story_prompt}`.

---

### POST /api/skills/upload
Upload a `.md` skill definition file.

**FormData:** `file` (must end in `.md`)

**Response:** `{"ok": true, "skill": {...}}`

Uploaded skills are stored in memory and registered in `skills._SKILL_MAP` so the pipeline can find them during video creation. They appear in the Layer 3 skill grid alongside built-in skills.

**.md format (YAML frontmatter):**
```markdown
---
id: my_custom_skill
name: My Custom Studio
badge: Custom · 30fps
desc: My personal 2D production style.
visual_style: 3d_animation
visual_engine: skill_2d
voice_style: storyteller
sfx_preset: cinematic_sfx
caption_style: bounce
hook_banner: false
---
Your story blueprint prompt goes here. It guides the AI when generating scene
breakdowns for this skill.
```

## Style Playbook

### GET /api/styles/playbook
Return image + motion prompt playbook for one or all animation styles. Query: `?style_id=claymation`.

### POST /api/styles/playbook/rewrite
Rewrite a style's prompts for a new character/location.

**Body:** `{character, setting, style_id, props, model}`

---

## Watermark Removal (video + images)

### POST /api/items/{sid}/clean
Remove watermark from a video or image.

**Body:** `{preset, method, box, boxes, sync}`

Presets: `genie_br`, `bottom_right`, `bottom_left`, `top_right`, `top_left`, `bottom_bar`, `custom`
Methods: `smart`, `inpaint`, `delogo`, `crop`

### GET /api/items/{sid}/status
Job status + progress.

### GET /api/items/{sid}/video
Serve cleaned MP4 (video) or JPG/PNG (image).

### GET /api/items/{sid}/download
Download cleaned file.

---

## Misc

### GET /healthz
`{"ok": true, "app": "Leviathon", "active": <running jobs>, "videos": <total jobs>}`

### GET /api/state
Full frontend state snapshot: AI info, usage, layers, media, voices, skills, jobs, storyboards, settings, etc.

### GET /api/sync?v=<version>
Poll endpoint. Returns `{"v": <current>}` if unchanged, otherwise full snapshot.

### GET /preview/{name}
Serve generated preview files (MP3, MP4, JPG, PNG) from the user's preview folder.

### GET /media/{jid}/asset/{name}
Serve per-job asset files (scene images/videos, voiceovers).

### GET /pub/{token}.mp4
Signed 1-hour public clip link.
