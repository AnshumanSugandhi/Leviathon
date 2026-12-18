import React from "react";
import { Composition } from "remotion";
import { Gullak2DShort } from "./Gullak2DShort";
import { buildDefaultBlueprintProps, dimensionsForAspect, resolveGullakBlueprint } from "./spec";
import type { Gullak2DProps } from "./types";

const DEFAULT_PROPS: Gullak2DProps = buildDefaultBlueprintProps("deadlock_gullak_horror");

const calculateGullakMetadata = ({ props }: { props: Gullak2DProps }) => {
  // Law #8 QA root cause: `--props=<raw blueprint.json>` shallow-merges over
  // defaultProps, leaving the stale 180-frame prototype in `props.blueprint`.
  // Read total_frames from the RAW top-level blueprint first (1871 for Law #8)
  // so full-length renders never truncate to the 6s preview default.
  const raw = props as unknown as Gullak2DProps & {
    total_frames?: number;
    fps?: number;
    duration_sec?: number;
    aspect?: string;
    shots?: Array<{ b?: number }>;
  };
  const bp = resolveGullakBlueprint(props);
  const fps = Math.max(1, Math.round(raw.total_frames ? raw.fps || bp?.fps || 30 : bp?.fps || raw.fps || 30));
  const lastShotB = Array.isArray(raw.shots) && raw.shots.length > 0 ? raw.shots[raw.shots.length - 1]?.b : undefined;
  const bpLastShotB =
    Array.isArray(bp?.shots) && bp.shots.length > 0 ? bp.shots[bp.shots.length - 1]?.b : undefined;
  const durationInFrames = Math.max(
    30,
    Math.round(
      (typeof raw.total_frames === "number" && raw.total_frames > 0 ? raw.total_frames : 0) ||
        lastShotB ||
        bp?.total_frames ||
        bpLastShotB ||
        Math.round((bp?.duration_sec || raw.duration_sec || 0) * fps) ||
        180
    )
  );
  const dims = dimensionsForAspect(bp?.aspect || raw.aspect || "9:16");
  return {
    durationInFrames,
    fps,
    width: (bp?.width as number | undefined) || dims.width,
    height: (bp?.height as number | undefined) || dims.height,
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Gullak2DShort"
        component={Gullak2DShort}
        durationInFrames={DEFAULT_PROPS.blueprint.total_frames}
        fps={DEFAULT_PROPS.blueprint.fps}
        width={DEFAULT_PROPS.blueprint.width}
        height={DEFAULT_PROPS.blueprint.height}
        defaultProps={DEFAULT_PROPS}
        calculateMetadata={calculateGullakMetadata}
      />
    </>
  );
};
