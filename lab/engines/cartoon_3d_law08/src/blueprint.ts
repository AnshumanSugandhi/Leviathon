/**
 * The episode blueprint is imported VERBATIM from
 * `lab/morning_batch/chupchaap_law08_gullak_demo.json` (copied byte-for-byte
 * to `src/law08_blueprint.json`): 8 shots (frames 0..1871 @ 30fps), 172 word
 * timestamps, cast, TopCards and overlay configs. Nothing here is rewritten —
 * the cartoon_3d engine only changes HOW the data is rendered (Three.js world
 * instead of 2D cutout planes), never WHAT the data says.
 */
import raw from "./law08_blueprint.json";
import type { Law08Blueprint } from "./types";

export const BLUEPRINT = raw as unknown as Law08Blueprint;

/** Audio tracks bundled in `public/` (mix rules: bed + SFX at half voice level). */
export const AUDIO_FILES = {
  voice: "chupchaap_law08_viraj.mp3",
  bed: "bed_ambient.wav",
  sfx: "sfx_cuts.wav",
} as const;

/** Audio mix per the skill's mixing rules: bed/SFX sit at HALF the voice level. */
export const AUDIO_MIX = {
  voice: 1.0,
  bed: 0.5,
  sfx: 0.5,
} as const;