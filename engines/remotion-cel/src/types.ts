export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker?: string;
  shot_index?: number;
}

export interface CelScene {
  id: string;
  trigger_word_index: number;
  start_sec: number;
  end_sec: number;
  set_id: string;
  visual_style: string;
  light: string;
  camera_preset: string;
  camera_roll_deg: number;
  dof_blur_px: number;
  flash_at_start: boolean;
  impact_kick: boolean;
  lighting_mode: string;
  pov_action: string;
  actors: CelActor[];
  props?: string[];
  on_screen_text?: string;
  text_animation?: string;
  text_position?: string;
  caption_style?: CelCaptionStyle;
  hero_prop?: HeroPropSpec;
}

export interface CelActor {
  cast_id: string;
  anchor: string;
  expression: string;
  action: string;
  actions?: string[];
  facing: string;
  pov_action?: string;
}

export interface CelCaptionStyle {
  font_family: string;
  font_weight: string;
  font_size_px: number;
  color: string;
  stroke_color: string;
  stroke_width: number;
  animation: string;
  glitch_intensity?: number;
}

export interface HeroPropSpec {
  type: string;
  title?: string;
  value?: string;
  subtitle?: string;
  accent?: string;
  progress?: number;
  count?: number;
  position?: [number, number, number];
  scale?: number;
}

export interface CastMember {
  id: string;
  name?: string;
  role: string;
  outfit_style: string;
  outfit_color: string;
  accent_color?: string;
  hair_style: string;
  hair_color: string;
  accessories?: string[];
  voice_id?: string;
  scale: number;
}

export interface DirectorScore {
  light: string;
  texture: string;
  depth: string;
  motion: string;
  effects: string;
  sound: string;
}

// Type alias (not interface) so Remotion's `Composition` generic constraint
// `Record<string, unknown>` is satisfied without losing prop typing.
export type CelAnimeProps = {
  title: string;
  set_id: string;
  style: string;
  visual_style: string;
  visual_render_mode: string;
  fps: number;
  total_frames: number;
  aspect: string;
  cast: CastMember[];
  shots: CelScene[];
  director_score: DirectorScore;
  words: WordTiming[];
};