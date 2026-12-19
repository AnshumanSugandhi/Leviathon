/**
 * ChupChaap 2D expressive character rig.
 *
 * Ports the clean gullak_2d cutout (visible eyes, brows, word-window lip
 * sync, Bunty/Boss/Kabir outfits, Kabir's glasses + stubble + charcoal
 * kurta) and upgrades it for fast beats:
 *   - crisp thick #1A161A cartoon outlines
 *   - 5 punchy pose presets (rest / hands_on_hips / present_prop /
 *     arms_up_shock / point_out) spring-blended on every beat cut
 *   - explicit per-actor held props only (`actor.prop`) — zero guessing
 *
 * All motion is deterministic from the frame number — no random calls.
 * Pure SVG: no filters, no shadows beyond flat translucent ellipses.
 */
import React from "react";
import { spring } from "remotion";
import { getExpressionTokens, hexToRgba, resolveHandProp, INK } from "./spec";
import type {
  ChupActor,
  ChupCastMember,
  ChupHandProp,
  ChupPose,
  WordTiming,
} from "./types";

export interface CharacterRigProps {
  actor: ChupActor;
  cast?: ChupCastMember;
  frame: number;
  fps: number;
  /** Frames elapsed since the active beat started (drives pose spring). */
  localFrame: number;
  beatProgress: number;
  width: number;
  height: number;
  /** Word-level timestamps from Whisper alignment; drives lip sync. */
  words?: WordTiming[];
  /** Current playback time in seconds (defaults to frame / fps). */
  time?: number;
  /** Number of visible actors in the beat (drives presence scale). */
  totalActors?: number;
}

const clamp01Num = (v: number) => Math.max(0, Math.min(1, v));
const lerpNum = (a: number, b: number, t: number) => a + (b - a) * t;

const VIEW_W = 420;
const VIEW_H = 760;

function hashSeed(text: string): number {
  let h = 0;
  for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) % 997;
  return h;
}

function hasAccessory(list: string[] | undefined, name: string): boolean {
  if (!list) return false;
  return list.some((a) => String(a).toLowerCase().includes(name));
}

/**
 * Map global time to a deterministic 0..1 mouth-open envelope inside word
 * windows. A small pad (default 1 frame @ 30fps) widens each window so fast
 * Whisper words still visibly open the mouth instead of flashing shut.
 */
export function evaluateSpeechEnvelope(
  words: WordTiming[] | undefined,
  timeSec: number,
  seedPhase: number,
  padSec: number = 1 / 30
): { active: boolean; level: number; word: string; local: number } {
  if (!words || words.length === 0) return { active: false, level: 0, word: "", local: 0 };
  const pad = Math.max(0, padSec);
  const active = words.find((w) => timeSec >= w.s - pad && timeSec <= w.e + pad);
  if (!active) return { active: false, level: 0, word: "", local: 0 };
  const winStart = active.s - pad;
  const winEnd = active.e + pad;
  const dur = Math.max(0.08, winEnd - winStart);
  const local = Math.max(0, Math.min(1, (timeSec - winStart) / dur));
  const letters = String(active.w || "").replace(/[^A-Za-z0-9]/g, "").length;
  const syllables = Math.max(1, Math.min(4, Math.round(letters / 3) || 1));
  const wave = Math.abs(Math.sin(Math.PI * syllables * local + seedPhase * Math.PI));
  // Fast words: keep a healthy floor so the mouth never reads as closed mid-word.
  const attack = Math.min(1, local / 0.06);
  const release = Math.min(1, (1 - local) / 0.08);
  const edge = Math.max(0.35, Math.min(attack, release));
  const level = Math.max(0.32, Math.min(1, 0.48 + wave * 0.52)) * edge;
  return { active: true, level, word: String(active.w || ""), local };
}

/** Word-synced mouth shape (deterministic): open vowels tall, e/i wide, m/b/p closed. */
export function mouthShapeForWord(word: string, local: number): "tall" | "wide" | "closed" | "oval" {
  const w = String(word || "").toLowerCase().replace(/[^a-z]/g, "");
  if (!w) return "oval";
  if (local < 0.18 && /^[mbp]/.test(w)) return "closed";
  if (/[aeiou]/.test(w[0]) && /[ao]/.test(w)) return "tall";
  if (/^[ei]/.test(w) || w.includes("ee") || w.includes("percent") || w.includes("hike")) return "wide";
  if (/[ao]/.test(w)) return "tall";
  return "oval";
}

interface PoseTargets {
  rightHand: { x: number; y: number };
  rightElbow: { x: number; y: number };
  leftHand: { x: number; y: number };
  leftElbow: { x: number; y: number };
}

const REST_POSE: PoseTargets = {
  rightHand: { x: 318, y: 578 },
  rightElbow: { x: 314, y: 512 },
  leftHand: { x: 104, y: 582 },
  leftElbow: { x: 108, y: 510 },
};

/** Punchy pose presets, authored in rig space (shoulders at y≈456). */
const POSE_TARGETS: Record<ChupPose, PoseTargets> = {
  rest: REST_POSE,
  hands_on_hips: {
    rightHand: { x: 294, y: 566 },
    rightElbow: { x: 344, y: 498 },
    leftHand: { x: 126, y: 566 },
    leftElbow: { x: 76, y: 498 },
  },
  present_prop: {
    rightHand: { x: 358, y: 502 },
    rightElbow: { x: 336, y: 476 },
    leftHand: { x: 112, y: 576 },
    leftElbow: { x: 110, y: 512 },
  },
  arms_up_shock: {
    rightHand: { x: 340, y: 316 },
    rightElbow: { x: 332, y: 424 },
    leftHand: { x: 80, y: 316 },
    leftElbow: { x: 88, y: 424 },
  },
  point_out: {
    rightHand: { x: 396, y: 466 },
    rightElbow: { x: 340, y: 486 },
    leftHand: { x: 112, y: 574 },
    leftElbow: { x: 110, y: 512 },
  },
};

export const CharacterRig: React.FC<CharacterRigProps> = ({
  actor,
  cast,
  frame,
  fps,
  localFrame,
  beatProgress,
  width,
  height,
  words,
  time,
  totalActors,
}) => {
  const tokens = getExpressionTokens(actor.expression);
  const safeFps = Math.max(1, fps || 30);
  const t = frame / safeFps;
  const seed = hashSeed(actor.cast_id || "actor");
  const seedPhase = (seed % 100) / 100;

  const skin = cast?.skin_color || "#E3A35D";
  const skinShadow = "#C8894B";
  const outfit = cast?.outfit_color || "#C2603E";
  const accent = cast?.accent_color || "#FFD166";
  const hairColor = cast?.hair_color || INK;
  const trouserColor = "#26305C";

  const accessories = cast?.accessories || [];
  const outfitStyle = String(cast?.outfit_style || "kurta").toLowerCase();
  const hairStyle = String(cast?.hair_style || "short").toLowerCase();

  const canTalk = Boolean(actor.speaking !== undefined ? actor.speaking : actor.talk);
  const handProp = resolveHandProp(actor.prop);
  const hasWordSync = Array.isArray(words) && words.length > 0;
  const nowSec = typeof time === "number" ? time : frame / safeFps;
  const speech = hasWordSync
    ? evaluateSpeechEnvelope(words, nowSec, seedPhase, 1 / safeFps)
    : { active: false, level: 0, word: "", local: 0 };
  const isSpeaking = canTalk && (hasWordSync ? speech.active : true);
  const mouthShape = mouthShapeForWord(speech.word, speech.local);

  // --- Pose system: spring-blend rest -> preset on every beat cut ----------
  // Slight overshoot (damping < critical) gives the punchy snap; positions
  // interpolate through it so limbs whip into place and settle.
  const pose: ChupPose = actor.pose || "rest";
  const poseSpring = spring({
    frame: Math.max(0, localFrame),
    fps: safeFps,
    config: { damping: 12, stiffness: 160, mass: 0.6 },
  });
  const blend = Math.max(-0.15, Math.min(1.15, poseSpring));
  const target = POSE_TARGETS[pose] || REST_POSE;

  const speechPulse =
    Math.sin(t * 3.4 + seedPhase * 6.28) * 0.6 + Math.sin(t * 5.3 + seedPhase * 3.1) * 0.4;
  // Small speaking gesture wobble layered on top of the pose target.
  const talkWobble = isSpeaking ? speechPulse * 4 : 0;

  const rightHand = {
    x: lerpNum(REST_POSE.rightHand.x, target.rightHand.x, blend),
    y: lerpNum(REST_POSE.rightHand.y, target.rightHand.y, blend) + talkWobble * (pose === "rest" ? 1 : 0.5),
  };
  const rightElbow = {
    x: lerpNum(REST_POSE.rightElbow.x, target.rightElbow.x, blend),
    y: lerpNum(REST_POSE.rightElbow.y, target.rightElbow.y, blend),
  };
  const idleSway = Math.sin(t * 1.35 + seedPhase * 4.2) * 1.2;
  const leftHand = {
    x: lerpNum(REST_POSE.leftHand.x, target.leftHand.x, blend) + idleSway * (pose === "rest" ? 1 : 0.4),
    y: lerpNum(REST_POSE.leftHand.y, target.leftHand.y, blend),
  };
  const leftElbow = {
    x: lerpNum(REST_POSE.leftElbow.x, target.leftElbow.x, blend),
    y: lerpNum(REST_POSE.leftElbow.y, target.leftElbow.y, blend),
  };

  // Presence scale relative to a 1080x1920 canvas: solo reads larger.
  const aspectScale = Math.max(0.55, height / 1920);
  const actorCount = Math.max(1, totalActors ?? 1);
  const presenceScale = actorCount >= 2 ? 1.14 : 1.34;
  const actorScale = (actor.scale ?? cast?.scale ?? 1) * aspectScale * presenceScale;
  const anchorX = Math.max(0.05, Math.min(0.95, actor.anchor?.x ?? 0.5));
  const anchorY = Math.max(0.3, Math.min(0.99, actor.anchor?.y ?? 0.87));
  const facingLeft = actor.facing === "left";
  const flip = facingLeft ? -1 : 1;

  // Directional gaze from look_at (screen directions / cast_id fallback).
  const lookRaw = String(actor.look_at || "").toLowerCase();
  const gazeScreenX =
    lookRaw === "left" ? -1 : lookRaw === "right" ? 1 : lookRaw && lookRaw !== "camera" && lookRaw !== "audience"
    ? anchorX < 0.5
      ? 1
      : anchorX > 0.5
      ? -1
      : 0
    : 0;
  const gazeScreenY = lookRaw === "up" ? -1 : lookRaw === "down" ? 1 : 0;
  const gazeX = gazeScreenX * flip;
  const gazeY = gazeScreenY;

  // Deterministic idle motion.
  const bob = Math.sin(t * 2.1 + seedPhase * 6.28) * 4;
  const headTilt = tokens.headTiltDeg + Math.sin(t * 1.25 + seedPhase * 5.1) * 1.6 + gazeScreenX * 2.2;
  const lean = tokens.leanPx + Math.sin(t * 1.7 + seedPhase * 3.3) * 2 + idleSway + gazeScreenX * 3;

  // Blink cycle ≈ 3.6s at 30fps (108 frames), 4 frames closed.
  const blinkPhase = (frame + (seed % 61)) % 108;
  const blinking = blinkPhase < 4 && tokens.eyeShape !== "arc_smile";

  const flap = hasWordSync ? (isSpeaking ? speech.level : 0) : canTalk ? 0.5 + 0.5 * Math.sin(t * 16.5 + seedPhase * 9.1) : 0;
  const mouthOpening = Math.max(0, Math.min(1.2, tokens.mouthOpen + (isSpeaking ? 0 : flap * 0.55)));

  const headGroupTransform = `translate(${lean.toFixed(2)} ${bob.toFixed(2)}) rotate(${headTilt.toFixed(2)} 210 255) translate(210 255) scale(1.16) translate(-210 -255)`;

  const renderEye = (cx: number, key: string) => {
    const cy = 252;
    const open = tokens.eyeOpen;
    if (blinking) {
      return (
        <path
          key={key}
          d={`M ${cx - 21} ${cy} Q ${cx} ${cy + 9} ${cx + 21} ${cy}`}
          fill="none"
          stroke={INK}
          strokeWidth={9}
          strokeLinecap="round"
        />
      );
    }
    if (tokens.eyeShape === "arc_smile") {
      return (
        <path
          key={key}
          d={`M ${cx - 22} ${cy + 4} Q ${cx} ${cy - 24} ${cx + 22} ${cy + 4}`}
          fill="none"
          stroke={INK}
          strokeWidth={11}
          strokeLinecap="round"
        />
      );
    }
    if (tokens.eyeShape === "wide") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy} rx={30} ry={Math.max(8, 34 * open)} fill="#FFFDF7" stroke={INK} strokeWidth={7} />
          <circle cx={cx + 2 + gazeX * 8} cy={cy + 1 + gazeY * 5} r={9} fill={INK} />
          <circle cx={cx - 2 + gazeX * 8} cy={cy - 4 + gazeY * 5} r={3.2} fill="#FFFFFF" />
        </g>
      );
    }
    if (tokens.eyeShape === "half_lid") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy + 3} rx={25} ry={Math.max(7, 23 * open)} fill="#FFFDF7" stroke={INK} strokeWidth={7} />
          <circle cx={cx + 3 + gazeX * 8} cy={cy + 3 + gazeY * 5} r={9} fill={INK} />
          <circle cx={cx + 1 + gazeX * 8} cy={cy - 1 + gazeY * 5} r={2.8} fill="#FFFFFF" />
          <rect x={cx - 29} y={cy - 26} width={58} height={19} rx={7} fill={skin} stroke={INK} strokeWidth={6} />
        </g>
      );
    }
    if (tokens.eyeShape === "narrow") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy + 2} rx={25} ry={Math.max(6, 15 * open)} fill="#FFFDF7" stroke={INK} strokeWidth={7} />
          <circle cx={cx + 2 + gazeX * 8} cy={cy + 2 + gazeY * 5} r={7} fill={INK} />
          <line x1={cx - 27} y1={cy - 5} x2={cx + 27} y2={cy - 2} stroke={INK} strokeWidth={8} strokeLinecap="round" />
        </g>
      );
    }
    return (
      <g key={key}>
        <ellipse cx={cx} cy={cy} rx={24} ry={Math.max(8, 27 * open)} fill="#FFFDF7" stroke={INK} strokeWidth={7} />
        <circle cx={cx + 2 + gazeX * 8} cy={cy + 1 + gazeY * 5} r={10} fill={INK} />
        <circle cx={cx - 3 + gazeX * 8} cy={cy - 5 + gazeY * 5} r={3.6} fill="#FFFFFF" />
      </g>
    );
  };

  const renderMouth = () => {
    const my = 324;
    // Speaking: ALWAYS override expression mouth while word windows are active
    // (never stuck on a closed smile). Cycles crisp open / mid / wide shapes
    // synced to the word cadence + syllable level.
    if (isSpeaking) {
      const cycle = Math.floor(speech.local * 3 + seedPhase * 3) % 3;
      const shape =
        mouthShape === "closed"
          ? cycle === 2
            ? "wide"
            : "mid"
          : mouthShape === "tall"
            ? cycle === 1
              ? "wide"
              : "open"
            : mouthShape === "wide"
              ? cycle === 1
                ? "open"
                : "wide"
              : cycle === 0
                ? "open"
                : "mid";
      const lv = Math.max(0.35, Math.min(1, speech.level));
      const rx = shape === "open" ? 16 + 5 * lv : shape === "mid" ? 20 + 5 * lv : 26 + 6 * lv;
      const ry = shape === "open" ? 11 + 16 * lv : shape === "mid" ? 7 + 10 * lv : 5 + 6 * lv;
      return (
        <g>
          <ellipse cx={210} cy={my + 2} rx={rx} ry={ry} fill="#3A1620" stroke={INK} strokeWidth={8} />
          {/* Upper teeth hint */}
          <path
            d={`M ${210 - rx * 0.72} ${my + 2 - ry * 0.62} Q 210 ${my + 2 - ry * 0.3} ${210 + rx * 0.72} ${my + 2 - ry * 0.62}`}
            stroke="#F4E4C1"
            strokeWidth={4}
            fill="none"
            strokeLinecap="round"
          />
          {/* Tongue tip for tall/wide open shapes */}
          {shape !== "mid" && (
            <ellipse cx={210} cy={my + 2 + ry * 0.52} rx={rx * 0.5} ry={Math.max(2.5, ry * 0.3)} fill="#C4586A" opacity={0.9} />
          )}
        </g>
      );
    }
    switch (tokens.mouth) {
      case "tight_smirk":
        return (
          <g>
            <path d={`M 186 ${my + 4} Q 212 ${my + 15} 240 ${my - 5}`} fill="none" stroke={INK} strokeWidth={9} strokeLinecap="round" />
            <path d={`M 238 ${my - 6} Q 244 ${my - 2} 243 ${my + 3}`} fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" />
          </g>
        );
      case "crooked_smirk":
        return (
          <g>
            <path d={`M 180 ${my + 2} Q 212 ${my + 16} 246 ${my - 8}`} fill="none" stroke={INK} strokeWidth={10} strokeLinecap="round" />
            <path d={`M 244 ${my - 9} Q 252 ${my - 4} 250 ${my + 3}`} fill="none" stroke={INK} strokeWidth={7} strokeLinecap="round" />
          </g>
        );
      case "o_gasp":
        return (
          <ellipse cx={210} cy={my + 2} rx={13 + mouthOpening * 4} ry={9 + mouthOpening * 13} fill="#3A1620" stroke={INK} strokeWidth={8} />
        );
      case "open_smile":
        return (
          <g>
            <path d={`M 176 ${my - 12} Q 210 ${my - 4} 244 ${my - 12} Q 238 ${my + 22} 210 ${my + 25} Q 182 ${my + 22} 176 ${my - 12} Z`} fill="#4A1F2B" stroke={INK} strokeWidth={9} strokeLinejoin="round" />
            <path d={`M 184 ${my - 8} Q 210 ${my - 1} 236 ${my - 8}`} stroke="#FFFDF7" strokeWidth={7} fill="none" strokeLinecap="round" />
          </g>
        );
      case "small_o":
        return (
          <ellipse cx={210} cy={my + 1} rx={8 + mouthOpening * 3} ry={7 + mouthOpening * 9} fill="#3A1620" stroke={INK} strokeWidth={7} />
        );
      case "soft_smile":
      default:
        if (mouthOpening > 0.28) {
          return (
            <path d={`M 184 ${my - 6} Q 210 ${my + 2} 236 ${my - 6} Q 230 ${my + 14 + mouthOpening * 10} 210 ${my + 16 + mouthOpening * 10} Q 190 ${my + 14 + mouthOpening * 10} 184 ${my - 6} Z`} fill="#4A1F2B" stroke={INK} strokeWidth={9} />
          );
        }
        return <path d={`M 184 ${my} Q 210 ${my + 18} 236 ${my}`} fill="none" stroke={INK} strokeWidth={10} strokeLinecap="round" />;
    }
  };

  const renderHairBack = () => {
    if (hairStyle === "bun") {
      return <circle cx={210} cy={112} r={46} fill={hairColor} stroke={INK} strokeWidth={10} />;
    }
    return null;
  };

  const renderHairFront = () => {
    // Neat combed side-part (Boss): smooth corporate cap + part lines.
    if (hairStyle === "side_part") {
      return (
        <g>
          <path
            d="M 90 234 Q 92 126 210 116 Q 328 126 330 234 Q 284 178 214 182 Q 148 186 90 234 Z"
            fill={hairColor}
            stroke={INK}
            strokeWidth={10}
            strokeLinejoin="round"
          />
          {/* Comb-through part lines */}
          <g stroke={hexToRgba("#FFFFFF", 0.22)} strokeWidth={5} strokeLinecap="round" fill="none">
            <path d="M 156 134 Q 210 122 262 142" />
            <path d="M 148 152 Q 208 138 268 158" />
            <path d="M 142 170 Q 206 156 272 176" />
          </g>
          {/* Defined part on the left */}
          <path d="M 152 128 Q 148 158 146 184" stroke={INK} strokeWidth={6} strokeLinecap="round" fill="none" />
        </g>
      );
    }
    // Clean modern textured crop (Bunty): smooth cap with subtle strand cuts.
    if (hairStyle === "textured") {
      return (
        <g>
          <path
            d="M 92 232 Q 96 130 210 120 Q 324 130 328 232 Q 282 172 210 176 Q 138 172 92 232 Z"
            fill={hairColor}
            stroke={INK}
            strokeWidth={10}
            strokeLinejoin="round"
          />
          {/* Textured fringe notches (crisp, not bulbous) */}
          <g fill={hairColor} stroke={INK} strokeWidth={7} strokeLinejoin="round">
            <path d="M 118 196 L 136 168 L 152 194 Z" />
            <path d="M 164 186 L 186 156 L 204 184 Z" />
            <path d="M 216 184 L 238 158 L 254 188 Z" />
            <path d="M 264 192 L 282 168 L 296 198 Z" />
          </g>
        </g>
      );
    }
    // Clean side-swept fringe (Kabir): smooth cap + asymmetric sweep.
    if (hairStyle === "side_swept") {
      return (
        <g>
          <path
            d="M 90 234 Q 94 124 214 114 Q 330 122 330 230 Q 288 170 212 174 Q 146 178 90 234 Z"
            fill={hairColor}
            stroke={INK}
            strokeWidth={10}
            strokeLinejoin="round"
          />
          {/* Side-swept fringe band across the forehead */}
          <path
            d="M 112 200 Q 150 138 258 132 Q 318 138 326 196 Q 290 152 214 158 Q 152 164 112 200 Z"
            fill={hairColor}
            stroke={INK}
            strokeWidth={7}
            strokeLinejoin="round"
          />
          <path d="M 168 146 Q 226 132 288 152" stroke={hexToRgba("#FFFFFF", 0.18)} strokeWidth={5} strokeLinecap="round" fill="none" />
        </g>
      );
    }
    // Silver-streaked combed hair (Client): neat executive sweep with crisp
    // salt-and-pepper strands and a clean side part.
    if (hairStyle === "combed_silver") {
      return (
        <g>
          <path
            d="M 88 234 Q 92 124 210 114 Q 328 124 332 234 Q 284 174 214 178 Q 146 182 88 234 Z"
            fill={hairColor}
            stroke={INK}
            strokeWidth={10}
            strokeLinejoin="round"
          />
          {/* Silver streaks combed back from the part */}
          <g stroke="#D5DAE2" strokeWidth={6} strokeLinecap="round" fill="none" opacity={0.88}>
            <path d="M 148 146 Q 206 128 268 150" />
            <path d="M 138 170 Q 204 148 278 172" />
            <path d="M 126 196 Q 190 170 286 196" />
            <path d="M 162 128 Q 214 116 260 132" />
          </g>
          <path d="M 156 128 Q 150 162 148 190" stroke={INK} strokeWidth={6} strokeLinecap="round" fill="none" />
        </g>
      );
    }
    return (
      <path
        d="M 88 230 Q 92 122 210 112 Q 328 122 332 230 Q 282 166 210 170 Q 138 166 88 230 Z"
        fill={hairColor}
        stroke={INK}
        strokeWidth={10}
        strokeLinejoin="round"
      />
    );
  };

  const renderOutfitDetails = () => {
    // Boss: structured executive suit blazer — crisp lapels, white dress
    // shirt, burgundy necktie, chest pocket square. No dots, no square pocket.
    if (outfitStyle === "suit") {
      return (
        <g>
          {/* White dress-shirt V under the blazer */}
          <path d="M 182 408 L 210 456 L 238 408 L 228 398 L 210 418 L 192 398 Z" fill="#F5F2EA" stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Burgundy necktie: knot + tapered blade */}
          <path d="M 202 446 L 218 446 L 214 464 L 206 464 Z" fill="#7A2E3A" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
          <path d="M 206 464 L 214 464 L 219 546 L 210 562 L 201 546 Z" fill="#7A2E3A" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
          {/* Crisp blazer lapels */}
          <path d="M 176 410 L 210 458 L 198 476 L 164 430 Z" fill={hexToRgba(INK, 0.30)} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          <path d="M 244 410 L 210 458 L 222 476 L 256 430 Z" fill={hexToRgba(INK, 0.30)} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Shoulder seam structure */}
          <line x1={150} y1={430} x2={172} y2={416} stroke={hexToRgba(INK, 0.4)} strokeWidth={5} strokeLinecap="round" />
          <line x1={270} y1={430} x2={248} y2={416} stroke={hexToRgba(INK, 0.4)} strokeWidth={5} strokeLinecap="round" />
          {/* Chest pocket square (his left / screen right) */}
          <rect x={242} y={488} width={30} height={20} rx={4} fill="#F5F2EA" stroke={INK} strokeWidth={5} />
          <path d="M 246 490 L 252 482 L 258 490 L 264 482 L 270 490" fill="none" stroke="#D9A86A" strokeWidth={4} strokeLinejoin="round" />
          {/* Double-breasted buttons */}
          {[540, 578].map((by, i) => (
            <circle key={i} cx={196} cy={by} r={5} fill="#D9A86A" stroke={INK} strokeWidth={3} />
          ))}
        </g>
      );
    }
    // Client: slate-grey tailored blazer, pale-blue shirt, teal tie, crisp
    // notched lapels + silver buttons (distinct senior-client silhouette).
    if (outfitStyle === "client_suit") {
      return (
        <g>
          {/* Pale-blue shirt V */}
          <path d="M 180 406 L 210 460 L 240 406 L 228 394 L 210 418 L 192 394 Z" fill="#DCE8F2" stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Teal necktie: knot + blade */}
          <path d="M 201 446 L 219 446 L 214 466 L 206 466 Z" fill="#1F7A7A" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
          <path d="M 206 466 L 214 466 L 220 552 L 210 570 L 200 552 Z" fill="#1F7A7A" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
          <line x1="207" y1="482" x2="214" y2="524" stroke="#7FD6D6" strokeWidth="4" strokeLinecap="round" opacity={0.8} />
          {/* Sharp notched lapels */}
          <path d="M 174 406 L 210 462 L 196 482 L 158 430 Z" fill={hexToRgba("#0F1620", 0.32)} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          <path d="M 246 406 L 210 462 L 224 482 L 262 430 Z" fill={hexToRgba("#0F1620", 0.32)} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Tailored shoulder seams */}
          <line x1={148} y1={432} x2={172} y2={416} stroke={hexToRgba(INK, 0.45)} strokeWidth={5} strokeLinecap="round" />
          <line x1={272} y1={432} x2={248} y2={416} stroke={hexToRgba(INK, 0.45)} strokeWidth={5} strokeLinecap="round" />
          {/* Pale pocket square */}
          <rect x={240} y={490} width={32} height={20} rx={4} fill="#DCE8F2" stroke={INK} strokeWidth={5} />
          <line x1="246" y1="492" x2="252" y2="484" stroke="#1F7A7A" strokeWidth="4" strokeLinecap="round" />
          <line x1="258" y1="492" x2="264" y2="484" stroke="#1F7A7A" strokeWidth="4" strokeLinecap="round" />
          {/* Silver buttons */}
          {[544, 584].map((by, i) => (
            <circle key={i} cx={196} cy={by} r={5} fill="#D5DAE2" stroke={INK} strokeWidth={3} />
          ))}
        </g>
      );
    }
    // Bunty: crisp smart-casual collared shirt with corporate ID lanyard.
    if (outfitStyle === "shirt_smart") {
      return (
        <g>
          {/* Clean collar V */}
          <path d="M 180 406 L 210 446 L 240 406 L 230 394 L 210 418 L 190 394 Z" fill="#F8F5EC" stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Placket + small buttons */}
          <line x1={210} y1={446} x2={210} y2={618} stroke={hexToRgba(INK, 0.55)} strokeWidth={5} />
          {[478, 516, 554, 592].map((by, i) => (
            <circle key={i} cx={210} cy={by} r={4.5} fill="#F8F5EC" stroke={INK} strokeWidth={3} />
          ))}
          {/* Corporate ID badge lanyard */}
          <path d="M 190 428 L 203 522" stroke={accent} strokeWidth={8} strokeLinecap="round" />
          <path d="M 230 428 L 217 522" stroke={accent} strokeWidth={8} strokeLinecap="round" />
          <rect x={188} y={522} width={44} height={56} rx={7} fill="#FFFDF7" stroke={INK} strokeWidth={6} />
          <rect x={196} y={532} width={18} height={22} rx={3} fill={hexToRgba(INK, 0.35)} />
          <line x1={220} y1={536} x2={226} y2={536} stroke={INK} strokeWidth={4} strokeLinecap="round" />
          <line x1={220} y1={546} x2={226} y2={546} stroke={INK} strokeWidth={4} strokeLinecap="round" />
          <line x1={196} y1={566} x2={224} y2={566} stroke={INK} strokeWidth={4} strokeLinecap="round" />
          {/* Tailored cuff hint at the waist line */}
          <line x1={152} y1={600} x2={268} y2={600} stroke={hexToRgba(INK, 0.25)} strokeWidth={5} />
        </g>
      );
    }
    // Kabir: sleek Mandarin-collar jacket over a black tee.
    if (outfitStyle === "mandarin") {
      const hem = 646;
      return (
        <g>
          {/* Black tee peeking at the neck */}
          <path d="M 190 408 L 210 440 L 230 408 Z" fill="#17131A" stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Mandarin collar band (no V, no skin) */}
          <path d="M 176 402 Q 210 388 244 402 L 244 426 Q 210 412 176 426 Z" fill={hexToRgba(INK, 0.45)} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
          {/* Centre placket + gold buttons */}
          <line x1={210} y1={428} x2={210} y2={hem - 14} stroke={hexToRgba(INK, 0.5)} strokeWidth={6} />
          {[472, 528, 584].map((by, i) => (
            <circle key={i} cx={210} cy={by} r={5} fill={accent} stroke={INK} strokeWidth={3} />
          ))}
          {/* Sharp jacket hem line */}
          <path d={`M 150 ${hem - 16} Q 210 ${hem - 4} 270 ${hem - 16}`} fill="none" stroke={hexToRgba(INK, 0.5)} strokeWidth={8} strokeLinecap="round" />
        </g>
      );
    }
    return (
      <g>
        <path d="M 176 410 L 210 444 L 244 410" fill={skin} stroke={INK} strokeWidth={8} />
        <line x1={210} y1={444} x2={210} y2={618} stroke={INK} strokeWidth={6} />
        {[500, 545, 590].map((by, i) => (
          <circle key={i} cx={210} cy={by} r={5.5} fill={accent} stroke={INK} strokeWidth={3} />
        ))}
      </g>
    );
  };

  const isLongOutfit = outfitStyle === "kurta";
  const torsoBottom = isLongOutfit ? 660 : 622;

  const renderExtras = () => (
    <g>
      {tokens.extras.includes("cheek_blush") && (
        <g fill="#E07A6B" opacity={0.55}>
          <ellipse cx={130} cy={300} rx={22} ry={12} />
          <ellipse cx={290} cy={300} rx={22} ry={12} />
        </g>
      )}
      {tokens.extras.includes("sweat_drop") && (
        <g transform={`translate(0 ${(Math.sin(t * 3.1) * 6).toFixed(2)})`}>
          <path d="M 318 172 Q 334 196 318 208 Q 302 196 318 172 Z" fill="#7CC6E8" stroke={INK} strokeWidth={5} />
        </g>
      )}
      {tokens.extras.includes("speed_lines") && (
        <g stroke="#FFD166" strokeWidth={8} strokeLinecap="round" opacity={0.85}>
          <line x1={52} y1={190} x2={78} y2={208} />
          <line x1={44} y1={240} x2={72} y2={246} />
          <line x1={368} y1={190} x2={342} y2={208} />
          <line x1={376} y1={240} x2={348} y2={246} />
        </g>
      )}
    </g>
  );

  /** Explicit pinned hand prop, gripped at the (pose-blended) right hand. */
  const renderHandProp = (): React.ReactNode => {
    if (!handProp) return null;
    const p: ChupHandProp = handProp;
    const tilt = (-8 + speechPulse * 2.5).toFixed(2);
    const hx = rightHand.x.toFixed(2);
    const hy = rightHand.y.toFixed(2);
    if (p === "white_envelope") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-55 -58)`}>
          <rect x={0} y={0} width={110} height={68} rx={8} fill="#F3E5C3" stroke={INK} strokeWidth={8} />
          <path d="M 4 6 L 55 42 L 106 6" fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" />
          <rect x={88} y={8} width={16} height={20} rx={3} fill="#2C7A7B" stroke={INK} strokeWidth={4} />
          <line x1={18} y1={52} x2={58} y2={52} stroke={INK} strokeWidth={5} strokeLinecap="round" opacity={0.7} />
          <line x1={18} y1={62} x2={46} y2={62} stroke={INK} strokeWidth={5} strokeLinecap="round" opacity={0.55} />
          <circle cx={55} cy={46} r={10} fill="#B9472F" stroke={INK} strokeWidth={4} />
          <circle cx={55} cy={46} r={4} fill="#F2B33D" stroke="none" />
        </g>
      );
    }
    if (p === "chai_cup") {
      const steam = (Math.sin(t * 3.4) * 3).toFixed(2);
      return (
        <g transform={`translate(${hx} ${hy}) rotate(-6) translate(-34 -92)`}>
          <path d="M 18 -18 q 6 -10 0 -20 M 38 -18 q 6 -10 0 -20" fill="none" stroke={accent} strokeWidth={5} strokeLinecap="round" transform={`translate(0 ${steam})`} />
          <path d="M 6 0 L 62 0 L 56 44 Q 34 54 12 44 Z" fill="#F08A3C" stroke={INK} strokeWidth={8} strokeLinejoin="round" />
          <path d="M 62 8 Q 80 14 68 30" fill="none" stroke={INK} strokeWidth={7} strokeLinecap="round" />
          <ellipse cx={34} cy={56} rx={38} ry={9} fill="#FFFDF7" stroke={INK} strokeWidth={6} />
        </g>
      );
    }
    if (p === "offer_letter") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-44 -104)`}>
          <rect x={0} y={0} width={88} height={108} rx={8} fill="#2B4C7E" stroke={INK} strokeWidth={8} />
          <rect x={7} y={7} width={74} height={94} rx={5} fill="none" stroke="#D9A86A" strokeWidth={4} />
          <rect x={14} y={13} width={60} height={13} rx={4} fill="#D9A86A" />
          {[38, 52, 66].map((ly, i) => (
            <line key={i} x1={15} y1={ly} x2={73 - i * 12} y2={ly} stroke="#F4E4C1" strokeWidth={5} strokeLinecap="round" opacity={0.85} />
          ))}
          <rect x={36} y={80} width={48} height={22} rx={11} fill="#D9A86A" stroke={INK} strokeWidth={4} />
          <text x={60} y={96} textAnchor="middle" fontSize={16} fontWeight={800} fill={INK} stroke="none">
            +40%
          </text>
          <circle cx={18} cy={90} r={8} fill="#D9A86A" stroke={INK} strokeWidth={4} />
        </g>
      );
    }
    if (p === "appraisal_paper") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-42 -104)`}>
          <rect x={0} y={0} width={84} height={108} rx={8} fill="#FFFDF7" stroke={INK} strokeWidth={8} />
          <rect x={12} y={12} width={60} height={14} rx={4} fill="#B9472F" />
          {[38, 54, 70].map((ly, i) => (
            <line key={i} x1={12} y1={ly} x2={72 - i * 10} y2={ly} stroke={INK} strokeWidth={5} strokeLinecap="round" opacity={0.75} />
          ))}
          <rect x={12} y={84} width={44} height={8} rx={4} fill="#E8D9C0" stroke={INK} strokeWidth={3} />
          <rect x={12} y={84} width={5} height={8} rx={2} fill="#B9472F" stroke="none" />
          <text x={72} y={94} textAnchor="end" fontSize={17} fontWeight={800} fill="#B9472F" stroke="none">
            5%
          </text>
        </g>
      );
    }
    if (p === "thick_file") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-84 -160)`}>
          {/* Back cover + paper block edge (reads thick, not a slip) */}
          <rect x="8" y="-14" width="160" height="204" rx="10" fill="#A9773F" stroke={INK} strokeWidth={8} />
          <rect x="18" y="-8" width="142" height="194" rx="4" fill="#FFFDF7" stroke={INK} strokeWidth={5} />
          {/* Kraft/manila front cover */}
          <rect x="0" y="0" width="168" height="198" rx="10" fill="#D8A45C" stroke={INK} strokeWidth={9} />
          {/* Folder tab */}
          <path d="M 2 14 L 52 14 L 66 32 L 2 32 Z" fill="#D8A45C" stroke={INK} strokeWidth={7} strokeLinejoin="round" />
          {/* Label plate */}
          <rect x="22" y="42" width="124" height="68" rx="7" fill="#FFFDF7" stroke={INK} strokeWidth={6} />
          <g transform={`translate(84 78) scale(${facingLeft ? -1 : 1} 1)`}>
            <text x="0" y="17" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="48" fill="#B9472F" letterSpacing="2">
              2 WKS
            </text>
          </g>
          <line x1="26" y1="132" x2="142" y2="132" stroke={INK} strokeWidth={6} strokeLinecap="round" opacity="0.65" />
          <line x1="26" y1="154" x2="118" y2="154" stroke={INK} strokeWidth={6} strokeLinecap="round" opacity="0.5" />
          <rect x="26" y="168" width="46" height="12" rx="6" fill="#B9472F" />
        </g>
      );
    }
    if (p === "single_page") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-36 -116)`}>
          <rect x="0" y="0" width="76" height="122" rx="6" fill="#FFFDF7" stroke={INK} strokeWidth={8} />
          {/* Folded corner */}
          <path d="M 52 0 L 76 24 L 52 24 Z" fill="#E8D9C0" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
          {/* Golden key-idea highlight */}
          <rect x="12" y="38" width="48" height="11" rx="5" fill="#FFD166" stroke={INK} strokeWidth={3} />
          {[60, 76, 92].map((ly, i) => (
            <line key={i} x1="12" y1={ly} x2={64 - i * 10} y2={ly} stroke={INK} strokeWidth={5} strokeLinecap="round" opacity="0.75" />
          ))}
          {/* Subtle golden highlight glints */}
          <path d="M 82 38 l 12 -6 M 84 54 l 12 2 M 82 74 l 9 -2" stroke="#FFD166" strokeWidth={5} strokeLinecap="round" />
        </g>
      );
    }
    if (p === "tablet_demo") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt + 4}) translate(-84 -124)`}>
          {/* Sleek dark tablet frame */}
          <rect x="0" y="0" width="168" height="122" rx="15" fill="#1B2430" stroke={INK} strokeWidth={9} />
          <rect x="12" y="12" width="144" height="98" rx="8" fill="#0C1B16" stroke="#2E7D4F" strokeWidth="5" />
          {/* Green live dot + mini chart */}
          <circle cx="30" cy="30" r="6" fill="#5CE09A" />
          <rect x="26" y="78" width="16" height="22" rx="2" fill="#2E7D4F" />
          <rect x="50" y="66" width="16" height="34" rx="2" fill="#3FA66A" />
          <rect x="74" y="52" width="16" height="48" rx="2" fill="#5CE09A" />
          <polyline points="30,66 58,54 86,38 132,26" fill="none" stroke="#5CE09A" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
          {/* Home button hint */}
          <circle cx="84" cy="116" r="3" fill="#8A95A3" />
        </g>
      );
    }
    if (p === "signed_contract") {
      return (
        <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-80 -136)`}>
          {/* Dark leather contract folder */}
          <rect x="0" y="0" width="160" height="132" rx="10" fill="#3B1E28" stroke={INK} strokeWidth={9} />
          <rect x="9" y="9" width="142" height="114" rx="6" fill="none" stroke="#D9A86A" strokeWidth="4" />
          {/* Gold seal (symmetric crest, flip-safe) */}
          <circle cx="80" cy="62" r="25" fill="#D9A86A" stroke={INK} strokeWidth={5} />
          <polygon points="80,45 87,60 103,62 88,68 80,84 72,68 57,62 73,60" fill="#FFF3C4" stroke={INK} strokeWidth="3" strokeLinejoin="round" />
          {/* Ribbon tails */}
          <path d="M 70 86 L 62 116 L 80 106 L 98 116 L 90 86" fill="#B9472F" stroke={INK} strokeWidth="4" strokeLinejoin="round" />
        </g>
      );
    }
    // Generic paper (resignation etc.): plain lines, NO percentage label.
    return (
      <g transform={`translate(${hx} ${hy}) rotate(${tilt}) translate(-42 -104)`}>
        <rect x={0} y={0} width={84} height={108} rx={8} fill="#FFFDF7" stroke={INK} strokeWidth={8} />
        <rect x={12} y={12} width={60} height={14} rx={4} fill="#8A7A5C" />
        {[38, 54, 70, 86].map((ly, i) => (
          <line key={i} x1={12} y1={ly} x2={72 - i * 8} y2={ly} stroke={INK} strokeWidth={5} strokeLinecap="round" opacity={0.75} />
        ))}
      </g>
    );
  };

  return (
    <div
      style={{
        position: "absolute",
        left: `${(anchorX * 100).toFixed(2)}%`,
        top: `${(anchorY * 100).toFixed(2)}%`,
        width: VIEW_W * actorScale,
        height: VIEW_H * actorScale,
        transform: "translate(-50%, -100%)",
        pointerEvents: "none",
      }}
    >
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        width={VIEW_W * actorScale}
        height={VIEW_H * actorScale}
        style={{ display: "block", overflow: "visible", transform: `scaleX(${flip})` }}
      >
        {/* Flat translucent contact shadow (no filters) */}
        <ellipse cx={210} cy={740} rx={152 - Math.abs(beatProgress - 0.5) * 8} ry={21} fill={hexToRgba(INK, 0.2)} />
        <ellipse cx={210} cy={738} rx={104} ry={15} fill={hexToRgba(INK, 0.22)} />

        <g transform={headGroupTransform}>{renderHairBack()}</g>

        {/* Legs + shoes */}
        <g>
          {[168, 252].map((lx, i) => (
            <g key={i}>
              <rect x={lx - 22} y={torsoBottom - 20} width={44} height={Math.max(40, 716 - (torsoBottom - 20))} rx={20} fill={trouserColor} stroke={INK} strokeWidth={9} />
              <ellipse cx={lx + (i === 0 ? -8 : 8)} cy={728} rx={36} ry={18} fill={INK} />
            </g>
          ))}
        </g>

        {/* Left arm */}
        <g>
          <path
            d={`M 140 456 Q ${leftElbow.x.toFixed(1)} ${leftElbow.y.toFixed(1)} ${leftHand.x.toFixed(1)} ${(leftHand.y - 8).toFixed(1)}`}
            fill="none"
            stroke={outfit}
            strokeWidth={30}
            strokeLinecap="round"
          />
          <circle cx={leftHand.x.toFixed(1)} cy={leftHand.y.toFixed(1)} r={19} fill={skin} stroke={INK} strokeWidth={8} />
        </g>

        {/* Torso */}
        <g>
          <rect
            x={135}
            y={408}
            width={150}
            height={Math.max(120, torsoBottom - 408)}
            rx={isLongOutfit ? 44 : 58}
            fill={outfit}
            stroke={INK}
            strokeWidth={10}
          />
          {renderOutfitDetails()}
        </g>

        {/* Right arm */}
        <g>
          <path
            d={`M 280 456 Q ${rightElbow.x.toFixed(1)} ${rightElbow.y.toFixed(1)} ${rightHand.x.toFixed(1)} ${(rightHand.y - 4).toFixed(1)}`}
            fill="none"
            stroke={outfit}
            strokeWidth={30}
            strokeLinecap="round"
          />
          <circle cx={rightHand.x.toFixed(1)} cy={rightHand.y.toFixed(1)} r={20} fill={skin} stroke={INK} strokeWidth={8} />
        </g>

        {/* Neck */}
        <rect x={190} y={366} width={40} height={56} rx={14} fill={skin} stroke={INK} strokeWidth={9} />

        {/* Head */}
        <g transform={headGroupTransform}>
          <circle cx={86} cy={262} r={23} fill={skin} stroke={INK} strokeWidth={9} />
          <circle cx={334} cy={262} r={23} fill={skin} stroke={INK} strokeWidth={9} />

          <circle cx={210} cy={255} r={126} fill={skin} stroke={INK} strokeWidth={11} />
          <ellipse cx={210} cy={344} rx={86} ry={26} fill={skinShadow} opacity={0.24} />

          {renderHairFront()}

          {/* Brows */}
          <g stroke={INK} strokeWidth={13} strokeLinecap="round">
            <line
              x1={138}
              y1={212 + tokens.browY + (tokens.extras.includes("raised_brow_left") ? -9 : 0)}
              x2={190}
              y2={212 + tokens.browY + (tokens.extras.includes("raised_brow_left") ? -2 : 0)}
              transform={`rotate(${(-tokens.browTiltDeg).toFixed(1)} 164 ${212 + tokens.browY})`}
            />
            <line
              x1={230}
              y1={212 + tokens.browY}
              x2={282}
              y2={212 + tokens.browY}
              transform={`rotate(${tokens.browTiltDeg.toFixed(1)} 256 ${212 + tokens.browY})`}
            />
          </g>

          {renderEye(166, "eye-left")}
          {renderEye(254, "eye-right")}

          <path d="M 200 286 Q 210 300 220 286" fill="none" stroke={INK} strokeWidth={7} strokeLinecap="round" />

          {/* Moustache (Boss) */}
          {hasAccessory(accessories, "moustache") && (
            <path
              d="M 162 306 Q 186 292 210 304 Q 234 292 258 306 Q 234 320 210 312 Q 186 320 162 306 Z"
              fill={hairColor}
              stroke={INK}
              strokeWidth={5}
              strokeLinejoin="round"
            />
          )}

          {/* Trimmed stubble (Kabir) */}
          {hasAccessory(accessories, "stubble") && (
            <path
              d="M 126 302 Q 142 360 210 366 Q 278 360 294 302 Q 260 342 210 344 Q 160 342 126 302 Z"
              fill={hairColor}
              opacity={0.3}
              stroke="none"
            />
          )}

          {/* Clean trimmed salt-and-pepper beard (Client) */}
          {hasAccessory(accessories, "beard") && (
            <g>
              <path
                d="M 124 294 Q 138 362 210 374 Q 282 362 296 294 Q 286 330 262 340 Q 244 348 210 348 Q 176 348 158 340 Q 134 330 124 294 Z"
                fill={hexToRgba(hairColor, 0.86)}
                stroke={INK}
                strokeWidth={5}
                strokeLinejoin="round"
              />
              <path
                d="M 170 306 Q 210 294 250 306 Q 232 316 210 311 Q 188 316 170 306 Z"
                fill={hexToRgba(hairColor, 0.82)}
                stroke={INK}
                strokeWidth={4}
                strokeLinejoin="round"
              />
              {/* Silver streaks in the beard */}
              <g stroke="#D5DAE2" strokeWidth={4} strokeLinecap="round" opacity={0.75} fill="none">
                <path d="M 154 334 Q 178 350 204 352" />
                <path d="M 216 352 Q 244 350 266 334" />
                <path d="M 140 314 Q 150 334 166 344" />
                <path d="M 280 314 Q 270 334 254 344" />
                <path d="M 190 306 Q 210 300 230 306" />
              </g>
            </g>
          )}

          {renderMouth()}

          {/* Sharp rectangular glasses (Kabir + Client) */}
          {hasAccessory(accessories, "glasses") && (
            <g fill={hexToRgba("#FFFFFF", 0.14)} stroke={INK} strokeWidth={8}>
              <rect x={130} y={224} width={72} height={52} rx={3} />
              <rect x={218} y={224} width={72} height={52} rx={3} />
              <line x1={202} y1={244} x2={218} y2={244} strokeWidth={7} />
              <line x1={130} y1={238} x2={112} y2={232} strokeWidth={6} strokeLinecap="round" />
              <line x1={290} y1={238} x2={308} y2={232} strokeWidth={6} strokeLinecap="round" />
            </g>
          )}

          {renderExtras()}
        </g>

        {renderHandProp()}
      </svg>
    </div>
  );
};
