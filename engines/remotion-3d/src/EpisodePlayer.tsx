import React, { useEffect, useMemo } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";

import { buildSet, SET_ANCHORS, applyLightPreset, type Vec3 } from "./sets";
import {
  drawActorTexture,
  createActorMaterial,
  createContactBlobMaterial,
  makeOutfit,
  mapExpr,
  NOINK,
} from "./actors";
import { LIGHTS, LOOK } from "./lights";
import { TONE, CHAR } from "./shade";
import type { EpisodeProps, ShotSpec, CastMember, ShotActor, WordTiming } from "./types";

function smootherstep(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return x * x * x * (x * (x * 6 - 15) + 10);
}

function hashSeed(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % 997;
}

function syncLightingUniforms(light: "day" | "golden") {
  const L = LIGHTS[light] || LIGHTS.day;
  const W = LOOK[light] || LOOK.day;
  TONE.uLitCol.value.set(L.lit[0], L.lit[1], L.lit[2]);
  TONE.uShadeCol.value.set(L.shade[0], L.shade[1], L.shade[2]);
  TONE.uShadeLift.value.set(L.lift[0], L.lift[1], L.lift[2]);
  TONE.uLambert.value = L.lambert;
  TONE.uSideK.value = L.sideK;
  TONE.uTerm.value = L.term;
  TONE.uBounce.value.set(W.bounce[0], W.bounce[1], W.bounce[2]);
  TONE.uSat.value = W.sat;

  CHAR.uCharTint.value.set(L.charTint[0], L.charTint[1], L.charTint[2]);
  CHAR.uCharShade.value = L.charShade;
  CHAR.uGrad.value = L.charGrad;
  CHAR.uBodyGrad.value = L.bodyGrad;
  CHAR.uSideTint.value.set(L.sideTint[0], L.sideTint[1], L.sideTint[2]);
}

function resolveAnchor(setId: string, anchorName: string, idx: number, total: number): Vec3 {
  const setAnchors = SET_ANCHORS[setId] || SET_ANCHORS.office_interior;
  const base = setAnchors[anchorName] || Object.values(setAnchors)[0] || [0, 0, 0];
  const spread = (idx - (total - 1) / 2) * 1.8;
  return [base[0] + spread, base[1], base[2]];
}

function computeCameraRig(
  preset: string,
  focus: Vec3,
  t: number,
  kickX: number,
): { pos: Vec3; lookAt: Vec3; fov: number } {
  const s = smootherstep(t);
  const [fx, fy, fz] = focus;
  const headY = fy + 1.65;

  switch (preset) {
    case "closeup_eyes":
      return {
        pos: [fx + kickX + (s - 0.5) * 0.25, headY + 0.15, fz + 3.4 - s * 0.35],
        lookAt: [fx, headY + 0.1, fz],
        fov: 34,
      };
    case "low_hero":
      return {
        pos: [fx + kickX - 0.6 + s * 0.5, fy + 0.85, fz + 5.2 - s * 0.5],
        lookAt: [fx, headY + 0.35, fz],
        fov: 40,
      };
    case "tracking_side":
      return {
        pos: [fx - 3.0 + s * 6.0 + kickX, fy + 2.1, fz + 7.2],
        lookAt: [fx + (s - 0.5) * 2.0, headY, fz],
        fov: 40,
      };
    case "over_shoulder":
      return {
        pos: [fx - 2.2 + s * 0.4 + kickX, headY + 0.35, fz + 4.4 - s * 0.3],
        lookAt: [fx + 0.6, headY, fz - 1.0],
        fov: 38,
      };
    case "aerial_drop":
      return {
        pos: [fx + kickX, fy + 12.0 - s * 4.5, fz + 14.0 - s * 3.0],
        lookAt: [fx, fy + 1.2, fz],
        fov: 46,
      };
    case "dramatic_push":
      return {
        pos: [fx + kickX, headY + 0.2, fz + 7.4 - s * 2.6],
        lookAt: [fx, headY, fz],
        fov: 38,
      };
    case "establishing_wide":
      return {
        pos: [fx - 2.4 + s * 2.8 + kickX, fy + 4.6, fz + 15.5 - s * 1.4],
        lookAt: [fx, fy + 1.8, fz],
        fov: 44,
      };
    case "medium_two_shot":
    default:
      return {
        pos: [fx + kickX + (s - 0.5) * 0.6, fy + 2.2, fz + 7.2 - s * 0.7],
        lookAt: [fx, headY, fz],
        fov: 40,
      };
  }
}

interface ActorCardProps {
  actor: ShotActor;
  member: CastMember | undefined;
  position: Vec3;
  light: "day" | "golden";
  frame: number;
  localFrame: number;
  renderHeight: number;
  cameraPos: Vec3;
}

const ActorCard: React.FC<ActorCardProps> = ({
  actor,
  member,
  position,
  light,
  frame,
  localFrame,
  renderHeight,
  cameraPos,
}) => {
  const seed = useMemo(() => hashSeed(actor.cast_id), [actor.cast_id]);
  const scale = member?.scale ?? 1.0;

  const outfit = useMemo(
    () => makeOutfit(member?.outfit_color || "#C84B31", member?.hat || "none", seed),
    [member?.outfit_color, member?.hat, seed],
  );

  // Full smooth 30fps motion (no jittery low-fps stepping)
  const { cardMat, tex } = useMemo(() => {
    const t = drawActorTexture(
      outfit,
      mapExpr(actor.expression),
      actor.action,
      actor.facing || "camera",
      frame,
      seed,
    );
    const m = createActorMaterial(t, renderHeight);
    return { cardMat: m, tex: t };
  }, [outfit, actor.expression, actor.action, actor.facing, frame, seed, renderHeight]);

  const blobMat = useMemo(() => createContactBlobMaterial(light), [light]);

  useEffect(() => {
    return () => {
      tex.dispose();
      cardMat.dispose();
    };
  }, [tex, cardMat]);

  useEffect(() => {
    return () => {
      blobMat.map?.dispose();
      blobMat.dispose();
    };
  }, [blobMat]);

  const isMoving = actor.action === "walk" || actor.action === "march" || actor.action === "run";
  const bob = isMoving ? Math.abs(Math.sin(localFrame * 0.28)) * 0.1 : Math.sin(localFrame * 0.08 + seed) * 0.015;
  const cardH = 2.65 * scale;
  const cardW = cardH * 0.6;
  const yaw = Math.atan2(cameraPos[0] - position[0], cameraPos[2] - position[2]);

  return (
    <group position={[position[0], position[1], position[2]]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]} material={blobMat}>
        <planeGeometry args={[1.35 * scale, 0.65 * scale]} />
      </mesh>
      <mesh
        position={[0, cardH / 2 + bob, 0]}
        rotation={[0, yaw, 0]}
        material={cardMat}
        castShadow={LIGHTS[light].actorShadow}
        onUpdate={(self) => self.layers.set(NOINK)}
      >
        <planeGeometry args={[cardW, cardH]} />
      </mesh>
    </group>
  );
};

/** Mandatory burned-in word-synced kinetic caption overlay (safe lower-third for 9:16 Shorts/Reels). */
const CaptionBar: React.FC<{ words: WordTiming[]; nowSec: number }> = ({ words, nowSec }) => {
  if (!words || words.length === 0) return null;

  let activeIdx = -1;
  for (let i = 0; i < words.length; i++) {
    if (nowSec >= words[i].s - 0.04 && nowSec <= words[i].e + 0.12) {
      activeIdx = i;
      break;
    }
  }
  if (activeIdx < 0) return null;

  const chunkSize = 4;
  const chunkStart = Math.floor(activeIdx / chunkSize) * chunkSize;
  const chunk = words.slice(chunkStart, chunkStart + chunkSize);

  // Scripts sometimes wrap a word in stray quotes ("'card'"), which look like noise burned in.
  const stripQuotes = (w: string) => w.replace(/^["'\u2018\u2019\u201c\u201d]+|["'\u2018\u2019\u201c\u201d]+$/g, "");
  const visible = chunk
    .map((w, idx) => ({ w, idx, text: stripQuotes(w.w) }))
    .filter((item) => item.text.length > 0);

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: "15%",
        display: "flex",
        justifyContent: "center",
        padding: "0 6%",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          columnGap: "18px",
          rowGap: "8px",
          maxWidth: "100%",
          background: "rgba(11, 13, 20, 0.68)",
          padding: "10px 22px",
          borderRadius: 16,
        }}
      >
        {visible.map(({ w, idx, text }) => {
          const isCurrent = chunkStart + idx === activeIdx;
          return (
            <span
              key={`${chunkStart + idx}-${w.w}`}
              style={{
                fontFamily: "Inter, 'Arial Black', system-ui, sans-serif",
                fontWeight: 900,
                fontSize: isCurrent ? 56 : 52,
                lineHeight: 1.15,
                textTransform: "uppercase",
                color: isCurrent ? "#FACC15" : "#FFFFFF",
                padding: isCurrent ? "0 4px" : 0,
                WebkitTextStroke: "3px #0B0D14",
                textShadow: "0 6px 18px rgba(0,0,0,0.85)",
              }}
            >
              {text}
            </span>
          );
        })}
      </div>
    </div>
  );
};

interface WorldStageProps {
  shot: ShotSpec;
  cast: CastMember[];
  frame: number;
  localFrame: number;
  t: number;
  kickX: number;
  renderHeight: number;
}

const WorldStage: React.FC<WorldStageProps> = ({
  shot,
  cast,
  frame,
  localFrame,
  t,
  kickX,
  renderHeight,
}) => {
  const { scene, camera, gl } = useThree();
  const light = shot.light === "golden" ? "golden" : "day";
  const setId = shot.set_id || "office_interior";

  useEffect(() => {
    gl.toneMapping = THREE.NeutralToneMapping;
    gl.toneMappingExposure = 1.0;
    gl.shadowMap.enabled = true;
    camera.layers.enable(0);
    camera.layers.enable(NOINK);
  }, [gl, camera]);

  const setGroup = useMemo(() => buildSet(setId, light), [setId, light]);

  syncLightingUniforms(light);
  applyLightPreset(scene, light);

  const actorPlacements = useMemo(() => {
    return shot.actors.map((actor, idx) => ({
      actor,
      member: cast.find((c) => c.id === actor.cast_id),
      position: resolveAnchor(setId, actor.anchor, idx, shot.actors.length),
    }));
  }, [shot.actors, cast, setId]);

  const focus: Vec3 = useMemo(() => {
    if (!actorPlacements.length) return [0, 0, 0];
    const sum = actorPlacements.reduce(
      (acc, p) => [acc[0] + p.position[0], acc[1] + p.position[1], acc[2] + p.position[2]] as Vec3,
      [0, 0, 0] as Vec3,
    );
    const n = actorPlacements.length;
    return [sum[0] / n, sum[1] / n, sum[2] / n];
  }, [actorPlacements]);

  const rig = computeCameraRig(shot.camera_preset, focus, t, kickX);

  useEffect(() => {
    camera.position.set(rig.pos[0], rig.pos[1], rig.pos[2]);
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.fov = rig.fov;
      camera.updateProjectionMatrix();
    }
    camera.lookAt(rig.lookAt[0], rig.lookAt[1], rig.lookAt[2]);
    if (shot.camera_roll_deg) {
      camera.rotation.z += THREE.MathUtils.degToRad(shot.camera_roll_deg);
    }
  }, [camera, rig.pos[0], rig.pos[1], rig.pos[2], rig.lookAt[0], rig.lookAt[1], rig.lookAt[2], rig.fov, shot.camera_roll_deg]);

  const L = LIGHTS[light];
  const azRad = THREE.MathUtils.degToRad(L.az);
  const elRad = THREE.MathUtils.degToRad(L.el);
  const sunDist = 32;
  const sunPos: Vec3 = [
    focus[0] + Math.sin(azRad) * Math.cos(elRad) * sunDist,
    focus[1] + Math.sin(elRad) * sunDist,
    focus[2] + Math.cos(azRad) * Math.cos(elRad) * sunDist,
  ];

  return (
    <>
      <hemisphereLight args={[L.sky, L.ground, L.hemiI]} />
      <directionalLight
        position={sunPos}
        intensity={L.sunI}
        color={L.sunCol}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-bias={L.bias}
        shadow-normalBias={L.normalBias}
      />
      <primitive object={setGroup} />
      {actorPlacements.map(({ actor, member, position }, idx) => (
        <ActorCard
          key={`${actor.cast_id}-${idx}`}
          actor={actor}
          member={member}
          position={position}
          light={light}
          frame={frame}
          localFrame={localFrame}
          renderHeight={renderHeight}
          cameraPos={rig.pos}
        />
      ))}
    </>
  );
};

export const EpisodePlayer: React.FC<EpisodeProps> = ({ blueprint, words }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();

  const activeShot: ShotSpec = useMemo(() => {
    const found = blueprint.shots.find((s) => frame >= s.a && frame < s.b);
    return found || blueprint.shots[blueprint.shots.length - 1];
  }, [blueprint.shots, frame]);

  const localFrame = Math.max(0, frame - activeShot.a);
  const shotLen = Math.max(1, activeShot.b - activeShot.a);
  const t = localFrame / shotLen;
  const nowSec = frame / (fps || 30);

  const skyBg =
    activeShot.light === "golden"
      ? "linear-gradient(180deg, #8a6f8a 0%, #ffc47c 100%)"
      : "linear-gradient(180deg, #3e7fd2 0%, #b8d0ec 100%)";

  const showFlash = activeShot.flash_at_start && localFrame < 2;
  const kickX =
    activeShot.impact_kick && localFrame < 7
      ? (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 7) * 0.24
      : 0;

  return (
    <AbsoluteFill style={{ background: skyBg }}>
      <ThreeCanvas
        width={width}
        height={height}
        shadows
        camera={{ position: [0, 3, 10], fov: 42, near: 0.2, far: 900 }}
      >
        <WorldStage
          shot={activeShot}
          cast={blueprint.cast}
          frame={frame}
          localFrame={localFrame}
          t={t}
          kickX={kickX}
          renderHeight={height}
        />
      </ThreeCanvas>
      <CaptionBar words={words} nowSec={nowSec} />
      {showFlash && <AbsoluteFill style={{ backgroundColor: "#ffffff", opacity: 0.92 }} />}
    </AbsoluteFill>
  );
};
