# Remotion 3D

## One composition, two character meshes

- Single composition `Cartoon3DShort` (`Root.tsx:56`). `EpisodePlayer.tsx:1397` always mounts `ThreeCanvas` + `WorldStage`.
- 2D-vs-3D is a character branch, not a second composition. `EpisodePlayer.tsx:1222`: `style !== "flat_card"` → `RoundfolkActor` (`roundfolk.ts:984`); else `ActorCard` (`actors.ts:73` `drawActorTexture`, 2D canvas card).
- `WorldStage` is passed `blueprint.style` only (`EpisodePlayer.tsx:1407`), not `shot.visual_style`.
- `visual_style` (`EpisodePlayer.tsx:1366`) drives grade, Deadlock contrast (`:1384`), and top cards for `chat_story|versus_split|evidence_board|creator_motion` (`:1375`). The 3D world still renders underneath.
- Sets: `sets.ts:278` `buildSet`. Known ids through `lab_interior` (`sets.ts:288-597`). Anything else, including new `bunker_room` / `dark_apartment`, hits the plaza `else` (`sets.ts:597`).

## Cast + props into inputProps

- Full render does not read the Cast Roster. `renderer.py:602` `direct_episode` → `validate_blueprint`. Persisted cast is merged only on the no-job still path (`studio.py:1565-1581`).
- Director copies names from the script cast, not wardrobe (`director.py:379-390`).
- Cleaned `blueprint.cast` is the Remotion cast (`schema.py:1032`, `renderer.py:289`).
- Lookup: `EpisodePlayer.tsx:881` `cast.find(c => c.id === actor.cast_id) || cast[0]`. Miss → first cast member.
- Shot `cast_id` is not lowercased (`schema.py:704-706`). Cast ids are (`schema.py:298`). A case mismatch fails the set check and becomes `cast[0]["id"]`.
- Props: string keys on the shot (`schema.py:901`). Player loads `staticFile("props/${key}.glb")` (`EpisodePlayer.tsx:1132`, `:1178`) into `sets.ts:866` `buildPropWithOptionalGlb`. Keys ending `.png`/`.svg` bypass the loader and render through `SpriteProp.tsx` on a transparent `alphaTest={0.5}` plane. No file or failed load keeps the procedural mesh (`sets.ts:868`, `:854` numeric fallback for unknown keys). Catalog scan: `schema.py:39` `get_available_props` (`public/props/*.glb` + `public/props/sprites/*.png|*.svg`). `GET /api/assets/props` additionally lists every `BUILTIN_PROPS` key as `type: "procedural", builtIn: true`; a same-named uploaded `.glb` shadows it and stays deletable.

## Why Bunty is the plain default in 3D

- There is no Bunty `.glb`. One procedural rig (`roundfolk.ts:459` `buildRoundfolkRig`). Role colors exist (`roundfolk.ts:14-36`, bunty orange `#E05A36`, hair `curly`) but only if member fields are empty.
- `_clean_cast_member` always writes a wardrobe (`schema.py:310-322`): missing color → `#C84B31` (`:315`, same as `Root.tsx:14` default hero), missing hair → `"none"` (`:302-304`).
- `resolveHairStyle` (`roundfolk.ts:77-79`) treats `"none"` as explicit and returns before `ROLE_HAIR.bunty`. `resolveOutfitColor` (`:94-96`) uses the filled `#C84B31` and skips `ROLE_COLORS.bunty`.
- Roster orange/curly (`assets.py:63-76`) never reaches `remotion_props.json` on a full render.
- In-progress `ToonCharacter3D.tsx:66-75` is a second generic body (amber `#D97706`, seed `"partner"`). Nothing imports it. `pov_toon_3d` still takes the Roundfolk branch.
