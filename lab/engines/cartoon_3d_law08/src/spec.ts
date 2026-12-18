/**
 * Pure data + pure helpers for the cartoon_3d Law #8 engine. No React or
 * Remotion imports: camera rig, sets, actors and overlays all share these.
 * Expression tokens mirror the gullak_2d spec so both engines act the SAME
 * beats — only the rendering vocabulary differs (3D toon rigs vs 2D cutouts).
 */
import type {
  Law08Expression,
  Law08FramingPreset,
  Law08HandProp,
  Law08Shot,
  ShotActor,
  WordTiming,
} from "./types";

export const clamp01 = (v: number): number => Math.max(0, Math.min(1, v));

export function isFramingPreset(value: unknown): value is Law08FramingPreset {
  return (
    value === "wide_2shot" ||
    value === "closeup_left" ||
    value === "closeup_right" ||
    value === "closeup_center"
  );
}

/** Resolve a shot's framing preset (explicit field first, then actor layout). */
export function resolveFramingPreset(shot: Law08Shot): Law08FramingPreset {
  const explicit = shot.framing_preset || shot.framing;
  if (isFramingPreset(explicit)) return explicit;
  const actors = shot.actors || [];
  if (actors.length >= 2) return "wide_2shot";
  const ax = actors[0]?.anchor?.x ?? 0.5;
  if (ax < 0.42) return "closeup_left";
  if (ax > 0.58) return "closeup_right";
  return "closeup_center";
}

/** Shots 7–8 (light = golden_hour_balcony) live on the Worli rooftop set. */
export function shotUsesRooftop(shot: Law08Shot): boolean {
  return shot.light === "golden_hour_balcony" || shot.index >= 6;
}

/** Resolve the active expression for a shot at progress 0..1. */
export function resolveShotExpression(shot: Law08Shot, progress: number): Law08Expression {
  const seq = [...(shot.expression_sequence || [])].sort((a, b) => a.at_pct - b.at_pct);
  let current: Law08Expression | undefined;
  for (const beat of seq) {
    if (progress >= beat.at_pct) current = beat.expression;
  }
  return current || shot.actors?.[0]?.expression || "calm";
}

// ---------------------------------------------------------------------------
// Expression tokens (mirrors gullak_2d DEFAULT_EXPRESSION_TOKENS)
// ---------------------------------------------------------------------------

export interface ExpressionTokens {
  /** Brow vertical offset in world units (negative = raised). */
  browY: number;
  /** Brow tilt in degrees (positive = inner end down). */
  browTiltDeg: number;
  /** Eye openness multiplier (1 = normal). */
  eyeOpen: number;
  /** Base mouth openness (0..1) when not lip-syncing. */
  mouthOpen: number;
  /** Mouth corner lift; negative = frown, positive = smirk/smile. */
  mouthCurve: number;
  /** Head tilt in degrees. */
  headTiltDeg: number;
  /** Forward/back lean in world units. */
  lean: number;
}

export const EXPRESSION_TOKENS: Record<Law08Expression, ExpressionTokens> = {
  calm: { browY: 0, browTiltDeg: 0, eyeOpen: 0.86, mouthOpen: 0.06, mouthCurve: 0.25, headTiltDeg: 0, lean: 0 },
  smug: { browY: -0.035, browTiltDeg: 8, eyeOpen: 0.55, mouthOpen: 0.04, mouthCurve: 0.55, headTiltDeg: 5, lean: 0.04 },
  stern: { browY: 0.03, browTiltDeg: 3, eyeOpen: 0.62, mouthOpen: 0.03, mouthCurve: -0.15, headTiltDeg: 1, lean: 0 },
  composed: { browY: 0, browTiltDeg: 1, eyeOpen: 0.78, mouthOpen: 0.03, mouthCurve: 0.1, headTiltDeg: 0, lean: 0 },
  shocked: { browY: -0.11, browTiltDeg: 0, eyeOpen: 1.3, mouthOpen: 0.75, mouthCurve: 0, headTiltDeg: -4, lean: -0.08 },
  dread: { browY: -0.05, browTiltDeg: -6, eyeOpen: 0.92, mouthOpen: 0.04, mouthCurve: -0.45, headTiltDeg: -3, lean: 0.02 },
  angry: { browY: 0.04, browTiltDeg: -18, eyeOpen: 0.82, mouthOpen: 0.2, mouthCurve: -0.7, headTiltDeg: 0, lean: 0.1 },
  warm: { browY: 0.03, browTiltDeg: 4, eyeOpen: 0.7, mouthOpen: 0.3, mouthCurve: 0.8, headTiltDeg: 4, lean: 0.04 },
  whisper: { browY: 0.02, browTiltDeg: -3, eyeOpen: 0.68, mouthOpen: 0.14, mouthCurve: 0.1, headTiltDeg: 8, lean: 0.12 },
};

export function getExpressionTokens(expression: Law08Expression): ExpressionTokens {
  return EXPRESSION_TOKENS[expression] || EXPRESSION_TOKENS.calm;
}

// ---------------------------------------------------------------------------
// World layout: blueprint anchors -> stage coordinates
// ---------------------------------------------------------------------------

/** Horizontal spread: anchor.x 0.3 -> -0.95, 0.5 -> 0, 0.7 -> +0.95 (180° lock: Bunty left, Boss right). */
export const ANCHOR_SPREAD = 3.2;

export function actorWorldX(anchorX: number): number {
  return (anchorX - 0.5) * ANCHOR_SPREAD;
}

/** layer_depth 0.64 -> z -0.12, 0.68 -> z +0.10 (speaker slightly nearer camera). */
export function actorWorldZ(layerDepth: number): number {
  return (layerDepth - 0.66) * 5.5;
}

/** Screen-direction yaw: left-side actor faces right, right-side faces left. */
export function actorYaw(anchorX: number): number {
  if (anchorX < 0.45) return 0.24;
  if (anchorX > 0.55) return -0.24;
  return 0;
}

// ---------------------------------------------------------------------------
// Word-window lip sync + gestures
// ---------------------------------------------------------------------------

export interface LipSyncState {
  /** True while an active word window is open for this actor. */
  speaking: boolean;
  /** Mouth openness 0..1 from the word envelope (0 when silent). */
  open: number;
  /** Gesture energy 0..1 — holds through short inter-word gaps. */
  gesture: number;
}

/**
 * Word-window mouth sync: the mouth opens and closes inside each transcribed
 * word window [s, e] with a syllable-like sine envelope, and holds a speaking
 * posture through the gaps between words of the same shot (the pose never
 * collapses mid-sentence — same rule as the production engine).
 */
export function resolveLipSync(
  words: WordTiming[],
  shot: Law08Shot,
  talk: boolean,
  nowSec: number,
  frame: number,
): LipSyncState {
  if (!talk) return { speaking: false, open: 0, gesture: 0 };
  const shotWords = words.filter((w) => w.shot_index === shot.index);
  if (shotWords.length === 0) return { speaking: false, open: 0, gesture: 0 };

  const startSec = shot.a / 30;
  const endSec = shot.b / 30;

  // Active word window -> syllable envelope.
  let open = 0;
  for (const w of shotWords) {
    if (nowSec >= w.s && nowSec <= w.e) {
      const dur = Math.max(0.08, w.e - w.s);
      const frac = clamp01((nowSec - w.s) / dur);
      // Two syllable pulses per word window: sin^1.5 keeps the mouth mostly
      // open on stressed words, closed between pulses.
      const pulse = Math.pow(Math.abs(Math.sin(frac * Math.PI * 2)), 1.4);
      open = 0.25 + 0.75 * pulse;
      break;
    }
  }

  // Gesture holds from the first to the last word of the shot (shot-locked,
  // never flickers in transcription gaps).
  const first = shotWords[0];
  const last = shotWords[shotWords.length - 1];
  const gesture =
    nowSec >= first.s - 0.15 && nowSec <= last.e + 0.25
      ? open > 0.05
        ? 1
        : 0.55
      : 0;

  // A faint jaw flutter keeps the face alive between words (deterministic).
  const flutter = 0.04 * Math.abs(Math.sin(frame * 0.55));
  const speaking = open > 0.05 || gesture > 0;
  return {
    speaking,
    open: Math.max(open, gesture > 0 ? flutter : 0),
    gesture,
  };
}

/** Deterministic blink schedule per actor seed (same recipe as production toon actors). */
export function blinkScale(seed: string, frame: number): number {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  const s = Math.abs(hash);
  const period = 86 + (s % 31);
  const phase = (frame + (s % 37)) % period;
  if (phase < 2) return 0.12;
  if (phase < 4) return 0.42;
  return 1;
}

/** Map a blueprint hand-prop string to a known prop id (most-specific first). */
export function handPropFor(prop: string | undefined | null): Law08HandProp | undefined {
  const p = String(prop || "").toLowerCase();
  if (!p) return undefined;
  if (p.includes("offer")) return "offer_letter";
  if (p.includes("appraisal")) return "appraisal_paper";
  if (p.includes("envelope") || p.includes("lifafa")) return "white_envelope";
  if (p.includes("resign")) return "resignation_letter";
  if (p.includes("chai") || p.includes("cup") || p.includes("tea")) return "chai_cup";
  if (p.includes("law") || p.includes("book")) return "law_book";
  if (p.includes("paper") || p.includes("letter")) return "appraisal_paper";
  return undefined;
}

/** Truncate TopCard text to the spoken-receipt word cap (hard max 5 words). */
export function clampTopCardWords(text: string, maxWords = 5): string {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean);
  return words.slice(0, Math.max(1, Math.min(5, maxWords))).join(" ");
}

/** Convert a hex color (#RGB / #RRGGBB) to rgba(); non-hex input passes through. */
export function hexToRgba(hex: string, alpha: number): string {
  const clean = String(hex || "").trim();
  if (!clean.startsWith("#")) return clean;
  const raw = clean.slice(1);
  const full = raw.length === 3 ? raw.split("").map((c) => c + c).join("") : raw;
  if (full.length !== 6) return clean;
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  if ([r, g, b].some((n) => Number.isNaN(n))) return clean;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/** True when a closeup framing hides the off-focus actor (clean single face). */
export function isSoloCloseup(framing: Law08FramingPreset, actorCount: number): boolean {
  return actorCount > 1 && (framing === "closeup_left" || framing === "closeup_right");
}

/** Index of the lead actor for a solo closeup (leftmost / rightmost anchor). */
export function leadActorIndex(actors: ShotActor[], framing: Law08FramingPreset): number {
  const sorted = actors
    .map((a, i) => ({ i, x: a.anchor?.x ?? 0.5 }))
    .sort((a, b) => a.x - b.x);
  return framing === "closeup_left" ? sorted[0]?.i ?? 0 : sorted[sorted.length - 1]?.i ?? 0;
}