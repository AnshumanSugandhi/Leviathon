/**
 * Cartoon3DShort — 100%-code Three.js test render of ChupChaap Law #8
 * ("Use Bait — Bunty's Silent Power Play").
 *
 * Same verbatim blueprint as the gullak_2d comparison render (8 shots,
 * 1871 frames @ 30fps, 172 word timestamps), rendered as a real 3D world:
 * code-built Mumbai boss cabin (shots 1–6) and Worli Sea Link rooftop
 * (shots 7–8), bean-head toon cast with ink outlines, gliding 3D cameras,
 * word-synced lip sync, TopCards + karaoke captions, and a synthesized
 * SFX/bed mix at half voice level.
 *
 * Zero external plates: every mesh, texture and sound is generated in code.
 */
import React, { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill,
  Audio,
  continueRender,
  delayRender,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ThreeCanvas } from "@remotion/three";
import * as THREE from "three";
import { BLUEPRINT, AUDIO_FILES, AUDIO_MIX } from "./blueprint";
import { CameraDirector, type CameraPlan } from "./CameraDirector";
import { BossCabin } from "./sets/BossCabin";
import { WorliRooftop } from "./sets/WorliRooftop";
import { BeanHead } from "./actors/BeanHead";
import { OverlayStack } from "./overlays/Overlays";
import {
  actorWorldX,
  actorWorldZ,
  actorYaw,
  clamp01,
  handPropFor,
  isSoloCloseup,
  leadActorIndex,
  resolveFramingPreset,
  resolveLipSync,
  resolveShotExpression,
  shotUsesRooftop,
} from "./spec";
import type { Cartoon3DProps, Law08Shot } from "./types";

// ---------------------------------------------------------------------------
// Caption fonts (bundled TTFs in public/fonts, gated so no frame shoots a
// fallback face — same recipe as the production engine).
// ---------------------------------------------------------------------------

const FONT_STYLE_ID = "cartoon3d-law08-fonts";
const FONT_FILES: Record<string, string> = {
  BebasNeue: "fonts/BebasNeue-Regular.ttf",
  "Poppins ExtraBold": "fonts/Poppins-ExtraBold.ttf",
};

function ensureFontFaces(): void {
  if (typeof document === "undefined" || document.getElementById(FONT_STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = FONT_STYLE_ID;
  style.textContent = Object.entries(FONT_FILES)
    .map(
      ([family, file]) =>
        `@font-face{font-family:"${family}";src:url("${staticFile(file)}") format("truetype");font-weight:100 900;font-style:normal;font-display:block;}`,
    )
    .join("\n");
  document.head.appendChild(style);
}

function useCaptionFonts(): void {
  ensureFontFaces();
  const [handle] = useState(() => delayRender("Loading caption fonts"));
  useEffect(() => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      continueRender(handle);
    };
    const families = Object.keys(FONT_FILES);
    const loads = families.flatMap((family) =>
      ["400", "700", "800", "900"].map((weight) =>
        document.fonts.load(`${weight} 48px "${family}"`).catch(() => []),
      ),
    );
    Promise.all(loads)
      .then(() => document.fonts.ready)
      .catch(() => undefined)
      .finally(finish);
    const guard = setTimeout(finish, 8000);
    return () => clearTimeout(guard);
  }, [handle]);
}

// ---------------------------------------------------------------------------
// Sky gradient backdrop (canvas texture, deterministic)
// ---------------------------------------------------------------------------

const SkyGradient: React.FC<{
  position: [number, number, number];
  width: number;
  height: number;
  top: string;
  mid: string;
  bottom: string;
}> = ({ position, width, height, top, mid, bottom }) => {
  const texture = useMemo(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 4;
    canvas.height = 256;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      const grad = ctx.createLinearGradient(0, 0, 0, 256);
      grad.addColorStop(0, top);
      grad.addColorStop(0.55, mid);
      grad.addColorStop(1, bottom);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 4, 256);
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.needsUpdate = true;
    return tex;
  }, [top, mid, bottom]);
  return (
    <mesh position={position}>
      <planeGeometry args={[width, height]} />
      <meshBasicMaterial map={texture} toneMapped={false} fog={false} />
    </mesh>
  );
};

// ---------------------------------------------------------------------------
// Scene: set + cast for the active shot
// ---------------------------------------------------------------------------

const SceneRig: React.FC<{
  shot: Law08Shot;
  shotProgress: number;
  frame: number;
  timeSec: number;
}> = ({ shot, shotProgress, frame, timeSec }) => {
  const rooftop = shotUsesRooftop(shot);
  const framing = resolveFramingPreset(shot);
  const actors = shot.actors || [];
  const solo = isSoloCloseup(framing, actors.length);
  const leadIdx = solo ? leadActorIndex(actors, framing) : -1;
  const words = BLUEPRINT.words;

  const castById = useMemo(() => new Map(BLUEPRINT.cast.map((c) => [c.id, c])), []);

  // Camera plan inputs: lead head position + group focus.
  const headFor = (idx: number): [number, number, number] => {
    const a = actors[idx];
    if (!a) return [0, 1.85, 0.1];
    const x = actorWorldX(a.anchor?.x ?? 0.5);
    const z = actorWorldZ(a.layer_depth ?? 0.66);
    const scale = a.scale ?? 1;
    return [x, 2.02 * scale, z];
  };
  const camIdx = solo ? leadIdx : framing === "closeup_center" ? 0 : -1;
  const head: [number, number, number] =
    framing === "wide_2shot" ? [0, 1.82, 0.1] : camIdx >= 0 ? headFor(camIdx) : headFor(0);

  const isFinalShot = shot.index === BLUEPRINT.shots.length - 1;
  const plan: CameraPlan = {
    preset: shot.camera_preset || shot.camera?.preset || "establishing_hold",
    framing,
    progress: clamp01(shotProgress),
    localFrame: frame - shot.a,
    direction: shot.camera?.direction ?? 1,
    intensity: shot.camera?.intensity ?? 1,
    focus: [0, 0, 0.2],
    head,
    isRooftop: rooftop,
    isFinalShot,
  };

  return (
    <>
      <CameraDirector plan={plan} />

      {/* Atmosphere per set */}
      {rooftop ? (
        <>
          <fog attach="fog" args={["#F0B87A", 25, 90]} />
          <color attach="background" args={["#F0B87A"]} />
          <SkyGradient position={[0, 9, -75]} width={110} height={40} top="#F5C168" mid="#F09A4A" bottom="#C96A3E" />
        </>
      ) : (
        <>
          <fog attach="fog" args={["#4A3A56", 14, 46]} />
          <color attach="background" args={["#4A3A56"]} />
          <SkyGradient position={[0, 7, -30]} width={70} height={32} top="#4A3A66" mid="#7A4E68" bottom="#B06A5E" />
        </>
      )}

      {rooftop ? <WorliRooftop frame={frame} /> : <BossCabin frame={frame} />}

      {actors.map((actor, idx) => {
        if (solo && idx !== leadIdx) return null;
        const member = castById.get(actor.cast_id);
        if (!member) return null;

        const isLead = idx === 0;
        const expression =
          isLead && (shot.expression_sequence?.length ?? 0) > 0
            ? resolveShotExpression(shot, shotProgress)
            : actor.expression;
        const lip = resolveLipSync(words, shot, Boolean(actor.talk), timeSec, frame);

        const x = actorWorldX(actor.anchor?.x ?? 0.5);
        const z = actorWorldZ(actor.layer_depth ?? 0.66);
        const yaw = actorYaw(actor.anchor?.x ?? 0.5);

        // Look toward the counterpart (180° screen-direction lock reinforcement).
        const other = actors.find((_, i) => i !== idx);
        const otherX = other ? actorWorldX(other.anchor?.x ?? 0.5) : x;
        const lookYaw = other ? (otherX > x ? 0.22 : -0.22) : 0;
        const pointSide: 1 | -1 = other ? (otherX > x ? 1 : -1) : 1;

        return (
          <BeanHead
            key={`${actor.cast_id}-${idx}`}
            member={member}
            expression={expression}
            action={actor.action || "idle"}
            talk={Boolean(actor.talk)}
            lip={lip}
            frame={frame}
            position={[x, 0, z]}
            yaw={yaw}
            lookYaw={lookYaw}
            pointSide={pointSide}
            handProp={handPropFor(actor.prop || actor.hand_prop)}
            scale={actor.scale ?? member.scale}
          />
        );
      })}
    </>
  );
};

// ---------------------------------------------------------------------------
// Composition
// ---------------------------------------------------------------------------

export const Cartoon3DShort: React.FC<Cartoon3DProps> = (props) => {
  const frame = useCurrentFrame();
  const video = useVideoConfig();
  const fps = Math.max(1, video.fps || BLUEPRINT.fps || 30);
  const width = video.width || BLUEPRINT.width;
  const height = video.height || BLUEPRINT.height;

  useCaptionFonts();

  const shots = useMemo(
    () => [...BLUEPRINT.shots].sort((a, b) => a.a - b.a),
    [],
  );
  const totalFrames = Math.max(1, BLUEPRINT.total_frames);
  const timeSec = frame / fps;

  const activeEntry = useMemo(() => {
    const found = shots.find((shot) => frame >= shot.a && frame < shot.b);
    const shot = found || shots[shots.length - 1];
    const shotIndex = shots.indexOf(shot);
    const shotStart = shot.a;
    const shotEnd = Math.max(shotStart + 1, shot.b);
    const shotFrames = Math.max(1, shotEnd - shotStart);
    const localFrame = Math.max(0, frame - shotStart);
    return { shot, shotIndex, shotStart, shotFrames, localFrame };
  }, [frame, shots]);

  const { shot, shotIndex, shotFrames, localFrame } = activeEntry;
  const shotProgress = clamp01(localFrame / shotFrames);

  const voiceSrc = staticFile(props.audio?.trim() || AUDIO_FILES.voice);
  const bedSrc = staticFile(AUDIO_FILES.bed);
  const sfxSrc = staticFile(AUDIO_FILES.sfx);

  return (
    <AbsoluteFill style={{ backgroundColor: "#1B1725", overflow: "hidden" }}>
      {/* Audio mix: VO full level; synthesized bed + cut SFX at HALF voice level */}
      <Audio src={voiceSrc} volume={AUDIO_MIX.voice} />
      <Audio src={bedSrc} volume={AUDIO_MIX.bed} />
      <Audio src={sfxSrc} volume={AUDIO_MIX.sfx} />

      <ThreeCanvas
        width={width}
        height={height}
        shadows
        camera={{ fov: 42, near: 0.1, far: 220, position: [0, 2.1, 7] }}
        gl={{ antialias: true, alpha: false, powerPreference: "high-performance" }}
        style={{ position: "absolute", inset: 0 }}
      >
        <SceneRig shot={shot} shotProgress={shotProgress} frame={frame} timeSec={timeSec} />
      </ThreeCanvas>

      <OverlayStack
        shot={shot}
        shotIndex={shotIndex}
        localFrame={localFrame}
        shotFrames={shotFrames}
        frame={frame}
        fps={fps}
        width={width}
        height={height}
        words={BLUEPRINT.words}
        topCardConfig={BLUEPRINT.topCardConfig}
        captionConfig={BLUEPRINT.captionConfig}
        fxConfig={BLUEPRINT.fxConfig}
      />
    </AbsoluteFill>
  );
};