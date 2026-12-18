import React from "react";
import { Composition } from "remotion";
import { Cartoon3DShort } from "./Cartoon3DShort";
import { BLUEPRINT } from "./blueprint";
import type { Cartoon3DProps } from "./types";

const DEFAULT_PROPS: Cartoon3DProps = {};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Cartoon3DShort"
        component={Cartoon3DShort}
        // Verbatim episode constants: 1871 frames @ 30fps, 1080x1920 (9:16).
        durationInFrames={BLUEPRINT.total_frames}
        fps={BLUEPRINT.fps}
        width={BLUEPRINT.width}
        height={BLUEPRINT.height}
        defaultProps={DEFAULT_PROPS}
      />
    </>
  );
};