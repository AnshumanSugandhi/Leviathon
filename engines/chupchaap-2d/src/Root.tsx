/**
 * ChupChaap 2D — Remotion root (production engine).
 *
 * The composition is fully dynamic: `calculateMetadata` derives
 * `durationInFrames`/`fps`/`width`/`height` from the incoming blueprint, so
 * ANY `chupchaap_2d/v1` episode can render from this engine without code
 * changes. The Law #8 fast blueprint (`src/law08_fast_blueprint.json`) is
 * bundled ONLY as `defaultProps` (Studio preview + zero-arg renders).
 *
 * Accepted `--props` JSON shapes:
 *   1. Wrapped (Studio/worker):  { blueprint, audioFile, sfxFile, captionStyle, muteSfx? }
 *   2. Raw blueprint:            the `chupchaap_2d/v1` JSON itself (Remotion
 *      shallow-merges it over defaultProps; `resolveBlueprint` accepts both).
 *
 * `captionStyle`: punch_pills (default) | karaoke_gold | comic_minimal | none.
 */
import React from "react";
import { Composition } from "remotion";
import { ChupChaap2DShort } from "./ChupChaap2DShort";
import { isRawBlueprintProps, resolveBlueprint } from "./spec";
import { validateBeatBlueprint, summarizeBeats } from "./validate";
import blueprintJson from "./law08_fast_blueprint.json";
import type { ChupBeatBlueprint, ChupChaap2DProps } from "./types";

const LAW08_BLUEPRINT = blueprintJson as unknown as ChupBeatBlueprint;

const DEFAULT_PROPS: ChupChaap2DProps = {
  blueprint: LAW08_BLUEPRINT,
};

// Dev-time guard: a broken bundled blueprint should scream immediately.
if (process.env.NODE_ENV !== "production") {
  const errors = validateBeatBlueprint(LAW08_BLUEPRINT);
  if (errors.length > 0) {
    // eslint-disable-next-line no-console
    console.error("[chupchaap_2d] bundled blueprint invalid:\n" + errors.join("\n"));
  }
}

/**
 * Dynamic metadata: duration comes from `blueprint.total_frames` (wrapped
 * props) or the raw top-level blueprint passed via `--props`. The Law #8
 * blueprint only supplies fallbacks when nothing else is present.
 */
const calculateChupMetadata = ({ props }: { props: ChupChaap2DProps }) => {
  const raw = props as unknown as Partial<ChupBeatBlueprint>;
  const bp = resolveBlueprint(props);
  const totalFrames =
    (typeof raw.total_frames === "number" && raw.total_frames > 0 && raw.total_frames) ||
    bp?.total_frames ||
    LAW08_BLUEPRINT.total_frames;
  const fps = Math.max(1, Math.round(raw.fps || bp?.fps || LAW08_BLUEPRINT.fps));
  const lastBeatB =
    Array.isArray(raw.beats) && raw.beats.length > 0
      ? raw.beats[raw.beats.length - 1]?.b
      : bp?.beats[bp.beats.length - 1]?.b;
  const durationInFrames = Math.max(30, Math.round(totalFrames || lastBeatB || LAW08_BLUEPRINT.total_frames));
  return {
    durationInFrames,
    fps,
    width: (bp?.width as number | undefined) || raw.width || LAW08_BLUEPRINT.width,
    height: (bp?.height as number | undefined) || raw.height || LAW08_BLUEPRINT.height,
  };
};

// Keep tree-shaking honest for the raw-props helper + summary (used by CLI).
void isRawBlueprintProps;
void summarizeBeats;

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ChupChaap2DShort"
      component={ChupChaap2DShort}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={calculateChupMetadata}
    />
  );
};