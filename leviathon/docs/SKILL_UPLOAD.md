# Custom Skill Upload — Leviathon

Leviathon's 2D production skills pair a story blueprint, voice style, and PyCairo animation engine into a single reusable template. Six skills are built in (horror, mystery, mythology, explainer, storytime, true crime). You can also upload your own `.md` skill file to define a custom style.

## How It Works

1. You upload a `.md` skill definition file on **Layer 03 · Video Studio** (Upload Custom Skill section)
2. The file is parsed into a skill dict and stored in memory (`UPLOADED_SKILLS`)
3. The skill is registered in `skills._SKILL_MAP` so `skills.get_skill()` can find it during video creation
4. Uploaded skills appear in the Layer 3 skill grid with an "Uploaded" pill
5. Selecting an uploaded skill sets `video_skill`, `visual_style`, and `visual_engine = "skill_2d"` for the job

> Uploaded skills live **in memory only**. They are lost when the server restarts. Persistence to disk is planned but not yet implemented.

## .md Skill Format

Use YAML frontmatter for structured fields, followed by the story blueprint prompt:

```markdown
---
id: my_cyberpunk_studio
name: Cyberpunk Neon Studio
badge: Custom · 30fps
desc: Rain-slicked streets, neon signs, cybernetic protagonists, synthwave palette.
visual_style: 3d_animation
visual_engine: skill_2d
voice_style: suspense
sfx_preset: cinematic_sfx
caption_style: hype
hook_banner: false
---
Write a cyberpunk noir story with concrete physical actions per scene
(walking through rain-slicked alleys, checking a neural interface,
confronting a corp agent in a neon-lit tower).

Give each scene vivid action cues (character posture, prop, neon
lighting, rain, hologram) so the 2D puppet rig acts every sentence.
Keep dialogue woven cleanly into single-narrator lines.
```

### Frontmatter Fields

| Field | Required | Default | Description |
|---|---|---|---|
| `id` | No | filename stem | Unique skill id (alphanumeric + underscore) |
| `name` | No | filename stem | Display name in the skill grid |
| `badge` | No | `Custom · 30fps` | Small label under the name |
| `desc` | No | `Skill uploaded from a .md file.` | Description shown below the name |
| `visual_style` | No | `3d_animation` | Animation style preset |
| `visual_engine` | No | `skill_2d` | Rendering engine |
| `voice_style` | No | `storyteller` | TTS delivery style |
| `sfx_preset` | No | `cinematic_sfx` | Sound effect preset |
| `caption_style` | No | `bounce` | Caption animation style |
| `hook_banner` | No | `false` | Whether to show a hook title banner |

### Story Blueprint

The body after the frontmatter is the `story_prompt` — instructions to the AI for generating scene breakdowns in this style. Include:
- Scene structure and pacing rules
- Visual cues (lighting, props, environments)
- Dialogue/narration style
- Character behavior

If you omit frontmatter, the parser falls back to detecting `# ` (name) and `## ` (description) headers, and uses the full file as the story prompt.

## Using the UI

1. Go to **Layer 03 · Video Studio**
2. Find the **Upload Custom Skill (.md)** card
3. Click **Choose File** and select a `.md` file
4. Click **Upload Skill**
5. The skill appears in the grid below with an "Uploaded" pill and a ⚙ placeholder (no preview video, since it's user-defined)
6. Click the skill card to select it
7. Click **Create Output Video →**

To refresh the list (e.g. after server-side changes), click **Refresh** next to the upload count.

## API

### GET /api/skills

**Response:**
```json
{
  "built_in": [{...skill dict...}, ...],
  "uploaded": [{...skill dict...}, ...]
}
```

### POST /api/skills/upload

**FormData:** `file` (must end in `.md`)

**Response:**
```json
{
  "ok": true,
  "skill": {
    "id": "my_cyberpunk_studio",
    "name": "Cyberpunk Neon Studio",
    "badge": "Custom · 30fps",
    "desc": "...",
    "visual_style": "3d_animation",
    "visual_engine": "skill_2d",
    "voice_style": "suspense",
    "sfx_preset": "cinematic_sfx",
    "caption_style": "hype",
    "hook_banner": false,
    "story_prompt": "..."
  }
}
```

## Limitations

- In-memory only (lost on restart)
- No preview video generation for uploaded skills (built-in skills get `/api/styles/sample/{id}` MP4s)
- Cannot edit or delete an uploaded skill without restarting the server (planned)
