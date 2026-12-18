/**
 * Typed mirror of the verbatim `gullak_2d/v1` blueprint
 * (`lab/morning_batch/chupchaap_law08_gullak_demo.json`, copied to
 * `src/law08_blueprint.json`). The cartoon_3d engine consumes the SAME episode
 * data as the gullak_2d comparison render — only the render mode differs.
 */

export type Law08Expression =
  | "calm"
  | "smug"
  | "stern"
  | "composed"
  | "shocked"
  | "dread"
  | "angry"
  | "warm"
  | "whisper";

export type Law08FramingPreset = "wide_2shot" | "closeup_left" | "closeup_right" | "closeup_center";

export type Law08CameraPreset =
  | "establishing_hold"
  | "parallax_pan"
  | "slow_dread_push"
  | "handheld_tension"
  | "whip_cut";

/** Hand-held props the blueprint may attach to an actor (code-built only). */
export type Law08HandProp =
  | "appraisal_paper"
  | "white_envelope"
  | "offer_letter"
  | "resignation_letter"
  | "chai_cup"
  | "law_book";

export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker: string;
  shot_index: number;
}

export interface CastMember {
  id: string;
  name: string;
  role: string;
  outfit_style: string;
  outfit_color: string;
  accent_color: string;
  hair_style: string;
  hair_color: string;
  accessories: string[];
  skin_color: string;
  voice_id: string;
  scale: number;
}

export interface ActorAnchor {
  x: number;
  y: number;
}

export interface ShotActor {
  cast_id: string;
  expression: Law08Expression;
  action: string;
  facing: string;
  anchor: ActorAnchor;
  layer_depth: number;
  talk: boolean;
  scale: number;
  prop?: string;
  hand_prop?: string;
}

export interface TopCardSpec {
  text: string;
  highlight: string;
  variant: "law" | "receipt" | "nostalgia" | "horror";
  editorial: boolean;
}

export interface ExpressionBeat {
  at_pct: number;
  expression: Law08Expression;
}

export interface ShotFx {
  flash_at_start: boolean;
  impact_kick: boolean;
  zoom_punch: boolean;
  rain: boolean;
  fog: boolean;
}

export type Law08ShotFx = ShotFx;

export interface Law08Shot {
  id: string;
  index: number;
  a: number;
  b: number;
  start_sec: number;
  end_sec: number;
  trigger_word_index: number;
  set_id: string;
  light: string;
  camera_preset: Law08CameraPreset;
  camera: { preset: Law08CameraPreset; direction: number; intensity: number };
  layers?: unknown[];
  actors: ShotActor[];
  props: string[];
  expression_sequence: ExpressionBeat[];
  top_card: TopCardSpec | null;
  fx: ShotFx;
  beat_text: string;
  background_image?: string;
  framing?: string;
  framing_preset?: string;
}

export interface Law08TopCardConfig {
  enabled: boolean;
  position: string;
  topPct: number;
  variant: string;
  fontFamily: string;
  fontSize: number;
  accent: string;
  backgroundColor: string;
  textColor: string;
  borderColor: string;
  maxWords: number;
  showIndex: boolean;
}

export interface Law08CaptionConfig {
  enabled: boolean;
  position: string;
  bottomPct: number;
  style: string;
  fontSize: number;
  highlightColor: string;
  fontFamily: string;
  wordsPerLine: number;
  uppercase: boolean;
  outlineWidth: number;
}

export interface Law08FxConfig {
  vignette: boolean;
  filmGrain: boolean;
  zoomPunch: boolean;
  flashOnCuts: boolean;
  impactShake: boolean;
  dustMotes: boolean;
  rain: boolean;
  fog: boolean;
}

export interface Law08Blueprint {
  schema_version: string;
  engine: string;
  title: string;
  variant: string;
  channel: string;
  visual_style: string;
  visual_render_mode: string;
  aspect: string;
  width: number;
  height: number;
  fps: number;
  total_frames: number;
  duration_sec: number;
  audio: string;
  cast: CastMember[];
  shots: Law08Shot[];
  topCardConfig: Law08TopCardConfig;
  captionConfig: Law08CaptionConfig;
  fxConfig: Law08FxConfig;
  words: WordTiming[];
  director_score: Record<string, string>;
  meta: Record<string, unknown>;
}

export interface Cartoon3DProps {
  /** Optional audio override; defaults to the bundled Viraj VO track. */
  audio?: string;
}