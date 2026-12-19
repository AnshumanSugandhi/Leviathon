/**
 * Blueprint validator for `chupchaap_2d/v1` beat blueprints.
 *
 * Pure TypeScript, zero imports beyond ./types + ./spec so it can be reused
 * by the composition (dev-time warning) and mirrored by the standalone
 * `scripts/validate_blueprint.mjs` CLI.
 *
 * Enforces:
 *   - contiguous, gap-free frame coverage 0..total_frames
 *   - every beat 45-90 frames (1.5-3.0s @ 30fps)
 *   - explicit kind-specific fields (set/camera/actors | prop_macro | layout)
 *   - zero prop guessing: actor props must be explicit enum values
 *   - 180-degree screen-direction lock (Bunty left of Boss)
 *   - overlay refs (speech_bubble.cast_id) resolve to a beat actor
 *   - all word timestamps well-formed and monotonic
 */
import {
  BACKDROP_ORDER,
  BOARDROOM_SCREEN_ORDER,
  CAMERA_ORDER,
  EXPRESSION_ORDER,
  HAND_PROP_ORDER,
  INFO_CARD_LAYOUT_ORDER,
  POSE_ORDER,
  PROP_MACRO_ORDER,
  SET_ORDER,
  STAMP_THEME_ORDER,
  TAG_THEME_ORDER,
} from "./spec";
import type { ChupBeat, ChupBeatBlueprint } from "./types";

export const MIN_BEAT_FRAMES = 45; // 1.5s @ 30fps
export const MAX_BEAT_FRAMES = 90; // 3.0s @ 30fps

/** Canonical 180-degree screen order: lower index = more screen-LEFT. */
const SCREEN_ORDER: Record<string, number> = { bunty: 0, kabir: 1, boss: 2, client: 3 };

/**
 * Unicode emoji / checkmark glyphs are forbidden in blueprints: Colab's
 * headless Linux image lacks emoji fonts and renders tofu boxes. Use crisp
 * inline SVG icons instead ("check", "cross", "bolt", "chart", "laptop").
 */
export const FORBIDDEN_GLYPH_RE =
  /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{20E3}]/u;

const inEnum = <T extends string>(value: unknown, order: readonly T[]): value is T =>
  typeof value === "string" && (order as readonly string[]).includes(value);

function validateBeat(beat: ChupBeat, i: number, bp: ChupBeatBlueprint, errors: string[]): void {
  const at = `beat[${i}] (${beat.id || "?"})`;
  const castIds = new Set((bp.cast || []).map((c) => c.id));

  if (!beat.id || typeof beat.id !== "string") errors.push(`${at}: missing id`);
  if (!Number.isInteger(beat.a) || !Number.isInteger(beat.b)) {
    errors.push(`${at}: a/b must be integers`);
    return;
  }
  const frames = beat.b - beat.a;
  if (frames < MIN_BEAT_FRAMES || frames > MAX_BEAT_FRAMES) {
    errors.push(
      `${at}: duration ${frames}f (${(frames / 30).toFixed(2)}s) outside 1.5-3.0s (${MIN_BEAT_FRAMES}-${MAX_BEAT_FRAMES}f)`
    );
  }
  if (!inEnum(beat.kind, ["scene", "prop_macro", "info_card"] as const)) {
    errors.push(`${at}: unknown kind "${String(beat.kind)}"`);
    return;
  }
  if (beat.backdrop !== undefined && !BACKDROP_ORDER.includes(beat.backdrop)) {
    errors.push(`${at}: unknown backdrop "${String(beat.backdrop)}"`);
  }

  if (beat.kind === "scene") {
    if (!inEnum(beat.set, SET_ORDER)) {
      errors.push(`${at}: scene needs set from ${SET_ORDER.join("|")} (got "${String(beat.set)}")`);
    }
    if (beat.screen !== undefined && !inEnum(beat.screen, BOARDROOM_SCREEN_ORDER)) {
      errors.push(`${at}: unknown boardroom screen "${String(beat.screen)}"`);
    }
    if (!inEnum(beat.camera, CAMERA_ORDER)) {
      errors.push(`${at}: scene needs explicit camera from ${CAMERA_ORDER.join("|")} (got "${String(beat.camera)}")`);
    }
    const actors = beat.actors || [];
    if (actors.length === 0) errors.push(`${at}: scene needs at least one actor`);

    // 180-degree screen-direction lock.
    const positions = actors.map((a) => ({ id: a.cast_id, x: a.anchor?.x ?? 0.5 }));
    for (let p = 0; p < positions.length; p++) {
      for (let q = p + 1; q < positions.length; q++) {
        const A = positions[p];
        const B = positions[q];
        const oa = SCREEN_ORDER[A.id];
        const ob = SCREEN_ORDER[B.id];
        if (oa === undefined || ob === undefined) continue;
        const expected = oa < ob ? A.x < B.x : A.x > B.x;
        if (!expected) {
          errors.push(
            `${at}: 180-degree lock violated — ${A.id}@${A.x} vs ${B.id}@${B.x} breaks canonical screen order`
          );
        }
      }
    }

    actors.forEach((actor, ai) => {
      const who = `${at}.actors[${ai}] (${actor.cast_id})`;
      if (!castIds.has(actor.cast_id)) errors.push(`${who}: cast_id not in cast`);
      if (!inEnum(actor.expression, EXPRESSION_ORDER)) {
        errors.push(`${who}: unknown expression "${String(actor.expression)}"`);
      }
      if (actor.pose !== undefined && !inEnum(actor.pose, POSE_ORDER)) {
        errors.push(`${who}: unknown pose "${String(actor.pose)}"`);
      }
      if (!["left", "right", "camera"].includes(String(actor.facing))) {
        errors.push(`${who}: facing must be left|right|camera (got "${String(actor.facing)}")`);
      }
      if (actor.speaking !== undefined && typeof actor.speaking !== "boolean") {
        errors.push(`${who}: speaking must be boolean`);
      }
      // Zero prop guessing: only explicit enum props, no free strings.
      if (actor.prop !== undefined && !HAND_PROP_ORDER.includes(actor.prop)) {
        errors.push(`${who}: prop "${String(actor.prop)}" not an explicit hand prop`);
      }
      const ax = actor.anchor?.x;
      const ay = actor.anchor?.y;
      if (typeof ax !== "number" || ax < 0.05 || ax > 0.95) errors.push(`${who}: anchor.x out of 0.05..0.95`);
      if (typeof ay !== "number" || ay < 0.3 || ay > 0.99) errors.push(`${who}: anchor.y out of 0.3..0.99`);
    });

    if (beat.callout_tag) {
      const tag = beat.callout_tag;
      if (!tag.text || String(tag.text).trim().length === 0) errors.push(`${at}: callout_tag needs text`);
      if (!inEnum(tag.theme, TAG_THEME_ORDER)) errors.push(`${at}: callout theme "${String(tag.theme)}" invalid`);
      if (tag.variant !== undefined && tag.variant !== "pill" && tag.variant !== "stat") {
        errors.push(`${at}: callout variant "${String(tag.variant)}" invalid (pill|stat)`);
      }
      const words = String(tag.text || "").trim().split(/\s+/).filter(Boolean);
      if (words.length > 4) errors.push(`${at}: callout_tag text > 4 words ("${tag.text}")`);
    }
    if (beat.speech_bubble) {
      const bubble = beat.speech_bubble;
      if (!bubble.text) errors.push(`${at}: speech_bubble needs text`);
      if (!actors.some((a) => a.cast_id === bubble.cast_id)) {
        errors.push(`${at}: speech_bubble.cast_id "${bubble.cast_id}" not among beat actors`);
      }
    }
    if (beat.stamp && !inEnum(beat.stamp.theme ?? "red", STAMP_THEME_ORDER)) {
      errors.push(`${at}: stamp theme "${String(beat.stamp.theme)}" invalid`);
    }
    if (beat.punch_text) {
      const words = String(beat.punch_text).trim().split(/\s+/).filter(Boolean);
      if (words.length > 3) errors.push(`${at}: punch_text must be 2-3 words ("${beat.punch_text}")`);
    }
  }

  if (beat.kind === "prop_macro") {
    if (!inEnum(beat.prop_macro, PROP_MACRO_ORDER)) {
      errors.push(`${at}: prop_macro needs explicit kind from ${PROP_MACRO_ORDER.join("|")} (got "${String(beat.prop_macro)}")`);
    }
    if (!beat.backdrop) errors.push(`${at}: prop_macro needs a backdrop`);
  }

  if (beat.kind === "info_card") {
    if (!inEnum(beat.layout, INFO_CARD_LAYOUT_ORDER)) {
      errors.push(`${at}: info_card needs layout from ${INFO_CARD_LAYOUT_ORDER.join("|")} (got "${String(beat.layout)}")`);
    }
    if (!beat.backdrop) errors.push(`${at}: info_card needs a backdrop`);
    if (!beat.card) errors.push(`${at}: info_card needs card spec`);
    if (beat.punch_text) errors.push(`${at}: info_card beats must not carry bottom punch_text (clutter rule)`);
  }
}

export function validateBeatBlueprint(bp: ChupBeatBlueprint | undefined | null): string[] {
  const errors: string[] = [];
  if (!bp) return ["blueprint is missing"];

  if (bp.schema_version !== "chupchaap_2d/v1") errors.push(`schema_version "${String(bp.schema_version)}" != chupchaap_2d/v1`);
  if (bp.engine !== "chupchaap_2d") errors.push(`engine "${String(bp.engine)}" != chupchaap_2d`);
  if (bp.width !== 1080 || bp.height !== 1920) errors.push(`dims ${bp.width}x${bp.height} != 1080x1920`);
  if (bp.fps !== 30) errors.push(`fps ${bp.fps} != 30`);
  if (!Array.isArray(bp.cast) || bp.cast.length === 0) errors.push("cast is empty");
  if (!Array.isArray(bp.beats) || bp.beats.length === 0) {
    errors.push("beats[] is empty");
    return errors;
  }

  // Contiguous coverage: first beat starts at 0, last ends at total_frames,
  // every beat.a equals the previous beat.b (zero gaps / zero overlaps).
  bp.beats.forEach((beat, i) => {
    if (i === 0 && beat.a !== 0) errors.push(`beat[0]: a=${beat.a} != 0`);
    if (i > 0 && beat.a !== bp.beats[i - 1].b) {
      errors.push(`beat[${i}]: a=${beat.a} != previous b=${bp.beats[i - 1].b} (gap/overlap)`);
    }
    validateBeat(beat, i, bp, errors);
  });
  const last = bp.beats[bp.beats.length - 1];
  if (last.b !== bp.total_frames) {
    errors.push(`last beat b=${last.b} != total_frames=${bp.total_frames}`);
  }

  // Words: well-formed + monotonic.
  const words = bp.words || [];
  if (words.length === 0) errors.push("words[] is empty");
  let prevEnd = -1;
  words.forEach((w, i) => {
    if (typeof w.w !== "string" || !w.w) errors.push(`words[${i}]: missing text`);
    if (typeof w.s !== "number" || typeof w.e !== "number" || w.e <= w.s) {
      errors.push(`words[${i}] ("${w.w}"): bad window ${w.s}-${w.e}`);
    }
    if (w.s < prevEnd - 0.001) errors.push(`words[${i}] ("${w.w}"): non-monotonic`);
    prevEnd = w.e;
  });

  // Zero Unicode emoji / checkmark glyphs anywhere in the blueprint payload.
  const raw = JSON.stringify(bp);
  const bad = raw.match(FORBIDDEN_GLYPH_RE);
  if (bad) {
    errors.push(`blueprint contains forbidden Unicode emoji/checkmark glyph "${bad[0]}" — use inline SVG icons`);
  }

  return errors;
}

/** Compact summary for CLI / dev logging. */
export function summarizeBeats(bp: ChupBeatBlueprint): {
  beatCount: number;
  avgBeatSec: number;
  kindCounts: Record<string, number>;
} {
  const kindCounts: Record<string, number> = {};
  let totalFrames = 0;
  for (const beat of bp.beats) {
    kindCounts[beat.kind] = (kindCounts[beat.kind] || 0) + 1;
    totalFrames += beat.b - beat.a;
  }
  return {
    beatCount: bp.beats.length,
    avgBeatSec: Number(((totalFrames / bp.beats.length) / bp.fps).toFixed(3)),
    kindCounts,
  };
}
