import React, { useMemo } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import type { EpisodeProps, ShotSpec } from "./types";

/**
 * JSON-driven Cartoon 3D World Player.
 *
 * Wire your proven look modules (lights.ts, shade.ts, ink.ts, lensblur.ts,
 * grade.ts, paint.ts, toon.ts, cast.ts, cardshade.ts) into <WorldStage />
 * and <CastBillboards /> below so every episode inherits the exact locked look
 * (near-black world ink, plum NOINK character cards, day/golden presets, DOF,
 * sight-line culling, and creeping smootherstep cameras).
 */
export const EpisodePlayer: React.FC<EpisodeProps> = ({ blueprint }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const activeShot: ShotSpec = useMemo(() => {
    const found = blueprint.shots.find((s) => frame >= s.a && frame < s.b);
    return found || blueprint.shots[blueprint.shots.length - 1];
  }, [blueprint.shots, frame]);

  const localFrame = Math.max(0, frame - activeShot.a);
  const shotLen = Math.max(1, activeShot.b - activeShot.a);
  const t = localFrame / shotLen;

  // Locked look sky palettes from the style bible (day vs golden)
  const skyBg =
    activeShot.light === "golden"
      ? "linear-gradient(180deg, #8a6f8a 0%, #ffc47c 100%)"
      : "linear-gradient(180deg, #3e7fd2 0%, #b8d0ec 100%)";

  // White flash after hook (2 frames)
  const showFlash = activeShot.flash_at_start && localFrame < 2;

  // Impact flip-shake decaying over 7 frames
  const kickX =
    activeShot.impact_kick && localFrame < 7
      ? (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 7) * 0.25
      : 0;

  // Creeping push-in (never a static freeze >= 12 frames)
  const camZ = 10 - t * 0.9;

  return (
    <AbsoluteFill style={{ background: skyBg }}>
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ position: [kickX, 2.5, camZ], fov: 42, near: 0.2, far: 500 }}
      >
        <ambientLight intensity={activeShot.light === "golden" ? 0.45 : 0.65} />
        <directionalLight
          position={activeShot.light === "golden" ? [3, 2, -12] : [12, 16, 8]}
          intensity={1.45}
          color={activeShot.light === "golden" ? "#FFB36B" : "#FFF6E6"}
        />
        {/* Ground plane placeholder — replace with your build.ts / world.ts set loader */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
          <planeGeometry args={[80, 80]} />
          <meshStandardMaterial color={activeShot.light === "golden" ? "#6b667a" : "#8f9882"} />
        </mesh>
        {/* Actor billboard slots — replace with your cast.ts / toon.ts Canvas2D bean-head cards on NOINK layer */}
        {activeShot.actors.map((actor, idx) => {
          const member = blueprint.cast.find((c) => c.id === actor.cast_id);
          const x = (idx - (activeShot.actors.length - 1) / 2) * 2.2;
          const bob = actor.action === "walk" || actor.action === "march" ? Math.abs(Math.sin(localFrame * 0.35)) * 0.14 : 0;
          return (
            <mesh key={`${actor.cast_id}-${idx}`} position={[x, 1.4 + bob, 0]}>
              <planeGeometry args={[1.2, 2.6]} />
              <meshStandardMaterial color={member?.outfit_color || "#C84B31"} />
            </mesh>
          );
        })}
      </ThreeCanvas>
      {showFlash && <AbsoluteFill style={{ backgroundColor: "#ffffff", opacity: 0.92 }} />}
    </AbsoluteFill>
  );
};
