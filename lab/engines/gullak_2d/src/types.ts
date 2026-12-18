/**
 * Gullak 2D prototype — shared types.
 *
 * Mirrors the validated `gullak_2d/v1` blueprint emitted by
 * `lab/engines/gullak_2d/director.py`. Everything here is pure 2D:
 * no Three.js, no 3D canvas, no external asset requirement.
 */

export type GullakVariant = "deadlock_gullak_horror" | "chupchaap_2d_film";
export type GullakAspect = "9:16" | "16:9";
export type GullakExpression =
  | "calm"
  | "smug"
  | "stern"
  | "composed"
  | "shocked"
  | "dread"
  | "angry"
  | "warm"
  | "whisper";
export type GullakCameraPreset =
  | "slow_dread_push"
  | "parallax_pan"
  | "whip_cut"
  | "handheld_tension"
  | "establishing_hold"
  // Framing aliases sometimes written in `camera_preset` by hand-authored
  // blueprints; canonical home is `shot.framing_preset` (see below).
  | "wide_2shot"
  | "closeup_left"
  | "closeup_right"
  | "closeup_center";

/** Crisp 2D framing presets: uniform zoom/pan of plate + characters together. */
export type GullakFramingPreset = "wide_2shot" | "closeup_left" | "closeup_right" | "closeup_center";
export type GullakPlaneName =
  | "sky"
  | "far_backdrop"
  | "mid_architecture"
  | "set_floor"
  | "characters"
  | "foreground_frame"
  | "atmosphere"
  | "overlay";
export type GullakTopCardVariant = "horror" | "law" | "receipt" | "nostalgia";

export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker?: string;
  shot_index?: number;
}

export interface GullakLightTokens {
  key: string;
  ambient: string;
  rim: string;
  shadow: string;
  fog: string;
}

export interface GullakPalette {
  ink: string;
  highlight: string;
  accent: string;
  paper: string;
  [key: string]: string;
}

export interface GullakLayer {
  id: string;
  plane?: GullakPlaneName | string;
  /** `proc:<plane>:<theme>` renders a procedural SVG plane; URLs render via <Img>. */
  asset: string;
  parallax_depth: number;
  /** Optional slow drift amount (px) applied as a sine wobble. */
  drift?: number;
  /** Legacy alias for drift (compatibility with 2d-chaipter blocks). */
  x_drift?: number;
  z?: number;
  base_scale?: number;
  blur_px?: number;
}

export interface GullakAnchor {
  /** Horizontal anchor as fraction of frame width (0..1). */
  x: number;
  /** Vertical anchor as fraction of frame height (0..1) — feet line. */
  y: number;
}

export type GullakHandProp =
  | "appraisal_paper"
  | "white_envelope"
  | "offer_letter"
  | "envelope"
  | "paper"
  | "chai_cup";

export interface GullakActor {
  cast_id: string;
  expression: GullakExpression;
  action: string;
  facing: "left" | "right" | "camera" | string;
  anchor: GullakAnchor;
  layer_depth?: number;
  talk?: boolean;
  scale?: number;
  /** Eye-gaze target: "camera" | "left" | "right" | another cast_id. */
  look_at?: string;
  /**
   * Explicit per-actor held prop (preferred spelling): "appraisal_paper" |
   * "white_envelope" | "offer_letter" | legacy "envelope" / "paper" / "chai_cup".
   * Only the named actor holds it — never inferred from shot.props at runtime.
   */
  prop?: GullakHandProp | string;
  /** Legacy alias for `prop` (kept for director-built blueprints). */
  hand_prop?: GullakHandProp | string;
}

export interface GullakExpressionBeat {
  at_pct: number;
  expression: GullakExpression;
}

export interface GullakCastMember {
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

export interface GullakTopCardSpec {
  text?: string;
  highlight?: string;
  variant?: GullakTopCardVariant;
  /** True when an editorial label condenses/translates the spoken line (skips spoken-token receipt check). */
  editorial?: boolean;
}

export interface GullakShotFx {
  flash_at_start?: boolean;
  impact_kick?: boolean;
  zoom_punch?: boolean;
  rain?: boolean;
  fog?: boolean;
}

export interface GullakCameraSpec {
  preset: GullakCameraPreset;
  direction?: number;
  intensity?: number;
  framing_preset?: GullakFramingPreset | string;
}

export interface GullakShot {
  id: string;
  index: number;
  a: number;
  b: number;
  start_sec: number;
  end_sec: number;
  trigger_word_index: number;
  set_id: string;
  light: string;
  camera_preset: GullakCameraPreset;
  camera?: GullakCameraSpec;
  /** Optional 2D framing preset (wide_2shot / closeup_*); zoom/pans plate + cast together. */
  framing_preset?: GullakFramingPreset | string;
  /** Alias for `framing_preset` written by hand-authored blueprints (e.g. Law #8 demo). */
  framing?: GullakFramingPreset | string;
  /**
   * Optional illustrated 2D background plate (public/-relative path or URL),
   * rendered via <Img src={staticFile(...)} /> behind the cast. Omit to fall
   * back to the procedural SVG planes.
   */
  background_image?: string;
  /** Camel-case alias accepted from hand-authored blueprints. */
  backgroundImage?: string;
  layers: GullakLayer[];
  actors: GullakActor[];
  /** Alias for `actors` in hand-authored blueprints. */
  cast?: GullakActor[];
  props?: string[];
  expression_sequence?: GullakExpressionBeat[];
  top_card?: GullakTopCardSpec | null;
  fx?: GullakShotFx;
  beat_text?: string;
  on_screen_text?: string;
}

export interface DirectorScore {
  light: string;
  texture: string;
  depth: string;
  motion: string;
  effects: string;
  sound: string;
}

/** Overlay configs are fully decoupled from shot/camera state. */
export interface GullakTopCardConfig {
  enabled: boolean;
  position: "top" | "center" | "bottom";
  topPct: number;
  variant: GullakTopCardVariant;
  fontFamily: string;
  fontSize: number;
  accent: string;
  backgroundColor: string;
  textColor: string;
  borderColor: string;
  maxWords: number;
  showIndex: boolean;
}

export interface GullakCaptionConfig {
  enabled: boolean;
  position: "bottom" | "middle" | "top";
  bottomPct: number;
  style: "pill" | "bold" | "karaoke" | "minimal";
  fontSize: number;
  highlightColor: string;
  fontFamily: string;
  wordsPerLine: number;
  uppercase: boolean;
  outlineWidth: number;
}

export interface GullakFxConfig {
  vignette: boolean;
  filmGrain: boolean;
  zoomPunch: boolean;
  flashOnCuts: boolean;
  impactShake: boolean;
  dustMotes: boolean;
  rain: boolean;
  fog: boolean;
}

export interface GullakBlueprint {
  schema_version: string;
  engine: string;
  title: string;
  variant: GullakVariant;
  channel?: string;
  visual_style?: string;
  visual_render_mode?: string;
  aspect: GullakAspect;
  width: number;
  height: number;
  fps: number;
  total_frames: number;
  duration_sec: number;
  cast: GullakCastMember[];
  shots: GullakShot[];
  /** Optional voiceover path (public-dir relative or http/data URL) played via Remotion <Audio>. */
  audio?: string;
  topCardConfig?: Partial<GullakTopCardConfig>;
  captionConfig?: Partial<GullakCaptionConfig>;
  fxConfig?: Partial<GullakFxConfig>;
  words?: WordTiming[];
  director_score?: DirectorScore;
  meta?: Record<string, unknown>;
}

/**
 * Remotion composition props. Type alias (not interface) so Remotion's
 * `Composition` generic constraint `Record<string, unknown>` is satisfied.
 */
export type Gullak2DProps = {
  blueprint: GullakBlueprint;
  /** Optional audio override (public-dir relative or http/data URL). Wins over blueprint.audio. */
  audio?: string;
  words?: WordTiming[];
  topCardConfig?: Partial<GullakTopCardConfig>;
  captionConfig?: Partial<GullakCaptionConfig>;
  fxConfig?: Partial<GullakFxConfig>;
  /** Preview-only helper strip for L3 shot review; off in final renders. */
  showDirectorStrip?: boolean;
  renderQuality?: string;
};

export interface CameraRigTransform {
  scale: number;
  translateXpct: number;
  translateYpct: number;
  rotateDeg: number;
  blurPx: number;
  /**
   * Motion-only component (framing excluded) for per-layer depth parallax.
   * The outer CameraRig applies the full transform uniformly so framing
   * closeups keep plate + cast anchored together; depth offsets must only
   * ever use this motion component, never the framing zoom/pan.
   */
  parallaxScale?: number;
  parallaxTranslateXpct?: number;
  parallaxTranslateYpct?: number;
}
