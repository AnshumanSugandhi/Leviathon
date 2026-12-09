# Current state

- Branch: `feat/leviathon-studio-v3` (tracks `origin/feat/leviathon-studio-v3`). No branch named `v3`.
- Do not revert or overwrite the dirty/untracked files. They are the in-progress `pov_toon_3d` upgrade.

## Last 3 commits

- `5aa9acf` fix(v3.1): street road props, KPI pill clearance, live FX preview, Hinglish Whisper chunking, job alerts.
- `67fdd30` feat(v3.1): UI polish, E2E, 3D props, live YT/IG insights, series review gate.
- `bd92614` feat(v3): UI de-clutter, Cast Studio, Publish hub, E2E, audit fixes.

## Dirty `pov_toon_3d` (Phase 1 + early Phase 2) — done

- `schema.py` (modified): `VISUAL_STYLES` adds `card_3d`, `pov_toon_3d` (`schema.py:29-35`). Adds `LIGHTING_MODES`, `POV_ACTIONS`, `SPEAKER_ROLES`, `HUD_TONES`. New sets `bunker_room`, `dark_apartment` (`schema.py:99-108`) registered on `ASSET_CATALOG`.
- `types.ts` (modified): `VisualStyle`, `LightingMode`, `PovAction`, `SpeakerRole`, HUD types (`types.ts:34-80`). Shot fields `lighting_mode`, `pov_action`, `camera_shake`, `speaker_role`, `set_sign_text` (`types.ts:109-116`). `EpisodeBlueprint.hud_config` (`types.ts:140`).
- `client.ts` (modified): same unions plus `EpisodeHudConfig`, `RenderStillRequest` / `RenderStillShotOverrides`. `renderStill` sends them.
- `AssetPreviewPicker.tsx` (modified): fallback sets `bunker_room`, `dark_apartment`; fallback styles `card_3d`, `pov_toon_3d` (`AssetPreviewPicker.tsx:151`).
- `ToonOutlineMesh.tsx` (untracked): inverted-hull outline mesh. Used only by `ToonCharacter3D`.
- `ToonCharacter3D.tsx` (untracked): procedural beanie actor, poses `idle|pointing|reaching|bracing`, expressions `neutral|worried|urgent`. Not imported by `EpisodePlayer`.

## Completed: Cast Roster merge + Props Library

- Cast cleaning (`schema.py:_clean_cast_member`) no longer invents `#C84B31` / `"none"` / tshirt defaults; missing wardrobe is left unset so Roundfolk role fallbacks apply. `merge_cast_roster()` overlays the persisted `data/cast/characters.json` wardrobe (Bunty `#E05A36`, curly hair, hoodie, lanyard) before rendering.
- Full render paths now merge the Cast Roster: `render_episode`, `render_blueprint`, `_write_props`, `render_from_props` (HD/restyle) and job-backed `/api/render/still`.
- Props backend: `GET /api/assets/props`, `POST /api/assets/props/upload`, `DELETE /api/assets/props/{id}`, `GET /api/assets/props/file/{id}`. GLBs live in `public/props/`, PNG/SVG cutouts in `public/props/sprites/`; uploads are slugged, capped at 25 MB, and delete is blocked for built-ins or props referenced by saved episodes.
- Remotion: new `SpriteProp.tsx` draws PNG/SVG cutouts on a transparent `alphaTest={0.5}` plane; the prop resolver sends `.png`/`.svg` keys to it, `.glb` to the GLTF loader, and everything else to procedural primitives. `get_available_props()` now returns both GLB stems and sprite filenames.
- Frontend: `PropsPage` at `/props` (Sidebar → Props Library) lists 2D Cutouts and 3D GLB Models with upload/delete/thumbnails; `AssetPreviewPicker` has a Props tab and writes per-shot `props` into Studio and Frame Editor. `STYLE_CATALOG` now includes `card_3d` and `pov_toon_3d`.

## Still open on `pov_toon_3d`

- `validate_blueprint` does not copy `lighting_mode`, `pov_action`, `camera_shake`, `speaker_role`, `set_sign_text`, or `hud_config` onto the blueprint (`schema.py:887-908`, `to_dict` `schema.py:276`).
- `sets.ts:597` else-branch: `bunker_room` and `dark_apartment` render as the plaza.
- `EpisodePlayer.tsx:1222` never mounts `ToonCharacter3D`. `WorldStage` ignores `visual_style` (`:1407`).
- `ToonCharacter3D` takes no `CastMember`. Defaults are amber/beanie (`ToonCharacter3D.tsx:67-75`), so Bunty would still not match the roster.
- No handheld camera, flashlight/phone/radio props, or HUD countdown/vote/poll overlay for the new types.
- Director prompt (`director.py`) still asks for `style: "roundfolk_3d"` only.

## Verification

- `npx tsc --noEmit` passes in `frontend/` and `engines/remotion-3d/`.
- `uv run python -m py_compile` passes for the four modified backend files.
- Remotion still smoke tests rendered a sprite cutout in 3D and verified merged Bunty wardrobe (`#E05A36`, `hoodie`, `curly`, lanyard) in generated props.

