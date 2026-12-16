---
name: gpu-render-bridge
description: Manages Layer 04 remote rendering via lab/scripts/dispatch_gpu.py: checks lab/.vm_url or COLAB_VM_URL, runs health check + dispatch, enforces zero-flicker Colab T4 worker expectations (headless-shell, concurrency=1, png), interprets ffprobe / 5-band tile-flicker failures, and retries once on transient Cloudflare/DNS drops. Never renders locally.
---

# GPU Render Bridge

**Trigger**: Invoked by `lab-5layer-orchestrator` at L4 after `render_props.json` is validated. Also callable directly: "render episode <ep_id> on GPU".

**Negative triggers**: Do NOT use for local rendering, style reverse-engineering, or publish packs — those are `lab-5layer-orchestrator`, `style-reverse-engineer`, `insta-hook-lab`.

## Prerequisites (Verified by Orchestrator)

- `lab/episodes/<style>/<ep_id>/render_props.json` exists and passes schema validation
- `lab/episodes/<style>/<ep_id>/voice_clean.mp3` exists
- `lab/episodes/<style>/<ep_id>/words.json` exists (zero dropout)

## Worker URL Resolution

Priority order:
1. `--vm-url` flag (explicit override)
2. `COLAB_VM_URL` environment variable
3. `lab/.vm_url` file (single-line URL, e.g., `https://xxx.ngrok-free.app`)

```powershell
# Read .vm_url if exists
Get-Content lab/.vm_url
```

## Dispatch Command (Black-Box CLI)

```powershell
$env:PYTHONUTF8="1"; uv run python lab/scripts/dispatch_gpu.py --episode-dir lab/episodes/<style>/<ep_id> --engine remotion-3d [--composition Cartoon3DShort] [--quality hd] [--vm-url <url>]
```

### Flags (from --help)
| Flag | Required | Description |
|---|---|---|
| `--episode-dir` | Yes | Path to episode folder |
| `--engine` | No | `remotion-3d` \| `remotion-2d-chaipter` \| `remotion-cel` (default: remotion-3d) |
| `--composition` | No | Composition ID (default: engine default) |
| `--quality` | No | `draft` \| `hd` (default: hd) |
| `--vm-url` | No | Override worker URL |

## Zero-Flicker Enforcement (Non-Negotiable)

The script **must** pass these flags to the Colab T4 worker:
```
--gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png
```

> [!WARNING]
> Never use `chrome-for-testing` with `concurrency=2` for 3D renders — it triggers 5-band 384px vertical tile flicker.

## Health Check (Automatic)

Before dispatch, `dispatch_gpu.py` calls `GET /health` on the worker. Expected response:
```json
{
  "status": "healthy",
  "gpu": "T4",
  "gl": "angle-egl",
  "chrome_mode": "headless-shell",
  "concurrency": 1,
  "image_format": "png"
}
```
If health check fails → **abort with error**, do not dispatch.

## Render Flow

1. **Health check** → `GET /health`
2. **Dispatch** → `POST /render` (multipart: props + audio + optional frames)
3. **Poll** → `GET /render/{job_id}` until `status: "completed"`
4. **Download** → `GET /render/{job_id}/result` → saves `final.mp4` in episode dir
5. **QA Gate** → Run 5-band tile-flicker check + `ffprobe` validation

## QA Gate: 5-Band Tile Flicker + ffprobe

### 5-Band Tile Flicker Check
- Slices 1080×1920 frame into 5 vertical bands (384px each)
- Compares band boundaries across consecutive frames
- **Pass**: Zero flicker pixels at band seams
- **Fail**: Any flicker → retry once with same props

### ffprobe Validation
```powershell
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,duration,codec_name -of csv=p=0 final.mp4
```
Expected: `1080,1920,~60s,h264` (duration ~episode length)

## Retry Logic

| Failure Type | Action |
|---|---|
| Cloudflare 5xx / DNS timeout / connection reset | Retry **once** (same job, new dispatch) |
| 5-band flicker detected | Retry **once** (re-dispatch with same props) |
| ffprobe mismatch (wrong resolution/codec) | Retry **once** |
| Worker health check fail | **Abort** — fix worker first |
| Schema validation error in props | **Abort** — fix `render_props.json` first |

## Output

On success: `lab/episodes/<style>/<ep_id>/final.mp4` (QA-passed)
On failure: Error message with failure type, logs, and suggested fix.

## Usage

```text
Orchestrator: "Run L4 render for chupchaap ep01"
Agent: Runs dispatch_gpu.py → polls → downloads → QA → reports pass/fail
```