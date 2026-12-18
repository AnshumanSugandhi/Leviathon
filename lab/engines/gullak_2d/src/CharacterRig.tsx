/**
 * Gullak 2D expressive character rig.
 *
 * One self-contained layered SVG cutout (round Gullak head, tiny body, thick
 * ink outline) that switches between 9 expressions:
 *   calm | smug | stern | composed | shocked | dread | angry | warm | whisper
 *
 * Expression acting lives in brows, eyelids, mouth, head tilt + extras
 * (sweat drop, blush, vein mark, whisper lines, finger-to-lips). Arms rest at
 * shoulder/chest/waist height and only pulse into small speaking gestures
 * while `isSpeaking`; held props are explicit per actor (`actor.prop`).
 * All motion is deterministic from frame number — no random calls.
 */
import React from "react";
import { getExpressionTokens, getPalette, hexToRgba } from "./spec";
import type { GullakActor, GullakCastMember, GullakVariant, WordTiming } from "./types";

export interface CharacterRigProps {
  actor: GullakActor;
  cast?: GullakCastMember;
  variant: GullakVariant;
  frame: number;
  fps: number;
  shotProgress: number;
  width: number;
  height: number;
  /** Word-level timestamps from Whisper alignment; drives speech-synced lip flap. */
  words?: WordTiming[];
  /** Current playback time in seconds (defaults to frame / fps). */
  time?: number;
  /** Number of actors in the shot (drives presence scale: solo > duo). */
  totalActors?: number;
}

export type ResolvedHandProp =
  | "appraisal_paper"
  | "white_envelope"
  | "offer_letter"
  | "paper"
  | "chai_cup";

/**
 * Normalise any raw per-actor prop name to a distinct pinned hand prop.
 * Most-specific kinds win first so an offer letter never renders as an
 * appraisal sheet (and generic paper carries no hardcoded percentage).
 */
export function resolveHandProp(raw: string | undefined | null): ResolvedHandProp | undefined {
  const p = String(raw || "").toLowerCase();
  if (!p) return undefined;
  if (p.includes("offer")) return "offer_letter";
  if (p.includes("appraisal")) return "appraisal_paper";
  if (p.includes("envelope") || p.includes("lifafa")) return "white_envelope";
  if (p.includes("chai") || p.includes("cup") || p.includes("tea")) return "chai_cup";
  if (p.includes("paper") || p.includes("letter") || p.includes("resignation")) return "paper";
  return undefined;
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

function actionMatches(action: string, keys: string[]): boolean {
  const lower = String(action || "").toLowerCase();
  return keys.some((k) => lower.includes(k));
}

/** Map global time to a deterministic 0..1 mouth-open envelope inside active word windows. */
export function evaluateSpeechEnvelope(
  words: WordTiming[] | undefined,
  timeSec: number,
  seedPhase: number
): { active: boolean; level: number; word: string; local: number } {
  if (!words || words.length === 0) return { active: false, level: 0, word: "", local: 0 };
  const active = words.find((w) => timeSec >= w.s && timeSec <= w.e);
  if (!active) return { active: false, level: 0, word: "", local: 0 };
  const dur = Math.max(0.08, active.e - active.s);
  const local = Math.max(0, Math.min(1, (timeSec - active.s) / dur));
  const letters = String(active.w || "").replace(/[^A-Za-z0-9]/g, "").length;
  const syllables = Math.max(1, Math.min(4, Math.round(letters / 3) || 1));
  const wave = Math.abs(Math.sin(Math.PI * syllables * local + seedPhase * Math.PI));
  const attack = Math.min(1, local / 0.14);
  const release = Math.min(1, (1 - local) / 0.16);
  const edge = Math.max(0, Math.min(1, Math.min(attack, release)));
  const level = Math.max(0.18, Math.min(1, 0.22 + wave * 0.78)) * edge;
  return { active: true, level, word: String(active.w || ""), local };
}

/**
 * Word-synced mouth shape from the active spoken word (deterministic):
 * open vowels = tall oval, e/i = wide flat, m/b/p onset = briefly closed.
 */
export function mouthShapeForWord(word: string, local: number): "tall" | "wide" | "closed" | "oval" {
  const w = String(word || "").toLowerCase().replace(/[^a-z]/g, "");
  if (!w) return "oval";
  if (local < 0.18 && /^[mbp]/.test(w)) return "closed";
  if (/[aeiou]/.test(w[0]) && /[ao]/.test(w)) return "tall";
  if (/^[ei]/.test(w) || w.includes("ee") || w.includes("percent") || w.includes("hike")) return "wide";
  if (/[ao]/.test(w)) return "tall";
  return "oval";
}

export const CharacterRig: React.FC<CharacterRigProps> = ({
  actor,
  cast,
  variant,
  frame,
  fps,
  shotProgress,
  width,
  height,
  words,
  time,
  totalActors,
}) => {
  const palette = getPalette(variant);
  const tokens = getExpressionTokens(actor.expression);
  const safeFps = Math.max(1, fps || 30);
  const t = frame / safeFps;
  const seed = hashSeed(actor.cast_id || "actor");
  const seedPhase = (seed % 100) / 100;

  // Softer dark-espresso ink (never pure #000) so painted plates stay warm.
  const ink = "#231B22";
  const skin = cast?.skin_color || (variant === "deadlock_gullak_horror" ? palette.skin_ochre : palette.skin_warm) || "#D9954A";
  const skinShadow = variant === "deadlock_gullak_horror" ? palette.skin_deep || "#B8753A" : "#C8894B";
  const outfit = cast?.outfit_color || palette.accent || "#E4572E";
  const accent = cast?.accent_color || palette.highlight || "#FFC857";
  const hairColor = cast?.hair_color || ink;
  const trouserColor = variant === "deadlock_gullak_horror" ? "#1D2748" : "#26305C";

  const accessories = cast?.accessories || [];
  const outfitStyle = String(cast?.outfit_style || "kurta").toLowerCase();
  const hairStyle = String(cast?.hair_style || "short").toLowerCase();

  const isWhisper = actor.expression === "whisper" || hasAccessory(accessories, "whisper");
  const canTalk =
    Boolean(actor.talk) ||
    actionMatches(actor.action, ["talk", "speak", "say", "explain", "warn", "shout"]);
  // Explicit per-actor prop only (`prop` preferred, `hand_prop` legacy alias).
  const handProp = resolveHandProp(actor.prop ?? actor.hand_prop);
  const hasWordSync = Array.isArray(words) && words.length > 0;
  const nowSec = typeof time === "number" ? time : frame / safeFps;
  const speech = hasWordSync
    ? evaluateSpeechEnvelope(words, nowSec, seedPhase)
    : { active: false, level: 0, word: "", local: 0 };
  const isSpeaking = canTalk && (hasWordSync ? speech.active : true);
  const speakingNow = isSpeaking;
  // Look ±0.3s around now so gesture pulses bridge tiny inter-word gaps
  // instead of snapping down between every word; real pauses still rest.
  const speechNearLevel = hasWordSync
    ? Math.max(
        speech.level,
        evaluateSpeechEnvelope(words, Math.max(0, nowSec - 0.3), seedPhase).level,
        evaluateSpeechEnvelope(words, nowSec + 0.3, seedPhase).level
      )
    : speech.level;
  const speechNearActive = speechNearLevel > 0.02;
  const mouthShape = mouthShapeForWord(speech.word, speech.local);

  // --- Relaxed arms: no frozen ear-level wave, ever -------------------------
  // Hands rest at waist/side height and only lift into small chest/shoulder
  // gesture pulses while the actor is actually speaking (`isSpeaking`), then
  // settle smoothly back to rest during pauses / non-speaking beats. Hands
  // never rise above shoulder height (y >= 458 in rig space; shoulder = 456).
  const speechPulse =
    Math.sin(t * 3.4 + seedPhase * 6.28) * 0.6 + Math.sin(t * 5.3 + seedPhase * 3.1) * 0.4; // -1..1
  const wantsGesture = actionMatches(actor.action, [
    "point",
    "raise",
    "wave",
    "stop",
    "warn",
    "talk",
    "explain",
    "speak",
    "say",
  ]);
  let gestureTarget = 0;
  if (handProp) gestureTarget = Math.max(gestureTarget, 0.6); // hold prop low at chest/waist
  if (canTalk && wantsGesture) {
    gestureTarget = hasWordSync
      ? Math.max(gestureTarget, speechNearActive ? 0.45 + 0.5 * speechNearLevel : 0)
      : Math.max(gestureTarget, 0.6 + 0.25 * Math.sin(t * 1.8 + seedPhase * 6.28));
  }
  if (!canTalk && !handProp) gestureTarget = 0;
  const gestureAmount = clamp01Num(gestureTarget);
  const isPointAction = actionMatches(actor.action, ["point"]);

  // Right-hand targets: rest (waist/side) -> gesture (chest, or a shoulder-
  // height outward point) -> prop-hold (low chest, hand under the prop).
  const restRightHand = { x: 318, y: 578 };
  const gestureRightHand = isPointAction
    ? { x: 368, y: 460 + speechPulse * 3 }
    : { x: 328 + speechPulse * 4, y: 484 + speechPulse * 6 };
  const propLift = handProp ? Math.max(0.6, gestureAmount) : 0;
  const propHand = {
    x: lerpNum(304, 318 + speechPulse * 3, propLift),
    y: lerpNum(536, 510 + speechPulse * 4, propLift),
  };
  const rightHandX = handProp
    ? propHand.x
    : lerpNum(restRightHand.x, gestureRightHand.x, gestureAmount);
  const rightHandY = handProp
    ? propHand.y
    : lerpNum(restRightHand.y, gestureRightHand.y, gestureAmount);
  const rightElbowX = handProp
    ? lerpNum(314, 336, propLift)
    : lerpNum(314, isPointAction ? 332 : 340, gestureAmount);
  const rightElbowY = handProp
    ? lerpNum(512, 516, propLift)
    : lerpNum(512, isPointAction ? 472 : 504, gestureAmount);
  // Left arm stays relaxed at the waist with only a whisper of speaking sway.
  const idleSway = Math.sin(t * 1.35 + seedPhase * 4.2) * 1.2;
  const leftHandX = 104 + idleSway - gestureAmount * 5;
  const leftHandY = 582 - gestureAmount * 10 + speechPulse * 2 * gestureAmount;

  // Presence scale relative to a 1080x1920 canvas: solo actors read larger
  // (Ellery closeup energy), duos stay a touch smaller so both heads clear.
  const aspectScale = Math.max(0.55, height / 1920);
  const actorCount = Math.max(1, totalActors ?? 1);
  const presenceScale = actorCount >= 2 ? 1.14 : 1.34;
  const actorScale = (actor.scale ?? cast?.scale ?? 1) * aspectScale * presenceScale;
  const anchorX = Math.max(0.05, Math.min(0.95, actor.anchor?.x ?? 0.5));
  const anchorY = Math.max(0.15, Math.min(0.99, actor.anchor?.y ?? 0.9));
  const facingLeft = actor.facing === "left";
  const flip = facingLeft ? -1 : 1;

  // Directional gaze from look_at: "left"/"right" are screen directions,
  // a cast_id falls back to the side opposite the anchor centre, anything
  // else (camera/audience/undefined) looks straight out.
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
  // Whole-SVG scaleX(flip) mirrors pupils, so compensate in SVG space.
  const gazeX = gazeScreenX * flip;
  const gazeY = gazeScreenY;

  // Deterministic idle motion.
  const bob = Math.sin(t * 2.1 + seedPhase * 6.28) * 4;
  const sway = Math.sin(t * 1.35 + seedPhase * 4.2) * 1.2;
  const headTilt = tokens.headTiltDeg + Math.sin(t * 1.25 + seedPhase * 5.1) * 1.6 + gazeScreenX * 2.2;
  const lean = tokens.leanPx + Math.sin(t * 1.7 + seedPhase * 3.3) * 2 + sway + gazeScreenX * 3;

  // Blink cycle ≈ 3.6s at 30fps (108 frames), 4 frames closed.
  const blinkPhase = (frame + (seed % 61)) % 108;
  const blinking = blinkPhase < 4 && tokens.eyeShape !== "arc_smile";

  // Lip flap: synced to real word windows when `words` are supplied; deterministic
  // preview flap only when no word timings exist.
  const flap = hasWordSync
    ? speakingNow
      ? speech.level
      : 0
    : canTalk
    ? 0.5 + 0.5 * Math.sin(t * 16.5 + seedPhase * 9.1)
    : 0;
  const isTalking = hasWordSync ? speakingNow : canTalk;
  const mouthOpening = Math.max(0, Math.min(1.2, tokens.mouthOpen + flap * 0.55));

  // Ellery × Gullak: oversized expressive head (scale about head centre,
  // applied inside the tilt/bob transform so features stay aligned).
  const headGroupTransform = `translate(${lean.toFixed(2)} ${bob.toFixed(2)}) rotate(${headTilt.toFixed(2)} 210 255) translate(210 255) scale(1.16) translate(-210 -255)`;

  // Eye rendering helper.
  const renderEye = (cx: number, key: string) => {
    const cy = 252;
    const open = tokens.eyeOpen;
    if (blinking) {
      return (
        <path
          key={key}
          d={`M ${cx - 21} ${cy} Q ${cx} ${cy + 9} ${cx + 21} ${cy}`}
          fill="none"
          stroke={ink}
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
          stroke={ink}
          strokeWidth={11}
          strokeLinecap="round"
        />
      );
    }
    if (tokens.eyeShape === "wide") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy} rx={30} ry={Math.max(8, 34 * open)} fill="#FFFDF7" stroke={ink} strokeWidth={7} />
          <circle cx={cx + 2 + gazeX * 8} cy={cy + 1 + gazeY * 5} r={9} fill={ink} />
          <circle cx={cx - 2 + gazeX * 8} cy={cy - 4 + gazeY * 5} r={3.2} fill="#FFFFFF" />
        </g>
      );
    }
    if (tokens.eyeShape === "half_lid") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy + 3} rx={25} ry={Math.max(7, 23 * open)} fill="#FFFDF7" stroke={ink} strokeWidth={7} />
          <circle cx={cx + 3 + gazeX * 8} cy={cy + 3 + gazeY * 5} r={9} fill={ink} />
          <circle cx={cx + 1 + gazeX * 8} cy={cy - 1 + gazeY * 5} r={2.8} fill="#FFFFFF" />
          <rect x={cx - 29} y={cy - 26} width={58} height={19} rx={7} fill={skin} stroke={ink} strokeWidth={6} />
        </g>
      );
    }
    if (tokens.eyeShape === "narrow") {
      return (
        <g key={key}>
          <ellipse cx={cx} cy={cy + 2} rx={25} ry={Math.max(6, 15 * open)} fill="#FFFDF7" stroke={ink} strokeWidth={7} />
          <circle cx={cx + 2 + gazeX * 8} cy={cy + 2 + gazeY * 5} r={7} fill={ink} />
          <line x1={cx - 27} y1={cy - 5} x2={cx + 27} y2={cy - 2} stroke={ink} strokeWidth={8} strokeLinecap="round" />
        </g>
      );
    }
    // "dot" default
    return (
      <g key={key}>
        <ellipse cx={cx} cy={cy} rx={24} ry={Math.max(8, 27 * open)} fill="#FFFDF7" stroke={ink} strokeWidth={7} />
        <circle cx={cx + 2 + gazeX * 8} cy={cy + 1 + gazeY * 5} r={10} fill={ink} />
        <circle cx={cx - 3 + gazeX * 8} cy={cy - 5 + gazeY * 5} r={3.6} fill="#FFFFFF" />
      </g>
    );
  };

  // Mouth rendering.
  const renderMouth = () => {
    const my = 324;
    if (isTalking && flap > 0.18 && tokens.mouth !== "o_gasp" && tokens.mouth !== "open_smile") {
      // Word-synced shape: closed (m/b/p onset) / wide (e/i) / tall (a/o) / oval.
      if (mouthShape === "closed") {
        return <line x1={190} y1={my + 2} x2={230} y2={my + 2} stroke={ink} strokeWidth={10} strokeLinecap="round" />;
      }
      const ry = mouthShape === "wide" ? 5 + 6 * flap : mouthShape === "tall" ? 7 + 15 * flap : 6 + 11 * flap;
      const rx = mouthShape === "wide" ? 24 + 6 * flap : mouthShape === "tall" ? 13 + 3 * flap : 15 + 3 * flap;
      return (
        <g>
          <ellipse cx={210} cy={my + 2} rx={rx} ry={ry} fill="#3A1620" stroke={ink} strokeWidth={8} />
          <path d={`M ${210 - rx * 0.72} ${my - ry * 0.55} Q 210 ${my - ry * 0.2} ${210 + rx * 0.72} ${my - ry * 0.55}`} stroke="#F4E4C1" strokeWidth={4} fill="none" />
        </g>
      );
    }
    switch (tokens.mouth) {
      case "tight_smirk":
        // Subtle closed smirk (stern/composed): calm, knowing, no teeth/flap.
        return (
          <g>
            <path d={`M 186 ${my + 4} Q 212 ${my + 15} 240 ${my - 5}`} fill="none" stroke={ink} strokeWidth={9} strokeLinecap="round" />
            <path d={`M 238 ${my - 6} Q 244 ${my - 2} 243 ${my + 3}`} fill="none" stroke={ink} strokeWidth={6} strokeLinecap="round" />
          </g>
        );
      case "crooked_smirk":
        return (
          <g>
            <path d={`M 180 ${my + 2} Q 212 ${my + 16} 246 ${my - 8}`} fill="none" stroke={ink} strokeWidth={10} strokeLinecap="round" />
            <path d={`M 244 ${my - 9} Q 252 ${my - 4} 250 ${my + 3}`} fill="none" stroke={ink} strokeWidth={7} strokeLinecap="round" />
          </g>
        );
      case "o_gasp":
        return (
          <ellipse cx={210} cy={my + 2} rx={13 + mouthOpening * 4} ry={9 + mouthOpening * 13} fill="#3A1620" stroke={ink} strokeWidth={8} />
        );
      case "flat_tight":
        return <line x1={188} y1={my + 2} x2={232} y2={my + 2} stroke={ink} strokeWidth={11} strokeLinecap="round" />;
      case "snarl":
        return (
          <g>
            <path d={`M 178 ${my - 8} Q 210 ${my + 4} 242 ${my - 8} L 236 ${my + 14} Q 210 ${my + 24} 184 ${my + 14} Z`} fill="#F4E4C1" stroke={ink} strokeWidth={9} strokeLinejoin="round" />
            <line x1={196} y1={my + 2} x2={196} y2={my + 16} stroke={ink} strokeWidth={4} />
            <line x1={210} y1={my + 4} x2={210} y2={my + 19} stroke={ink} strokeWidth={4} />
            <line x1={224} y1={my + 2} x2={224} y2={my + 16} stroke={ink} strokeWidth={4} />
          </g>
        );
      case "open_smile":
        return (
          <g>
            <path d={`M 176 ${my - 12} Q 210 ${my - 4} 244 ${my - 12} Q 238 ${my + 22} 210 ${my + 25} Q 182 ${my + 22} 176 ${my - 12} Z`} fill="#4A1F2B" stroke={ink} strokeWidth={9} strokeLinejoin="round" />
            <path d={`M 184 ${my - 8} Q 210 ${my - 1} 236 ${my - 8}`} stroke="#FFFDF7" strokeWidth={7} fill="none" strokeLinecap="round" />
          </g>
        );
      case "small_o":
        return (
          <ellipse cx={210} cy={my + 1} rx={8 + mouthOpening * 3} ry={7 + mouthOpening * 9} fill="#3A1620" stroke={ink} strokeWidth={7} />
        );
      case "soft_smile":
      default:
        if (mouthOpening > 0.28) {
          return (
            <g>
              <path d={`M 184 ${my - 6} Q 210 ${my + 2} 236 ${my - 6} Q 230 ${my + 14 + mouthOpening * 10} 210 ${my + 16 + mouthOpening * 10} Q 190 ${my + 14 + mouthOpening * 10} 184 ${my - 6} Z`} fill="#4A1F2B" stroke={ink} strokeWidth={9} />
            </g>
          );
        }
        return <path d={`M 184 ${my} Q 210 ${my + 18} 236 ${my}`} fill="none" stroke={ink} strokeWidth={10} strokeLinecap="round" />;
    }
  };

  const renderHairBack = () => {
    if (hairStyle === "bun") {
      return <circle cx={210} cy={112} r={46} fill={hairColor} stroke={ink} strokeWidth={10} />;
    }
    if (hairStyle === "long") {
      return (
        <g fill={hairColor} stroke={ink} strokeWidth={10}>
          <rect x={72} y={220} width={46} height={175} rx={22} />
          <rect x={302} y={220} width={46} height={175} rx={22} />
        </g>
      );
    }
    return null;
  };

  const renderHairFront = () => {
    if (hairStyle === "bald") {
      return (
        <g fill={hairColor}>
          <ellipse cx={95} cy={270} rx={16} ry={26} />
          <ellipse cx={325} cy={270} rx={16} ry={26} />
        </g>
      );
    }
    if (hairStyle === "curly") {
      return (
        <g fill={hairColor} stroke={ink} strokeWidth={9}>
          {[110, 150, 210, 270, 310].map((cx, i) => (
            <circle key={i} cx={cx} cy={i === 2 ? 128 : 152} r={38} />
          ))}
        </g>
      );
    }
    if (hairStyle === "messy") {
      return (
        <path
          d="M 86 230 Q 82 138 140 108 L 158 132 L 186 94 L 214 126 L 248 96 L 272 132 L 304 112 Q 338 150 334 230 Q 284 172 210 176 Q 136 172 86 230 Z"
          fill={hairColor}
          stroke={ink}
          strokeWidth={10}
          strokeLinejoin="round"
        />
      );
    }
    return (
      <path
        d="M 88 230 Q 92 122 210 112 Q 328 122 332 230 Q 282 166 210 170 Q 138 166 88 230 Z"
        fill={hairColor}
        stroke={ink}
        strokeWidth={10}
        strokeLinejoin="round"
      />
    );
  };

  const renderOutfitDetails = () => {
    if (outfitStyle === "shirt" || outfitStyle === "uniform" || outfitStyle === "security") {
      return (
        <g>
          <path d="M 176 410 L 210 452 L 244 410" fill={skin} stroke={ink} strokeWidth={8} strokeLinejoin="round" />
          <line x1={210} y1={452} x2={210} y2={618} stroke={ink} strokeWidth={7} />
          {[488, 524, 560, 596].map((by, i) => (
            <circle key={i} cx={210} cy={by} r={6} fill={accent} stroke={ink} strokeWidth={3} />
          ))}
          <rect x={242} y={486} width={30} height={36} rx={5} fill={hexToRgba(accent, 0.85)} stroke={ink} strokeWidth={5} />
          {outfitStyle !== "shirt" && (
            <>
              <rect x={135} y={592} width={150} height={24} fill={ink} />
              <rect x={210} y={592} width={28} height={24} fill={accent} />
            </>
          )}
        </g>
      );
    }
    if (outfitStyle === "hoodie") {
      return (
        <g>
          <path d="M 150 424 Q 210 380 270 424 Q 242 456 210 456 Q 178 456 150 424 Z" fill={outfit} stroke={ink} strokeWidth={9} />
          <line x1={190} y1={438} x2={188} y2={498} stroke={accent} strokeWidth={7} strokeLinecap="round" />
          <line x1={230} y1={438} x2={232} y2={498} stroke={accent} strokeWidth={7} strokeLinecap="round" />
          <path d="M 172 548 Q 210 532 248 548 L 252 596 Q 210 610 168 596 Z" fill={hexToRgba(ink, 0.18)} stroke={ink} strokeWidth={7} />
        </g>
      );
    }
    if (outfitStyle === "kurta" || outfitStyle === "nightgown") {
      const hem = outfitStyle === "kurta" ? 646 : 668;
      return (
        <g>
          <path d={`M 180 410 L 210 444 L 240 410`} fill={skin} stroke={ink} strokeWidth={8} strokeLinejoin="round" />
          {/* Crisp collar band (e.g. Kabir's charcoal kurta) over the V neck */}
          <path d="M 172 404 L 210 448 L 248 404 L 238 390 L 210 422 L 182 390 Z" fill={hexToRgba(ink, 0.22)} stroke={ink} strokeWidth={6} strokeLinejoin="round" />
          <line x1={210} y1={444} x2={210} y2={hem - 12} stroke={ink} strokeWidth={6} />
          {[486, 532, 578, 620].map((by, i) =>
            by < hem - 6 ? <circle key={i} cx={210} cy={by} r={5.5} fill={accent} stroke={ink} strokeWidth={3} /> : null
          )}
          <path d={`M 150 ${hem - 16} Q 210 ${hem} 270 ${hem - 16}`} fill="none" stroke={accent} strokeWidth={10} strokeLinecap="round" />
        </g>
      );
    }
    if (outfitStyle === "tshirt") {
      return (
        <g>
          <path d="M 178 412 Q 210 442 242 412" fill={skin} stroke={ink} strokeWidth={8} />
          <rect x={140} y={556} width={140} height={18} rx={6} fill={accent} opacity={0.9} />
        </g>
      );
    }
    if (outfitStyle === "apron") {
      return (
        <g>
          <line x1={166} y1={430} x2={178} y2={500} stroke={accent} strokeWidth={14} strokeLinecap="round" />
          <line x1={254} y1={430} x2={242} y2={500} stroke={accent} strokeWidth={14} strokeLinecap="round" />
          <rect x={166} y={492} width={88} height={124} rx={12} fill={accent} stroke={ink} strokeWidth={7} />
          <rect x={188} y={540} width={44} height={38} rx={6} fill={hexToRgba(ink, 0.25)} stroke={ink} strokeWidth={5} />
        </g>
      );
    }
    if (outfitStyle === "saree") {
      return (
        <g>
          <path d="M 152 418 Q 210 444 268 418 L 280 458 Q 210 482 140 458 Z" fill={accent} stroke={ink} strokeWidth={8} strokeLinejoin="round" />
          <path d="M 290 470 Q 306 560 322 696 L 284 700 Q 268 590 258 480 Z" fill={accent} stroke={ink} strokeWidth={8} />
          <line x1={152} y1={560} x2={276} y2={548} stroke={hexToRgba(ink, 0.35)} strokeWidth={6} />
        </g>
      );
    }
    return (
      <g>
        <path d="M 176 410 L 210 444 L 244 410" fill={skin} stroke={ink} strokeWidth={8} />
        <line x1={210} y1={444} x2={210} y2={618} stroke={ink} strokeWidth={6} />
        {[500, 545, 590].map((by, i) => (
          <circle key={i} cx={210} cy={by} r={5.5} fill={accent} stroke={ink} strokeWidth={3} />
        ))}
      </g>
    );
  };

  const isLongOutfit = outfitStyle === "kurta" || outfitStyle === "nightgown";
  const isSkirtOutfit = outfitStyle === "saree";
  const torsoBottom = isLongOutfit ? 660 : isSkirtOutfit ? 470 : 622;

  const renderExtras = () => (
    <g>
      {tokens.extras.includes("under_eye_shadow") && (
        <g fill={hexToRgba(ink, 0.34)}>
          <ellipse cx={166} cy={286} rx={24} ry={9} />
          <ellipse cx={254} cy={286} rx={24} ry={9} />
        </g>
      )}
      {tokens.extras.includes("cheek_blush") && (
        <g fill="#E07A6B" opacity={0.55}>
          <ellipse cx={130} cy={300} rx={22} ry={12} />
          <ellipse cx={290} cy={300} rx={22} ry={12} />
        </g>
      )}
      {tokens.extras.includes("sweat_drop") && (
        <g transform={`translate(0 ${(Math.sin(t * 3.1) * 6).toFixed(2)})`}>
          <path d="M 318 172 Q 334 196 318 208 Q 302 196 318 172 Z" fill="#7CC6E8" stroke={ink} strokeWidth={5} />
        </g>
      )}
      {tokens.extras.includes("speed_lines") && (
        <g stroke={palette.highlight || "#FFC857"} strokeWidth={8} strokeLinecap="round" opacity={0.85}>
          <line x1={52} y1={190} x2={78} y2={208} />
          <line x1={44} y1={240} x2={72} y2={246} />
          <line x1={368} y1={190} x2={342} y2={208} />
          <line x1={376} y1={240} x2={348} y2={246} />
        </g>
      )}
      {tokens.extras.includes("vein_mark") && (
        <g stroke={palette.accent || "#E4572E"} strokeWidth={8} strokeLinecap="round">
          <line x1={292} y1={140} x2={318} y2={166} />
          <line x1={318} y1={140} x2={292} y2={166} />
          <line x1={305} y1={132} x2={305} y2={174} />
        </g>
      )}
      {tokens.extras.includes("whisper_lines") && (
        <g stroke={accent} strokeWidth={5} strokeLinecap="round" fill="none" opacity={0.9}>
          <path d="M 258 312 Q 268 320 258 328" />
          <path d="M 272 304 Q 286 320 272 336" />
          <path d="M 286 298 Q 304 320 286 342" />
        </g>
      )}
      {tokens.extras.includes("finger_to_lips") && (
        <g>
          <rect x={222} y={322} width={72} height={24} rx={12} fill={skin} stroke={ink} strokeWidth={7} transform="rotate(-24 222 334)" />
        </g>
      )}
    </g>
  );

  // Distinct pinned hand prop, gripped at the low chest/waist hand
  // (propHand), drawn last so it stays on top of the hand. Each kind has its
  // own graphic — the percentage label lives ONLY on the appraisal sheet.
  const renderHandProp = () => {
    if (!handProp) return null;
    const steam = (Math.sin(t * 3.4) * 3).toFixed(2);
    const tilt = (-8 + speechPulse * 2.5).toFixed(2);
    if (handProp === "white_envelope") {
      // Sealed cream envelope: flap, wax seal, stamp corner, address lines.
      return (
        <g transform={`translate(${propHand.x.toFixed(2)} ${propHand.y.toFixed(2)}) rotate(${tilt}) translate(-55 -58)`}>
          <rect x={0} y={0} width={110} height={68} rx={8} fill="#F3E5C3" stroke={ink} strokeWidth={8} />
          <path d="M 4 6 L 55 42 L 106 6" fill="none" stroke={ink} strokeWidth={6} strokeLinecap="round" />
          <rect x={88} y={8} width={16} height={20} rx={3} fill="#2C7A7B" stroke={ink} strokeWidth={4} />
          <line x1={18} y1={52} x2={58} y2={52} stroke={ink} strokeWidth={5} strokeLinecap="round" opacity={0.7} />
          <line x1={18} y1={62} x2={46} y2={62} stroke={ink} strokeWidth={5} strokeLinecap="round" opacity={0.55} />
          <circle cx={55} cy={46} r={10} fill="#B9472F" stroke={ink} strokeWidth={4} />
          <circle cx={55} cy={46} r={4} fill="#F2B33D" stroke="none" />
        </g>
      );
    }
    if (handProp === "chai_cup") {
      return (
        <g transform={`translate(${propHand.x.toFixed(2)} ${propHand.y.toFixed(2)}) rotate(-6) translate(-34 -92)`}>
          <path d={`M 18 -18 q 6 -10 0 -20 M 38 -18 q 6 -10 0 -20`} fill="none" stroke={accent} strokeWidth={5} strokeLinecap="round" transform={`translate(0 ${steam})`} />
          <path d="M 6 0 L 62 0 L 56 44 Q 34 54 12 44 Z" fill="#F08A3C" stroke={ink} strokeWidth={8} strokeLinejoin="round" />
          <path d="M 62 8 Q 80 14 68 30" fill="none" stroke={ink} strokeWidth={7} strokeLinecap="round" />
          <ellipse cx={34} cy={56} rx={38} ry={9} fill="#FFFDF7" stroke={ink} strokeWidth={6} />
        </g>
      );
    }
    if (handProp === "offer_letter") {
      // Official blue/gold sealed sheet with its own percentage badge.
      return (
        <g transform={`translate(${propHand.x.toFixed(2)} ${propHand.y.toFixed(2)}) rotate(${tilt}) translate(-44 -104)`}>
          <rect x={0} y={0} width={88} height={108} rx={8} fill="#2B4C7E" stroke={ink} strokeWidth={8} />
          <rect x={7} y={7} width={74} height={94} rx={5} fill="none" stroke="#D9A86A" strokeWidth={4} />
          <rect x={14} y={13} width={60} height={13} rx={4} fill="#D9A86A" />
          {[38, 52, 66].map((ly, i) => (
            <line key={i} x1={15} y1={ly} x2={73 - i * 12} y2={ly} stroke="#F4E4C1" strokeWidth={5} strokeLinecap="round" opacity={0.85} />
          ))}
          <rect x={36} y={80} width={48} height={22} rx={11} fill="#D9A86A" stroke={ink} strokeWidth={4} />
          <text x={60} y={96} textAnchor="middle" fontSize={16} fontWeight={800} fill="#231B22" stroke="none">
            +40%
          </text>
          <circle cx={18} cy={90} r={8} fill="#D9A86A" stroke={ink} strokeWidth={4} />
        </g>
      );
    }
    if (handProp === "appraisal_paper") {
      // White appraisal sheet: header bar, lines, tiny bar + label.
      return (
        <g transform={`translate(${propHand.x.toFixed(2)} ${propHand.y.toFixed(2)}) rotate(${tilt}) translate(-42 -104)`}>
          <rect x={0} y={0} width={84} height={108} rx={8} fill="#FFFDF7" stroke={ink} strokeWidth={8} />
          <rect x={12} y={12} width={60} height={14} rx={4} fill="#B9472F" />
          {[38, 54, 70].map((ly, i) => (
            <line key={i} x1={12} y1={ly} x2={72 - i * 10} y2={ly} stroke={ink} strokeWidth={5} strokeLinecap="round" opacity={0.75} />
          ))}
          <rect x={12} y={84} width={44} height={8} rx={4} fill="#E8D9C0" stroke={ink} strokeWidth={3} />
          <rect x={12} y={84} width={5} height={8} rx={2} fill="#B9472F" stroke="none" />
          <text x={72} y={94} textAnchor="end" fontSize={17} fontWeight={800} fill="#B9472F" stroke="none">
            5%
          </text>
        </g>
      );
    }
    // Generic paper (e.g. resignation sheet): plain lines, NO percentage label.
    return (
      <g transform={`translate(${propHand.x.toFixed(2)} ${propHand.y.toFixed(2)}) rotate(${tilt}) translate(-42 -104)`}>
        <rect x={0} y={0} width={84} height={108} rx={8} fill="#FFFDF7" stroke={ink} strokeWidth={8} />
        <rect x={12} y={12} width={60} height={14} rx={4} fill="#8A7A5C" />
        {[38, 54, 70, 86].map((ly, i) => (
          <line key={i} x1={12} y1={ly} x2={72 - i * 8} y2={ly} stroke={ink} strokeWidth={5} strokeLinecap="round" opacity={0.75} />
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
        zIndex: 50 + Math.round((actor.layer_depth ?? 0.66) * 10),
        pointerEvents: "none",
      }}
    >
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        width={VIEW_W * actorScale}
        height={VIEW_H * actorScale}
        style={{ display: "block", overflow: "visible", transform: `scaleX(${flip})` }}
      >
        {/* Soft translucent contact shadow grounding the actor on the plate */}
        <ellipse cx={210} cy={740} rx={152 - Math.abs(shotProgress - 0.5) * 8} ry={21} fill={hexToRgba(ink, 0.2)} />
        <ellipse cx={210} cy={738} rx={104} ry={15} fill={hexToRgba(ink, 0.22)} />

        {/* Hair behind head (bun / long) */}
        <g transform={headGroupTransform}>{renderHairBack()}</g>

        {/* Legs + shoes */}
        {!isSkirtOutfit && (
          <g>
            {[168, 252].map((lx, i) => (
              <g key={i}>
                <rect x={lx - 22} y={torsoBottom - 20} width={44} height={Math.max(40, 716 - (torsoBottom - 20))} rx={20} fill={trouserColor} stroke={ink} strokeWidth={9} />
                <ellipse cx={lx + (i === 0 ? -8 : 8)} cy={728} rx={36} ry={18} fill={ink} />
              </g>
            ))}
          </g>
        )}

        {/* Skirt / saree lower drape */}
        {isSkirtOutfit && (
          <g>
            <path d="M 140 462 L 280 462 L 318 706 L 102 706 Z" fill={outfit} stroke={ink} strokeWidth={10} strokeLinejoin="round" />
            <ellipse cx={166} cy={724} rx={34} ry={17} fill={ink} />
            <ellipse cx={254} cy={724} rx={34} ry={17} fill={ink} />
          </g>
        )}

        {/* Left arm: relaxed at the waist, faint speaking sway only */}
        <g>
          <path
            d={`M 140 456 Q 108 508 ${leftHandX.toFixed(1)} ${(leftHandY - 8).toFixed(1)}`}
            fill="none"
            stroke={outfit}
            strokeWidth={30}
            strokeLinecap="round"
          />
          <circle cx={leftHandX.toFixed(1)} cy={leftHandY.toFixed(1)} r={19} fill={skin} stroke={ink} strokeWidth={8} />
        </g>

        {/* Torso */}
        <g>
          <rect
            x={135}
            y={408}
            width={150}
            height={Math.max(120, torsoBottom - 408)}
            rx={isLongOutfit || isSkirtOutfit ? 44 : 58}
            fill={outfit}
            stroke={ink}
            strokeWidth={10}
          />
          {renderOutfitDetails()}
        </g>

        {/* Scarf drape */}
        {hasAccessory(accessories, "scarf") && (
          <g>
            <rect x={118} y={412} width={46} height={196} rx={14} fill="#B9472F" stroke={ink} strokeWidth={8} transform="rotate(-5 141 510)" />
            {[446, 482, 518, 554].map((sy, i) => (
              <line key={i} x1={124} y1={sy} x2={160} y2={sy - 6} stroke="#F4E4C1" strokeWidth={6} />
            ))}
          </g>
        )}

        {/*
          Right arm: rests at waist/side height, pulses to a chest/shoulder
          gesture only while `isSpeaking` (or holds a prop low at the chest),
          then eases back to rest. Never stuck beside the ear.
        */}
        <g>
          <path
            d={`M 280 456 Q ${rightElbowX.toFixed(1)} ${rightElbowY.toFixed(1)} ${rightHandX.toFixed(1)} ${(rightHandY - 4).toFixed(1)}`}
            fill="none"
            stroke={outfit}
            strokeWidth={30}
            strokeLinecap="round"
          />
          <circle cx={rightHandX.toFixed(1)} cy={rightHandY.toFixed(1)} r={20} fill={skin} stroke={ink} strokeWidth={8} />
        </g>

        {/* Neck */}
        <rect x={190} y={366} width={40} height={56} rx={14} fill={skin} stroke={ink} strokeWidth={9} />

        {/* Head */}
        <g transform={headGroupTransform}>
          {/* Ears */}
          <circle cx={86} cy={262} r={23} fill={skin} stroke={ink} strokeWidth={9} />
          <circle cx={334} cy={262} r={23} fill={skin} stroke={ink} strokeWidth={9} />
          {hasAccessory(accessories, "earring") && (
            <g fill={accent} stroke={ink} strokeWidth={4}>
              <circle cx={84} cy={296} r={10} />
              <circle cx={336} cy={296} r={10} />
            </g>
          )}

          {/* Head base */}
          <circle cx={210} cy={255} r={126} fill={skin} stroke={ink} strokeWidth={11} />
          {/* Soft cheek/jaw shade */}
          <ellipse cx={210} cy={344} rx={86} ry={26} fill={skinShadow} opacity={0.24} />

          {/* Hair front / cap */}
          {renderHairFront()}

          {hasAccessory(accessories, "cap") && (
            <g>
              <path d="M 92 208 Q 104 112 214 112 Q 316 118 328 208 Q 210 172 92 208 Z" fill={accent} stroke={ink} strokeWidth={10} />
              <path d="M 196 196 Q 302 180 360 214 Q 306 228 206 216 Z" fill={accent} stroke={ink} strokeWidth={9} />
              <circle cx={210} cy={150} r={16} fill="#F4E4C1" stroke={ink} strokeWidth={6} />
            </g>
          )}

          {/* Bindi / tika */}
          {hasAccessory(accessories, "bindi") && <circle cx={210} cy={172} r={9} fill="#C62828" stroke={ink} strokeWidth={3} />}
          {hasAccessory(accessories, "tika") && (
            <g>
              <line x1={210} y1={142} x2={210} y2={196} stroke="#F2B33D" strokeWidth={10} strokeLinecap="round" />
              <line x1={204} y1={150} x2={216} y2={150} stroke="#C62828" strokeWidth={7} strokeLinecap="round" />
            </g>
          )}

          {/* Brows */}
          <g stroke={ink} strokeWidth={13} strokeLinecap="round">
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

          {/* Eyes */}
          {renderEye(166, "eye-left")}
          {renderEye(254, "eye-right")}

          {/* Nose */}
          <path d="M 200 286 Q 210 300 220 286" fill="none" stroke={ink} strokeWidth={7} strokeLinecap="round" />

          {/* Moustache */}
          {hasAccessory(accessories, "moustache") && (
            <path
              d="M 162 306 Q 186 292 210 304 Q 234 292 258 306 Q 234 320 210 312 Q 186 320 162 306 Z"
              fill={hairColor}
              stroke={ink}
              strokeWidth={5}
              strokeLinejoin="round"
            />
          )}

          {/* Beard */}
          {hasAccessory(accessories, "beard") && (
            <path
              d="M 118 302 Q 136 368 210 378 Q 284 368 302 302 Q 276 352 210 356 Q 144 352 118 302 Z"
              fill={hairColor}
              stroke={ink}
              strokeWidth={7}
            />
          )}

          {/* Trimmed stubble (soft jaw shade, distinct from a full beard) */}
          {hasAccessory(accessories, "stubble") && !hasAccessory(accessories, "beard") && (
            <path
              d="M 126 302 Q 142 360 210 366 Q 278 360 294 302 Q 260 342 210 344 Q 160 342 126 302 Z"
              fill={hairColor}
              opacity={0.3}
              stroke="none"
            />
          )}

          {/* Mouth */}
          {renderMouth()}

          {/* Glasses */}
          {hasAccessory(accessories, "glasses") && (
            <g fill={hexToRgba("#FFFFFF", 0.14)} stroke={ink} strokeWidth={8}>
              <rect x={132} y={222} width={68} height={56} rx={18} />
              <rect x={220} y={222} width={68} height={56} rx={18} />
              <line x1={200} y1={246} x2={220} y2={246} strokeWidth={7} />
            </g>
          )}

          {renderExtras()}
        </g>

        {/* Pinned hand prop (envelope / paper / chai_cup) above the raised hand */}
        {renderHandProp()}
      </svg>
    </div>
  );
};
