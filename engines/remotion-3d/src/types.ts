export interface WordTiming {
  w: string;
  s: number;
  e: number;
}

export interface CastMember {
  id: string;
  role: string;
  outfit_color: string;
  hat: string;
  scale: number;
}

export interface ShotActor {
  cast_id: string;
  anchor: string;
  expression: string;
  action: string;
  facing: string;
}

export interface ShotSpec {
  id: string;
  a: number;
  b: number;
  set_id: string;
  light: "day" | "golden";
  camera_preset: string;
  camera_roll_deg: number;
  dof_blur_px: number;
  xfade: boolean;
  flash_at_start: boolean;
  impact_kick: boolean;
  foreground_prop: string;
  crowd_mode: string;
  actors: ShotActor[];
  sfx: string[];
  beat_note: string;
}

export interface EpisodeBlueprint {
  title: string;
  set_id: string;
  fps: number;
  total_frames: number;
  aspect: "9:16" | "16:9" | "1:1";
  cast: CastMember[];
  shots: ShotSpec[];
}

// Type alias (not interface) so Remotion's `Composition` generic constraint
// `Record<string, unknown>` is satisfied without losing prop typing.
export type EpisodeProps = {
  blueprint: EpisodeBlueprint;
  words: WordTiming[];
};
