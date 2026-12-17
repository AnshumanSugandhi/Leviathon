import * as THREE from "three";

export interface WordTiming {
  w: string;
  s: number;
  e: number;
  speaker?: string;
  shot_index?: number;
}

export type OutfitStyle = "tshirt" | "shirt" | "coat" | "hoodie";
export type HairStyle = "none" | "short" | "messy" | "slick" | "bun" | "long" | "curly" | "bald";

export interface CastMember {
  id: string;
  name?: string;
  role: string;
  outfit_style?: OutfitStyle | string;
  outfit_color: string;
  accent_color?: string;
  hair_style?: HairStyle | string;
  hair_color?: string;
  hat: string;
  accessories?: string[];
  voice_id?: string;
  scale: number;
}

export interface ShotActor {
  cast_id: string;
  anchor: string;
  expression: string;
  action: string;
  actions?: string[];
  facing: string;
}

export type VisualStyle =
  | "card_3d"
  | "pov_toon_3d"
  | "roundfolk_3d"
  | "deadlock_2d"
  | "chat_story"
  | "versus_split"
  | "evidence_board"
  | "creator_motion";

export type LightingMode = "normal" | "dim_amber" | "blackout_flashlight" | "red_alert";
export type PovAction =
  | "none"
  | "hold_flashlight"
  | "hold_phone"
  | "hold_radio"
  | "grab_handle"
  | "reach_out";
export type SpeakerRole = "partner" | "protagonist" | "radio" | "narrator";

/** Sprint 1: named camera keyframe rigs, interpolated start->end across the shot's [a, b] progress. */
export type CameraMove =
  | "static"
  | "prop_pullback"
  | "ots_sparring"
  | "punch_in"
  | "parallax_track"
  | "iso_sweep";

/** Sprint 1: top-half floating dark-glass proof cards rendered in the upper third of 9:16. */
export type CardVariant = "chat" | "email" | "law";

export interface CardSpec {
  variant: CardVariant;
  title: string;
  subtitle?: string;
  body: string;
  badge?: string;
  accent?: string;
}

/** Sprint 2: parametric canvas-textured 3D hero props rendered as 3D hero objects in shots. */
export type HeroPropType =
  | "smartphone"
  | "document_slab"
  | "impact_blocks"
  | "clock_pie"
  | "cash_tube";

/** Sprint 3: modular stage archetypes driven by `stage_config` on a shot. */
export type StageArchetype =
  | "reskinnable_room"
  | "transit_strip"
  | "iso_minimap"
  | "metaphor_void";

/**
 * MP3: office dressing mood. "day" = bright daytime dressing (sunlit window, crisp key + soft fill),
 * "evening" = moody lamp-lit dressing (slate walls, night skyline, warm desk-lamp pool).
 */
export type OfficeMood = "day" | "evening";

export type StagePalette =
  | "office"
  | "office_evening"
  | "courtroom"
  | "cafe"
  | "home"
  | "dark_thriller"
  | "golden";

export interface StageConfig {
  archetype: StageArchetype;
  palette?: StagePalette;
  accent?: string;
  wall_text?: string;
  speed?: number;
  /** MP3: office day/evening mood. Wins over `palette` when both name an office palette. */
  mood?: OfficeMood;
}

/** Result of building a modular stage: the group plus an imperative per-frame update and full dispose. */
export interface StageArchetypeResult {
  group: THREE.Group;
  update(localFrame: number, fps: number): void;
  dispose(): void;
}

export interface HeroPropSpec {
  type: HeroPropType;
  title?: string;
  value?: string;
  subtitle?: string;
  accent?: string;
  progress?: number;
  count?: number;
  position?: [number, number, number];
  scale?: number;
  /**
   * MP3 (renderer-only, never persisted): yaw in radians that points the prop's face at the shot
   * camera. EpisodePlayer resolves it from the camera rig; a blueprint never carries it.
   */
  yaw?: number;
}

export interface HeroProp {
  group: THREE.Group;
  update(localFrame: number, fps: number): void;
  dispose(): void;
}

export interface HudStatusPill {
  text: string;
  tone: "red" | "amber" | "cyan";
}

export interface OpeningVoteCard {
  part_label: string;
  winning_choice: string;
  duration_sec: number;
}

export interface EndingPollCard {
  prompt: string;
  option_a: string;
  option_b: string;
  footer: string;
  duration_sec: number;
}

export interface HudConfig {
  enabled: boolean;
  countdown_label: string;
  countdown_start_seconds: number;
  status_pill?: HudStatusPill | null;
  opening_vote_card?: OpeningVoteCard | null;
  ending_poll_card?: EndingPollCard | null;
}

export interface HudBadge {
  label: string;
  value_text?: string;
  from?: number;
  to?: number;
  prefix?: string;
  suffix?: string;
  tone?: "good" | "bad" | "gold" | "info";
}

export type VisualInsertType = "whatsapp_chat" | "notification" | "checklist_card" | "law_card";

export type TextAnimation = "typewriter" | "bold_bounce" | "hype_pop" | "glitch" | "fade_slide" | "none";
export type TextPosition = "top" | "center";

export interface VisualInsert {
  type: VisualInsertType;
  title: string;
  sender?: string;
  lines: string[];
  start_offset_s: number;
  duration_s: number;
}

export interface ShotSpec {
  id: string;
  a: number;
  b: number;
  set_id: string;
  visual_style?: VisualStyle | string;
  light: "day" | "golden" | "night";
  camera_preset: string;
  camera_roll_deg: number;
  dof_blur_px: number;
  xfade: boolean;
  flash_at_start: boolean;
  impact_kick: boolean;
  foreground_prop: string;
  props?: string[];
  crowd_mode: string;
  actors: ShotActor[];
  /**
   * Optional per-character expression map, keyed by cast id (or character name). Each visible
   * character resolves their face from this map FIRST, independently of the speaker/listener
   * fields. Additive: blueprints without it render exactly as before.
   */
  char_expressions?: Record<string, string>;
  sfx: string[];
  beat_note: string;
  hud_badge?: HudBadge | null;
  /** Per-shot kinetic on-screen headline card (renders even on silent shots with 0 words). */
  on_screen_text?: string;
  text_animation?: TextAnimation | string;
  text_position?: TextPosition | "top" | "center";
  /** 2D Frames mode: still image for this shot, relative to Remotion's public/ (set by backend). */
  frame_src?: string | null;
  lighting_mode?: LightingMode;
  pov_action?: PovAction;
  camera_shake?: number;
  speaker_role?: SpeakerRole;
  set_sign_text?: string;
  visual_insert?: VisualInsert;
  scene_direction?: SceneDirection;
  /** Sprint 1: camera keyframe rig preset; defaults to "static" when omitted. */
  camera_move?: CameraMove | string;
  /** Sprint 1: top-half floating proof card (chat / email / law). Renders in the upper third of 9:16. */
  ui_card?: CardSpec | null;
  /** Sprint 2: parametric canvas-textured 3D hero prop rendered as a mid-foreground 3D object. */
  hero_prop?: HeroPropSpec | null;
  /** Sprint 3: optional modular stage archetype config (reskinnable room, transit strip, iso minimap, metaphor void). */
  stage_config?: StageConfig | null;
}

/** Per-shot kinetic on-screen headline card (renders even on silent shots with 0 words). */
export type Shot = ShotSpec;

export interface SceneDirection {
  set?: string;
  props?: string[];
  lighting?: "normal" | "spotlight" | "dramatic_dim";
  blocking?: "two_shot" | "solo_focus" | "foreground_bg_blur";
  character_poses?: Record<string, { pose?: string; expression?: string }>;
}

export interface DirectorScore {
  light: string;
  texture: string;
  depth: string;
  motion: string;
  effects: string;
  sound: string;
}

/** Public episode formats. "16:10" is internal-only (procedural prop previews). */
export type AspectRatio = "9:16" | "16:9" | "1:1";
export type EpisodeAspect = AspectRatio | "16:10";

export const ASPECT_DIMENSIONS: Record<EpisodeAspect, { width: number; height: number }> = {
  "9:16": { width: 1080, height: 1920 },
  "16:9": { width: 1920, height: 1080 },
  "1:1": { width: 1080, height: 1080 },
  "16:10": { width: 1280, height: 800 },
};

/** Resolve any incoming aspect value to a supported format, defaulting to vertical Shorts. */
export function normalizeAspectRatio(value?: string | null): AspectRatio {
  return value === "16:9" || value === "1:1" ? value : "9:16";
}

export function dimensionsForAspect(value?: string | null): { width: number; height: number } {
  if (value === "16:9" || value === "1:1" || value === "16:10") return ASPECT_DIMENSIONS[value];
  return ASPECT_DIMENSIONS["9:16"];
}

/** MP3: ChupChaap's dressed office is lamp-lit at night by default. */
export const DEFAULT_OFFICE_MOOD: OfficeMood = "evening";

/** Clamp any incoming value to a supported office mood ("day" | "evening"). */
export function normalizeOfficeMood(
  value?: string | null,
  fallback: OfficeMood = DEFAULT_OFFICE_MOOD,
): OfficeMood {
  const v = String(value || "").trim().toLowerCase();
  return v === "day" || v === "evening" ? v : fallback;
}

export interface EpisodeBlueprint {
  title: string;
  set_id: string;
  style?: string;
  visual_style?: VisualStyle | string;
  /**
   * MP3: office Day/Evening dressing for every office set in the episode. Persisted on the
   * blueprint so re-directing or re-rendering keeps the chosen palette. Defaults to "evening"
   * (ChupChaap's lamp-lit look); non-office sets ignore it.
   */
  office_mood?: OfficeMood;
  show_character_labels?: boolean;
  fps: number;
  total_frames: number;
  aspect: EpisodeAspect;
  cast: CastMember[];
  shots: ShotSpec[];
  director_score?: DirectorScore;
  hud_config?: HudConfig | null;
}

export type CaptionPosition = "bottom" | "middle" | "top";
export type CaptionStyle = "pill" | "bold" | "karaoke" | "minimal";

/** Burned-in caption styling, editable from the Frame Editor without re-running Layers 1-2. */
export interface CaptionConfig {
  enabled?: boolean;
  position: CaptionPosition;
  /** Vertical inset in % of frame height (bottom offset for "bottom", top offset for "top"/"middle"). */
  bottomPct?: number;
  style: CaptionStyle;
  fontSize: number;
  highlightColor: string;
  /** PeakCut caption face; must match a family declared in EpisodePlayer's FONT_FILES. */
  fontFamily: string;
  /** Max words rendered per caption chunk (1-4). */
  wordsPerLine: number;
  uppercase: boolean;
  /** Text stroke width in px around each caption word (0-10). */
  outlineWidth: number;
}

/** Post effects driven purely by frame number, so renders stay deterministic. */
export interface FxConfig {
  vignette: boolean;
  filmGrain: boolean;
  zoomPunch: boolean;
  flashOnCuts: boolean;
  impactShake: boolean;
  /** Phase B: master toggle for the HUD badge overlay (upper-third motion card). Defaults true. */
  showHudBadges?: boolean;
  /** Phase B: master toggle for the Nafay style overlay (chat_story / versus_split / evidence_board / creator_motion). Defaults true. */
  showStyleOverlay?: boolean;
  /** Phase B: master toggle for the timed 2D visual-insert overlay (WhatsApp chat, notification, checklist, law card). Defaults true. */
  showVisualInserts?: boolean;
}

export const DEFAULT_CAPTION_CONFIG: CaptionConfig = {
  enabled: true,
  position: "bottom",
  bottomPct: 15,
  style: "pill",
  fontSize: 52,
  highlightColor: "#FACC15",
  fontFamily: "Poppins ExtraBold",
  wordsPerLine: 3,
  uppercase: true,
  outlineWidth: 4,
};

export const DEFAULT_FX_CONFIG: FxConfig = {
  vignette: false,
  filmGrain: false,
  zoomPunch: false,
  flashOnCuts: false,
  impactShake: true,
  showHudBadges: true,
  showStyleOverlay: true,
  showVisualInserts: true,
};

/**
 * Phase B: External UI Overlay Layer config for the top-half proof/HUD cards (TopCard,
 * HudBadgeOverlay, StyleOverlayLayer cards). All fields optional — when the whole config is
 * omitted the player renders the exact pre-Phase-B look: enabled, top 9%, width 88%, opacity 1.
 */
export interface TopCardConfig {
  /** Master toggle: hide every top-of-frame card cleanly (TopCard + HUD badge + style cards). */
  enabled?: boolean;
  /** Vertical anchor of the card in % of frame height (replaces the hardcoded 9%). Clamped 4–35. */
  topPct?: number;
  /** Card width in % of frame width (replaces the hardcoded 88%). Clamped 60–94. */
  widthPct?: number;
  /** Layer opacity multiplier 0.5–1.0 applied on top of the entrance/exit spring opacity. */
  opacity?: number;
}

export const DEFAULT_TOP_CARD_CONFIG: Required<TopCardConfig> = {
  enabled: true,
  topPct: 9,
  widthPct: 88,
  opacity: 1,
};

/** Clamp helper so out-of-range slider input can never push cards off the 9:16 frame. */
export function clampTopCardConfig(config?: Partial<TopCardConfig> | null): Required<TopCardConfig> {
  const c = config || {};
  const num = (v: unknown, fallback: number) =>
    typeof v === "number" && Number.isFinite(v) ? v : fallback;
  return {
    enabled: typeof c.enabled === "boolean" ? c.enabled : DEFAULT_TOP_CARD_CONFIG.enabled,
    topPct: Math.max(4, Math.min(35, num(c.topPct, DEFAULT_TOP_CARD_CONFIG.topPct))),
    widthPct: Math.max(60, Math.min(94, num(c.widthPct, DEFAULT_TOP_CARD_CONFIG.widthPct))),
    opacity: Math.max(0.5, Math.min(1, num(c.opacity, DEFAULT_TOP_CARD_CONFIG.opacity))),
  };
}

// Type alias (not interface) so Remotion's `Composition` generic constraint
// `Record<string, unknown>` is satisfied without losing prop typing.
export type EpisodeProps = {
  blueprint: EpisodeBlueprint;
  /** Episode format ("9:16" Shorts default, "16:9" long-form, "1:1" square). Falls back to blueprint.aspect. */
  aspectRatio?: AspectRatio;
  words: WordTiming[];
  captionConfig?: Partial<CaptionConfig>;
  fxConfig?: Partial<FxConfig>;
  /** Phase B: External UI Overlay Layer config for the top-of-frame card stack. */
  topCardConfig?: Partial<TopCardConfig>;
  /**
   * Render quality from the backend ("draft" | "hd"). `--scale` shrinks the output pixels but
   * Remotion's `useVideoConfig()` still reports the composition size, so this prop is the only
   * reliable signal that lets the player drop expensive shadow resolution for draft renders.
   */
  render_quality?: string;
  /** Visual mode from the backend ("3d_cartoon" | "2d_frames"); selects the composition, not the player. */
  visualRenderMode?: string;
  /** Backend job id; 2D frame stills live under public/jobs/{jobId}/frames/. */
  jobId?: string;
};