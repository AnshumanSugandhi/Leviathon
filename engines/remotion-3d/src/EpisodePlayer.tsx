import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  getStaticFiles,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";

import {
  buildSet,
  buildPropWithOptionalGlb,
  isSpritePropKey,
  spritePropSrc,
  SET_ANCHORS,
  TABLETOP_PROPS,
  VEHICLE_PROPS,
  SET_INTERIOR_BOUNDS,
  clampVec3,
  applyLightPreset,
  type Vec3,
  type InteriorBounds,
} from "./sets";
import { buildStageArchetype } from "./stageArchetypes";
import {
  drawActorTexture,
  createActorMaterial,
  createContactBlobMaterial,
  makeOutfit,
  mapExpr,
  NOINK,
} from "./actors";
import { getSetComponent } from "./engines/cartoon3d/sets";
import { LIGHTS, LOOK } from "./lights";
import { resolveGradeParams } from "./grade";
import { TONE, CHAR } from "./shade";
import { RoundfolkActor } from "./roundfolk";
import { SpriteProp } from "./SpriteProp";
import { buildHeroProp, buildSmartphone } from "./heroProps";
import type {
  EpisodeProps,
  ShotSpec,
  CastMember,
  ShotActor,
  WordTiming,
  HudBadge,
  CaptionConfig,
  FxConfig,
  DirectorScore,
  VisualInsert,
  SceneDirection,
  CameraMove,
  CardSpec,
  StageConfig,
  StageArchetypeResult,
  OfficeMood,
} from "./types";
import {
  DEFAULT_CAPTION_CONFIG,
  DEFAULT_FX_CONFIG,
  normalizeOfficeMood,
} from "./types";

function smootherstep(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return x * x * x * (x * (x * 6 - 15) + 10);
}

/** Ease-out with a subtle 7% anticipation pull before settling smoothly. */
function anticipateEase(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  if (x < 0.08) {
    const p = x / 0.08;
    return -0.025 * Math.sin(p * Math.PI);
  }
  const u = (x - 0.08) / 0.92;
  return 1 - Math.pow(1 - u, 3);
}

/** Cubic ease-in-out: slow start, fast middle, slow settle (used for the camera keyframe rig). */
function cubicEaseInOut(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}

/** Ease-out: fast start, gentle settle. Used for the punch_in 10-frame zoom. */
function easeOut(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return 1 - Math.pow(1 - x, 3);
}

function hashSeed(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % 997;
}

// `staticFile()` never verifies that a file exists, so an optional .glb that was never bundled
// still triggers a 404 network request (and a console error on every render). `getStaticFiles()`
// gives the real public/ manifest; cache it once per render tab and fall back to procedural.
let staticFileNames: Set<string> | null = null;
function staticFileIfExists(name: string): string | undefined {
  if (typeof window === "undefined") return undefined;
  if (!staticFileNames) {
    try {
      staticFileNames = new Set(getStaticFiles().map((file) => file.name.replace(/\\/g, "/")));
    } catch {
      staticFileNames = new Set();
    }
  }
  return staticFileNames.has(name) ? staticFile(name) : undefined;
}

// Pre-baked monochrome film grain. The old inline SVG noise filter forced Chromium to
// recompute procedural Perlin noise for the full-screen overlay on every frame. One 220x220 PNG
// baked at module load keeps the exact same look for nearly zero per-frame cost.
let filmGrainUrl: string | null = null;
function getFilmGrainUrl(): string {
  if (filmGrainUrl !== null) return filmGrainUrl;
  if (typeof document === "undefined") return "";
  const size = 220;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    filmGrainUrl = "";
    return filmGrainUrl;
  }
  const pixels = ctx.createImageData(size, size);
  let state = 0x9e3779b9; // deterministic xorshift32: every tab bakes identical grain
  for (let i = 0; i < pixels.data.length; i += 4) {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    const v = 90 + ((state >>> 0) % 140); // 90..229 around neutral gray for overlay blend
    pixels.data[i] = v;
    pixels.data[i + 1] = v;
    pixels.data[i + 2] = v;
    pixels.data[i + 3] = 153; // 60% alpha, matching the old SVG rect
  }
  ctx.putImageData(pixels, 0, 0);
  filmGrainUrl = canvas.toDataURL("image/png");
  return filmGrainUrl;
}

function syncLightingUniforms(light: "day" | "golden" | "night") {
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

const OPEN_WALK_ANCHORS = new Set([
  "cubicle_aisle",
  "sidewalk_left",
  "crosswalk_center",
  "street_start",
  "path_bend",
  "plaza_center",
]);

function resolveAnchor(setId: string, anchorName: string, idx: number, total: number): Vec3 {
  const setAnchors = SET_ANCHORS[setId] || SET_ANCHORS.office_interior;
  const base = setAnchors[anchorName] || Object.values(setAnchors)[0] || [0, 0, 0];
  const spread = (idx - (total - 1) / 2) * 1.45;
  return [base[0] + spread, base[1], base[2]];
}

// ---------------------------------------------------------------------------------------------
// MP2: shot-locked acting state
//
// Everything below exists because per-WORD state was leaking into per-SHOT decisions. The
// rendered Salary Negotiation Short (job 20261215-103938) cut to a new camera angle in the middle
// of Shot 4: `activeSpeaker` was read from the word under the playhead, so the moment Whisper's
// timestamps hit the 1.3s gap between "sir" and "notice" the speaker became "" and the rig
// re-targeted from the speaker to the group midpoint (a visible camera teleport at 0:22-0:24).
// Reaction bubbles, nametags and the speaker's gesture pose blinked on the same gaps, and the
// stationary `watercooler` actor played a `walk` action, which roundfolk renders as leg swing +
// body bob with zero displacement: a treadmill.
//
// Rule: shot metadata owns speaker / rig / pose / bubbles / nametags / props. Word timestamps own
// ONLY the mouth (lip-sync) and the caption bar.
// ---------------------------------------------------------------------------------------------

/** Body-channel actions that displace the legs and bob the torso. */
const LOCOMOTION_ACTIONS = new Set(["walk", "march", "run"]);

function readGroundVector(value: unknown): [number, number] | null {
  if (Array.isArray(value) && value.length >= 2) {
    const x = Number(value[0]);
    const z = Number(value[value.length - 1]);
    if (Number.isFinite(x) && Number.isFinite(z)) return [x, z];
  }
  if (value && typeof value === "object") {
    const raw = value as Record<string, unknown>;
    const x = Number(raw.x);
    const z = Number(raw.z ?? raw.y);
    if (Number.isFinite(x) && Number.isFinite(z)) return [x, z];
  }
  return null;
}

/**
 * Whether this actor actually changes its `[x, z]` position across the shot.
 *
 * The renderer places an actor at its anchor for the whole shot; there is no per-shot path, so a
 * `walk`/`march`/`run` action at an ordinary anchor can only ever swing the legs and bob the body
 * *on the spot*. That is the "walking in place" treadmill. Translation is real when either:
 *  - the shot metadata declares both endpoints (`walk_from`/`walk_to` as `[x, z]` or `{x, z}`),
 *  - `translate: true` is set explicitly, or
 *  - the actor plays a locomotion action at an OPEN_WALK_ANCHOR, which roundfolk slides 1.6 units
 *    across the shot (aisle / sidewalk / crosswalk / path). Everywhere else: feet planted.
 */
function actorTravels(actor: ShotActor): boolean {
  const meta = actor as unknown as Record<string, unknown>;
  if (meta.translate === false) return false;
  const from = readGroundVector(meta.walk_from ?? meta.travel_from ?? meta.path_from);
  const to = readGroundVector(meta.walk_to ?? meta.travel_to ?? meta.path_to);
  if (from && to) return Math.hypot(to[0] - from[0], to[1] - from[1]) > 0.35;
  if (meta.translate === true) return true;
  const acts =
    Array.isArray(actor.actions) && actor.actions.length > 0 ? actor.actions : [actor.action];
  const wantsLocomotion = acts.some((a) =>
    LOCOMOTION_ACTIONS.has(String(a || "").toLowerCase()),
  );
  return wantsLocomotion && OPEN_WALK_ANCHORS.has(actor.anchor);
}

/** Kabir owns both the narrator cast slot and the explicit `kabir` alias in legacy blueprints. */
function isKabirAliasId(id: string): boolean {
  const v = String(id || "").trim().toLowerCase();
  return v === "narrator" || v === "kabir";
}

/**
 * Compare two actor identifiers, treating `narrator` and `kabir` as the same on-screen character.
 * Used by speaker resolution, lip-sync, expression matching and shot targeting so Kabir lip-syncs
 * and owns his `char_expressions` entry regardless of which alias a blueprint/word track emits.
 */
function sameActorId(a: string, b: string): boolean {
  const x = String(a || "").trim().toLowerCase();
  const y = String(b || "").trim().toLowerCase();
  if (!x || !y) return false;
  if (x === y) return true;
  return isKabirAliasId(x) && isKabirAliasId(y);
}

/**
 * Actions handed to roundfolk for this shot.
 *
 * - Locomotion only survives when the actor genuinely translates (see `actorTravels`), otherwise
 *   the feet stay planted and the body channel falls back to its next action (or `idle`).
 * - The shot's speaker always carries `talk`, so the talking arm gesture and the head nod hold
 *   through the silence gaps between transcribed words. `isSpeaking` still flickers with the word
 *   track (that is the mouth), but the pose no longer collapses to the rest position mid-sentence.
 */
function resolveRenderedActions(
  actor: ShotActor,
  travels: boolean,
  isShotSpeaker: boolean,
): string[] {
  const raw =
    Array.isArray(actor.actions) && actor.actions.length > 0
      ? actor.actions.map((a) => String(a || "").toLowerCase())
      : [String(actor.action || "idle").toLowerCase()];
  const cleaned = raw.filter(Boolean);
  const kept = travels ? cleaned : cleaned.filter((a) => !LOCOMOTION_ACTIONS.has(a));
  const base = kept.length > 0 ? kept : ["idle"];
  if (isShotSpeaker && !base.includes("talk")) return [...base, "talk"];
  return base;
}

/**
 * The actor who speaks in this shot, decided from the WHOLE shot window and then frozen for every
 * frame of it. Returns "" when the shot has no identifiable speaker.
 *
 * Priority: the word track's clear majority speaker inside the window (cast ids that are not in
 * this shot are ignored; Kabir/narrator IS counted when the narrator actor is in the shot so he
 * gets talk pose + lip-sync), otherwise the shot's only actor. Because the value is computed from
 * the full window it cannot blink off during a transcription gap, so the camera rig, the reaction
 * bubbles and the nametags stay locked for the whole shot.
 */
function resolveShotSpeaker(
  shot: ShotSpec,
  words: WordTiming[] | undefined,
  cast: CastMember[],
  fps: number,
): string {
  const shotActors =
    shot.actors && shot.actors.length > 0
      ? shot.actors
      : [{ cast_id: cast[0]?.id || "bunty" }];
  const known = new Set(
    shotActors.map((a) => String(a.cast_id || "").trim().toLowerCase()).filter(Boolean),
  );
  const castNameById = new Map<string, string>();
  for (const member of cast) {
    const id = String(member.id || "").trim().toLowerCase();
    const name = String(member.name || "").trim().toLowerCase();
    if (id && name) castNameById.set(id, name);
  }
  const resolveKnownSpeaker = (raw: string): string => {
    if (!raw) return "";
    if (known.has(raw)) return raw;
    for (const id of known) {
      if (sameActorId(id, raw)) return id;
      if (castNameById.get(id) === raw) return id;
    }
    return "";
  };
  const safeFps = Math.max(1, fps || 30);
  const startSec = shot.a / safeFps;
  const endSec = shot.b / safeFps;
  const tally = new Map<string, number>();
  let best = "";
  let bestCount = 0;
  for (const word of words || []) {
    if (!(word.e > startSec && word.s < endSec)) continue;
    const spk = resolveKnownSpeaker(String(word.speaker || "").trim().toLowerCase());
    if (!spk) continue;
    const count = (tally.get(spk) || 0) + 1;
    tally.set(spk, count);
    if (count > bestCount) {
      best = spk;
      bestCount = count;
    }
  }
  if (best) return best;
  const onlyActors = [...known];
  return onlyActors.length === 1 ? onlyActors[0] : "";
}

/**
 * Stop large flat set pieces (back walls, side walls, storefront panels) from sampling the
 * character shadow map.
 *
 * Those planes are the only surfaces that receive a character's directional shadow across their
 * full face. At a close-up camera distance a 1024px shadow map spans a metre per texel there, so
 * the silhouette behind the actor is a staircase of blocks (the 0:48-0:51 outro of the Salary
 * Negotiation Short). Walls keep their real lighting from the light itself; the soft contact
 * shadow blob under each actor still grounds them.
 */
function disableBackdropShadowReceiving(root: THREE.Object3D): void {
  const box = new THREE.Box3();
  const size = new THREE.Vector3();
  root.updateWorldMatrix(true, true);
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!(mesh as unknown as { isMesh?: boolean }).isMesh) return;
    if (!mesh.receiveShadow) return;
    box.setFromObject(mesh);
    if (box.isEmpty()) return;
    box.getSize(size);
    // Tall + wide + thin => a wall/backdrop panel. A floor, desk, chair or prop never matches.
    const maxGround = Math.max(size.x, size.z);
    const minDim = Math.min(size.x, size.y, size.z);
    if (size.y > 2.2 && maxGround > 5.5 && minDim < 1.6) {
      mesh.receiveShadow = false;
    }
  });
}

function computeCameraRig(
  preset: string,
  focus: Vec3,
  t: number,
  kickX: number,
  bounds?: InteriorBounds,
  lookAtTarget?: Vec3,
  shotIndex: number = 0,
  localFrame?: number,
): { pos: Vec3; lookAt: Vec3; fov: number } {
  const s = Math.max(-0.04, Math.min(1.04, anticipateEase(t) * 0.65 + smootherstep(t) * 0.35));
  const ease = cubicEaseInOut(t);
  const [fx, fy, fz] = focus;
  const headY = fy + 1.65;

  let pos: Vec3 = [fx, fy, fz];
  let lookAt: Vec3 = [fx, headY, fz];
  let fov = 40;

  switch (preset) {
    case "closeup_eyes":
      pos = [fx + kickX + (s - 0.5) * 0.25, headY + 0.15, fz + 3.4 - s * 0.35];
      lookAt = [fx, headY + 0.1, fz];
      fov = 34;
      break;
    case "low_hero":
      pos = [fx + kickX - 0.6 + s * 0.5, fy + 0.85, fz + 5.2 - s * 0.5];
      lookAt = [fx, headY + 0.35, fz];
      fov = 40;
      break;
    case "tracking_side": {
      const panX = Math.max(-0.9, Math.min(0.9, (s - 0.5) * 1.8));
      pos = [fx + panX + kickX, fy + 2.1, fz + 7.4];
      lookAt = [fx, headY, fz];
      fov = 40;
      break;
    }
    case "over_shoulder": {
      const shoulderPan = Math.max(-1.05, Math.min(-0.45, -1.05 + s * 0.4));
      pos = [fx + shoulderPan + kickX, headY + 0.35, fz + 5.2 - s * 0.3];
      lookAt = [fx, headY, fz];
      fov = 40;
      break;
    }
    case "aerial_drop":
      pos = [fx + kickX, fy + 12.0 - s * 4.5, fz + 14.0 - s * 3.0];
      lookAt = [fx, fy + 1.2, fz];
      fov = 46;
      break;
    case "dramatic_push":
      pos = [fx + kickX, headY + 0.2, fz + 7.4 - s * 2.6];
      lookAt = [fx, headY, fz];
      fov = 38;
      break;
    case "establishing_wide": {
      const widePan = Math.max(-1.2, Math.min(1.2, -1.0 + s * 2.0));
      pos = [fx + widePan + kickX, fy + 4.6, fz + 15.5 - s * 1.4];
      lookAt = [fx, fy + 1.8, fz];
      fov = 44;
      break;
    }
    case "prop_pullback": {
      // Start zoomed tight (z - 2.4, slight pitch down) and dolly back to standard medium framing.
      const start: Vec3 = [fx, fy + 1.1, fz - 2.4];
      const end: Vec3 = [fx + kickX * 0.25, fy + 2.2, fz + 7.2];
      pos = [
        start[0] + (end[0] - start[0]) * ease,
        start[1] + (end[1] - start[1]) * ease,
        start[2] + (end[2] - start[2]) * ease,
      ];
      // Slight pitch down at the start (looking just below head height), settling on the head.
      lookAt = [fx, headY - 0.35 * (1 - ease), fz];
      fov = 30;
      break;
    }
    case "ots_sparring": {
      // Over-the-shoulder shot-reverse-shot: alternate +/- 1.15 X angle by shot index so
      // back-and-forth dialogue cuts between the two shoulders.
      const side = (shotIndex % 2 === 0 ? -1.15 : 1.15) + kickX * 0.2;
      pos = [fx + side, headY + 0.35, fz + 5.2 - ease * 0.3];
      lookAt = [fx, headY, fz];
      fov = 40;
      break;
    }
    case "punch_in": {
      // Fast ease-out zoom (z - 1.6) over the first 10 frames onto the speaker's chest/head,
      // then settling into standard medium framing.
      const punchFrames = 10;
      const frames = localFrame !== undefined ? Math.max(0, localFrame) : t * 1000;
      const zDolly = 1.6 * (1 - easeOut(Math.min(frames, punchFrames) / punchFrames));
      pos = [fx + kickX, headY + 0.2, fz + 7.2 - zDolly];
      // Tight FOV while zoomed in, relaxing back to medium as the dolly settles.
      fov = 34 + 6 * easeOut(Math.min(frames, punchFrames) / punchFrames);
      break;
    }
    case "parallax_track": {
      // Smooth lateral glide (x from -1.4 to +1.4) across the shot duration.
      const glideX = -1.4 + 2.8 * ease;
      pos = [fx + glideX + kickX, fy + 2.2, fz + 7.2];
      lookAt = [fx, headY, fz];
      fov = 40;
      break;
    }
    case "iso_sweep": {
      // Elevated 45-degree diagonal pan (y + 2.2, x sweep) for overview beats.
      const sweepX = -1.4 + 2.8 * ease;
      pos = [fx + sweepX + kickX, fy + 2.2 + 2.2, fz + 10.0];
      lookAt = [fx, fy + 1.0, fz];
      fov = 46;
      break;
    }
    case "medium_two_shot":
    default:
      pos = [fx + kickX + (s - 0.5) * 0.6, fy + 2.2, fz + 7.2 - s * 0.7];
      lookAt = [fx, headY, fz];
      fov = 40;
      break;
  }

  // Clamp camera strictly inside the active room's interior bounds so it can never spawn behind
  // a wall, window, or prop mesh.
  if (bounds) {
    pos = clampVec3(pos, bounds);
    // Guarantee the camera stays in front of the focus (actors). If the bounds clamp pushed the
    // camera behind the group, push it back in front so the speaking actor is never occluded by
    // a wall/desk and the nametag is never projected onto a blank blue window.
    if (pos[2] < focus[2] + 1.5) {
      pos[2] = focus[2] + 1.5;
    }
  }

  // lookAt targets the active shot.speaker's actual chest/head coordinates with clear line-of-sight.
  if (lookAtTarget) {
    lookAt = [lookAtTarget[0], lookAtTarget[1] + 1.6, lookAtTarget[2]];
  }

  return { pos, lookAt, fov };
}

interface ActorCardProps {
  actor: ShotActor;
  member: CastMember | undefined;
  position: Vec3;
  light: "day" | "golden" | "night";
  frame: number;
  localFrame: number;
  t: number;
  isSpeaking: boolean;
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
  t,
  isSpeaking,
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
  const tex = drawActorTexture(
    outfit,
    mapExpr(actor.expression),
    actor.action,
    actor.facing || "camera",
    frame,
    seed,
    isSpeaking,
    `card|${actor.cast_id}|${seed}|${renderHeight}`,
  );
  const cardMat = useMemo(() => createActorMaterial(tex, renderHeight), [tex, renderHeight]);

  const blobMat = useMemo(() => createContactBlobMaterial(light), [light]);

  useEffect(() => {
    return () => {
      // The canvas texture is cached per actor (see actors.ts) — only the per-frame material dies.
      cardMat.dispose();
    };
  }, [cardMat]);

  const isMoving = actor.action === "walk" || actor.action === "march" || actor.action === "run";
  const walkOffsetX =
    actor.action === "walk" && OPEN_WALK_ANCHORS.has(actor.anchor) ? (t - 0.5) * 1.6 : 0;
  const worldX = position[0] + walkOffsetX;
  const bob = isMoving ? Math.abs(Math.sin(localFrame * 0.28)) * 0.1 : Math.sin(localFrame * 0.08 + seed) * 0.015;
  const cardH = 2.65 * scale;
  const cardW = cardH * 0.6;
  const yaw = Math.atan2(cameraPos[0] - worldX, cameraPos[2] - position[2]);
  const flipX = actor.facing === "left" ? -1 : 1;

  return (
    <group position={[worldX, position[1], position[2]]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]} material={blobMat}>
        <planeGeometry args={[1.35 * scale, 0.65 * scale]} />
      </mesh>
      <mesh
        position={[0, cardH / 2 + bob, 0]}
        rotation={[0, yaw, 0]}
        scale={[flipX, 1, 1]}
        material={cardMat}
        castShadow={LIGHTS[light].actorShadow}
        onUpdate={(self) => self.layers.set(NOINK)}
      >
        <planeGeometry args={[cardW, cardH]} />
      </mesh>
    </group>
  );
};

/** Mandatory burned-in word-synced kinetic caption overlay, style-configurable from the Frame Editor. */
const stripQuotes = (w: string) =>
  w.replace(/^["'\u2018\u2019\u201c\u201d]+|["'\u2018\u2019\u201c\u201d]+$/g, "");

/** PeakCut's 11 signature caption faces: family name -> bundled TTF in public/fonts. */
export const FONT_FILES: Record<string, string> = {
  "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
  "Poppins Black": "Poppins-Black.ttf",
  Anton: "Anton-Regular.ttf",
  "Archivo Black": "ArchivoBlack-Regular.ttf",
  "Bebas Neue": "BebasNeue-Regular.ttf",
  Bangers: "Bangers-Regular.ttf",
  "Luckiest Guy": "LuckiestGuy-Regular.ttf",
  "Lilita One": "LilitaOne-Regular.ttf",
  "Titan One": "TitanOne-Regular.ttf",
  "Permanent Marker": "PermanentMarker-Regular.ttf",
  Righteous: "Righteous-Regular.ttf",
};

export const FONT_FAMILIES = Object.keys(FONT_FILES);

const FONT_STYLE_ID = "peakcut-caption-fonts";

/** Inject @font-face rules for every PeakCut face once, pointing at Remotion's static bundle. */
function ensureFontFaces(): void {
  if (typeof document === "undefined" || document.getElementById(FONT_STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = FONT_STYLE_ID;
  style.textContent = Object.entries(FONT_FILES)
    .map(
      ([family, file]) =>
        `@font-face{font-family:"${family}";src:url("${staticFile(
          `fonts/${file}`,
        )}") format("truetype");font-weight:100 900;font-style:normal;font-display:block;}`,
    )
    .join("\n");
  document.head.appendChild(style);
}

/**
 * Remotion waits for the selected caption face before shooting frame 0, so a render never
 * bakes a fallback font into the first seconds of the video.
 */
export function useCaptionFont(fontFamily: string): void {
  ensureFontFaces();
  const [handle] = useState(() => delayRender(`Loading caption font "${fontFamily}"`));
  useEffect(() => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      continueRender(handle);
    };
    const loads = ["400", "700", "800", "900"].map((weight) =>
      document.fonts.load(`${weight} 48px "${fontFamily}"`).catch(() => []),
    );
    Promise.all(loads)
      .then(() => document.fonts.ready)
      .catch(() => undefined)
      .finally(finish);
    // Never hang a render if the browser throttles font loading.
    const guard = setTimeout(finish, 8000);
    return () => clearTimeout(guard);
  }, [handle, fontFamily]);
}

export const CaptionBar: React.FC<{ words: WordTiming[]; nowSec: number; config: CaptionConfig; height?: number }> = ({
  words,
  nowSec,
  config,
  height = 1920,
}) => {
  const {
    position,
    bottomPct,
    style,
    fontSize,
    highlightColor,
    fontFamily,
    uppercase,
    outlineWidth,
    wordsPerLine,
  } = config;
  const captionFrame = useCurrentFrame();
  const { fps: captionFps } = useVideoConfig();
  if (!words || words.length === 0) return null;

  let activeIdx = -1;
  for (let i = 0; i < words.length; i++) {
    if (nowSec >= words[i].s - 0.04 && nowSec <= words[i].e + 0.12) {
      activeIdx = i;
      break;
    }
  }
  if (activeIdx < 0) return null;

  // Group words into chunks of at most `wordsPerLine` words (PeakCut 1-4) OR max 20 characters
  // so a long word never clips past the frame edge.
  const maxWords = Math.min(4, Math.max(1, Math.round(wordsPerLine ?? 3) || 3));
  const chunks: Array<{ start: number; items: Array<{ w: WordTiming; idx: number; text: string }> }> = [];
  let curStart = 0;
  let curItems: Array<{ w: WordTiming; idx: number; text: string }> = [];
  let curChars = 0;
  for (let i = 0; i < words.length; i++) {
    const clean = stripQuotes(words[i].w);
    const nextChars = curItems.length === 0 ? clean.length : curChars + 1 + clean.length;
    const prev = curItems.length > 0 ? curItems[curItems.length - 1].w : null;
    const shotChanged =
      curItems.length > 0 &&
      (words[i].shot_index !== undefined || prev?.shot_index !== undefined) &&
      words[i].shot_index !== prev?.shot_index;
    const sentenceBreak =
      curItems.length > 0 && /[.!?]$/.test(stripQuotes(prev!.w).trim());
    if (curItems.length > 0 && (curItems.length >= maxWords || nextChars > 20 || shotChanged || sentenceBreak)) {
      chunks.push({ start: curStart, items: curItems });
      curStart = i;
      curItems = [];
      curChars = 0;
    }
    if (curItems.length === 0) curStart = i;
    curItems.push({ w: words[i], idx: i, text: clean });
    curChars = curItems.length === 1 ? clean.length : curChars + 1 + clean.length;
  }
  if (curItems.length > 0) chunks.push({ start: curStart, items: curItems });

  const activeChunk =
    chunks.find((c) => activeIdx >= c.start && activeIdx < c.start + c.items.length) || chunks[0];
  const chunkStart = activeChunk.start;
  const visible = activeChunk.items
    .map((item, relIdx) => ({ w: item.w, idx: relIdx, text: item.text }))
    .filter((item) => item.text.length > 0);

  const vertical: React.CSSProperties =
    position === "top"
      ? { top: `${bottomPct}%` }
      : position === "middle"
        ? { top: "50%", transform: "translateY(-50%)" }
        : { bottom: `${bottomPct}%` };

  // Layer 03 / Frame Editor expose 24-92px; keep the burned-in captions honest instead of capping at 42.
  // Scale by frame height so the same fontSize keeps the same relative size in 16:9 / 1:1 (1080p tall)
  // as in 9:16 (1920 tall) instead of looming or clipping.
  const heightScale = Math.max(0.45, Math.min(1.25, (height || 1920) / 1920));
  const baseFont = Math.max(12, Math.round(Math.min(92, Math.max(20, fontSize || 42)) * heightScale));
  const isKaraoke = style === "karaoke";
  const isMinimal = style === "minimal";
  const isBold = style === "bold";
  const family = `"${fontFamily || "Poppins ExtraBold"}", "Poppins ExtraBold", Inter, "Arial Black", system-ui, sans-serif`;
  const transform = uppercase === false ? "none" : "uppercase";
  const strokePx = Math.max(0, Math.min(10, Math.round((outlineWidth ?? 4) * heightScale)));
  // Active-word spring pop: the spoken word springs 1.0 -> 1.12 (overshoot) then settles,
  // so bottom captions (incl. Deadlock2DShort) feel punchy instead of flat.
  const framesSinceActive = Math.max(
    0,
    captionFrame - Math.round(words[activeIdx].s * (captionFps || 30))
  );
  const activeSpring = spring({
    frame: Math.max(0, framesSinceActive),
    fps: captionFps || 30,
    config: { damping: 14, stiffness: 200, mass: 0.6 },
  });
  const activeWordScale = interpolate(activeSpring, [0, 0.5, 1], [1, 1.12, 1.05], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        ...vertical,
        zIndex: 40,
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
          alignItems: "center",
          // The active word springs to 1.12x with up to 10px of text stroke, so at a 12px
          // column gap the pop visually merged adjacent words ("UNKO DISCOUNT NAHI",
          // "PREMIUM TALENT"). +5px of breathing room keeps every word cleanly separated.
          columnGap: "17px",
          rowGap: "6px",
          maxWidth: "84%",
          width: "fit-content",
          margin: "0 auto",
          ...(style === "pill"
            ? { background: "rgba(11, 13, 20, 0.68)", padding: "8px 18px", borderRadius: 14 }
            : { padding: "8px 18px" }),
        }}
      >
        {visible.map(({ w, idx, text }) => {
          const isCurrent = chunkStart + idx === activeIdx;
          const spoken = chunkStart + idx < activeIdx;

          if (isKaraoke) {
            // Each word is its own chip: sung words dim, the active word fills with the accent.
            return (
              <span
                key={`${chunkStart + idx}-${w.w}`}
                style={{
                  display: "inline-block",
                  transform: isCurrent ? `scale(${activeWordScale})` : undefined,
                  fontFamily: family,
                  fontWeight: 800,
                  fontSize: baseFont,
                  lineHeight: 1.15,
                  textTransform: transform,
                  color: isCurrent ? "#0B0D14" : "#FFFFFF",
                  background: isCurrent ? highlightColor : "rgba(11, 13, 20, 0.62)",
                  padding: "2px 12px",
                  borderRadius: 10,
                  opacity: isCurrent ? 1 : spoken ? 0.62 : 0.88,
                  WebkitTextStroke: isCurrent || strokePx === 0
                    ? "0"
                    : `${Math.min(4, strokePx)}px rgba(11,13,20,0.85)`,
                  boxShadow: isCurrent ? `0 6px 22px ${highlightColor}55` : "none",
                }}
              >
                {text}
              </span>
            );
          }

          return (
            <span
              key={`${chunkStart + idx}-${w.w}`}
              style={{
                display: "inline-block",
                fontFamily: family,
                fontWeight: isMinimal ? 700 : 900,
                fontSize: baseFont,
                lineHeight: 1.15,
                textTransform: isMinimal && uppercase === false ? "none" : transform,
                letterSpacing: isBold ? "1px" : 0,
                color: isCurrent ? highlightColor : isMinimal ? "rgba(255,255,255,0.94)" : "#FFFFFF",
                padding: isCurrent && style === "pill" ? "0 4px" : 0,
                transform: isCurrent ? `scale(${activeWordScale})` : undefined,
                WebkitTextStroke: strokePx === 0 || isMinimal ? "0" : `${strokePx}px #0B0D14`,
                textShadow: isBold
                  ? "0 10px 26px rgba(0,0,0,0.95)"
                  : isMinimal
                    ? "0 2px 10px rgba(0,0,0,0.75)"
                    : "0 6px 18px rgba(0,0,0,0.85)",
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

/** Deterministic post FX + Director's Score modulation + Deadlock 2D rim/grade polish. */
const FxLayer: React.FC<{
  fx: FxConfig;
  frame: number;
  localFrame: number;
  visualStyle: string;
  directorScore?: DirectorScore;
}> = ({ fx, frame, localFrame, visualStyle, directorScore }) => {
  const grainOffset = (frame * 37) % 220;
  const grainOffsetY = (frame * 61) % 220;
  const scoreHints = `${directorScore?.texture || ""} ${directorScore?.effects || ""} ${directorScore?.depth || ""}`.toLowerCase();
  const isDeadlock = visualStyle === "deadlock_2d";
  const wantGrain = fx.filmGrain || isDeadlock || scoreHints.includes("grain") || scoreHints.includes("paper");
  const wantVig = fx.vignette || isDeadlock || scoreHints.includes("vignette") || scoreHints.includes("haze");
  // Baked once (data URL) instead of an inline SVG noise filter, which Chromium re-ran for every
  // frame of the full-screen overlay.
  const grainUrl = useMemo(() => (wantGrain ? getFilmGrainUrl() : ""), [wantGrain]);
  // `flash_at_start` used to slam a single 0.92-opacity PURE WHITE frame over the cut (~0:05.3 of
  // the Salary Negotiation Short). One near-white frame is unavoidable to the eye and reads as a
  // render glitch, so the shot-level white burst is gone: a cut is now carried by the camera /
  // blocking change and the subtle `flashOnCuts` grade lift only (deadlock keeps its own tint).
  const flash =
    (fx.flashOnCuts || isDeadlock) && localFrame < 2
      ? isDeadlock
        ? 0.34
        : 0.22
      : 0;

  return (
    <>
      {isDeadlock && (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            boxShadow: "inset 0 0 90px rgba(220, 38, 38, 0.35)",
            background:
              "linear-gradient(180deg, rgba(15, 23, 42, 0.24) 0%, rgba(0, 0, 0, 0) 35%, rgba(127, 29, 29, 0.22) 100%)",
          }}
        />
      )}
      {wantGrain && grainUrl && (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            opacity: isDeadlock ? 0.08 : 0.045,
            mixBlendMode: "overlay",
            backgroundImage: `url(${grainUrl})`,
            backgroundPosition: `${grainOffset}px ${grainOffsetY}px`,
          }}
        />
      )}
      {wantVig && (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            background: isDeadlock
              ? "radial-gradient(ellipse at center, rgba(0,0,0,0) 34%, rgba(5,5,12,0.42) 70%, rgba(0,0,0,0.78) 100%)"
              : "radial-gradient(ellipse at center, rgba(0,0,0,0) 44%, rgba(0,0,0,0.22) 74%, rgba(0,0,0,0.48) 100%)",
          }}
        />
      )}
      {flash > 0 && (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            backgroundColor: isDeadlock ? "#FCA5A5" : "#ffffff",
            opacity: flash,
          }}
        />
      )}
    </>
  );
};

/** Nafay Coded 9:16 Style Overlays anchored outside caption & bottom HUD safe zones. */
const StyleOverlayLayer: React.FC<{
  visualStyle: string;
  shot: ShotSpec;
  title: string;
  words: WordTiming[];
  shotStartSec: number;
  shotEndSec: number;
  localFrame: number;
  fps: number;
  height?: number;
}> = ({ visualStyle, shot, title, words, shotStartSec, shotEndSec, localFrame, fps, height = 1920 }) => {
  const pop = spring({
    frame: localFrame,
    fps: fps || 30,
    config: { damping: 14, stiffness: 200, mass: 0.65 },
  });
  const slideY = (1 - pop) * 18;
  const opacity = Math.min(1, localFrame / 5);
  const hs = Math.max(0.5, Math.min(1.25, (height || 1920) / 1920));

  if (visualStyle === "chat_story") {
    const shotWords = (words || [])
      .filter((w) => w.s >= shotStartSec && w.s <= shotEndSec)
      .map((w) => stripQuotes(w.w))
      .slice(0, 14)
      .join(" ");
    const msg = shotWords || shot.beat_note || title;
    const sender = shot.actors?.[0]?.cast_id || "Unknown";
    return (
      <div
        style={{
          position: "absolute",
          top: "12%",
          left: 44,
          right: 44,
          display: "flex",
          flexDirection: "column",
          gap: 10,
          pointerEvents: "none",
          zIndex: 22,
          opacity,
          transform: `translateY(${slideY}px)`,
        }}
      >
        <div
          style={{
            alignSelf: "flex-start",
            maxWidth: "82%",
            background: "rgba(30, 41, 59, 0.92)",
            border: "1.5px solid rgba(148, 163, 184, 0.35)",
            borderRadius: "20px 20px 20px 6px",
            padding: "14px 20px",
            boxShadow: "0 14px 30px rgba(0,0,0,0.45)",
          }}
        >
          <div style={{ fontSize: Math.round(18 * hs), fontWeight: 800, color: "#38BDF8", marginBottom: 4, textTransform: "uppercase" }}>
            {sender}
          </div>
          <div style={{ fontSize: Math.round(28 * hs), fontWeight: 700, color: "#F8FAFC", lineHeight: 1.25 }}>
            {msg}
          </div>
        </div>
      </div>
    );
  }

  if (visualStyle === "versus_split") {
    return (
      <AbsoluteFill style={{ pointerEvents: "none", zIndex: 21 }}>
        <div
          style={{
            position: "absolute",
            inset: 0,
            background:
              "linear-gradient(90deg, rgba(14, 165, 233, 0.16) 0%, rgba(14, 165, 233, 0.04) 48%, rgba(239, 68, 68, 0.04) 52%, rgba(239, 68, 68, 0.18) 100%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: "50%",
            width: 3,
            background: "rgba(255,255,255,0.45)",
            boxShadow: "0 0 18px rgba(255,255,255,0.65)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: "14%",
            left: "50%",
            transform: `translate(-50%, 0) scale(${0.65 + 0.35 * pop})`,
            width: 96,
            height: 96,
            borderRadius: "50%",
            background: "#111827",
            border: "4px solid #FACC15",
            display: "grid",
            placeItems: "center",
            fontSize: 38,
            fontWeight: 900,
            color: "#FACC15",
            boxShadow: "0 12px 32px rgba(0,0,0,0.65)",
          }}
        >
          VS
        </div>
      </AbsoluteFill>
    );
  }

  if (visualStyle === "evidence_board") {
    return (
      <AbsoluteFill style={{ pointerEvents: "none", zIndex: 21, opacity }}>
        <svg viewBox="0 0 1080 540" style={{ position: "absolute", top: 0, left: 0, width: "100%", height: "28%" }}>
          <line x1="120" y1="120" x2="540" y2="260" stroke="#EF4444" strokeWidth="4" strokeDasharray="10 6" opacity="0.82" />
          <line x1="940" y1="140" x2="540" y2="260" stroke="#EF4444" strokeWidth="4" strokeDasharray="10 6" opacity="0.82" />
          <circle cx="120" cy="120" r="10" fill="#DC2626" stroke="#FEE2E2" strokeWidth="3" />
          <circle cx="940" cy="140" r="10" fill="#DC2626" stroke="#FEE2E2" strokeWidth="3" />
          <circle cx="540" cy="260" r="10" fill="#DC2626" stroke="#FEE2E2" strokeWidth="3" />
        </svg>
        <div
          style={{
            position: "absolute",
            top: "8%",
            left: "50%",
            transform: `translate(-50%, ${slideY}px)`,
            background: "rgba(24, 24, 27, 0.9)",
            border: "2px solid #EF4444",
            borderRadius: 10,
            padding: "8px 20px",
            color: "#FCA5A5",
            fontSize: 22,
            fontWeight: 900,
            letterSpacing: "2px",
            textTransform: "uppercase",
          }}
        >
          CASE FILE // {shot.id.toUpperCase()}
        </div>
      </AbsoluteFill>
    );
  }

  if (visualStyle === "creator_motion") {
    return (
      <div
        style={{
          position: "absolute",
          top: "10%",
          left: 40,
          right: 40,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          pointerEvents: "none",
          zIndex: 21,
          opacity,
          transform: `translateY(${slideY}px)`,
        }}
      >
        <div
          style={{
            background: "rgba(15, 23, 42, 0.88)",
            border: "2px solid #FF8B33",
            borderRadius: 999,
            padding: "8px 18px",
            color: "#FFFFFF",
            fontSize: Math.round(21 * hs),
            fontWeight: 800,
            boxShadow: "0 8px 20px rgba(0,0,0,0.45)",
          }}
        >
          {shot.beat_note ? shot.beat_note.slice(0, 42) : title.slice(0, 42)}
        </div>
      </div>
    );
  }

  return null;
};


const HUD_ACCENT: Record<string, string> = {
  good: "#22C55E",
  bad: "#EF4444",
  gold: "#FACC15",
  info: "#38BDF8",
};

/** Animated upper-third motion HUD card with spring pop-in & eased numeric counter. */
const HudBadgeOverlay: React.FC<{
  badge: HudBadge | null | undefined;
  localFrame: number;
  fps: number;
  height?: number;
}> = ({ badge, localFrame, fps, height = 1920 }) => {
  if (!badge || (!badge.label && !badge.value_text && typeof badge.to !== "number")) {
    return null;
  }
  const accent = HUD_ACCENT[String(badge.tone || "gold").toLowerCase()] || HUD_ACCENT.gold;
  const pop = spring({
    frame: localFrame,
    fps: fps || 30,
    config: { damping: 12, stiffness: 190, mass: 0.65 },
  });
  const scale = 0.55 + 0.45 * pop;
  const opacity = Math.min(1, localFrame / 4);
  const heightScale = Math.max(0.5, Math.min(1.25, (height || 1920) / 1920));

  let displayVal = badge.value_text || "";
  if (typeof badge.to === "number") {
    const startVal = typeof badge.from === "number" ? badge.from : 0;
    const durationFrames = Math.max(1, Math.round(0.7 * (fps || 30)));
    const rawT = Math.max(0, Math.min(1, localFrame / durationFrames));
    const eased = 1 - Math.pow(1 - rawT, 3);
    const cur = startVal + (badge.to - startVal) * eased;
    const isInt = Number.isInteger(startVal) && Number.isInteger(badge.to);
    const numStr = isInt ? String(Math.round(cur)) : cur.toFixed(1);
    displayVal = `${badge.prefix || ""}${numStr}${badge.suffix || ""}`;
  }

  return (
    <div
      style={{
        position: "absolute",
        top: "11%",
        left: "50%",
        transform: `translate(-50%, 0) scale(${scale})`,
        opacity,
        pointerEvents: "none",
        zIndex: 24,
        maxWidth: "82%",
        padding: "14px 24px",
        borderRadius: 18,
        background: "rgba(11, 13, 20, 0.86)",
        border: `2.5px solid ${accent}`,
        boxShadow: `0 14px 36px rgba(0, 0, 0, 0.55), 0 0 24px ${accent}33`,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 4,
        textAlign: "center",
      }}
    >
      {badge.label && (
        <div
          style={{
            fontFamily: "Inter, 'Arial Black', system-ui, sans-serif",
            fontWeight: 800,
            fontSize: Math.round(22 * heightScale),
            letterSpacing: "1.8px",
            textTransform: "uppercase",
            color: accent,
            lineHeight: 1.1,
          }}
        >
          {badge.label}
        </div>
      )}
      {displayVal && (
        <div
          style={{
            fontFamily: "Inter, 'Arial Black', system-ui, sans-serif",
            fontWeight: 900,
            fontSize: Math.round(48 * heightScale),
            lineHeight: 1.08,
            color: "#FFFFFF",
            fontVariantNumeric: "tabular-nums",
            textShadow: "0 4px 14px rgba(0,0,0,0.65)",
          }}
        >
          {displayVal}
        </div>
      )}
    </div>
  );
};


/** Spring config for pop-in/out animations. */
const VISUAL_INSERT_SPRING = { damping: 18, stiffness: 220, mass: 0.6 };

/** 9:16 Safe Zone overlay for timed 2D Visual Inserts (WhatsApp chat, notification, checklist, law card). */
const VisualInsertOverlay: React.FC<{
  insert: VisualInsert | null | undefined;
  shotStartSec: number;
  shotEndSec: number;
  nowSec: number;
  localFrame: number;
  fps: number;
  width: number;
  height: number;
}> = ({ insert, shotStartSec, shotEndSec, nowSec, localFrame, fps, width, height }) => {
  if (!insert) return null;

  const insertStart = shotStartSec + insert.start_offset_s;
  const insertEnd = insertStart + insert.duration_s;
  if (nowSec < insertStart || nowSec > insertEnd) return null;

  const progress = (nowSec - insertStart) / insert.duration_s;
  const localInsertFrame = Math.round(progress * insert.duration_s * fps);
  const pop = spring({
    frame: localInsertFrame,
    fps: fps || 30,
    config: VISUAL_INSERT_SPRING,
  });
  const fadeOutStart = Math.max(0, localInsertFrame - Math.max(1, Math.round(0.15 * insert.duration_s * fps)));
  // Feed elapsed frames since fade start (not the absolute frame) so the card stays visible for its
  // full duration_s and only fades out during the final 15% window.
  const fadeOut = 1 - spring({
    frame: Math.max(0, localInsertFrame - fadeOutStart),
    fps: fps || 30,
    config: VISUAL_INSERT_SPRING,
  });
  const opacity = Math.min(pop, fadeOut);
  if (opacity <= 0.01) return null;

  const heightScale = Math.max(0.5, Math.min(1.25, height / 1920));
  const widthScale = Math.max(0.5, Math.min(1.25, width / 1080));
  const scale = Math.min(heightScale, widthScale);
  const is916 = Math.abs(width / height - 9 / 16) < 0.02;

  // Darkened/blurred backdrop for all visual inserts
  const backdropStyle: React.CSSProperties = {
    position: "absolute",
    inset: 0,
    pointerEvents: "none",
    zIndex: 25,
    background: "rgba(0, 0, 0, 0.35)",
    backdropFilter: "blur(4px)",
    opacity,
  };

  if (insert.type === "whatsapp_chat") {
    const lines = insert.lines || [];
    const staggeredLines = lines.map((line, idx) => {
      const lineStartFrame = Math.round((idx * 0.12) * insert.duration_s * fps);
      const linePop = spring({
        frame: Math.max(0, localInsertFrame - lineStartFrame),
        fps: fps || 30,
        config: VISUAL_INSERT_SPRING,
      });
      return { line, opacity: Math.min(linePop, opacity) };
    });

    return (
      <>
        <div style={backdropStyle} />
        <div
          style={{
            position: "absolute",
            top: is916 ? "18%" : "12%",
            left: "50%",
            transform: `translate(-50%, 0) scale(${0.9 + 0.1 * pop})`,
            opacity,
            pointerEvents: "none",
            zIndex: 26,
            width: "88%",
            maxWidth: 420,
          }}
        >
          {/* Phone frame */}
          <div
            style={{
              background: "#111827",
              border: "2px solid #374151",
              borderRadius: Math.round(28 * scale),
              padding: Math.round(16 * scale),
              boxShadow: "0 20px 50px rgba(0,0,0,0.6)",
              position: "relative",
            }}
          >
            {/* Top bar */}
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: Math.round(12 * scale) }}>
              <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#FF3B30" }} />
              <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#FF9F0A" }} />
              <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#34C759" }} />
              <div
                style={{
                  flex: 1,
                  textAlign: "center",
                  fontWeight: 700,
                  fontSize: Math.round(14 * scale),
                  color: "#FFFFFF",
                }}
              >
                {insert.title || "WhatsApp"}
              </div>
            </div>

            {/* Messages */}
            <div style={{ display: "flex", flexDirection: "column", gap: Math.round(10 * scale) }}>
              {staggeredLines.map(({ line, opacity: lineOpacity }, idx) => (
                <div
                  key={idx}
                  style={{
                    opacity: lineOpacity,
                    transform: `translateY(${Math.max(0, 20 - lineOpacity * 20)}px)`,
                    alignSelf: "flex-end",
                    maxWidth: "75%",
                  }}
                >
                  <div
                    style={{
                      background: "#005C4B",
                      borderRadius: `${Math.round(18 * scale)}px ${Math.round(18 * scale)}px ${Math.round(4 * scale)}px ${Math.round(18 * scale)}px`,
                      padding: `${Math.round(10 * scale)}px ${Math.round(14 * scale)}px`,
                      boxShadow: "0 2px 8px rgba(0,0,0,0.3)",
                    }}
                  >
                    {insert.sender && (
                      <div
                        style={{
                          fontSize: Math.round(11 * scale),
                          fontWeight: 700,
                          color: "#A5D6A7",
                          marginBottom: 2,
                        }}
                      >
                        {insert.sender}
                      </div>
                    )}
                    <div
                      style={{
                        fontSize: Math.round(15 * scale),
                        lineHeight: 1.3,
                        color: "#FFFFFF",
                        wordBreak: "break-word",
                      }}
                    >
                      {line}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </>
    );
  }

  if (insert.type === "notification") {
    return (
      <>
        <div style={backdropStyle} />
        <div
          style={{
            position: "absolute",
            top: is916 ? "6%" : "4%",
            left: "50%",
            transform: `translate(-50%, 0) scale(${0.9 + 0.1 * pop})`,
            opacity,
            pointerEvents: "none",
            zIndex: 26,
            width: "90%",
            maxWidth: 400,
          }}
        >
          <div
            style={{
              background: "rgba(17, 24, 39, 0.95)",
              border: "1px solid rgba(75, 85, 99, 0.5)",
              borderRadius: Math.round(16 * scale),
              padding: `${Math.round(12 * scale)}px ${Math.round(16 * scale)}px`,
              boxShadow: "0 10px 30px rgba(0,0,0,0.5)",
              display: "flex",
              alignItems: "flex-start",
              gap: Math.round(10 * scale),
            }}
          >
            <div
              style={{
                width: Math.round(36 * scale),
                height: Math.round(36 * scale),
                borderRadius: "50%",
                background: "linear-gradient(135deg, #3B82F6, #8B5CF6)",
                display: "grid",
                placeItems: "center",
                flexShrink: 0,
                marginTop: Math.round(2 * scale),
              }}
            >
              <svg width={Math.round(18 * scale)} height={Math.round(18 * scale)} viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                <path d="M13.73 21a2 2 0 0 1-3.46 0" />
              </svg>
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              {insert.title && (
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: Math.round(14 * scale),
                    color: "#FFFFFF",
                    marginBottom: 2,
                  }}
                >
                  {insert.title}
                </div>
              )}
              <div
                style={{
                  fontSize: Math.round(13 * scale),
                  color: "#D1D5DB",
                  lineHeight: 1.4,
                }}
              >
                {insert.lines.join("\n") || "New notification"}
              </div>
            </div>
            <div
              style={{
                fontSize: Math.round(11 * scale),
                color: "#9CA3AF",
                marginTop: Math.round(4 * scale),
              }}
            >
              Just now
            </div>
          </div>
        </div>
      </>
    );
  }

  if (insert.type === "checklist_card") {
    return (
      <>
        <div style={backdropStyle} />
        <div
          style={{
            position: "absolute",
            top: is916 ? "22%" : "16%",
            left: "50%",
            transform: `translate(-50%, 0) scale(${0.9 + 0.1 * pop})`,
            opacity,
            pointerEvents: "none",
            zIndex: 26,
            width: "85%",
            maxWidth: 380,
          }}
        >
          <div
            style={{
              background: "rgba(17, 24, 39, 0.95)",
              border: "1.5px solid rgba(59, 130, 246, 0.4)",
              borderRadius: Math.round(20 * scale),
              padding: Math.round(20 * scale),
              boxShadow: "0 16px 40px rgba(0,0,0,0.5), 0 0 20px rgba(59,130,246,0.2)",
            }}
          >
            <div
              style={{
                fontWeight: 800,
                fontSize: Math.round(18 * scale),
                color: "#3B82F6",
                textTransform: "uppercase",
                letterSpacing: "1px",
                marginBottom: Math.round(16 * scale),
                textAlign: "center",
              }}
            >
              {insert.title || "CHECKLIST"}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: Math.round(10 * scale) }}>
              {insert.lines.map((line, idx) => (
                <div
                  key={idx}
                  style={{
                    opacity,
                    display: "flex",
                    alignItems: "center",
                    gap: Math.round(12 * scale),
                    padding: `${Math.round(8 * scale)}px ${Math.round(12 * scale)}px`,
                    background: "rgba(31, 41, 55, 0.6)",
                    borderRadius: Math.round(10 * scale),
                    border: "1px solid rgba(75, 85, 99, 0.3)",
                  }}
                >
                  <div
                    style={{
                      width: Math.round(22 * scale),
                      height: Math.round(22 * scale),
                      borderRadius: "50%",
                      border: "2px solid #3B82F6",
                      display: "grid",
                      placeItems: "center",
                      flexShrink: 0,
                    }}
                  >
                    <div
                      style={{
                        width: Math.round(10 * scale),
                        height: Math.round(10 * scale),
                        borderRadius: "50%",
                        background: "#3B82F6",
                      }}
                    />
                  </div>
                  <div
                    style={{
                      fontSize: Math.round(14 * scale),
                      color: "#FFFFFF",
                      fontWeight: 500,
                    }}
                  >
                    {line}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </>
    );
  }

  if (insert.type === "law_card") {
    return (
      <>
        <div style={backdropStyle} />
        <div
          style={{
            position: "absolute",
            top: "50%",
            left: "50%",
            transform: `translate(-50%, -50%) scale(${0.8 + 0.2 * pop})`,
            opacity,
            pointerEvents: "none",
            zIndex: 26,
            width: "88%",
            maxWidth: 500,
            textAlign: "center",
          }}
        >
          <div
            style={{
              background: "rgba(11, 13, 20, 0.95)",
              border: "3px solid #FACC15",
              borderRadius: Math.round(24 * scale),
              padding: `${Math.round(32 * scale)}px ${Math.round(24 * scale)}px`,
              boxShadow: "0 24px 60px rgba(0,0,0,0.7), 0 0 40px rgba(250, 204, 21, 0.3)",
            }}
          >
            <div
              style={{
                fontWeight: 900,
                fontSize: Math.round(14 * scale),
                color: "#FACC15",
                textTransform: "uppercase",
                letterSpacing: "3px",
                marginBottom: Math.round(8 * scale),
              }}
            >
              POWER LAW
            </div>
            <div
              style={{
                fontWeight: 900,
                fontSize: Math.round(36 * scale),
                color: "#FACC15",
                lineHeight: 1.1,
                marginBottom: Math.round(16 * scale),
                textShadow: "0 0 30px rgba(250,204,21,0.5)",
              }}
            >
              {insert.title || "LAW"}
            </div>
            {insert.lines.length > 0 && (
              <div
                style={{
                  fontSize: Math.round(18 * scale),
                  color: "#F8FAFC",
                  lineHeight: 1.4,
                  fontWeight: 500,
                }}
              >
                {insert.lines.join(" — ")}
              </div>
            )}
          </div>
        </div>
      </>
    );
  }

  return null;
};

interface ActorPlacement {
  actor: ShotActor;
  member: CastMember | undefined;
  position: Vec3;
}

/** Max conversational inward turn (rad) for multi-actor shots: ~28.6deg, inside the 24-33deg readability window. */
const TWO_SHOT_FACING_CLAMP = 0.5;

/**
 * Conversational 3/4 facing for multi-actor shots: turn each actor inward toward their
 * partner(s) using atan2(other.x - self.x, other.z - self.z), clamped to ±0.5 rad so Bunty and
 * Boss clearly address each other while both sticker faces stay readable from the camera.
 * Solo shots stay square to the lens (0 rad). Explicit `facing: "camera"` or a numeric
 * `facing_yaw` / `facingYaw` override is respected as-is.
 */
function resolveConversationalFacingYaw(
  actor: ShotActor,
  selfPos: Vec3,
  partnerPositions: Vec3[],
): number {
  if (partnerPositions.length === 0) return 0;
  const numericOverride =
    (actor as any).facing_yaw ?? (actor as any).facingYaw ?? (actor as any).facing_angle;
  if (typeof numericOverride === "number" && Number.isFinite(numericOverride)) {
    return numericOverride;
  }
  const facingRaw = String(actor.facing || "").trim().toLowerCase();
  if (facingRaw === "camera") return 0;
  const otherX = partnerPositions.reduce((sum, p) => sum + p[0], 0) / partnerPositions.length;
  const otherZ = partnerPositions.reduce((sum, p) => sum + p[2], 0) / partnerPositions.length;
  const rawYaw = Math.atan2(otherX - selfPos[0], otherZ - selfPos[2]);
  return Math.max(-TWO_SHOT_FACING_CLAMP, Math.min(TWO_SHOT_FACING_CLAMP, rawYaw));
}

function computeShotSceneState(
  shot: ShotSpec,
  cast: CastMember[],
  kickX: number,
  t: number,
  frameAspect: number = 9 / 16,
  speakerCastId?: string,
  shotIndex: number = 0,
  localFrame?: number,
): {
  actorPlacements: ActorPlacement[];
  focus: Vec3;
  rig: { pos: Vec3; lookAt: Vec3; fov: number };
  sceneDirection: SceneDirection | null | undefined;
  effectiveSetId: string;
} {
  const sceneDir = shot.scene_direction;
  const effectiveSetId = sceneDir?.set || shot.set_id || "office_interior";
  // The metaphor_void stage (Mumbai rooftop café terrace) replaces whatever legacy set/street
  // anchor a blueprint carries: actors stand on the terrace at origin and the camera uses the
  // terrace bounds so the Sea Link + skyline sit cleanly behind Kabir in 9:16.
  const isVoidArchetype =
    String(shot.stage_config?.archetype || "") === "metaphor_void" ||
    effectiveSetId === "metaphor_void" ||
    effectiveSetId === "kabir_void";
  const anchorSetId = isVoidArchetype ? "metaphor_void" : effectiveSetId;
  const bounds = isVoidArchetype
    ? SET_INTERIOR_BOUNDS.metaphor_void
    : SET_INTERIOR_BOUNDS[effectiveSetId];
  const rawActors =
    shot.actors && shot.actors.length > 0
      ? shot.actors
      : [
          {
            cast_id: cast[0]?.id || "bunty",
            anchor: Object.keys(SET_ANCHORS[anchorSetId] || SET_ANCHORS.office_interior)[0],
            expression: "neutral",
            action: "talk",
            facing: "camera",
          },
        ];

  // Apply scene_direction blocking to actor positions
  let actorsWithBlocking = [...rawActors];
  if (sceneDir?.blocking) {
    if (sceneDir.blocking === "solo_focus" && actorsWithBlocking.length > 1) {
      // Keep only the first (primary) actor
      actorsWithBlocking = [actorsWithBlocking[0]];
    } else if (sceneDir.blocking === "foreground_bg_blur" && actorsWithBlocking.length >= 2) {
      // foreground_bg_blur: push the second actor back on Z after position resolution (below).
      // Deliberately do NOT rewrite its anchor to a non-existent "_bg" key, which previously
      // teleported it to resolveAnchor's fallback (the first anchor).
    }
    // two_shot keeps both actors side by side (default behavior)
  }

  // Apply character_poses from scene_direction
  if (sceneDir?.character_poses) {
    actorsWithBlocking = actorsWithBlocking.map((a) => {
      const poseInfo = sceneDir.character_poses![a.cast_id];
      if (poseInfo) {
        return {
          ...a,
          expression: poseInfo.expression || a.expression,
          action: poseInfo.pose || a.action,
        };
      }
      return a;
    });
  }

  // Perspective-aware per-character expressions win over both the actor field and scene poses.
  // Each character resolves independently, so a composed listener never mirrors a shocked speaker.
  if (shot.char_expressions) {
    actorsWithBlocking = actorsWithBlocking.map((a) => {
      const explicit = resolveCharExpression(shot, a.cast_id, cast);
      return explicit ? { ...a, expression: explicit } : a;
    });
  }

  const actorPlacements: ActorPlacement[] = actorsWithBlocking.map((actor, idx) => ({
    actor,
    member: cast.find((c) => c.id === actor.cast_id) || cast[0],
    position: resolveAnchor(anchorSetId, actor.anchor, idx, actorsWithBlocking.length),
  }));

  // 9:16 portrait safe frame: a vertical canvas carries only ~56% of a landscape frame's
  // horizontal field of view at the same distance. Side-placed anchors (bunty_desk -3.2 /
  // boss_cabin +4.5) used to push the group >9 world units apart, slicing Boss off screen left
  // and half-clipping Bunty right in the opening establishing_wide / medium_two_shot. Clamp each
  // actor toward the group centroid so every nametag sits directly over a visible character.
  const isPortrait = frameAspect < 0.8;
  if (isPortrait && actorPlacements.length > 1) {
    const cx = actorPlacements.reduce((s, p) => s + p.position[0], 0) / actorPlacements.length;
    const PORTRAIT_ACTOR_X = 1.6;
    for (const p of actorPlacements) {
      p.position = [
        Math.max(cx - PORTRAIT_ACTOR_X, Math.min(cx + PORTRAIT_ACTOR_X, p.position[0])),
        p.position[1],
        p.position[2],
      ] as Vec3;
    }
  }

  // foreground_bg_blur: offset the background actor's Z cleanly instead of appending "_bg" to an
  // anchor key that doesn't exist (which teleported the actor to the first anchor).
  if (sceneDir?.blocking === "foreground_bg_blur" && actorPlacements.length >= 2) {
    actorPlacements[1].position[2] -= 1.5;
  }

  // MP4.5: the metaphor_void cyclorama floor sits at y = 0, but street anchors carry a
  // sidewalk lift (y = 0.22) — in the void that floats the actor AND his contact-shadow blob
  // above the glowing grid (the Day-8 outro had Kabir hovering over the void floor). Flatten
  // small foot lifts onto the void floor; raised anchors (town_river bridges at y >= 1.8)
  // are deliberately left alone.
  if (isVoidArchetype) {
    for (const p of actorPlacements) {
      if (p.position[1] > 0 && p.position[1] <= 0.35) p.position[1] = 0;
    }
  }

  // Midpoint of all actors (feet-level anchors). Used to centre the camera on the group so no
  // actor is sliced at the screen edge, and to keep the camera looking into the room (never at a
  // blank wall/window or behind the actors).
  const sum = actorPlacements.reduce(
    (acc, p) => [acc[0] + p.position[0], acc[1] + p.position[1], acc[2] + p.position[2]] as Vec3,
    [0, 0, 0] as Vec3,
  );
  const n = Math.max(1, actorPlacements.length);
  const focus: Vec3 = [sum[0] / n, sum[1] / n, sum[2] / n];

  // lookAt target: centre on the midpoint of all actors for two-shots/multi-actor shots so neither
  // actor is cropped at the left/right edge; for solos, look at the speaking actor.
  let speakerLookAtTarget: Vec3 | undefined;
  if (speakerCastId && actorPlacements.length === 1) {
    const speaker = actorPlacements.find((p) => sameActorId(p.actor.cast_id, speakerCastId));
    if (speaker) {
      speakerLookAtTarget = speaker.position as Vec3;
    }
  }
  if (!speakerLookAtTarget && actorPlacements.length > 1) {
    speakerLookAtTarget = focus as Vec3;
  }

  const baseRig = computeCameraRig(shot.camera_preset, focus, t, kickX, bounds, speakerLookAtTarget, shotIndex, localFrame);
  let rig = baseRig;

  // Apply scene_direction lighting to camera rig
  if (sceneDir?.lighting === "spotlight") {
    // Narrow FOV for spotlight effect
    rig = { ...rig, fov: Math.max(25, rig.fov - 10) };
  } else if (sceneDir?.lighting === "dramatic_dim") {
    // Slightly wider, more dramatic angle
    rig = { ...rig, fov: rig.fov + 5 };
  }

  if (isPortrait) {
    // A portrait rig's lateral pan/wide-pan offsets are the other half of the cropping bug:
    // even with actors clamped, an offset camera pushes one of them past the narrow frame edge.
    // Keep the lens horizontally centred on the group (a whisper of the original pan survives
    // for parallax), then let the distance guard below frame both characters.
    rig = {
      ...rig,
      pos: [focus[0] + (rig.pos[0] - focus[0]) * 0.18, rig.pos[1], rig.pos[2]] as Vec3,
    };
  }

  if (actorPlacements.length > 1) {
    // Frame the whole group in the middle third: keep the furthest actor inside the screen
    // half-width so neither Bunty nor Boss is sliced at the left/right edge. Pull the camera
    // back (increase dz) when the current distance is too tight. 9:16 uses a smaller head
    // margin and a higher usable-width budget than landscape so the pair still reads at a
    // medium distance instead of being pushed into a far long shot.
    const margin = isPortrait ? 0.45 : 0.85;
    const usage = isPortrait ? 0.82 : 0.50;
    const maxDx = Math.max(
      ...actorPlacements.map((p) => Math.abs(p.position[0] - focus[0]) + margin),
    );
    const tanHalfH = Math.tan((baseRig.fov * Math.PI) / 360) * frameAspect;
    const curDz = Math.max(1.0, baseRig.pos[2] - focus[2]);
    const neededDz = Math.min(isPortrait ? 16.0 : 15.5, maxDx / Math.max(0.12, usage * tanHalfH));
    if (neededDz > curDz) {
      rig = {
        ...rig,
        pos: [rig.pos[0], rig.pos[1], focus[2] + neededDz] as Vec3,
      };
    }
  }
  return { actorPlacements, focus, rig, sceneDirection: sceneDir, effectiveSetId };
}

function formatCharacterLabel(member: CastMember | undefined, castId: string): string {
  const idLower = (member?.id || castId || "").trim().toLowerCase();
  // MP4: canonical narrator identity is KABIR — the narrator/outro slot never renders RAHUL.
  const fallbackName =
    idLower === "narrator" || idLower === "viraj" || idLower === "rahul" || idLower === "kabir"
      ? "Kabir"
      : idLower || "Character";
  const raw = (member?.name || fallbackName).trim();
  return raw.replace(/[_-]+/g, " ").toUpperCase();
}

/**
 * Highest-priority per-character expression. A director or the Shot Director strip can pin each
 * visible character's face by cast id (or name) in `shot.char_expressions`; this map wins over the
 * actor's own field and over any inference below. Returns "" when the shot has no explicit entry.
 * Blueprints without the map resolve exactly as before (fully backward compatible).
 */
function resolveCharExpression(shot: ShotSpec, castId: string, cast: CastMember[]): string {
  const map = shot.char_expressions;
  if (!map || typeof map !== "object") return "";
  const member = cast.find((c) => c.id === castId);
  const keySet = new Set(
    [castId, member?.id, member?.name].filter(Boolean).map((k) => String(k).trim().toLowerCase()),
  );
  // Kabir's cast id is `narrator` but directors often key his expression as `kabir` (and vice versa).
  if ([...keySet].some((k) => isKabirAliasId(k))) {
    keySet.add("narrator");
    keySet.add("kabir");
  }
  const keys = [...keySet];
  for (const key of keys) {
    const value = map[key];
    if (typeof value === "string" && value.trim()) return value.trim().toLowerCase();
  }
  // Hand-authored maps may use display casing ("Boss", "Bunty") — match keys case-insensitively.
  for (const [key, value] of Object.entries(map)) {
    if (keys.includes(key.trim().toLowerCase()) && typeof value === "string" && value.trim()) {
      return value.trim().toLowerCase();
    }
  }
  return "";
}

/**
 * Fallback reaction preset for a listener whose shot carries no explicit expression. Perspective
 * aware (mirrors director.py::_infer_reaction_expression): the listener reads THEIR side of the
 * power dynamic and never mirrors the speaker's shock or defaults to "shocked".
 */
function reactionExpression(listenerId: string, dialogue: string, speakerExpr: string): string {
  const low = String(dialogue || "").toLowerCase();
  const lid = String(listenerId || "").trim().toLowerCase();
  const se = String(speakerExpr || "").trim().toLowerCase();
  const leverageHolder = lid === "boss" || lid === "manager";

  // 1) Speaker losing control -> the listener holding leverage stays calm/smug (NEVER shocked).
  if (["shocked", "panicked", "worried", "scared", "nervous", "angry"].includes(se)) {
    return leverageHolder ? "smug" : "calm";
  }
  // 2) Confident smug/twist dropping a rival counter-offer -> authority is caught off guard.
  if (["smug", "confident", "proud", "happy", "relieved", "determined"].includes(se)
      && /\brival\b|\b40\s*%|\bcounter[- ]?offer\b|\btwist\b/.test(low)) {
    return leverageHolder ? "shocked" : "calm";
  }
  // 3) Condescending offer or a rattled question -> composed poker face, not wide-eyed shock.
  if (["smug", "confident", "proud", "happy", "relieved", "determined"].includes(se)
      || /\?|\boffer\b|\bdiscount\b|\b5\s*%/.test(low)) {
    if (leverageHolder) return "skeptical";
    return /\b(please|sorry|humble)\b/.test(low) ? "humble" : "calm";
  }
  if (["angry", "stern"].includes(se)) return leverageHolder ? "skeptical" : "worried";
  return leverageHolder ? "stern" : "curious";
}

const labelCamera = new THREE.PerspectiveCamera(42, 1, 0.2, 900);
const labelHeadWorld = new THREE.Vector3();

/** 3D-tracked floating Character Name Tags projected through the active camera into 9:16 screen coords. */
const CharacterLabelsLayer: React.FC<{
  shot: ShotSpec;
  cast: CastMember[];
  t: number;
  kickX: number;
  localFrame: number;
  width: number;
  height: number;
  hasTopCard?: boolean;
  shotIndex?: number;
  /** Shot-locked speaker, so the tag projection uses the exact rig the stage renders with. */
  speaker?: string;
}> = ({ shot, cast, t, kickX, localFrame, width, height, hasTopCard = false, shotIndex = 0, speaker }) => {
  // When a top card (HUD badge, style card, or proof card) is present, clamp tags below y = 22% so it never collides.
  const minTagY = hasTopCard ? Math.round(height * 0.22) + 56 : 76;
  const projected = useMemo(() => {
    const { actorPlacements, rig } = computeShotSceneState(
      shot,
      cast,
      kickX,
      t,
      width / Math.max(1, height),
      speaker || undefined,
      shotIndex,
      localFrame,
    );
    const cam = labelCamera;
    cam.fov = rig.fov;
    cam.aspect = width / Math.max(1, height);
    cam.position.set(rig.pos[0], rig.pos[1], rig.pos[2]);
    cam.lookAt(rig.lookAt[0], rig.lookAt[1], rig.lookAt[2]);
    if (shot.camera_roll_deg) {
      cam.rotation.z += THREE.MathUtils.degToRad(shot.camera_roll_deg);
    }
    cam.updateMatrixWorld(true);
    cam.updateProjectionMatrix();

    const rawTags: Array<{
      key: string;
      label: string;
      accent: string;
      x: number;
      y: number;
    }> = [];

    actorPlacements.forEach(({ actor, member, position }, idx) => {
      const scale = member?.scale ?? 1.0;
      // Tag follows the walk offset ONLY when the shot actually translates the actor; otherwise a
      // stationary `walk` action would slide the nametag off the head (the treadmill's evil twin).
      const walkOffsetX =
        actorTravels(actor) &&
        actor.action === "walk" &&
        OPEN_WALK_ANCHORS.has(actor.anchor)
          ? (t - 0.5) * 1.6
          : 0;
      const headWorld = labelHeadWorld.set(
        position[0] + walkOffsetX,
        position[1] + 2.48 * scale,
        position[2],
      );
      headWorld.project(cam);
      if (headWorld.z < -1 || headWorld.z > 1) return;

      const px = (headWorld.x * 0.5 + 0.5) * width;
      const py = (-headWorld.y * 0.5 + 0.5) * height;
      rawTags.push({
        key: `${actor.cast_id}-${idx}`,
        label: formatCharacterLabel(member, actor.cast_id),
        accent: member?.outfit_color || "#FACC15",
        x: Math.max(90, Math.min(width - 90, px)),
        y: Math.max(minTagY, Math.min(height * 0.71, py)),
      });
    });

    // Gentle de-overlap vertical nudge when characters stand close horizontally.
    for (let i = 1; i < rawTags.length; i++) {
      for (let j = 0; j < i; j++) {
        const dx = Math.abs(rawTags[i].x - rawTags[j].x);
        const dy = Math.abs(rawTags[i].y - rawTags[j].y);
        if (dx < 165 && dy < 54) {
          rawTags[i].y = Math.max(minTagY, rawTags[j].y - 54);
        }
      }
    }
    return rawTags;
  }, [shot, cast, t, kickX, width, height, minTagY, speaker, shotIndex, localFrame]);

  if (!projected.length) return null;

  const entryP = Math.max(0, Math.min(1, localFrame / 6));
  const entryScale = 1 - Math.pow(1 - entryP, 3);

  return (
    <AbsoluteFill style={{ pointerEvents: "none", zIndex: 23 }}>
      {projected.map((tag) => (
        <div
          key={tag.key}
          style={{
            position: "absolute",
            left: tag.x,
            top: tag.y,
            transform: `translate(-50%, -100%) scale(${entryScale})`,
            transformOrigin: "50% 100%",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              padding: "6px 14px",
              borderRadius: 999,
              background: "rgba(12, 14, 20, 0.90)",
              border: "1.5px solid rgba(255, 255, 255, 0.22)",
              boxShadow: "0 8px 20px rgba(0, 0, 0, 0.48)",
            }}
          >
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                backgroundColor: tag.accent,
                boxShadow: `0 0 8px ${tag.accent}`,
                flexShrink: 0,
              }}
            />
            <span
              style={{
                fontFamily: '"Poppins ExtraBold", "Poppins", Inter, system-ui, sans-serif',
                fontWeight: 800,
                fontSize: 22,
                letterSpacing: "1.1px",
                lineHeight: 1.05,
                color: "#FFFFFF",
                whiteSpace: "nowrap",
              }}
            >
              {tag.label}
            </span>
          </div>
          <div
            style={{
              width: 0,
              height: 0,
              borderLeft: "7px solid transparent",
              borderRight: "7px solid transparent",
              borderTop: "7px solid rgba(12, 14, 20, 0.90)",
            }}
          />
        </div>
      ))}
    </AbsoluteFill>
  );
};

interface WorldStageProps {
  shot: ShotSpec;
  cast: CastMember[];
  /**
   * MP3: episode-level office Day/Evening dressing. Resolved once by EpisodePlayer from
   * blueprint.office_mood (falling back to the shot's stage_config.mood, then "evening").
   */
  officeMood?: OfficeMood;
  style?: string;
  frame: number;
  localFrame: number;
  fps: number;
  t: number;
  /** Shot-locked speaker: drives rig targeting, expression, gesture pose and reaction bubbles. */
  activeSpeaker: string;
  /** Per-word speaker for this frame: drives lip-sync ONLY (may be "" mid-sentence). */
  speakingActor: string;
  kickX: number;
  renderHeight: number;
  draft: boolean;
  width?: number;
  height?: number;
  shotIndex?: number;
}

const WorldStage: React.FC<WorldStageProps> = ({
  shot,
  cast,
  officeMood,
  style,
  frame,
  localFrame,
  fps,
  t,
  activeSpeaker,
  speakingActor,
  kickX,
  renderHeight,
  draft,
  width = 1080,
  height = 1920,
  shotIndex = 0,
}) => {
  const { scene, camera, gl } = useThree();
  const light = shot.light === "night" ? "night" : shot.light === "golden" ? "golden" : "day";
  const baseSetId = shot.set_id || "office_interior";

  useEffect(() => {
    gl.toneMapping = THREE.NeutralToneMapping;
    gl.toneMappingExposure = 1.0;
    gl.shadowMap.enabled = true;
    camera.layers.enable(0);
    camera.layers.enable(NOINK);
  }, [gl, camera]);

  const frameAspect = width / Math.max(1, height);
  const { actorPlacements, focus, rig, sceneDirection, effectiveSetId } = useMemo(
    () => computeShotSceneState(shot, cast, kickX, t, frameAspect, activeSpeaker, shotIndex, localFrame),
    [shot, cast, kickX, t, frameAspect, activeSpeaker, shotIndex, localFrame],
  );

  const RegistrySet = getSetComponent(effectiveSetId);

  // Sprint 3: build the modular stage once per (shot, stage_config) — keyed on the
  // serialized config, NEVER on frame — so the geometry/textures are built once and
  // animated imperatively via update() each frame. When stage_config is absent we
  // fall back to the legacy set/buildSet path below.
  const stageConfig: StageConfig | null = shot.stage_config ?? null;
  // MP4.6: the metaphor_void stage is the bright golden-hour Mumbai rooftop terrace. It must
  // NEVER inherit a dark `night` underexposure, even when the blueprint pins shot.light = "night".
  const isVoidStage =
    stageConfig?.archetype === "metaphor_void" ||
    effectiveSetId === "metaphor_void" ||
    effectiveSetId === "kabir_void" ||
    baseSetId === "metaphor_void" ||
    baseSetId === "kabir_void";
  const rigLight: "day" | "golden" | "night" = isVoidStage ? "golden" : light;
  // ChupChaap day-light fix: the explicit shot light is AUTHORITATIVE for office dressing. A
  // shot pinned to "day" in ShotDirectorStrip must never inherit a pitch-black "evening" mood
  // from the episode blueprint; "golden" keeps the bright room tinted by the warm key rig;
  // "night" keeps the lamp-lit midnight office. Non-office palettes are left untouched.
  const officePalette =
    !stageConfig ||
    ["office", "office_evening", ""].includes(String(stageConfig.palette || "").trim().toLowerCase());
  const lightMood: OfficeMood = light === "night" ? "evening" : "day";
  const effectiveStageConfig: StageConfig | null =
    stageConfig && officePalette ? { ...stageConfig, mood: lightMood } : stageConfig;
  const stage = useMemo(() => {
    if (!effectiveStageConfig) return null;
    return buildStageArchetype(effectiveStageConfig);
  }, [JSON.stringify(effectiveStageConfig)]);

  // MP3/MP4.6: metaphor_void is the rooftop terrace — legacy ground/set props (the parked scooter,
  // crates, vehicles) have no business there, so they are suppressed for that stage only.
  const suppressLegacyProps = isVoidStage;

  // MP3: the office mood only changes the office set; a shot-level stage_config.mood wins over the
  // episode default so a single blueprint flip repaints every shot. Day/golden light now wins over
  // a stale evening mood so the office sky/windows/walls and ambient fill actually read as daytime.
  const resolvedOfficeMood = normalizeOfficeMood(effectiveStageConfig?.mood ?? officeMood);
  const officeDressingMood: OfficeMood =
    effectiveSetId === "office_interior" ? lightMood : resolvedOfficeMood;

  const setGroup = useMemo(
    () =>
      stageConfig || RegistrySet
        ? null
        : buildSet(effectiveSetId, rigLight, officeDressingMood),
    [RegistrySet, effectiveSetId, rigLight, stageConfig, officeDressingMood],
  );

  useEffect(() => {
    syncLightingUniforms(rigLight);
    applyLightPreset(scene, rigLight);
    
    // Apply scene_direction lighting overrides (never dim/spotlight the golden-hour terrace).
    const sceneDir = shot.scene_direction;
    if (!isVoidStage && sceneDir?.lighting === "spotlight") {
      // Add dramatic spotlight on active speaker area
      const spotLight = new THREE.SpotLight(0xffffff, 2.5, 20, Math.PI / 6, 0.5, 1);
      spotLight.position.set(focus[0], focus[1] + 5, focus[2] - 5);
      spotLight.target.position.set(focus[0], focus[1], focus[2]);
      spotLight.castShadow = true;
      spotLight.shadow.mapSize.width = 512;
      spotLight.shadow.mapSize.height = 512;
      scene.add(spotLight);
      scene.add(spotLight.target);
      return () => {
        scene.remove(spotLight);
        scene.remove(spotLight.target);
        spotLight.dispose();
      };
    }
    const isDramaticDim = !isVoidStage && sceneDir?.lighting === "dramatic_dim";
    // Always restore/expose explicitly so a later shot never stays dimmed after a dramatic_dim shot.
    gl.toneMappingExposure = isDramaticDim ? 0.7 : 1.0;
  }, [scene, rigLight, isVoidStage, shot.scene_direction]);

  // Tracks the previously mounted prop mesh groups so they can be disposed on shot change /
  // unmount (geometries/materials are unique clones per prop, safe to dispose).
  const prevPropPlacementsRef = useRef<
    { key: string; kind: "mesh"; meshGroup: THREE.Group; heroDispose?: () => void }[]
  >([]);

  // Tracks the previously mounted modular stage (or legacy set clone) so it can be disposed
  // when the shot/stage config changes or the component unmounts — no GPU memory creep across cuts.
  const prevStageRef = useRef<StageArchetypeResult | null>(null);
  const prevSetGroupRef = useRef<THREE.Group | null>(null);

  const propPlacements = useMemo(() => {
    type PropPlacement =
      | { key: string; kind: "mesh"; meshGroup: THREE.Group; heroDispose?: () => void }
      | { key: string; kind: "sprite"; position: Vec3; rotationY: number; src: string };
    // MP3: the abstract cyclorama has no ground to park props on — return early so no scooter,
    // crate or vehicle is ever built into a metaphor_void shot.
    if (suppressLegacyProps) return [] as PropPlacement[];
    const {
      actorPlacements: staticActorPlacements,
      focus: staticFocus,
      rig: staticRig,
    } = computeShotSceneState(shot, cast, 0, 0, frameAspect);
    const baseProps = (shot.props || [])
      .map((p) => String(p || "").trim().toLowerCase())
      .filter(Boolean)
      .slice(0, 3);
    // Add scene_direction props
    const sceneDirProps = sceneDirection?.props || [];
    const keys = [...baseProps, ...sceneDirProps]
      .filter((k, idx, arr) => arr.indexOf(k) === idx)
      .slice(0, 3);
    if (keys.length === 0) return [] as PropPlacement[];
    const seen = new Set<string>();
    const uniqueKeys = keys.filter((k) => {
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
    const baseY = staticActorPlacements.length > 0 ? Math.min(...staticActorPlacements.map((p) => p.position[1])) : staticFocus[1];
    const streetRoadY = effectiveSetId === "indian_street_view" ? 0.01 : baseY;
    let vehicleIdx = 0;
    let smallIdx = 0;
    const smallSlots: Array<[number, number, number]> = [
      [-1.18, 0.28, 0.28],
      [1.18, 0.28, -0.28],
      [-1.55, -0.85, 0.45],
    ];
    return uniqueKeys
      .map<PropPlacement | null>((key) => {
      if (key === "road") {
        // Optional: no .glb is bundled for road in this repo, so skip the request entirely
        // instead of firing a 404 on every render.
        const roadGroup = buildPropWithOptionalGlb(key, false, staticFileIfExists(`props/${key}.glb`));
        roadGroup.position.set(staticFocus[0], Math.min(0.01, baseY), staticFocus[2] - 1.6);
        roadGroup.rotation.y = 0;
        return { key, kind: "mesh", meshGroup: roadGroup };
      }

      const isVehicle = VEHICLE_PROPS.has(key);
      let px = staticFocus[0];
      let py = baseY;
      let pz = staticFocus[2];
      let rotY = 0;
      if (isVehicle) {
        const side = vehicleIdx % 2 === 0 ? -1 : 1;
        px = staticFocus[0] + side * (2.15 + vehicleIdx * 0.65);
        if (effectiveSetId === "indian_street_view") {
          // Sit vehicles cleanly on the asphalt road lane (x in [-3.4 .. +3.4]) rather than on raised sidewalk tiles.
          px = Math.max(-3.4, Math.min(3.4, px));
          py = streetRoadY;
        }
        pz = staticFocus[2] - 2.05;
        rotY = side * -0.55;
        vehicleIdx += 1;
      } else {
        const slot = smallSlots[smallIdx % smallSlots.length];
        px = staticFocus[0] + slot[0];
        pz = staticFocus[2] + slot[1];
        rotY = slot[2];
        smallIdx += 1;
      }
      // MP4.5: actor clearance. The old 0.85 m threshold + fixed 0.72 m step let the Day-8
      // coffee-mug crate stand ("side table") sit 0.87 m from Boss's hip at the spread
      // bunty_desk anchor — its 0.72 m top read as clipping his leg/hip at 0:28. Push
      // horizontally (never diagonally toward the lens, so no new occluder appears in front
      // of an actor) until the prop clears EVERY actor by ACTOR_PROP_CLEAR + margin.
      const ACTOR_PROP_CLEAR = 1.45;
      for (let pass = 0; pass < 3; pass++) {
        let moved = false;
        for (const ap of staticActorPlacements) {
          const dx = px - ap.position[0];
          const dz = pz - ap.position[2];
          const dist = Math.hypot(dx, dz);
          if (dist >= ACTOR_PROP_CLEAR) continue;
          // Horizontal separation required to clear this actor at the current depth offset.
          const needX =
            Math.sqrt(Math.max(0.04, ACTOR_PROP_CLEAR * ACTOR_PROP_CLEAR - dz * dz)) + 0.2;
          const dirX = Math.abs(dx) > 1e-4 ? Math.sign(dx) : px >= staticFocus[0] ? 1 : -1;
          if (Math.abs(dx) < needX) {
            px = ap.position[0] + dirX * needX;
            moved = true;
          }
        }
        if (!moved) break;
      }
      if (isVehicle && effectiveSetId === "indian_street_view") {
        px = Math.max(-3.4, Math.min(3.4, px));
      }
      // 9:16: the actor-clearance push can shove a side prop (appraisal easel / whiteboard,
      // smartphone, tabletop stand) past the narrow vertical frame edge. Clamp it back inside
      // the portrait X safe bounds so no prop is half-cropped off the left/right edge.
      if (frameAspect < 0.8) {
        const PORTRAIT_PROP_X = 2.4;
        px = Math.max(
          staticFocus[0] - PORTRAIT_PROP_X,
          Math.min(staticFocus[0] + PORTRAIT_PROP_X, px),
        );
      }
      if (isSpritePropKey(key)) {
        // Stand cutouts upright at ground level instead of floating like tabletop models.
        const spriteX = staticFocus[0] + (px - staticFocus[0]) * 0.72;
        return {
          key,
          kind: "sprite",
          position: [spriteX, py + 0.56, pz] as Vec3,
          rotationY: rotY,
          src: spritePropSrc(key),
        };
      }
      // MP4.5: the legacy procedural smartphone rendered as a tiny blank blue slab on the
      // crate stand (Day 8, 0:31). Route the scene-prop phone through the upgraded
      // camera-facing heroProps build at chest height instead; when the shot already carries
      // a smartphone hero_prop, the scene-prop copy is suppressed entirely (no double phone).
      if (key === "smartphone") {
        if (shot.hero_prop?.type === "smartphone") return null;
        const phoneYaw = Math.atan2(staticRig.pos[0] - px, staticRig.pos[2] - pz);
        const phone = buildSmartphone({
          type: "smartphone",
          title: "WORK PHONE",
          value: "NEW MSG",
          subtitle: "Rival company",
          position: [px, py + 1.02, pz],
          yaw: phoneYaw,
          scale: 0.8,
        });
        if (phone) {
          phone.group.rotation.x = -0.14; // propped-back read, matching the old table-phone tilt
          return { key, kind: "mesh", meshGroup: phone.group, heroDispose: phone.dispose };
        }
        return null;
      }
      const meshGroup = buildPropWithOptionalGlb(
        key,
        TABLETOP_PROPS.has(key),
        staticFileIfExists(`props/${key}.glb`),
      );
      meshGroup.position.set(px, py, pz);
      meshGroup.rotation.y = rotY;
      return { key, kind: "mesh", meshGroup };
      })
      .filter((p): p is PropPlacement => p !== null);
  }, [shot.id, effectiveSetId, cast, suppressLegacyProps, shot.hero_prop, frameAspect]);

  // Sprint 2: build the hero prop once per shot — keyed on shot id + serialized spec,
  // NEVER on frame — so the 3D mesh/textures are built once and animated imperatively.
  //
  // MP3/ChupChaap hero-prop fix: the old placement sat chest-high and 1.25 m TOWARD the lens,
  // so clock_pie / document_slab regularly covered a speaker's face or torso. Hero props now sit
  // in the horizontal GAP between actors, just above desk/waist height, and BEHIND them on Z
  // (smaller Z = further from the camera) — visually floating in the upper-mid background, never
  // occluding a character. 9:16 props are also scaled down ~35% so they fit the narrow safe frame.
  // The face still yaws to point straight at the shot camera (off-axis rigs used to see it edge-on).
  const heroProp = useMemo(() => {
    const spec = shot.hero_prop;
    if (!spec) return null;
    const baseScale = Math.max(0.4, Math.min(2.5, spec.scale ?? 1));
    const portrait = frameAspect < 0.8;
    const scale = portrait ? baseScale * 0.65 : baseScale;
    const staticState = computeShotSceneState(shot, cast, 0, 0, frameAspect);
    const cam = staticState.rig.pos;
    const xs = staticState.actorPlacements.map((p) => p.position[0]);
    const minZ = staticState.actorPlacements.length
      ? Math.min(...staticState.actorPlacements.map((p) => p.position[2]))
      : staticState.focus[2];
    const centerX = xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : staticState.focus[0];
    const explicit = spec.position;
    let pos: Vec3;
    if (explicit) {
      pos = [explicit[0], explicit[1], explicit[2]];
    } else {
      // Two-shot: dead centre of the horizontal gap. Solo: a small side step so the prop
      // doesn't sit directly behind (and visually merge with) the only actor.
      const gap = xs.length > 1 ? 0 : centerX > 0 ? -1.15 : 1.15;
      pos = [
        Math.max(portrait ? -2.4 : -6.5, Math.min(portrait ? 2.4 : 6.5, centerX + gap)),
        Math.max(1.5, staticState.focus[1] + 1.6),
        minZ - 0.55,
      ];
    }
    const yaw = Math.atan2(cam[0] - pos[0], cam[2] - pos[2]);
    return buildHeroProp({ ...spec, position: pos, scale, yaw });
  }, [shot.id, JSON.stringify(shot.hero_prop), cast, frameAspect]);

  const prevHeroPropRef = useRef<ReturnType<typeof buildHeroProp> | null>(null);

  // Call update every frame (imperative animation; localFrame changes each tick).
  useEffect(() => {
    if (heroProp) heroProp.update(localFrame, fps);
  }, [localFrame, fps, heroProp]);

  // Sprint 3: drive the modular stage's imperative per-frame animation (localFrame changes each tick).
  useEffect(() => {
    if (stage) stage.update(localFrame, fps);
  }, [localFrame, fps, stage]);

  // Dispose the previous hero prop when the shot/spec changes.
  useEffect(() => {
    const prev = prevHeroPropRef.current;
    prevHeroPropRef.current = heroProp ?? null;
    if (prev) prev.dispose();
  }, [heroProp]);

  // Dispose any remaining hero prop on unmount.
  useEffect(() => () => {
    if (prevHeroPropRef.current) prevHeroPropRef.current.dispose();
  }, []);

  const disposePropGroup = (group: THREE.Group) => {
    group.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (mesh.isMesh) {
        mesh.geometry.dispose();
        const mat = mesh.material;
        if (Array.isArray(mat)) {
          mat.forEach((m) => m.dispose());
        } else {
          mat.dispose();
        }
      }
    });
  };

  // Dispose outgoing prop mesh groups on shot change so geometries/materials don't leak across cuts.
  useEffect(() => {
    for (const placement of prevPropPlacementsRef.current) {
      disposePropGroup(placement.meshGroup);
      // MP4.5: hero-built scene props (the upgraded smartphone) own a CanvasTexture that
      // disposePropGroup cannot see — free it through the builder's own dispose hook.
      placement.heroDispose?.();
    }
    prevPropPlacementsRef.current = propPlacements.filter(
      (p): p is { key: string; kind: "mesh"; meshGroup: THREE.Group; heroDispose?: () => void } =>
        p.kind === "mesh",
    );
  }, [propPlacements]);

  // Dispose any remaining prop mesh groups on unmount.
  useEffect(() => () => {
    for (const placement of prevPropPlacementsRef.current) {
      disposePropGroup(placement.meshGroup);
      placement.heroDispose?.();
    }
  }, []);

  // Sprint 3: dispose the outgoing modular stage (or legacy set clone) when the
  // shot/stage config changes, so geometries/materials/CanvasTextures don't leak
  // across cuts. Also disposes previous buildSet clones when falling back to legacy sets.
  useEffect(() => {
    const prevStage = prevStageRef.current;
    if (prevStage) prevStage.dispose();
    prevStageRef.current = stage ?? null;

    const prevSet = prevSetGroupRef.current;
    if (prevSet) disposePropGroup(prevSet);
    prevSetGroupRef.current = setGroup ?? null;
  }, [stage, setGroup]);

  // Dispose any remaining stage / set clone on unmount.
  useEffect(() => () => {
    const prevStage = prevStageRef.current;
    if (prevStage) prevStage.dispose();
    const prevSet = prevSetGroupRef.current;
    if (prevSet) disposePropGroup(prevSet);
  }, []);

  // Apply camera transform immediately (as well as in useEffect) so shot cuts never render a stale-camera frame.
  camera.position.set(rig.pos[0], rig.pos[1], rig.pos[2]);
  if (camera instanceof THREE.PerspectiveCamera && camera.fov !== rig.fov) {
    camera.fov = rig.fov;
    camera.updateProjectionMatrix();
  }
  camera.lookAt(rig.lookAt[0], rig.lookAt[1], rig.lookAt[2]);
  if (shot.camera_roll_deg) {
    camera.rotation.z += THREE.MathUtils.degToRad(shot.camera_roll_deg);
  }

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

  const L = LIGHTS[rigLight];
  const azRad = THREE.MathUtils.degToRad(L.az);
  const elRad = THREE.MathUtils.degToRad(L.el);
  const sunDist = 32;
  const sunPos: Vec3 = [
    focus[0] + Math.sin(azRad) * Math.cos(elRad) * sunDist,
    focus[1] + Math.sin(elRad) * sunDist,
    focus[2] + Math.cos(azRad) * Math.cos(elRad) * sunDist,
  ];
  // MP4.6: golden-hour void lighting rig — warm front-side key so Kabir's face/wardrobe stay
  // readable, crisp cool-twilight rim from behind, soft warm/coral sky fill. Never the dark
  // `night` preset or a dimmed exposure.
  const keyLightPos: Vec3 = isVoidStage
    ? [focus[0] + 4.4, focus[1] + 5.8, focus[2] + 6.8]
    : sunPos;
  const keyLightColor = isVoidStage ? "#ffd2a4" : L.sunCol;
  const keyLightIntensity = isVoidStage ? 3.3 : L.sunI;
  const rimLightPos: Vec3 = isVoidStage
    ? [focus[0] - 3.9, focus[1] + 4.6, focus[2] - 6.6]
    : [
        focus[0] - (sunPos[0] - focus[0]) * 0.75,
        focus[1] + (sunPos[1] - focus[1]) * 0.55 + 4,
        focus[2] - (sunPos[2] - focus[2]) * 0.75,
      ];
  const rimLightColor = isVoidStage
    ? "#a9c1ff"
    : rigLight === "golden"
      ? "#a5b4fc"
      : rigLight === "night"
        ? "#93c5fd"
        : "#bae6fd";
  const rimLightIntensity = isVoidStage
    ? 1.85
    : rigLight === "golden"
      ? 1.1
      : rigLight === "night"
        ? 0.5
        : 0.7;
  const hemiSkyColor = isVoidStage ? "#ffd4b4" : L.sky;
  const hemiGroundColor = isVoidStage ? "#6c4f5c" : L.ground;
  const hemiIntensity = isVoidStage ? 1.25 : L.hemiI;

  const useRoundfolk = style !== "flat_card";
  // Oversized soft-shadow maps cost millions of shadow-map texels per frame (SwiftShader rasterises them all on
  // CPU). 1024² is visually identical at 1080p and draft renders can drop to 512².
  const shadowRes = draft ? 512 : 1024;
  // A ±12 ortho frustum threw all 1024² texels away on empty stage: ~2.3cm per texel at 1080p, which
  // is why the character's silhouette behind them was a staircase of blocks on close-ups. ±7 around
  // the (constant, shot-level) focus keeps the whole blocking/group in frame at ~3x the texel density.
  const shadowHalf = 7;

  // Big flat walls must not sample the character shadow map (see disableBackdropShadowReceiving).
  useEffect(() => {
    const root = stage?.group ?? setGroup ?? null;
    if (root) disableBackdropShadowReceiving(root);
  }, [stage, setGroup]);

  return (
    <>
      <hemisphereLight args={[hemiSkyColor, hemiGroundColor, hemiIntensity]} />
      <directionalLight
        position={keyLightPos}
        intensity={keyLightIntensity}
        color={keyLightColor}
        castShadow
        shadow-mapSize-width={shadowRes}
        shadow-mapSize-height={shadowRes}
        shadow-bias={-0.0006}
        shadow-normalBias={0.04}
        shadow-camera-left={-shadowHalf}
        shadow-camera-right={shadowHalf}
        shadow-camera-top={shadowHalf}
        shadow-camera-bottom={-shadowHalf}
        shadow-camera-near={1}
        shadow-camera-far={70}
      />
      <directionalLight
        position={rimLightPos}
        intensity={rimLightIntensity}
        color={rimLightColor}
      />
      {stage ? (
        <primitive key="modular-stage" object={stage.group} />
      ) : RegistrySet ? (
        <RegistrySet />
      ) : setGroup ? (
        <primitive object={setGroup} />
      ) : null}
      {heroProp && <primitive key="hero-prop" object={heroProp.group} />}
      {propPlacements.map((placement) =>
        placement.kind === "sprite" ? (
          <SpriteProp
            key={`prop-${placement.key}`}
            src={placement.src}
            position={placement.position}
            rotationY={placement.rotationY}
          />
        ) : (
          <primitive key={`prop-${placement.key}`} object={placement.meshGroup} />
        ),
      )}
      {actorPlacements.map(({ actor, member, position }, idx) => {
        const speakerId = String(activeSpeaker || "").trim().toLowerCase();
        // Shot-locked: who owns this shot. Constant for every frame of the shot, so expression,
        // gesture pose and reaction bubbles cannot blink on a transcription gap. Kabir/narrator
        // is a first-class speaking actor here (his cast id is `narrator`).
        const actorSpeaking = Boolean(speakerId) && sameActorId(actor.cast_id, speakerId);
        // Per-word: only the mouth follows the transcript.
        const lipSyncId = String(speakingActor || "").trim().toLowerCase();
        const actorLipSync = Boolean(lipSyncId) && sameActorId(actor.cast_id, lipSyncId);
        const actorCount = actorPlacements.length;
        const speakerActor = actorPlacements.find(
          (p) => sameActorId(p.actor.cast_id, speakerId),
        );
        const speakerExpr = String(speakerActor?.actor.expression || "").trim().toLowerCase();
        // Highest priority: an explicit per-character entry (even "neutral") is never overridden.
        const explicitCharExpr = resolveCharExpression(shot, actor.cast_id, cast);
        let effectiveExpression = explicitCharExpr || actor.expression;
        if (!actorSpeaking && !explicitCharExpr) {
          // Reaction shot: keep the director-inferred listener face (smug / calm / skeptical …).
          // Only fall back to perspective-aware inference when neither a char_expressions entry nor
          // the actor/scene fields gave a readable face. The listener never mirrors shock.
          const current = String(effectiveExpression || "").trim().toLowerCase();
          if (!current || current === "neutral" || current === "deadpan") {
            effectiveExpression = reactionExpression(
              actor.cast_id,
              `${String(shot.beat_note || "")} ${String(shot.on_screen_text || "")}`,
              speakerExpr,
            );
          }
        }
        const travels = actorTravels(actor);
        const effectiveActor = {
          ...actor,
          expression: effectiveExpression,
          actions: resolveRenderedActions(actor, travels, actorSpeaking),
          ...(actorCount === 1 ? { facing: "camera" } : {}),
        };
        const partnerPositions = actorPlacements
          .filter((_, otherIdx) => otherIdx !== idx)
          .map((p) => p.position);
        const facingYaw = resolveConversationalFacingYaw(actor, position, partnerPositions);
        if (useRoundfolk) {
          return (
            <RoundfolkActor
              key={`${actor.cast_id}-${idx}`}
              actor={effectiveActor}
              member={member}
              position={position}
              actorCount={actorCount}
              actorIndex={idx}
              facingYaw={facingYaw}
              frame={frame}
              localFrame={localFrame}
              fps={fps}
              t={t}
              isSpeaking={actorLipSync}
              // The `!` impact pop belongs to the cut, not to the whole shot: with `impactKick`
              // held true roundfolk popped it again on every word/silence flip for the full shot.
              impactKick={Boolean(shot.impact_kick) && localFrame < 8}
              isOpenWalkAnchor={travels && OPEN_WALK_ANCHORS.has(actor.anchor)}
              cameraPos={rig.pos}
            />
          );
        }
        return (
          <ActorCard
            key={`${actor.cast_id}-${idx}`}
            actor={effectiveActor}
            member={member}
            position={position}
            light={rigLight}
            frame={frame}
            localFrame={localFrame}
            t={t}
            isSpeaking={actorLipSync}
            renderHeight={renderHeight}
            cameraPos={rig.pos}
          />
        );
      })}
    </>
  );
};

export const EpisodePlayer: React.FC<EpisodeProps> = ({
  blueprint,
  aspectRatio,
  words,
  captionConfig,
  fxConfig,
  render_quality,
}) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  // Composition size comes from Root.calculateMetadata (aspectRatio ?? blueprint.aspect);
  // the canvas and every overlay below key off useVideoConfig() so any format frames cleanly.
  void aspectRatio;
  const cap: CaptionConfig = { ...DEFAULT_CAPTION_CONFIG, ...(captionConfig || {}) };
  // Block frame 0 until the chosen PeakCut face is actually available in the render browser.
  useCaptionFont(cap.fontFamily);
  const fx: FxConfig = { ...DEFAULT_FX_CONFIG, ...(fxConfig || {}) };
  const draft = String(render_quality || "").toLowerCase() === "draft";

  // MP3: episode-level office Day/Evening dressing, persisted on the blueprint (ChupChaap ships
  // with the lamp-lit "evening" room). Re-directing and re-rendering both read it from here.
  const episodeOfficeMood = normalizeOfficeMood(blueprint.office_mood);

  // Guarantee contiguous coverage across every frame so shots never drop out at boundaries.
  const orderedShots = useMemo(() => {
    const sorted = [...(blueprint.shots || [])].sort((x, y) => x.a - y.a);
    return sorted.map((s, idx) => {
      const nextA = idx + 1 < sorted.length ? sorted[idx + 1].a : Math.max(s.b, blueprint.total_frames || s.b);
      return {
        ...s,
        a: idx === 0 ? 0 : s.a,
        b: Math.max(s.a + 1, nextA),
      };
    });
  }, [blueprint.shots, blueprint.total_frames]);

  const activeShot: ShotSpec = useMemo(() => {
    if (orderedShots.length === 0) {
      // Guard against an empty blueprint.shots array (previously a hard TypeError at orderedShots[0]).
      return {
        id: "empty-shot",
        a: 0,
        b: Math.max(1, blueprint.total_frames || 1),
        set_id: "office_interior",
        light: "day",
        camera_preset: "default",
        camera_roll_deg: 0,
        dof_blur_px: 0,
        xfade: false,
        flash_at_start: false,
        impact_kick: false,
        actors: [],
        props: [],
        sfx: [],
        beat_note: "",
      } as unknown as ShotSpec;
    }
    const exact = orderedShots.find((s) => frame >= s.a && frame < s.b);
    if (exact) return exact;
    for (let i = orderedShots.length - 1; i >= 0; i--) {
      if (orderedShots[i].a <= frame) return orderedShots[i];
    }
    return orderedShots[0];
  }, [orderedShots, frame, blueprint.total_frames]);

  // Index of the active shot inside orderedShots (used for ots_sparring shot-reverse-shot parity).
  const activeShotIndex = useMemo(() => orderedShots.findIndex((s) => s === activeShot), [
    orderedShots,
    activeShot,
  ]);

  const localFrame = Math.max(0, frame - activeShot.a);
  const shotLen = Math.max(1, activeShot.b - activeShot.a);
  const t = Math.max(0, Math.min(1, localFrame / shotLen));
  const fpsSafe = fps || 30;
  const nowSec = frame / fpsSafe;
  const shotStartSec = activeShot.a / fpsSafe;
  const shotEndSec = activeShot.b / fpsSafe;
  // Match words that *overlap* the shot window (cut-straddling words count) instead of requiring
  // strict containment, so the first word of a shot still drives lip-sync/nod/mouth.
  const activeWord = (words || []).find(
    (w) =>
      w.e > shotStartSec &&
      w.s < shotEndSec &&
      nowSec >= Math.max(shotStartSec, w.s - 0.04) &&
      nowSec <= Math.min(shotEndSec, w.e + 0.04),
  );
  const rawSpeaker = activeWord ? (activeWord.speaker || "").trim().toLowerCase() : "";
  // Per-word speaker: feeds the mouth only, so it is allowed to drop out between transcribed words.
  // Kabir/narrator is included (sameActorId aliases narrator <-> kabir) so his mouth flaps.
  const speakingActor = rawSpeaker;
  // Shot-locked speaker: feeds the rig, the acting pose, the reaction bubbles and the nametags. It is
  // derived from the whole shot window, so a Whisper gap can never re-target the camera mid-shot.
  const shotSpeaker = useMemo(
    () => resolveShotSpeaker(activeShot, words, blueprint.cast, fpsSafe),
    [activeShot, words, blueprint.cast, fpsSafe],
  );

  const kickX =
    activeShot.impact_kick && localFrame < 7
      ? (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 7) * 0.24
      : 0;

  // Zoom punch + impact shake are transforms on the canvas wrapper, so they never affect the
  // 3D lighting/animation and stay byte-identical across re-renders of the same frame.
  const punch = fx.zoomPunch && localFrame < 9 ? 1 + 0.045 * (1 - localFrame / 9) : 1;
  const shake =
    fx.impactShake && localFrame < 6
      ? {
          x: (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 6) * 9,
          y: (localFrame % 3 === 0 ? 1 : -1) * (1 - localFrame / 6) * 5,
        }
      : { x: 0, y: 0 };

  const activeVisualStyle = String(
    activeShot.visual_style || blueprint.visual_style || blueprint.style || "roundfolk_3d",
  );
  const hasHudBadge = Boolean(
    activeShot.hud_badge &&
      (activeShot.hud_badge.label ||
        activeShot.hud_badge.value_text ||
        typeof activeShot.hud_badge.to === "number"),
  );
  const hasTopStyleCard = ["chat_story", "versus_split", "evidence_board", "creator_motion"].includes(
    activeVisualStyle,
  );
  // A shot renders at most ONE top-of-frame card. `ui_card` (TopCard) wins: the HUD badge is
  // suppressed so the two never stack on top of each other in the upper third.
  const hudBadgeVisible = hasHudBadge && !activeShot.ui_card;
  const hasTopCard = hudBadgeVisible || hasTopStyleCard || Boolean(activeShot.ui_card);
  const gradeTone = resolveGradeParams(
    activeShot.light === "night" ? "night" : activeShot.light === "golden" ? "golden" : "day",
    activeVisualStyle,
    blueprint.director_score,
  );
  const deadlockFilter =
    activeVisualStyle === "deadlock_2d"
      ? `contrast(${gradeTone.vig[0] > 0.3 ? 1.18 : 1.12}) saturate(${gradeTone.sat[1]}) brightness(0.92)`
      : undefined;

  return (
    <AbsoluteFill style={{ background: "#0B0D14", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          transform: `translate(${shake.x}px, ${shake.y}px) scale(${punch})`,
          filter: deadlockFilter,
        }}
      >
        <ThreeCanvas
          width={width}
          height={height}
          shadows="basic"
          // Pin the pixel ratio to 1 (Remotion renders at composition size, never at a HiDPI
          // ratio), disable renderer MSAA (SwiftShader software rasterisation is far cheaper
          // without it; the ink/grade passes carry edge definition), and ask Chromium for the
          // high-performance GPU path.
          dpr={1}
          gl={{ antialias: false, powerPreference: "high-performance", stencil: false }}
          camera={{ position: [0, 3, 10], fov: 42, near: 0.2, far: 900 }}
        >
          <WorldStage
            shot={activeShot}
            cast={blueprint.cast}
            officeMood={episodeOfficeMood}
            style={blueprint.style}
            frame={frame}
            localFrame={localFrame}
            fps={fpsSafe}
            t={t}
            activeSpeaker={shotSpeaker}
            speakingActor={speakingActor}
            kickX={kickX}
            renderHeight={height}
            draft={draft}
            width={width}
            height={height}
            shotIndex={activeShotIndex}
          />
        </ThreeCanvas>
      </AbsoluteFill>
      <FxLayer
        fx={fx}
        frame={frame}
        localFrame={localFrame}
        visualStyle={activeVisualStyle}
        directorScore={blueprint.director_score}
      />
      {fx.showStyleOverlay !== false && (
        <StyleOverlayLayer
          visualStyle={activeVisualStyle}
          shot={activeShot}
          title={blueprint.title}
          words={words}
          shotStartSec={shotStartSec}
          shotEndSec={shotEndSec}
          localFrame={localFrame}
          fps={fpsSafe}
          height={height}
        />
      )}
      {blueprint.show_character_labels !== false && (
        <CharacterLabelsLayer
          shot={activeShot}
          cast={blueprint.cast}
          t={t}
          kickX={kickX}
          localFrame={localFrame}
          width={width}
          height={height}
          hasTopCard={hasTopCard}
          shotIndex={activeShotIndex}
          speaker={shotSpeaker}
        />
      )}
      {fx.showHudBadges !== false && (
        <HudBadgeOverlay
          badge={hudBadgeVisible ? activeShot.hud_badge : null}
          localFrame={localFrame}
          fps={fpsSafe}
          height={height}
        />
      )}
      <VisualInsertOverlay
        insert={activeShot.visual_insert}
        shotStartSec={shotStartSec}
        shotEndSec={shotEndSec}
        nowSec={nowSec}
        localFrame={localFrame}
        fps={fpsSafe}
        width={width}
        height={height}
      />
      {activeShot.ui_card && (
        <TopCard
          card={activeShot.ui_card}
          width={width}
          height={height}
          localFrame={localFrame}
          fps={fpsSafe}
          shotLen={shotLen}
        />
      )}
      {cap.enabled && <CaptionBar words={words} nowSec={nowSec} config={cap} height={height} />}
    </AbsoluteFill>
  );
};

/** Sprint 1: top-half floating dark-glass proof card (chat / email / law).
 *
 * Renders in the upper third of the 9:16 frame (top: 9%, zIndex: 28 — safely below
 * CaptionBar at zIndex: 40 and clear of the bottom subtitle band) with a smooth
 * spring entrance at shot start and fade-out exit over the last frames of the shot.
 */
const TopCard: React.FC<{
  card: CardSpec;
  width: number;
  height: number;
  localFrame: number;
  fps: number;
  shotLen: number;
  topPct?: number;
  widthPct?: number;
  opacity?: number;
  enabled?: boolean;
}> = ({ card, height, localFrame, fps, shotLen, topPct = 9, widthPct = 88, opacity = 1, enabled = true }) => {
  if (enabled === false) return null;
  // Spring entrance over the first frames of the shot; fade out over the last ~8 frames.
  const entry = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: { damping: 16, stiffness: 240, mass: 0.45 },
  });
  const p = interpolate(entry, [0, 1], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const exit = Math.max(0, Math.min(1, (shotLen - localFrame) / 8));
  const baseOpacity = p * exit;
  const finalOpacity = baseOpacity * opacity;
  const accent = card.accent || "#3B82F6";
  // Every size below is authored for the 1920px-tall vertical frame and scales with the real
  // composition height, so the card reads at the same apparent weight on any output size.
  const s = Math.max(0.75, Math.min(1.3, (height || 1920) / 1920));
  const px = (v: number) => Math.round(v * s);

  const sheet: React.CSSProperties = {
    background: `linear-gradient(180deg, rgba(15, 18, 26, 0.9), rgba(11, 13, 19, 0.82))`,
    backdropFilter: "blur(16px) saturate(1.1)",
    WebkitBackdropFilter: "blur(16px) saturate(1.1)",
    // Crisp accent edge: a 2px accent border plus a hairline inner highlight keeps the card
    // separated from the 3D plate instead of dissolving into it.
    border: `2px solid ${accent}`,
    borderRadius: 20,
    boxShadow: `0 22px 48px rgba(0, 0, 0, 0.62), inset 0 1px 0 rgba(255, 255, 255, 0.12)`,
    padding: `${px(26)}px ${px(26)}px ${px(24)}px`,
    color: "#F2F6FC",
  };

  const head: React.CSSProperties = {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: px(10),
    marginBottom: px(10),
  };
  const title: React.CSSProperties = {
    fontFamily: '"Poppins ExtraBold", "Poppins", Inter, system-ui, sans-serif',
    fontWeight: 800,
    fontSize: px(36),
    lineHeight: 1.18,
    letterSpacing: "0.2px",
    color: "#FFFFFF",
    textShadow: "0 2px 10px rgba(0, 0, 0, 0.55)",
  };
  const subtitle: React.CSSProperties = {
    fontSize: px(24),
    color: "#B9C8DC",
    marginTop: px(2),
  };
  const body: React.CSSProperties = {
    fontSize: px(28),
    lineHeight: 1.45,
    color: "#F2F6FC",
    whiteSpace: "pre-wrap",
  };

  // MP4.5: the director writes the same punchy header into `title` AND `body` on every card
  // variant (Day 8 rendered "APPRAISAL: 40 40 LETTER" twice — once as the title, once in the
  // grey body box). Suppress the body box whenever body merely repeats the title
  // (case/whitespace-insensitive); a genuinely different body still renders as before.
  const titleText = String(card.title || "").trim().toUpperCase();
  const bodyText = String(card.body || "").trim();
  const showBody = bodyText.length > 0 && bodyText.toUpperCase() !== titleText;

  return (
    <div
      style={{
        position: "absolute",
        left: "50%",
        top: "9%",
        width: "88%",
        transform: `translate(-50%, 0) translateY(${20 * (1 - p)}px) scale(${0.94 + 0.06 * p})`,
        transformOrigin: "50% 0",
        opacity,
        zIndex: 28,
        pointerEvents: "none",
      }}
    >
      <div style={sheet}>
        <div style={head}>
          <div style={{ display: "flex", alignItems: "center", gap: px(10) }}>
            {card.variant === "law" && (
              <span
                style={{
                  fontFamily: '"Poppins ExtraBold", "Poppins", Inter, system-ui, sans-serif',
                  fontWeight: 800,
                  fontSize: px(22),
                  letterSpacing: "1px",
                  textTransform: "uppercase",
                  color: accent,
                  border: `1.5px solid ${accent}`,
                  borderRadius: 8,
                  padding: `${px(2)}px ${px(10)}px`,
                  boxShadow: `0 0 12px ${accent}`,
                  whiteSpace: "nowrap",
                }}
              >
                {card.badge || "LAW"}
              </span>
            )}
            <span style={title}>{card.title}</span>
          </div>
          {card.variant === "chat" && card.badge && (
            <span style={{ fontSize: px(22), color: "#B9C8DC", fontFamily: "Inter, system-ui, sans-serif", whiteSpace: "nowrap" }}>
              {card.badge}
            </span>
          )}
        </div>
        {card.subtitle && (
          <div
            style={{
              ...subtitle,
              display: "inline-flex",
              alignItems: "center",
              gap: px(6),
              background: "rgba(255, 255, 255, 0.06)",
              borderRadius: 10,
              padding: `${px(3)}px ${px(12)}px`,
              marginBottom: px(10),
              maxWidth: "84%",
            }}
          >
            {card.variant === "email" ? (
              <>
                <span style={{ fontSize: px(22), color: accent, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.5px" }}>
                  from
                </span>
                <span style={{ color: "#D3DEEB" }}>{card.subtitle}</span>
              </>
            ) : (
              card.subtitle
            )}
          </div>
        )}
        {card.variant === "chat" ? (
          showBody ? (
            <div style={{ background: "rgba(255, 255, 255, 0.08)", borderRadius: 14, padding: `${px(12)}px ${px(16)}px`, borderLeft: `${px(3)}px solid ${accent}` }}>
              <div style={{ fontSize: px(22), color: "#B9C8DC", marginBottom: px(4), fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.6px" }}>
                Message
              </div>
              <div style={body}>{card.body}</div>
            </div>
          ) : null
        ) : card.variant === "email" ? (
          // MP4: non-spoiler receipt card — the body IS the punchy <=6-word receipt header,
          // so the literal "Snippet" subtitle label is gone (it only advertised pasted dialogue).
          // MP4.5: when that header duplicates the title, the grey box is dropped entirely.
          showBody ? (
            <div style={{ background: "rgba(255, 255, 255, 0.07)", borderRadius: 14, padding: `${px(12)}px ${px(16)}px` }}>
              <div style={body}>{card.body}</div>
            </div>
          ) : null
        ) : showBody ? (
          <div style={{ ...body, lineHeight: 1.5 }}>{card.body}</div>
        ) : null}
      </div>
    </div>
  );
};

