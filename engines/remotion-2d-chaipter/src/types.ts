export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker?: string;
  shot_index?: number;
}

export interface ChaipterScene {
  id: string;
  trigger_word_index: number;
  start_sec: number;
  end_sec: number;
  set_id: string;
  visual_style: string;
  light: string;
  camera_preset: string;
  layers: ParallaxLayer[];
  actors: SceneActor[];
  on_screen_text?: string;
  text_animation?: string;
  text_position?: string;
  caption_style?: CaptionStyle;
}

export interface ParallaxLayer {
  id: string;
  asset: string;
  parallax_depth: number;
  x_drift: number;
}

export interface SceneActor {
  cast_id: string;
  layer: number;
  expression: string;
  action: string;
  facing: string;
}

export interface CaptionStyle {
  font_family: string;
  font_weight: string;
  font_size_px: number;
  color: string;
  stroke_color: string;
  stroke_width: number;
  animation: string;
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
export type Chaipter2DProps = {
  title: string;
  set_id: string;
  style: string;
  visual_style: string;
  visual_render_mode: string;
  fps: number;
  total_frames: number;
  aspect: string;
  cast: CastMember[];
  shots: ChaipterScene[];
  director_score: DirectorScore;
  words: WordTiming[];
};