import React from "react";
import { Composition } from "remotion";
import { Gullak2DShort } from "./Gullak2DShort";
import { buildDefaultBlueprintProps, dimensionsForAspect, resolveGullakBlueprint } from "./spec";
import type { Gullak2DProps } from "./types";

const DEFAULT_PROPS: Gullak2DProps = buildDefaultBlueprintProps("deadlock_gullak_horror");

const calculateGullakMetadata = ({ props }: { props: Gullak2DProps }) => {
  const bp = resolveGullakBlueprint(props);
  const dims = dimensionsForAspect(bp?.aspect || "9:16");
  return {
    durationInFrames: Math.max(30, bp?.total_frames || 180),
    fps: bp?.fps || 30,
    ...dims,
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
