/**
 * ChupChaap 2D — strict L3 beat blueprint types (`chupchaap_2d/v1`).
 *
 * Replaces gullak_2d's long 6-12s shots with a `beats[]` timeline where every
 * beat is 1.5-3.0s (45-90 frames @ 30fps) with an explicit `kind`:
 *   - scene:      layered coded 2D set + characters + camera move
 *   - prop_macro: full-frame animated close-up of one coded prop
 *   - info_card:  thick-black-bordered graphic card over a striped backdrop
 *
 * Hard rules enforced by `validate.ts`:
 *   - zero prop guessing: props are explicit per actor (`actor.prop`) or an
 *     explicit `prop_macro` kind — never inferred at runtime.
 *   - 180-degree screen-direction lock: Bunty always screen-LEFT of Boss.
 *   - solo close-ups: `tight_left`/`tight_right` hide off-focus actors.
 *
 * Everything is pure 2D SVG + HTML/CSS: no Three.js, no WebGL, no CSS blur /
 * drop-shadow filters (Colab free CPU render budget ~2-3 minutes).
 */

export type ChupAspect = "9:16" | "16:9";

/** Ported expressive faces from gullak_2d (subset used by ChupChaap). */
export type ChupExpression =
  | "calm"
  | "composed"
  | "smug"
  | "stern"
  | "shocked"
  | "warm";

/** Punchy animated pose presets; spring-blended on every beat cut. */
export type ChupPose =
  | "rest"
  | "hands_on_hips"
  | "present_prop"
  | "arms_up_shock"
  | "point_out";

/** Fast 2D camera moves for `scene` beats. */
export type ChupCamera =
  | "hold"
  | "push_in"
  | "pull_out"
  | "whip_left"
  | "whip_right"
  | "tight_left"
  | "tight_right";

export type ChupSetId = "boss_cabin" | "worli_rooftop";

/** Bold flat / subtly-striped card backdrops for prop_macro + info_card. */
export type ChupBackdrop = "teal" | "mustard" | "crimson" | "slate";

/** Coded full-frame prop close-ups (explicit — never guessed). */
export type ChupPropMacro =
  | "appraisal_5pct"
  | "white_envelope_drop"
  | "offer_letter_40pct"
  | "calendar_3days"
  | "dustbin_teaser";

/** Info-card graphic layouts. */
export type ChupInfoCardLayout =
  | "split_compare"
  | "ledger_math"
  | "calendar_check"
  | "stamp_verdict"
  | "law_title";

/** Luggage / price-tag callout badge themes. */
export type ChupTagTheme = "yellow" | "green" | "red" | "white";

/** Rubber-stamp themes. */
export type ChupStampTheme = "red" | "green" | "ink";

/** Explicit held-prop names (mirrors gullak_2d hand props). */
export type ChupHandProp =
  | "appraisal_paper"
  | "white_envelope"
  | "offer_letter"
  | "paper"
  | "chai_cup";

export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker?: string;
}

export interface ChupAnchor {
  /** Horizontal anchor as fraction of frame width (0..1) — 180-degree locked. */
  x: number;
  /** Vertical anchor as fraction of frame height (0..1) — feet line. */
  y: number;
}

export interface ChupCastMember {
  id: string;
  name?: string;
  role: string;
  outfit_style: string;
  outfit_color: string;
  accent_color?: string;
  hair_style: string;
  hair_color: string;
  accessories?: string[];
  skin_color?: string;
  voice_id?: string;
  scale: number;
}

export interface ChupActor {
  cast_id: string;
  expression: ChupExpression;
  pose?: ChupPose;
  facing: "left" | "right" | "camera";
  anchor: ChupAnchor;
  /**
   * Explicit held prop — REQUIRED to be authored, never inferred. Omit the
   * field entirely when the actor holds nothing (zero prop guessing).
   */
  prop?: ChupHandProp;
  /** Word-sync lip flap driver (narration VO is voice-over, so usually false). */
  talk?: boolean;
  scale?: number;
  /** Eye-gaze target: "camera" | "left" | "right" | another cast_id. */
  look_at?: string;
}

export interface ChupCalloutTag {
  text: string;
  theme: ChupTagTheme;
  /**
   * Visual variant:
   *   "pill" — compact rounded narrative badge (default)
   *   "stat" — angled numeric/money stat chip with accent fill
   */
  variant?: "pill" | "stat";
  /** Beat progress (0..1) when the tag pops in. */
  at_pct?: number;
  /** Screen side for horizontal placement (default "right"). */
  side?: "left" | "right";
  /** Vertical placement fraction (default 0.24 — below the clear top 20%). */
  y?: number;
}

export interface ChupSpeechBubble {
  cast_id: string;
  text: string;
  at_pct?: number;
}

export interface ChupStampSpec {
  text: string;
  theme?: ChupStampTheme;
  at_pct?: number;
  /** Rotation override in degrees (default -12). */
  rotate?: number;
}

export interface ChupSplitSide {
  label: string;
  value: string;
  theme?: ChupTagTheme;
  /** Optional mini document icon above the label (2-document reveals). */
  icon?: "resignation" | "offer_letter";
}

export interface ChupLedgerRow {
  label: string;
  value: string;
  emphasis?: boolean;
}

export interface ChupInfoCardSpec {
  /** Big heading (law_title / stamp_verdict) or card title. */
  title?: string;
  subtitle?: string;
  /** split_compare columns. */
  left?: ChupSplitSide;
  right?: ChupSplitSide;
  center_badge?: string;
  /** ledger_math rows + total. */
  rows?: ChupLedgerRow[];
  total?: string;
  /** calendar_check highlighted day numbers (1-based). */
  days?: number[];
  /** stamp_verdict verdict text + slammed stamp. */
  verdict?: string;
  stamp?: string;
}

export interface ChupBeat {
  id: string;
  index: number;
  /** Inclusive start frame. */
  a: number;
  /** Exclusive end frame (next beat's `a`; last beat ends at total_frames). */
  b: number;
  start_sec: number;
  end_sec: number;
  kind: "scene" | "prop_macro" | "info_card";

  // --- scene-only fields ---
  set?: ChupSetId;
  camera?: ChupCamera;
  actors?: ChupActor[];
  callout_tag?: ChupCalloutTag | null;
  speech_bubble?: ChupSpeechBubble | null;
  stamp?: ChupStampSpec | null;
  /** 2-3 word bottom punch highlight (scene beats only, never on info_card). */
  punch_text?: string | null;

  // --- prop_macro-only field ---
  prop_macro?: ChupPropMacro;

  // --- info_card-only fields ---
  layout?: ChupInfoCardLayout;
  card?: ChupInfoCardSpec;

  // --- shared ---
  /** Card backdrop color for prop_macro / info_card beats. */
  backdrop?: ChupBackdrop;
}

export interface ChupBeatBlueprint {
  schema_version: "chupchaap_2d/v1";
  engine: "chupchaap_2d";
  title: string;
  episode_id?: string;
  channel?: string;
  aspect: ChupAspect;
  width: number;
  height: number;
  fps: number;
  total_frames: number;
  duration_sec: number;
  audio: string;
  /** Optional low-volume synth SFX bed (scripts/make_sfx_track.mjs). */
  sfx_audio?: string;
  cast: ChupCastMember[];
  beats: ChupBeat[];
  /** All 172 Whisper-aligned word timestamps, reused verbatim. */
  words: WordTiming[];
  meta?: Record<string, unknown>;
}

/**
 * Remotion composition props. Type alias (not interface) so Remotion's
 * `Composition` generic constraint `Record<string, unknown>` is satisfied.
 */
export type ChupChaap2DProps = {
  blueprint: ChupBeatBlueprint;
  /** Optional voice override (public-dir relative). Wins over blueprint.audio. */
  audio?: string;
  /** Optional SFX override. Wins over blueprint.sfx_audio. */
  sfxAudio?: string;
  /** Hide the synth SFX bed entirely. */
  muteSfx?: boolean;
};

export interface CameraTransform {
  scale: number;
  translateXpct: number;
  translateYpct: number;
  rotateDeg: number;
}
