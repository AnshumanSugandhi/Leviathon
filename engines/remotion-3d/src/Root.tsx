import React from "react";
import { Composition } from "remotion";
import { EpisodePlayer } from "./EpisodePlayer";
import type { EpisodeProps } from "./types";

const DEFAULT_PROPS: EpisodeProps = {
  blueprint: {
    title: "Cartoon 3D Preview",
    set_id: "town_river",
    style: "roundfolk_3d",
    fps: 30,
    total_frames: 180,
    aspect: "9:16",
    cast: [{ id: "hero", role: "narrator", outfit_color: "#C84B31", hat: "none", scale: 1.0 }],
    shots: [
      {
        id: "shot_01",
        a: 0,
        b: 180,
        set_id: "town_river",
        light: "day",
        camera_preset: "establishing_wide",
        camera_roll_deg: 0,
        dof_blur_px: 0,
        xfade: false,
        flash_at_start: false,
        impact_kick: false,
        foreground_prop: "",
        crowd_mode: "none",
        actors: [{ cast_id: "hero", anchor: "bridge_center", expression: "curious", action: "talk", facing: "camera" }],
        sfx: [],
        beat_note: "Default preview shot",
      },
    ],
  },
  words: [],
  captionConfig: {
    enabled: true,
    position: "bottom",
    bottomPct: 15,
    style: "pill",
    fontSize: 52,
    highlightColor: "#FACC15",
  },
  fxConfig: {
    vignette: false,
    filmGrain: false,
    zoomPunch: false,
    flashOnCuts: false,
    impactShake: true,
  },
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Cartoon3DShort"
      component={EpisodePlayer}
      durationInFrames={DEFAULT_PROPS.blueprint.total_frames}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={({ props }: { props: EpisodeProps }) => {
        const bp = props.blueprint || DEFAULT_PROPS.blueprint;
        // Widened to string: "16:10" is only used by procedural prop previews, not episodes.
        const aspect = String(bp.aspect || "9:16");
        const dims =
          aspect === "16:9"
            ? { width: 1920, height: 1080 }
            : aspect === "16:10"
              ? { width: 1280, height: 800 }
              : aspect === "1:1"
                ? { width: 1080, height: 1080 }
                : { width: 1080, height: 1920 };
        return {
          durationInFrames: Math.max(30, bp.total_frames || 180),
          fps: bp.fps || 30,
          ...dims,
        };
      }}
    />
  );
};
