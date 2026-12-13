import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Img,
  getStaticFiles,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { CaptionBar, useCaptionFont } from "./EpisodePlayer";
import {
  DEFAULT_CAPTION_CONFIG,
  DEFAULT_FX_CONFIG,
  type CaptionConfig,
  type EpisodeProps,
  type ShotSpec,
} from "./types";

/**
 * Deadlock2DShort — the 2D Frame Upload composition ("2d_frames" visual mode).
 *
 * Pure HTML/Remotion (no Three.js/WebGL): every blueprint shot shows its uploaded still
 * full-bleed with an alternating Ken Burns move, a dark graphic-novel vignette, and the
 * same flash/impact punctuation + kinetic captions as Cartoon3DShort. Still paths arrive
 * as `shot.frame_src` ("jobs/{jobId}/frames/{name}") stamped by the backend; shots without
 * a still (fewer uploads than shots, or pacing splits) hold the previous shot's frame.
 */

let staticFileNames: Set<string> | null = null;
function frameUrlIfExists(relPath: string): string | undefined {
  if (!staticFileNames) {
    try {
      staticFileNames = new Set(getStaticFiles().map((file) => file.name.replace(/\\/g, "/")));
    } catch {
      staticFileNames = new Set();
    }
  }
  const clean = relPath.replace(/^\/+/, "");
  return staticFileNames.has(clean) ? staticFile(clean) : undefined;
}

type OrderedShot = ShotSpec & { index: number };

function kenBurnsTransform(shot: OrderedShot, frame: number): string {
  const span = Math.max(1, shot.b - shot.a);
  const mode = Math.abs(shot.index) % 4;
  const zoomIn = interpolate(frame, [shot.a, shot.b], [1.02, 1.14], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  void span;
  switch (mode) {
    case 0: // slow push-in
      return `scale(${zoomIn})`;
    case 1: // slow pull-out
      return `scale(${interpolate(frame, [shot.a, shot.b], [1.14, 1.02], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })})`;
    case 2: // pan right-to-left
      return `scale(1.16) translateX(${interpolate(frame, [shot.a, shot.b], [2.2, -2.2], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}%)`;
    default: // pan left-to-right
      return `scale(1.16) translateX(${interpolate(frame, [shot.a, shot.b], [-2.2, 2.2], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}%)`;
  }
}

export const Deadlock2DShort: React.FC<EpisodeProps> = ({ blueprint, words, captionConfig, fxConfig }) => {
  const frame = useCurrentFrame();
  const { height, fps } = useVideoConfig();
  const cap: CaptionConfig = { ...DEFAULT_CAPTION_CONFIG, ...(captionConfig || {}) };
  useCaptionFont(cap.fontFamily);
  const fx = { ...DEFAULT_FX_CONFIG, ...(fxConfig || {}) };

  const orderedShots: OrderedShot[] = useMemo(() => {
    const sorted = [...(blueprint.shots || [])].sort((x, y) => x.a - y.a);
    return sorted.map((s, idx) => {
      const nextA = idx + 1 < sorted.length ? sorted[idx + 1].a : Math.max(s.b, blueprint.total_frames || s.b);
      return {
        ...s,
        index: idx,
        a: idx === 0 ? 0 : s.a,
        b: Math.max(s.a + 1, nextA),
      };
    });
  }, [blueprint.shots, blueprint.total_frames]);

  const activeShot: OrderedShot | undefined = useMemo(() => {
    const exact = orderedShots.find((s) => frame >= s.a && frame < s.b);
    if (exact) return exact;
    for (let i = orderedShots.length - 1; i >= 0; i--) {
      if (orderedShots[i].a <= frame) return orderedShots[i];
    }
    return orderedShots[0];
  }, [orderedShots, frame]);

  if (!activeShot) {
    return <AbsoluteFill style={{ background: "#0B0D14" }} />;
  }

  // Hold the last uploaded frame when a shot has no still of its own.
  let frameSrc: string | undefined;
  for (let i = activeShot.index; i >= 0; i--) {
    const rel = orderedShots[i]?.frame_src;
    if (rel) {
      frameSrc = frameUrlIfExists(rel);
      if (frameSrc) break;
    }
  }

  const localFrame = Math.max(0, frame - activeShot.a);
  const nowSec = frame / (fps || 30);

  const shakeX =
    activeShot.impact_kick && localFrame < 7
      ? (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 7) * 10
      : 0;
  const shakeY =
    activeShot.impact_kick && localFrame < 7 && localFrame % 3 === 0
      ? (1 - localFrame / 7) * 6
      : 0;
  const flashOpacity =
    activeShot.flash_at_start && localFrame < 4 ? (1 - localFrame / 4) * 0.55 : 0;

  const vignetteStrength = fx.vignette ? 0.72 : 0.55;

  return (
    <AbsoluteFill style={{ background: "#0B0D14", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          transform: `translate(${shakeX}px, ${shakeY}px)`,
        }}
      >
        {frameSrc ? (
          <Img
            src={frameSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: kenBurnsTransform(activeShot, frame),
              filter: "contrast(1.12) saturate(1.08) brightness(0.97)",
            }}
          />
        ) : (
          <AbsoluteFill
            style={{
              background:
                "radial-gradient(120% 90% at 50% 42%, #2A3045 0%, #141926 55%, #070A12 100%)",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                color: "rgba(255,255,255,0.82)",
                fontFamily: cap.fontFamily || "Poppins ExtraBold, sans-serif",
                fontSize: 44,
                letterSpacing: 2,
                textTransform: "uppercase",
                textAlign: "center",
                padding: "0 8%",
                textShadow: "0 4px 24px rgba(0,0,0,0.8)",
              }}
            >
              {blueprint.title || "Deadlock 2D"}
            </div>
          </AbsoluteFill>
        )}
      </AbsoluteFill>

      {/* Graphic-novel vignette + edge darkening (always on for the 2D look). */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background: `radial-gradient(115% 85% at 50% 45%, transparent 52%, rgba(0,0,0,${vignetteStrength}) 100%)`,
        }}
      />
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(to bottom, rgba(0,0,0,0.38) 0%, transparent 18%, transparent 78%, rgba(0,0,0,0.45) 100%)",
        }}
      />

      {flashOpacity > 0 && (
        <AbsoluteFill style={{ pointerEvents: "none", background: "#FFFFFF", opacity: flashOpacity }} />
      )}

      {cap.enabled && <CaptionBar words={words || []} nowSec={nowSec} config={cap} height={height} />}
    </AbsoluteFill>
  );
};
