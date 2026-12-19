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

export type ChupSetId = "boss_cabin" | "worli_rooftop" | "boardroom" | "late_night_desk";

/** Boardroom wall-screen state (scene-level `beat.screen`). */
export type ChupBoardroomScreen = "boss_slides_x" | "bunty_live_demo";

/** Crisp inline SVG icon badges (NEVER Unicode emoji — avoids Colab tofu). */
export type ChupSvgIcon = "check" | "cross" | "bolt" | "chart" | "laptop";

/** Bold flat / subtly-striped card backdrops for prop_macro + info_card. */
export type ChupBackdrop = "teal" | "mustard" | "crimson" | "slate";

/**
 * Coded full-frame prop close-ups (explicit — never guessed).
 *
 * The first five are the Law #8 macros (hardcoded art). The remaining five
 * are GENERIC, reusable macros whose text/labels come from the beat's
 * `prop_macro_spec` overrides, so Laws #9-#12 need zero new hardcoded art:
 *   document_sheet — generic letterhead document + circling highlight
 *   dustbin_file   — generic file tossed into a dustbin
 *   phone_alert    — phone with a sliding alert banner
 *   email_screen   — inbox/email UI close-up
 *   calendar_grid  — generic month grid with today/ticked/deadline days
 */
export type ChupPropMacro =
  | "appraisal_5pct"
  | "white_envelope_drop"
  | "offer_letter_40pct"
  | "calendar_3days"
  | "dustbin_teaser"
  | "document_sheet"
  | "dustbin_file"
  | "phone_alert"
  | "email_screen"
  | "calendar_grid"
  | "dustbin_pull_page"
  | "laptop_prototype";

/**
 * Optional text/label overrides for a prop_macro beat. Law #8 macros ignore
 * most fields (their art is hardcoded); generic macros read these with
 * sensible fallbacks so no episode string is ever hardcoded in the engine.
 */
export interface ChupPropMacroSpec {
  /** Bottom/top caption override (e.g. "RESIGNATION AA GAYI"). */
  caption?: string;
  /** Caption color override (default per macro). */
  caption_color?: string;
  /** Caption vertical position in % of frame height (default 12 top / 84 bottom). */
  caption_top_pct?: number;
  /** document_sheet / email_screen heading. */
  title?: string;
  /** document_sheet body lines (max ~4 rendered). */
  lines?: string[];
  /** Stamp/badge text slammed on document_sheet (e.g. "REJECTED"). */
  badge?: string;
  /** phone_alert / email_screen app or service label. */
  app_name?: string;
  /** phone_alert alert body / email_screen preview line. */
  message?: string;
  /** email_screen sender line. */
  sender?: string;
  /** email_screen subject line. */
  subject?: string;
  /** calendar_grid header text (e.g. "REVIEW WINDOW"). */
  header?: string;
  /** calendar_grid highlighted "today" day number (1-based). */
  today?: number;
  /** calendar_grid ticked/completed days (1-based). */
  ticked?: number[];
  /** calendar_grid deadline day number (1-based). */
  deadline?: number;
  /** dustbin_file label printed on the tossed file. */
  file_label?: string;
  /** document_sheet badge ink color override (default crimson #B9472F). */
  badge_color?: string;
  /** document_sheet highlight color override (default crimson #D64535). */
  highlight_color?: string;
  /** document_sheet: animate the fountain pen tracing the highlight ellipse. */
  pen?: boolean;
  /** document_sheet badge: crisp inline SVG icon rendered beside the badge text. */
  badge_icon?: ChupSvgIcon;
}

/** Bottom-caption styles (`captionStyle` prop; CPU-safe, zero blur). */
export type ChupCaptionStyle = "punch_pills" | "karaoke_gold" | "comic_minimal" | "none";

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
  | "chai_cup"
  | "thick_file"
  | "single_page"
  | "tablet_demo"
  | "signed_contract";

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
  /** Word-sync lip flap driver (legacy alias; `speaking` wins when both exist). */
  talk?: boolean;
  /**
   * Lip-sync driver: true -> cycles open/mid/wide speaking mouth shapes
   * synced to active `blueprint.words` windows (never stuck on a closed smile);
   * false/omitted -> holds the expression mouth (no random flapping).
   */
  speaking?: boolean;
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
  /** Mini icon above the label: doc icons + crisp inline SVG badges. */
  icon?: "resignation" | "offer_letter" | ChupSvgIcon;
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
  /** stamp_verdict top kicker eyebrow (default "VERDICT"). */
  eyebrow?: string;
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
  /** Optional boardroom wall-screen state for `set: "boardroom"`. */
  screen?: ChupBoardroomScreen;
  camera?: ChupCamera;
  actors?: ChupActor[];
  callout_tag?: ChupCalloutTag | null;
  speech_bubble?: ChupSpeechBubble | null;
  stamp?: ChupStampSpec | null;
  /** 2-3 word bottom punch highlight (scene beats only, never on info_card). */
  punch_text?: string | null;

  // --- prop_macro-only fields ---
  prop_macro?: ChupPropMacro;
  /** Text/label overrides for the macro (generic macros; Law #8 art ignores). */
  prop_macro_spec?: ChupPropMacroSpec | null;

  // --- info_card-only fields ---
  layout?: ChupInfoCardLayout;
  card?: ChupInfoCardSpec;

  // --- shared ---
  /** Card backdrop color for prop_macro / info_card beats. */
  backdrop?: ChupBackdrop;
  /** Per-beat SFX override consumed by scripts/make_sfx_track.mjs ("silent" = no synth SFX). */
  sfx?: "silent" | "soft" | "normal";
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
  /** Optional voice override (public-dir relative or absolute URL). Wins over blueprint.audio. */
  audio?: string;
  /** Optional voice override alias used by the Studio/worker `--props` JSON. */
  audioFile?: string;
  /** Optional SFX override. Wins over blueprint.sfx_audio. */
  sfxAudio?: string;
  /** Optional SFX override alias used by the Studio/worker `--props` JSON. */
  sfxFile?: string;
  /** Hide the synth SFX bed entirely. */
  muteSfx?: boolean;
  /**
   * Bottom caption style (default "punch_pills"):
   *   punch_pills    — 2-3 word bold punch pills on scene beats
   *   karaoke_gold   — word-synced gold karaoke, 3-4 words per line
   *   comic_minimal  — compact high-contrast subtitle strip (ink outline)
   *   none           — no bottom captions (CalloutTag/SpeechBubble/Stamp/InfoCard remain)
   */
  captionStyle?: ChupCaptionStyle;
};

export interface CameraTransform {
  scale: number;
  translateXpct: number;
  translateYpct: number;
  rotateDeg: number;
}
