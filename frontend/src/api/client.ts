export type ChannelId = "chupchaap" | "deadlock" | "chitraverse" | "clipper";
/** Visual render mode (distinct from the worker `render_mode`: auto/local/kaggle/colab). */
export type VisualRenderMode = "3d_cartoon" | "2d_frames";
export type ActiveChannel = "all" | ChannelId;

export interface ChannelKeyStatus {
  provider: string;
  label: string;
  configured: boolean;
  length: number;
}

export interface ChannelPreset {
  label: string;
  engine: string;
  default_set?: string;
  default_layout?: string;
  default_font: string;
  default_voices?: Record<string, string>;
  api_keys?: Record<string, ChannelKeyStatus>;
}

export type ChannelPresetsMap = Record<ChannelId, ChannelPreset>;

export interface SkillItem {
  id: string;
  name: string;
  category: string;
  category_label: string;
  badge: string;
  desc: string;
  layers: string[];
  captions: boolean;
  visual_engine: string;
  source: string;
}

export interface LayerState {
  status?: string;
  model?: string;
  engine?: string;
  scale?: number;
  quality?: string;
  duration?: number;
  skills?: string[];
  [k: string]: unknown;
}

export interface HookOption {
  hook: string;
  angle: string;
  visual_hook: string;
  score: number;
  why_it_works: string;
}

export interface ScoredHook {
  hook: string;
  text?: string;
  formula: string;
  formula_id?: string;
  angle?: string;
  visual_hook?: string;
  why_it_works?: string;
  score: number;
  score_out_of_10?: number;
  scroll_stop?: number;
  three_second_clarity?: number;
  spoken_punch?: number;
  scores?: {
    scroll_stop: number;
    three_second_clarity: number;
    clarity_3s?: number;
    spoken_punch: number;
  };
}

export interface HumanizeCheck {
  id?: string;
  key?: string;
  name?: string;
  label?: string;
  score: number;
  max_score?: number;
  findings?: string[];
}

export interface HumanizeFlaggedDetail {
  line_index?: number;
  index?: number;
  line?: number;
  text: string;
  issues?: string[];
  checks?: string[];
}

export interface HumanizeResult {
  score: number;
  checks: HumanizeCheck[];
  flagged_lines: string[];
  flagged_details?: HumanizeFlaggedDetail[];
  humanized_script: string;
  romanized_hindi_words?: string[];
}

export type ScriptStyle = "witty" | "closed_loop" | "open_loop" | "dark_thriller";

export interface TtsScriptResult {
  job_id: string;
  channel_id: string;
  title?: string;
  script_style: ScriptStyle | string;
  cta_template?: string;
  resolved_cta?: string;
  episode_number?: number | null;
  next_number?: number | null;
  scene_count?: number;
  speakers?: Array<{ id: string; name: string }>;
  single_speaker_text: string;
  multi_speaker_text: string;
  two_speaker_text?: string;
  max_speakers?: number;
  style_prompt: string;
  cached?: boolean;
  used_fallback?: boolean;
  conversion_error?: string;
  lines?: Array<{
    index: number;
    scene_index?: number;
    speaker: string;
    speaker_name: string;
    text: string;
    romanized_words?: string[];
  }>;
}

export interface StoryboardScene {
  chapter: string;
  speaker: string;
  voiceover: string;
  expr: string;
  action: string;
  light: string;
  prompt: string;
  duration: number;
  visual?: string;
  visual_prompt?: string;
  visual_description?: string;
  setId?: string;
  image_prompt?: string;
  visual_insert?: VisualInsert;
  scene_direction?: SceneDirection;
}

export interface ScriptData {
  title: string;
  description?: string;
  hashtags?: string[];
  thumbnail_prompt?: string;
  thumbnail_text?: string;
  hook_text?: string;
  script_style?: string;
  cta_template?: string;
  resolved_cta?: string;
  episode_number?: number | null;
  next_number?: number | null;
  scenes: StoryboardScene[];
}

export interface VoiceoverScene {
  scene: number;
  speaker: string;
  emotion: string;
  path: string;
  duration: number;
  audio_url: string;
  filename?: string;
  text?: string;
  start_s?: number;
  end_s?: number;
  provider?: string;
  engine?: string;
}

export interface BlueprintActor {
  cast_id: string;
  anchor: string;
  expression: string;
  action: string;
  actions?: string[];
  facing?: string;
}

export interface BlueprintHudBadge {
  label: string;
  value_text?: string;
  from?: number;
  to?: number;
  prefix?: string;
  suffix?: string;
  tone?: "good" | "bad" | "gold" | "info";
}

/** New styles are explicit while existing/custom backend style IDs remain valid. */
export type VisualStyle = "card_3d" | "pov_toon_3d" | (string & {});
export type LightingMode = "normal" | "dim_amber" | "blackout_flashlight" | "red_alert";
export type PovAction = "none" | "hold_flashlight" | "hold_phone" | "hold_radio" | "grab_handle" | "reach_out";
export type SpeakerRole = "partner" | "protagonist" | "radio" | "narrator";
export type EpisodeHudTone = "red" | "amber" | "cyan";

export interface EpisodeHudStatusPill {
  text: string;
  tone: EpisodeHudTone;
}

export interface EpisodeOpeningVoteCard {
  part_label: string;
  winning_choice: string;
  duration_sec: number;
}

export interface EpisodeEndingPollCard {
  prompt: string;
  option_a: string;
  option_b: string;
  footer: string;
  duration_sec: number;
}

export interface EpisodeHudConfig {
  enabled: boolean;
  countdown_label: string;
  countdown_start_seconds: number;
  status_pill?: EpisodeHudStatusPill | null;
  opening_vote_card?: EpisodeOpeningVoteCard | null;
  ending_poll_card?: EpisodeEndingPollCard | null;
}

export interface BlueprintShot {
  id: string;
  a: number;
  b: number;
  /** Manual timing overrides from the Shot Inspector (seconds, 30fps frames). */
  start_sec?: number;
  end_sec?: number;
  start_frame?: number;
  end_frame?: number;
  set_id?: string;
  light: string;
  camera_preset: string;
  camera_move?: string;
  camera_roll_deg?: number;
  dof_blur_px?: number;
  xfade?: boolean;
  flash_at_start?: boolean;
  impact_kick?: boolean;
  foreground_prop?: string;
  props?: string[];
  crowd_mode?: string;
  visual_style?: VisualStyle;
  lighting_mode?: LightingMode;
  pov_action?: PovAction;
  /** Normalized handheld camera shake intensity (0–1). */
  camera_shake?: number;
  speaker_role?: SpeakerRole;
  set_sign_text?: string;
  actors: BlueprintActor[];
  /** Optional per-character expression map (cast id/name -> preset). Wins over actor.expression. */
  char_expressions?: Record<string, string>;
  sfx?: string[];
  beat_note?: string;
  /** Per-shot kinetic on-screen headline (renders even on silent shots with 0 words). */
  on_screen_text?: string;
  text_animation?: string;
  text_position?: string;
  hud_badge?: BlueprintHudBadge | null;
  visual_insert?: VisualInsert;
  scene_direction?: SceneDirection;
  /** Scene ownership for scene-bound shots (backend stamps these). */
  scene_index?: number;
  speaker?: string;
  dialogue?: string;
  text?: string;
  /** 2D Frames mode: backend-stamped still path for this shot ("jobs/{jobId}/frames/..."). */
  frame_src?: string | null;
  /** Sprint 1: top-half floating proof card (chat / email / law). Renders in the upper third of 9:16. */
  ui_card?: { variant: "chat" | "email" | "law"; badge?: string; title?: string; subtitle?: string; body?: string; accent?: string } | null;
  /** Sprint 2: parametric canvas-textured 3D hero prop rendered as a mid-foreground 3D object. */
  hero_prop?: { type: string; title?: string; value?: string; subtitle?: string; accent?: string; progress?: number; count?: number; position?: [number, number, number]; scale?: number } | null;
  /** Sprint 3: optional modular stage archetype config (reskinnable room, transit strip, iso minimap, metaphor void). */
  stage_config?: { archetype: string; palette?: string; accent?: string; wall_text?: string; speed?: number; mood?: "day" | "evening" } | null;
}

export type VisualInsertType = "whatsapp_chat" | "notification" | "checklist_card" | "law_card";

export interface VisualInsert {
  type: VisualInsertType;
  title: string;
  sender?: string;
  lines: string[];
  start_offset_s: number;
  duration_s: number;
}

export interface SceneDirection {
  set?: string;
  props?: string[];
  lighting?: "normal" | "spotlight" | "dramatic_dim";
  blocking?: "two_shot" | "solo_focus" | "foreground_bg_blur";
  character_poses?: Record<string, { pose?: string; expression?: string }>;
}

export interface BlueprintCastMember {
  id: string;
  name?: string;
  role: string;
  outfit_style?: string;
  outfit_color: string;
  accent_color?: string;
  hair_style?: string;
  hair_color?: string;
  hat?: string;
  accessories?: string[];
  voice_id?: string;
  scale?: number;
}

export interface DirectorScore {
  light: string;
  texture: string;
  depth: string;
  motion: string;
  effects: string;
  sound: string;
}

export interface CatalogSetItem {
  id: string;
  label: string;
  desc: string;
  anchors: string[];
  default_light: string;
  palette: string[];
  source: string;
  preview_url: string | null;
}

export interface CatalogCharacterItem {
  id: string;
  name: string;
  role: string;
  outfit_style?: string;
  outfit_color: string;
  accent_color?: string;
  hair_style?: string;
  hair_color?: string;
  accessories?: string[];
  accessory: string;
  hat: string;
  voice_id?: string;
  provider?: string;
  voice_name: string;
  style_prompt: string;
  default_voice_id: string;
  scale?: number;
  preview_url: string | null;
}

export interface CastMemberInput {
  id?: string;
  name: string;
  role: string;
  outfit_style: string;
  outfit_color: string;
  accent_color: string;
  hair_style: string;
  hair_color: string;
  accessories: string[];
  voice_id: string;
  provider?: string;
  voice_name: string;
  style_prompt: string;
  scale: number;
}

export interface CatalogActionItem {
  id: string;
  label: string;
  desc: string;
  engine_action: string;
  engine_expr: string;
  preview_url: string | null;
}

export interface CatalogStyleItem {
  id: string;
  label: string;
  desc: string;
  badge: string;
  preview_url: string | null;
}

export interface CatalogCameraItem {
  id: string;
  label: string;
  desc: string;
  preview_url: string | null;
}

export type PropAssetType = "glb" | "sprite" | "procedural";

/** A Remotion prop entry: 3D `.glb` model, 2D `.png`/`.svg` cutout, or built-in procedural geometry. */
export interface PropAssetItem {
  id: string;
  name: string;
  type: PropAssetType;
  url: string;
  defaultScale: number;
  /** True for engine-generated props that ship with the renderer and cannot be deleted. */
  builtIn?: boolean;
}

export interface VisualAssetCatalog {
  sets: CatalogSetItem[];
  characters: CatalogCharacterItem[];
  actions: CatalogActionItem[];
  styles: CatalogStyleItem[];
  cameras: CatalogCameraItem[];
  lighting_presets: string[];
  expressions: string[];
  default_director_score: DirectorScore;
}

export interface EpisodeBlueprint {
  title: string;
  set_id: string;
  /** Visual mode ("3d_cartoon" | "2d_frames"); 2d_frames renders via Deadlock2DShort. */
  visual_render_mode?: string;
  /** Legacy style ID retained for backwards compatibility. */
  style?: string;
  visual_style?: VisualStyle;
  hud_config?: EpisodeHudConfig;
  fps: number;
  total_frames: number;
  aspect?: string;
  cast: BlueprintCastMember[];
  shots: BlueprintShot[];
  director_score?: DirectorScore;
  /**
   * MP3: office Day/Evening dressing for the episode ("day" = sunlit office,
   * "evening" = slate walls + warm desk lamp). Defaults to "evening" (ChupChaap).
   */
  office_mood?: OfficeMood;
  _meta?: Record<string, unknown>;
}

/** MP3: office dressing moods. */
export type OfficeMood = "day" | "evening";
export const OFFICE_MOODS: OfficeMood[] = ["day", "evening"];
export const DEFAULT_OFFICE_MOOD: OfficeMood = "evening";

export interface AssetCatalog {
  sets: Record<string, { desc: string; anchors: string[]; default_light?: string }>;
  lighting_presets: string[];
  expressions: string[];
  actions: string[];
  camera_presets: string[];
  sfx_cues: string[];
  props?: string[];
}

export interface RenderStillShotOverrides {
  set_id?: string;
  camera_preset?: string;
  light?: string;
  props?: string[];
  visual_style?: VisualStyle;
  lighting_mode?: LightingMode;
  pov_action?: PovAction;
  camera_shake?: number;
  speaker_role?: SpeakerRole;
  set_sign_text?: string;
  [key: string]: unknown;
}

export interface RenderStillRequest {
  job_id?: string;
  shot_index?: number;
  frame?: number;
  set_id?: string;
  character_id?: string;
  cast?: BlueprintCastMember[] | string;
  action?: string;
  camera_preset?: string;
  light?: string;
  style?: string;
  visual_style?: VisualStyle;
  caption_text?: string;
  font?: string;
  scale?: number;
  props?: string[];
  director_score?: DirectorScore;
  lighting_mode?: LightingMode;
  pov_action?: PovAction;
  camera_shake?: number;
  speaker_role?: SpeakerRole;
  set_sign_text?: string;
  hud_config?: EpisodeHudConfig;
  shot_overrides?: RenderStillShotOverrides;
}

export interface PublishPack {
  youtube?: { title: string; description: string; tags: string[] };
  youtube_shorts?: { title: string; description: string; tags: string[]; hashtags: string[] };
  instagram?: { first_line: string; caption: string; hashtags: string[] };
  instagram_reels?: { first_line: string; caption: string; hashtags: string[]; audio_name: string; cover_text: string };
  pinned_comment?: string;
}

export interface JobClipInfo {
  filename: string;
  size_bytes?: number;
  duration?: number;
  width?: number;
  height?: number;
  has_audio?: boolean;
  normalized?: boolean;
}

export interface JobFrameInfo {
  filename: string;
  url: string;
  shot_id?: string | null;
  shot_index?: number | null;
}

export interface JobFramesResponse {
  ok: boolean;
  job_id: string;
  saved: string[];
  frames: JobFrameInfo[];
  count: number;
  visual_render_mode: string;
}

export interface JobBedResponse {
  ok: boolean;
  job_id: string;
  filename: string;
  url: string;
  visual_render_mode: string;
}

export interface ClipUploadResponse {
  ok: boolean;
  job_id: string;
  filename: string;
  path: string;
  size_bytes: number;
  duration: number;
  width: number;
  height: number;
  has_audio: boolean;
}

export interface Layer3StitchRequest {
  output_name?: string;
  /** Ordered uploaded-clip filenames to stitch (defaults to every uploaded clip). */
  filenames?: string[];
  clip_filenames?: string[];
  watermark_crop?: boolean;
  watermark_crop_pct?: number;
  burn_subtitles?: boolean;
  clip_audio_volume?: number;
  bgm_volume?: number;
  bgm_path?: string;
}

export interface Layer3StitchResponse {
  ok: boolean;
  job_id: string;
  stitched_file: string;
  stitched_path: string;
  duration: number;
  width: number;
  height: number;
  normalized_count: number;
  failed_clips: string[];
  video_url: string;
  final_video_url?: string;
  seo_unlocked?: boolean;
  publish_unlocked?: boolean;
}

export interface CustomVideoUploadResponse {
  ok: boolean;
  job_id: string;
  filename: string;
  path: string;
  duration: number;
  width: number;
  height: number;
  has_audio: boolean;
  video_url: string;
  seo_unlocked: boolean;
  publish_unlocked: boolean;
}

export interface JobClipsResponse {
  job_id: string;
  clips: Array<{ uploaded: JobClipInfo[]; stitched: boolean }> | JobClipInfo[];
}

export interface JobMetrics {
  views: number;
  likes: number;
  comments: number;
  shares: number;
  youtube_url?: string;
  instagram_url?: string;
}

export interface InsightsLayerStats {
  done: number;
  running: number;
  error: number;
  pending: number;
  engines: Record<string, number>;
}

export interface InsightsSnapshot {
  channel_id: string;
  summary: {
    total: number;
    ready: number;
    running: number;
    failed: number;
    draft: number;
    success_rate: number;
    hd_count: number;
    draft_quality_count: number;
    total_voice_sec: number;
    avg_voice_sec: number;
    total_scenes: number;
    seo_ready: number;
    thumbnail_ready: number;
    total_views: number;
    total_likes: number;
    total_comments: number;
    total_shares: number;
  };
  by_channel: Array<{
    channel_id: ChannelId;
    label: string;
    engine: string;
    total: number;
    ready: number;
    running: number;
    failed: number;
    success_rate: number;
    seo_ready: number;
    views: number;
  }>;
  layers: Record<string, InsightsLayerStats>;
  engines: {
    story_models: Record<string, number>;
    voice_engines: Record<string, number>;
    visual_engines: Record<string, number>;
    seo_models: Record<string, number>;
  };
  recent_errors: Array<{
    id: string;
    channel_id?: ChannelId;
    title: string;
    stage: string;
    error: string;
    created?: number;
  }>;
  publish_ready: Array<{
    id: string;
    channel_id?: ChannelId;
    title: string;
    created?: number;
    quality: string;
    has_thumbnail: boolean;
    has_youtube_seo: boolean;
    has_instagram_seo: boolean;
    metrics: JobMetrics;
    video_url: string;
  }>;
}

export interface LiveInsightVideo {
  id: string;
  platform: "youtube" | "instagram";
  title: string;
  url: string;
  published_at: string;
  views: number;
  avg_view_duration_sec: number | null;
  avg_view_percentage: number | null;
  retention?: number | null;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  is_new?: boolean;
}

export interface LivePlatformInsight {
  source: string;
  needs_reauth?: boolean;
  error?: string;
  account_name?: string;
  views?: number;
  avg_view_duration_sec?: number;
  avg_view_percentage?: number;
  likes?: number;
  comments?: number;
  shares?: number;
  saves?: number;
  subscribers_gained?: number;
}

export interface LiveInsightsSnapshot {
  channel_id: string;
  days: number;
  source: "live" | "cached" | "needs_reauth" | "disconnected" | string;
  needs_reauth: boolean;
  reauth_platforms: string[];
  cached_at: number;
  totals: {
    views: number;
    avg_view_duration_sec: number;
    avg_view_percentage: number;
    likes: number;
    comments: number;
    shares: number;
    saves: number;
    subscribers_gained: number;
    best_posting_hour_ist: string;
  };
  platforms: {
    youtube: LivePlatformInsight;
    instagram: LivePlatformInsight;
  };
  top_videos: LiveInsightVideo[];
}

export type SocialPlatform = "youtube" | "instagram";

export interface SocialAppPlatformInfo {
  ready: boolean;
  id_label: string;
  secret_label: string;
  id_hint: string;
  redirect: string;
  https: boolean;
  from_dashboard: boolean;
  config_label?: string;
  facebook?: boolean;
  config_hint?: string;
}

export interface SocialAppsSnapshot {
  public_base_url: string;
  effective_base_url: string;
  https: boolean;
  platforms: Record<SocialPlatform, SocialAppPlatformInfo>;
}

export interface SocialAccount {
  id: string;
  platform: SocialPlatform;
  label: string;
  name: string;
  added?: number;
  detail?: string;
  channels: ChannelId[];
}

export type ChannelBindingsMap = Record<ChannelId, Record<SocialPlatform, string | null>>;

export interface PublishResultItem {
  platform: SocialPlatform;
  account_id: string;
  account_name: string;
  channel_id: ChannelId;
  published_at: number;
  status: "posted" | "failed";
  post_id: string;
  url: string;
  error: string;
  privacy?: string;
  thumbnail_attached?: boolean;
  publish_at?: string;
  scheduled_native?: boolean;
  studio_url?: string;
}

export type ScheduledUploadMode = "youtube_native" | "local_queue";
export type ScheduledUploadStatus = "scheduled" | "uploading" | "published" | "failed" | "cancelled";

export interface ScheduledUploadItem {
  id: string;
  job_id: string;
  channel_id: ChannelId;
  platform: SocialPlatform;
  account_id: string;
  account_name: string;
  title: string;
  description: string;
  caption: string;
  tags: string[];
  privacy: "public" | "unlisted" | "private" | string;
  scheduled_at: string;
  scheduled_unix: number;
  mode: ScheduledUploadMode;
  status: ScheduledUploadStatus;
  post_id: string;
  post_url: string;
  studio_url?: string;
  error: string;
  created_at: number;
  published_at: number | null;
  has_video?: boolean;
  thumbnail_url?: string | null;
  video_url?: string | null;
}

export interface ScheduleCounts {
  scheduled: number;
  published_today: number;
  failed: number;
  total: number;
}

export type InstagramQueueStatus = "SCHEDULED" | "UPLOADING" | "PUBLISHED" | "FAILED";

export interface InstagramQueueItem {
  id: string;
  episode_id: string;
  caption: string;
  scheduled_at: string;
  status: InstagramQueueStatus;
  ig_media_id: string | null;
  error_message: string | null;
  created_at: string;
  channel_id: ChannelId;
}

export interface StudioJob {
  id: string;
  channel_id?: ChannelId;
  /** Visual mode ("3d_cartoon" | "2d_frames") mirrored from options.visual_render_mode. */
  render_mode?: string;
  title: string;
  status: "queued" | "running" | "done" | "error" | "draft" | "published";
  published?: boolean;
  stage: string;
  progress: number;
  created?: number;
  error?: string | null;
  layers: Record<string, LayerState>;
  options?: {
    channel_id?: ChannelId;
    topic?: string;
    duration?: number;
    scenes?: number;
    lang?: string;
    aspect?: string;
    aspect_ratio?: string;
    chosen_hook?: string;
    skill_ids?: string[];
    render_mode?: string;
    visual_render_mode?: string;
    quality?: string;
    tts_engine?: string;
    notes?: string;
    script_style?: string;
    cta_template?: string;
    /** MP3: persisted office Day/Evening dressing for this job. */
    office_mood?: OfficeMood;
    caption_config?: Partial<CaptionConfig>;
  };
  script?: ScriptData | null;
  blueprint?: EpisodeBlueprint | null;
  director_score?: DirectorScore | null;
  voiceovers?: VoiceoverScene[];
  thumbnail_text?: string;
  has_video?: boolean;
  has_episode?: boolean;
  has_script?: boolean;
  has_master?: boolean;
  has_words?: boolean;
  has_thumbnail?: boolean;
  video_url?: string;
  thumbnail_url?: string;
  seo?: PublishPack | null;
  metrics?: JobMetrics | null;
  publish_history?: PublishResultItem[];
  qa?: QaReport | null;
}

export interface QaReport {
  ok: boolean;
  warnings: string[];
  shot_warnings: Array<{ id: string; duration_s: number; message: string }>;
  stats: {
    duration_s?: number;
    blank_frames?: number;
    frozen_ratio?: number;
    tonal_range?: number;
    flat_fill?: number;
    shot_count?: number;
    max_shot_sec?: number;
  };
}

export interface AutoBatchPayload {
  channel_id: ChannelId;
  topics: string[];
  voice_engine: "elevenlabs" | "edge_tts" | "auto" | "edge" | "sarvam" | "google_ai_studio";
  caption_font: string;
  caption_anim: "pop" | "box" | "fill" | "none";
  caption_position?: CaptionPosition;
  words_per_line?: number;
  highlight_color?: string;
  snap_to_beat: boolean;
  procedural_sfx: boolean;
  auto_seo: boolean;
  quality?: "draft" | "hd";
  aspect?: string;
  aspect_ratio?: string;
  duration?: number;
  scenes?: number;
}

export interface BatchStatusResponse {
  batch_id: string;
  channel_id: ChannelId;
  total: number;
  done: number;
  failed: number;
  running: number;
  options: Record<string, unknown>;
  jobs: StudioJob[];
}

export interface WorkerSlot {
  kaggle: string;
  colab: string;
  active: string;
}

export interface WorkerStatus {
  connected: boolean;
  kind?: string;
  url?: string;
  gpu?: string;
  compute_mode?: "cpu" | "gpu";
  concurrency?: number;
  reason?: string;
  checking?: boolean;
  age_s?: number;
  elapsed_ms?: number;
  status_code?: number;
  engines?: string[];
  voices?: string[];
  active_renders?: number;
  remotion_ready?: boolean;
  gl?: string;
  slots?: WorkerSlot;
  platform?: string;
}

export type FarmItemStatus = "queued" | "running" | "done" | "error" | "cancelled";

export interface FarmQueueItem {
  queue_id: string;
  worker_id: string;
  job_id: string;
  episode_title: string;
  composition_id?: string | null;
  scale?: number;
  concurrency?: number;
  quality?: string;
  status: FarmItemStatus;
  stage: string;
  frames_rendered: number;
  frames_total: number;
  output_url: string;
  error?: string | null;
  created_at: number;
}

export interface FarmWorker {
  worker_id: string;
  name: string;
  url: string;
  status: string;
  gpu?: string;
  active_job_id?: string | null;
  is_local?: boolean;
  queued_count?: number;
  running_count?: number;
  queue?: FarmQueueItem[];
  items?: FarmQueueItem[];
}

export interface FarmSnapshot {
  workers: FarmWorker[];
  items: FarmQueueItem[];
}

export interface FrameItem {
  idx: number;
  t: number;
  frame: number;
  shot_id: string;
  thumb_url: string;
  full_url: string;
}

export interface EpisodeFrames {
  job_id: string;
  fps: number;
  count: number;
  duration: number;
  frames: FrameItem[];
  shots: Array<{
    id: string;
    a: number;
    b: number;
    camera_preset?: string;
    beat_note?: string;
    actors?: Array<{ cast_id: string; anchor: string; expression: string }>;
  }>;
  video_url: string;
  captionConfig: Partial<CaptionConfig>;
  fxConfig: Partial<FxConfig>;
  topCardConfig?: Partial<TopCardConfig>;
  quality: string;
}

export type CaptionPosition = "bottom" | "middle" | "top";
export type CaptionStyle = "pill" | "bold" | "karaoke" | "minimal";

export interface CaptionConfig {
  enabled: boolean;
  position: CaptionPosition;
  bottomPct: number;
  style: CaptionStyle;
  fontSize: number;
  highlightColor: string;
  /** PeakCut caption face (one of FONT_FAMILIES). */
  fontFamily: string;
  /** Max words per caption chunk, 1-4. */
  wordsPerLine: number;
  uppercase: boolean;
  /** Text stroke width in px, 0-10. */
  outlineWidth: number;
}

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

/** Layer 03 caption studio choice carried on job create / run / Layer 3 render calls. */
export interface CaptionStudioPayload {
  caption_config?: Partial<CaptionConfig>;
  fx_config?: Partial<FxConfig>;
  top_card_config?: Partial<TopCardConfig>;
}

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

export interface Annotation {
  id: string;
  frame: number;
  time_sec: number;
  shot_id: string;
  x_pct: number;
  y_pct: number;
  note: string;
}

export interface PresetItem {
  id: string;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface WatermarkUpload {
  ok: boolean;
  file_id: string;
  width: number;
  height: number;
  duration: number;
  kind: "video" | "image";
  preview_url: string;
  source_url: string;
  original_name?: string;
}

export interface SettingsSnapshot {
  app: string;
  version: string;
  keys: Array<{
    provider: string;
    env_key: string;
    label: string;
    configured: boolean;
    length: number;
    pool_count?: number;
  }>;
  models: { story: string; director: string; seo: string };
  quality: { draft_scale: number; hd_scale: number };
  worker: WorkerSlot;
  env_file: string;
}

export interface ClipperLayoutSpec {
  id: string;
  label: string;
  hint: string;
  boxes: Array<{ flex: number; label: string }>;
}

export interface ClipperMoment {
  id: string;
  title: string;
  hook_banner: string;
  start_sec: number;
  end_sec: number;
  virality_score: number;
  reason: string;
  suggested_layout: string;
  highlight_words?: string[];
  hashtags?: string[];
  youtube_caption?: string;
  instagram_caption?: string;
}

export interface ClipperRenderedClip {
  id: string;
  title: string;
  hook_banner: string;
  layout: string;
  start_sec: number;
  end_sec: number;
  status: "queued" | "rendering" | "done" | "error";
  job_id: string;
  video_url: string;
  thumbnail_url: string;
  error?: string | null;
  job?: StudioJob;
}

export interface ClipperSessionSummary {
  session_id: string;
  status: "analyzing" | "ready" | "rendering" | "done" | "error" | "interrupted";
  stage: string;
  progress: number;
  source_title: string;
  source_url: string;
  channel_id: ChannelId;
  moments_count: number;
  rendered_count: number;
  created_at?: number;
  updated_at?: number;
}

export interface ClipperSession {
  ok?: boolean;
  session_id: string;
  channel_id: ChannelId;
  status: "analyzing" | "ready" | "rendering" | "done" | "error" | "interrupted";
  stage: string;
  progress: number;
  source_info: {
    title?: string;
    uploader?: string;
    source_url?: string;
    source_type?: string;
    width?: number;
    height?: number;
    duration?: number;
    facecam_box?: number[];
  };
  moments: ClipperMoment[];
  clips: ClipperRenderedClip[];
  words_count?: number;
  detected_lang?: string;
  error?: string | null;
  created_at?: number;
  updated_at?: number;
}

export type RenderQueueLane = "colab" | "local";
export type RenderQueueStatus = "queued" | "running" | "done" | "error" | "cancelled";

export interface RenderQueueItem {
  queue_id: string;
  job_id: string;
  episode_title: string;
  composition_id?: string | null;
  lane: RenderQueueLane;
  status: RenderQueueStatus;
  stage: string;
  frames_rendered: number;
  frames_total: number;
  eta_sec?: number | null;
  output_url: string;
  error: string;
  created_at: number;
  started_at?: number | null;
  finished_at?: number | null;
  progress?: number;
  scale?: number | null;
  concurrency?: number;
  quality?: string;
}

export interface RenderQueueSnapshot {
  items: RenderQueueItem[];
  active_count: number;
  queued_count: number;
}

export interface RenderQueueEnqueuePayload {
  job_id: string;
  episode?: EpisodeBlueprint;
  quality?: string;
  aspect?: string;
  aspect_ratio?: string;
  render_mode?: string;
  visual_render_mode?: VisualRenderMode;
  strict_gpu?: boolean;
  scale?: number;
  concurrency?: number;
  use_remote?: boolean;
  remote_url?: string;
  lane?: RenderQueueLane;
  composition_id?: string;
  episode_title?: string;
  caption_config?: Partial<CaptionConfig>;
  fx_config?: Partial<FxConfig>;
  top_card_config?: Partial<TopCardConfig>;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    const txt = await res.text();
    let detail = txt;
    try {
      const parsed = JSON.parse(txt);
      detail = parsed.detail || txt;
    } catch {
      /* plain text error */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

const jsonInit = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  // --- studio
  listSkills: () => req<{ skills: SkillItem[]; count: number }>("/api/skills"),
  uploadSkill: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean; skill: SkillItem }>("/api/skills/upload", { method: "POST", body: fd });
  },
  replicateSkillFromReference: (file?: File, description = "", name = "") => {
    const fd = new FormData();
    if (file) fd.append("file", file);
    if (description) fd.append("description", description);
    if (name) fd.append("name", name);
    return req<{
      ok: boolean;
      skill: SkillItem;
      preset: { set_id: string; light: string; visual_style?: string; camera_presets: string[]; captionConfig: Partial<CaptionConfig> };
      palette?: string[];
      director_score?: DirectorScore;
      metrics?: Record<string, unknown>;
    }>("/api/skills/from-reference", { method: "POST", body: fd });
  },
  deleteSkill: (id: string) => req<{ ok: boolean }>(`/api/skills/${id}`, { method: "DELETE" }),
  listChannels: () => req<ChannelPresetsMap>("/api/channels"),
  updateChannel: (
    channelId: ChannelId,
    payload: {
      label?: string;
      default_set?: string;
      default_layout?: string;
      default_font?: string;
      default_voices?: Record<string, string>;
      api_keys?: Record<string, string>;
    },
  ) =>
    req<{ ok: boolean; channel_id: ChannelId; channel: ChannelPreset; channels: ChannelPresetsMap }>(
      `/api/channels/${channelId}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  listJobs: (params?: { channel_id?: string; status?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.channel_id && params.channel_id !== "all") sp.set("channel_id", params.channel_id);
    if (params?.status && params.status !== "all") sp.set("status", params.status);
    if (params?.search?.trim()) sp.set("search", params.search.trim());
    const qs = sp.toString();
    return req<{ jobs: StudioJob[] }>(`/api/jobs${qs ? `?${qs}` : ""}`);
  },
  deleteJob: (jobId: string) =>
    req<{ deleted: boolean; job_id: string }>(`/api/jobs/${jobId}`, { method: "DELETE" }),
  updateJobChannel: (jobId: string, channel_id: ChannelId, update_schedule = true) =>
    req<{
      ok: boolean;
      job_id: string;
      channel_id: ChannelId;
      job: StudioJob;
      upload_schedule_updated: number;
      instagram_schedule_updated: number;
    }>(`/api/jobs/${jobId}/channel`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel_id, update_schedule }),
    }),
  insights: (channel_id?: string) => {
    const qs = channel_id && channel_id !== "all" ? `?channel_id=${encodeURIComponent(channel_id)}` : "";
    return req<InsightsSnapshot>(`/api/insights${qs}`);
  },
  liveInsights: (channel_id = "chupchaap", days = 28, refresh = false) => {
    const params = new URLSearchParams({
      channel_id,
      days: String(days),
      refresh: refresh ? "true" : "false",
    });
    return req<LiveInsightsSnapshot>(`/api/insights/live?${params.toString()}`);
  },
  saveJobMetrics: (jobId: string, payload: JobMetrics) =>
    req<{ ok: boolean; job_id: string; metrics: JobMetrics }>(`/api/jobs/${jobId}/metrics`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getJob: (id: string) => req<StudioJob>(`/api/jobs/${id}`),
  createJob: (payload: Record<string, unknown> & CaptionStudioPayload) =>
    req<{ ok: boolean; job: StudioJob; draft?: boolean }>("/api/jobs", jsonInit(payload)),
  runJob: (jobId: string, payload: Record<string, unknown> & CaptionStudioPayload) =>
    req<{ ok: boolean; job: StudioJob }>(`/api/jobs/${jobId}/run`, jsonInit(payload)),
  hooks: (payload: Record<string, unknown>) =>
    req<{ hooks: HookOption[]; model: string; provider: string; tokens: number }>("/api/hooks", jsonInit(payload)),
  scoredHooks: (payload: Record<string, unknown>) =>
    req<{ hooks: ScoredHook[]; channel_id?: string; ban_list?: string[]; model: string; provider: string; tokens: number }>(
      "/api/studio/scripts/hooks",
      jsonInit(payload),
    ),
  humanizeScript: (payload: Record<string, unknown>) =>
    req<HumanizeResult>("/api/studio/scripts/humanize", jsonInit(payload)),
  script: (payload: Record<string, unknown>) =>
    req<{
      script: ScriptData;
      model: string;
      provider: string;
      tokens: number;
      scenes: StoryboardScene[];
      saved_to_job?: string;
    }>("/api/script", jsonInit(payload)),
  parseRawScript: (payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job: StudioJob;
      script: ScriptData;
      scenes: StoryboardScene[];
      model: string;
      provider: string;
      tokens: number;
    }>("/api/script/from-raw", jsonInit(payload)),
  saveScript: (jobId: string, payload: Record<string, unknown>) =>
    req<{ ok: boolean; job_id: string; script: ScriptData; scenes: StoryboardScene[] }>(`/api/jobs/${jobId}/script`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  importScript: (jobId: string, payload: { raw_script?: string; scenes?: StoryboardScene[]; script_style?: string; cta_template?: string }) =>
    req<{ ok: boolean; job_id: string; scenes: number; script: ScriptData }>(`/api/studio/jobs/${jobId}/import-script`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getTtsScript: (jobId: string, opts?: { refresh?: boolean; max_speakers?: number }) => {
    const qs = new URLSearchParams();
    if (opts?.refresh) qs.set("refresh", "true");
    if (typeof opts?.max_speakers === "number") qs.set("max_speakers", String(opts.max_speakers));
    return req<TtsScriptResult>(`/api/studio/jobs/${jobId}/tts-script${qs.toString() ? `?${qs.toString()}` : ""}`);
  },
  saveBlueprint: (jobId: string, blueprint: EpisodeBlueprint) =>
    req<{ ok: boolean; job: StudioJob; blueprint: EpisodeBlueprint }>(`/api/jobs/${jobId}/blueprint`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ blueprint }),
    }),
  autoBatch: (payload: AutoBatchPayload) =>
    req<{ ok: boolean; batch_id: string; channel_id: ChannelId; job_ids: string[]; jobs: StudioJob[] }>(
      "/api/studio/auto-batch",
      jsonInit(payload),
    ),
  batchStatus: (batchId: string) => req<BatchStatusResponse>(`/api/studio/batch/${batchId}`),

  // --- per-layer stepper endpoints
  layer2Voice: (jobId: string, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      engine: string;
      duration: number;
      words: Array<{ w: string; s: number; e: number; speaker?: string }>;
      voiceovers: VoiceoverScene[];
      scene_audio_urls: string[];
      master_wav: string;
      audio_url: string;
      scenes: number;
    }>(`/api/jobs/${jobId}/layer2-voice`, jsonInit(payload)),
  layer2Scene: (jobId: string, sceneIdx: number, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      scene: number;
      retake_index: number;
      engine: string;
      duration: number;
      words: Array<{ w: string; s: number; e: number; speaker?: string }>;
      voiceovers: VoiceoverScene[];
      scene_audio_urls: string[];
      master_wav: string;
      audio_url: string;
    }>(`/api/jobs/${jobId}/layer2-scene/${sceneIdx}`, jsonInit(payload)),
  layer2UploadVo: (jobId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      ok: boolean;
      job_id: string;
      engine: string;
      duration: number;
      words: Array<{ w: string; s: number; e: number; speaker?: string }>;
      voiceovers: VoiceoverScene[];
      master_wav: string;
      audio_url: string;
      scenes: number;
    }>(`/api/jobs/${jobId}/layer2-upload-vo`, { method: "POST", body: fd });
  },
  uploadSceneAudio: (jobId: string, sceneIndex: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      ok: boolean;
      job_id: string;
      scene: number;
      scene_duration?: number;
      duration: number;
      audio_url: string;
      master_wav: string;
      master_audio_url: string;
      voiceovers: VoiceoverScene[];
      words: Array<{ w: string; s: number; e: number; speaker?: string }>;
    }>(`/api/jobs/${jobId}/scenes/${sceneIndex}/audio`, { method: "POST", body: fd });
  },
  layer3Direct: (jobId: string, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      blueprint: EpisodeBlueprint;
      visual_render_mode?: string;
      shots: BlueprintShot[];
      set_id: string;
      total_frames: number;
      meta: Record<string, unknown>;
      catalog?: AssetCatalog;
    }>(`/api/jobs/${jobId}/layer3-direct`, jsonInit(payload)),
  layer3Render: (
    jobId: string,
    payload: { episode?: EpisodeBlueprint; quality?: string; aspect?: string; aspect_ratio?: string; render_mode?: string; visual_render_mode?: VisualRenderMode; strict_gpu?: boolean; caption_config?: Partial<CaptionConfig>; fx_config?: Partial<FxConfig>; top_card_config?: Partial<TopCardConfig> },
  ) =>
    req<{
      ok: boolean;
      job_id: string;
      quality: string;
      render_mode: string;
      visual_render_mode?: string;
      composition_id?: string | null;
      scale: number;
      status: string;
      blueprint?: EpisodeBlueprint;
      video_url: string;
    }>(`/api/jobs/${jobId}/layer3-render`, jsonInit(payload)),
  enqueueRenderQueue: (payload: RenderQueueEnqueuePayload) =>
    req<{ ok: boolean; item: RenderQueueItem }>("/api/studio/render-queue", jsonInit(payload)),
  listRenderQueue: () => req<RenderQueueSnapshot>("/api/studio/render-queue"),
  cancelRenderQueueItem: (queueId: string) =>
    req<{ ok: boolean; queue_id: string; status: string; item: RenderQueueItem | null }>(
      `/api/studio/render-queue/${encodeURIComponent(queueId)}`,
      { method: "DELETE" },
    ),
  uploadJobFrames: (
    jobId: string,
    files: File[],
    target?: { shot_id?: string; shot_index?: number },
  ) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (target?.shot_id) fd.append("shot_id", target.shot_id);
    if (typeof target?.shot_index === "number") fd.append("shot_index", String(target.shot_index));
    return req<JobFramesResponse>(`/api/jobs/${jobId}/frames`, { method: "POST", body: fd });
  },
  uploadJobBed: (jobId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<JobBedResponse>(`/api/jobs/${jobId}/bed`, { method: "POST", body: fd });
  },
  uploadJobClip: (jobId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<ClipUploadResponse>(`/api/jobs/${jobId}/clips/upload`, { method: "POST", body: fd });
  },
  listJobClips: (jobId: string) => req<JobClipsResponse>(`/api/jobs/${jobId}/clips`),
  layer3Stitch: (jobId: string, payload: Layer3StitchRequest = {}) =>
    req<Layer3StitchResponse>(`/api/jobs/${jobId}/layer3-stitch`, jsonInit({ job_id: jobId, ...payload })),
  uploadCustomVideo: (jobId: string, file: File, useAsFinal = true) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("use_as_final", String(useAsFinal));
    return req<CustomVideoUploadResponse>(`/api/jobs/${jobId}/video/upload`, { method: "POST", body: fd });
  },
  layer4Thumbnail: (jobId: string, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      thumbnail_url: string;
      thumbnail_text: string;
      at_sec: number;
      width: number;
      height: number;
    }>(`/api/jobs/${jobId}/layer4-thumbnail`, jsonInit(payload)),
  layer5Publish: (jobId: string, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      pack: PublishPack;
      model: string;
      provider: string;
      tokens: number;
    }>(`/api/jobs/${jobId}/layer5-publish`, jsonInit(payload)),
  saveSeo: (jobId: string, pack: PublishPack) =>
    req<{ ok: boolean; job_id: string; pack: PublishPack }>(`/api/jobs/${jobId}/seo`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pack }),
    }),
  saveDirectorScore: (jobId: string, director_score: DirectorScore) =>
    req<{ ok: boolean; job_id: string; director_score: DirectorScore }>(`/api/jobs/${jobId}/director-score`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ director_score }),
    }),
  assetCatalog: () => req<VisualAssetCatalog>("/api/assets/catalog"),
  listCast: () => req<{ characters: CatalogCharacterItem[] }>("/api/assets/cast"),
  createCastMember: (payload: CastMemberInput) =>
    req<{ character: CatalogCharacterItem }>("/api/assets/cast", jsonInit(payload)),
  updateCastMember: (charId: string, payload: CastMemberInput) =>
    req<{ character: CatalogCharacterItem }>(`/api/assets/cast/${encodeURIComponent(charId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteCastMember: (charId: string) =>
    req<{ deleted: boolean; id: string }>(`/api/assets/cast/${encodeURIComponent(charId)}`, {
      method: "DELETE",
    }),
  listProps: () => req<{ props: PropAssetItem[]; count: number }>("/api/assets/props"),
  uploadProp: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean; prop: PropAssetItem }>("/api/assets/props/upload", {
      method: "POST",
      body: fd,
    });
  },
  deleteProp: (propId: string) =>
    req<{ deleted: boolean; id: string }>(`/api/assets/props/${encodeURIComponent(propId)}`, {
      method: "DELETE",
    }),
  renderStill: (payload: RenderStillRequest) =>
    req<{ ok: boolean; still_url: string; frame: number; elapsed_s: number }>("/api/render/still", jsonInit(payload)),

  // --- frame editor
  frames: (jobId: string, fps = 2, force = false) =>
    req<EpisodeFrames>(`/api/jobs/${jobId}/frames?fps=${fps}${force ? "&force=1" : ""}`),
  restyle: (jobId: string, payload: { captionConfig?: Partial<CaptionConfig>; fxConfig?: Partial<FxConfig>; topCardConfig?: Partial<TopCardConfig>; quality?: string }) =>
    req<{ ok: boolean; quality: string }>(`/api/jobs/${jobId}/restyle`, jsonInit(payload)),
  aiEdits: (jobId: string, annotations: Annotation[], notes: string) =>
    req<{ ok: boolean; patched_shots: unknown[]; meta: Record<string, unknown> }>(
      `/api/jobs/${jobId}/ai-edits`,
      jsonInit({ annotations, notes }),
    ),
  rerender: (jobId: string, quality: "draft" | "hd") =>
    req<{ ok: boolean; quality: string; scale: number }>(`/api/jobs/${jobId}/rerender`, jsonInit({ quality })),
  clearFrames: (jobId: string) => req<{ ok: boolean }>(`/api/jobs/${jobId}/frames`, { method: "DELETE" }),

  // --- watermark
  watermarkPresets: () =>
    req<{ presets: PresetItem[]; methods: Array<{ id: string; label: string; note: string }> }>(
      "/api/watermark/presets",
    ),
  watermarkUpload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<WatermarkUpload>("/api/watermark/upload", { method: "POST", body: fd });
  },
  watermarkRemove: (payload: {
    file_id: string;
    method: string;
    preset?: string;
    x?: number;
    y?: number;
    w?: number;
    h?: number;
  }) =>
    req<{
      ok: boolean;
      method: string;
      box: { x: number; y: number; w: number; h: number };
      elapsed_s: number;
      result_url: string;
      kind: string;
    }>("/api/watermark/remove", jsonInit(payload)),

  // --- worker
  workerStatus: () => req<WorkerStatus>("/api/worker/status"),
  workerStatusFresh: () => req<WorkerStatus>("/api/worker/status?fresh=1"),
  saveWorker: (worker_url: string, kind: "kaggle" | "colab", opts?: { compute_mode?: "cpu" | "gpu"; concurrency?: number }) =>
    req<{ ok: boolean; worker_url: string; kind: string; slots: WorkerSlot; health: WorkerStatus }>(
      "/api/worker/config",
      jsonInit({ worker_url, kind, ...opts }),
    ),
  diagnoseWorker: () =>
    req<{ slots: WorkerSlot; kind: string; url: string; health: WorkerStatus; hint: string }>(
      "/api/worker/diagnose",
    ),

  // --- multi-VM render farm (Kanban per-VM queues)
  getFarm: () => req<FarmSnapshot>("/api/studio/farm"),
  addFarmWorker: (payload: { name?: string; url: string; worker_id?: string; gpu?: string }) =>
    req<{ ok: boolean; worker: FarmWorker; workers: FarmWorker[]; items: FarmQueueItem[] }>(
      "/api/studio/farm/workers",
      jsonInit(payload),
    ),
  deleteFarmWorker: (workerId: string) =>
    req<{ ok: boolean; worker_id: string; workers: FarmWorker[]; items: FarmQueueItem[] }>(
      `/api/studio/farm/workers/${encodeURIComponent(workerId)}`,
      { method: "DELETE" },
    ),
  enqueueFarm: (payload: {
    worker_id?: string;
    job_id: string;
    scale?: number;
    concurrency?: number;
    quality?: string;
    episode_title?: string;
    composition_id?: string;
    episode?: EpisodeBlueprint;
    aspect?: string;
    aspect_ratio?: string;
    visual_render_mode?: VisualRenderMode;
    caption_config?: Partial<CaptionConfig>;
    fx_config?: Partial<FxConfig>;
    top_card_config?: Partial<TopCardConfig>;
  }) => req<{ ok: boolean; item: FarmQueueItem }>("/api/studio/farm/enqueue", jsonInit(payload)),
  deleteFarmQueueItem: (queueId: string) =>
    req<{ ok: boolean; queue_id: string; status: string; item?: FarmQueueItem | null }>(
      `/api/studio/farm/queue/${encodeURIComponent(queueId)}`,
      { method: "DELETE" },
    ),

  // --- settings
  settings: () => req<SettingsSnapshot>("/api/settings"),
  saveKey: (provider: string, value: string) =>
    req<{ ok: boolean; provider: string; configured: boolean; persisted: boolean; persist_error: string }>(
      "/api/settings/keys",
      jsonInit({ provider, value }),
    ),

  // --- social oauth & auto-publish
  publishApps: () => req<SocialAppsSnapshot>("/api/publish/apps"),
  savePublishApp: (
    platform: SocialPlatform,
    payload: { client_id?: string; client_secret?: string; config_id?: string; public_base_url?: string },
  ) => req<SocialAppsSnapshot>(`/api/publish/apps/${platform}`, jsonInit(payload)),
  connectSocial: (platform: SocialPlatform, channel_id?: string) => {
    const qs = channel_id ? `?channel_id=${encodeURIComponent(channel_id)}` : "";
    return req<{ ok: boolean; platform: SocialPlatform; url: string }>(`/api/publish/connect/${platform}${qs}`);
  },
  listSocialAccounts: () =>
    req<{ accounts: SocialAccount[]; bindings: ChannelBindingsMap }>("/api/publish/accounts"),
  bindSocialAccount: (accountId: string, channel_id: ChannelId, bind = true) =>
    req<{ ok: boolean; account: SocialAccount; accounts: SocialAccount[]; bindings: ChannelBindingsMap }>(
      `/api/publish/accounts/${accountId}/bind`,
      jsonInit({ channel_id, bind }),
    ),
  deleteSocialAccount: (accountId: string) =>
    req<{ ok: boolean; accounts: SocialAccount[]; bindings: ChannelBindingsMap }>(
      `/api/publish/accounts/${accountId}`,
      { method: "DELETE" },
    ),
  publishJob: (
    jobId: string,
    payload: {
      platforms: SocialPlatform[];
      account_ids?: string[];
      youtube_title?: string;
      youtube_description?: string;
      youtube_tags?: string[];
      youtube_privacy?: "public" | "unlisted" | "private";
      instagram_caption?: string;
    },
  ) =>
    req<{
      ok: boolean;
      job_id: string;
      channel_id: ChannelId;
      results: PublishResultItem[];
      metrics: JobMetrics;
      publish_history: PublishResultItem[];
    }>(`/api/publish/jobs/${jobId}`, jsonInit(payload)),
  listScheduledUploads: (params?: { channel_id?: string; status?: string }) => {
    const q = new URLSearchParams();
    if (params?.channel_id) q.set("channel_id", params.channel_id);
    if (params?.status) q.set("status", params.status);
    const qs = q.toString();
    return req<{ items: ScheduledUploadItem[]; counts: ScheduleCounts }>(
      `/api/publish/schedule${qs ? `?${qs}` : ""}`,
    );
  },
  createScheduledUpload: (payload: {
    job_id: string;
    platforms: SocialPlatform[];
    account_ids?: string[];
    youtube_title?: string;
    youtube_description?: string;
    youtube_tags?: string[];
    youtube_privacy?: "public" | "unlisted" | "private";
    instagram_caption?: string;
    scheduled_at?: string;
    auto_space?: boolean;
    gap_minutes?: number;
    use_native_schedule?: boolean;
  }) =>
    req<{ ok: boolean; items: ScheduledUploadItem[] }>("/api/publish/schedule", jsonInit(payload)),
  updateScheduledUpload: (
    itemId: string,
    payload: {
      scheduled_at?: string;
      title?: string;
      description?: string;
      caption?: string;
      tags?: string[];
      privacy?: string;
    },
  ) =>
    req<{ ok: boolean; item: ScheduledUploadItem }>(`/api/publish/schedule/${encodeURIComponent(itemId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  publishScheduledNow: (itemId: string) =>
    req<{ ok: boolean; item: ScheduledUploadItem }>(
      `/api/publish/schedule/${encodeURIComponent(itemId)}/publish-now`,
      { method: "POST" },
    ),
  deleteScheduledUpload: (itemId: string) =>
    req<{ deleted: boolean; id: string }>(`/api/publish/schedule/${encodeURIComponent(itemId)}`, {
      method: "DELETE",
    }),
  instagramQueue: (channelId?: string) => {
    const qs = channelId ? `?channel_id=${encodeURIComponent(channelId)}` : "";
    return req<{ items: InstagramQueueItem[] }>(`/api/instagram/queue${qs}`);
  },
  instagramPublishNow: (payload: { job_id: string; caption: string; channel_id: ChannelId }) =>
    req<{ ok: boolean; item: InstagramQueueItem }>("/api/instagram/publish-now", jsonInit(payload)),
  instagramSchedule: (payload: { job_id: string; caption: string; channel_id: ChannelId; scheduled_at: string }) =>
    req<{ ok: boolean; item: InstagramQueueItem }>("/api/instagram/schedule", jsonInit(payload)),
  instagramCancel: (postId: string) =>
    req<{ deleted: boolean; id: string }>(`/api/instagram/schedule/${encodeURIComponent(postId)}`, {
      method: "DELETE",
    }),

  // --- feature #5: viral clipper
  clipperLayouts: () => req<{ layouts: ClipperLayoutSpec[] }>("/api/clipper/layouts"),
  clipperAnalyzeUrl: (payload: {
    url: string;
    max_clips: number;
    min_sec: number;
    max_sec: number;
    channel_id: ChannelId;
  }) => req<ClipperSession>("/api/clipper/analyze", jsonInit(payload)),
  clipperAnalyzeUpload: (formData: FormData) =>
    req<ClipperSession>("/api/clipper/analyze", { method: "POST", body: formData }),
  clipperSession: (sessionId: string) => req<ClipperSession>(`/api/clipper/sessions/${sessionId}`),
  clipperListSessions: () => req<{ sessions: ClipperSessionSummary[] }>("/api/clipper/sessions"),
  clipperDeleteSession: (sessionId: string) =>
    req<{ deleted: boolean; session_id: string }>(`/api/clipper/sessions/${sessionId}`, { method: "DELETE" }),
  clipperRender: (
    sessionId: string,
    payload: {
      channel_id: ChannelId;
      caption_font: string;
      caption_anim: "pop" | "box" | "fill" | "none";
      words_per_line?: number;
      highlight_color?: string;
      caption_position?: CaptionPosition;
      moments: Array<{
        id: string;
        title: string;
        hook_banner: string;
        start_sec: number;
        end_sec: number;
        layout: string;
        caption_font?: string;
        caption_anim?: string;
        words_per_line?: number;
        highlight_color?: string;
        caption_position?: string;
        highlight_words?: string[];
        hashtags?: string[];
        youtube_caption?: string;
        instagram_caption?: string;
        reason?: string;
      }>;
    },
  ) => req<ClipperSession>(`/api/clipper/sessions/${sessionId}/render`, jsonInit(payload)),

  // --- cel-anime (Valmiki Ramayan) engine
  celAnimeKaands: () =>
    req<{
      kaands: Array<{
        id: string;
        name: string;
        kaand: string;
        episodes: Array<{ id: string; title: string; cast: string[]; place: string; emotion: string; shots: string[] }>;
      }>;
    }>("/api/cel-anime/kaands"),
  celAnimeUploadShots: (jobId: string, shots: Array<{ id: string; prompt?: string; frame_path?: string }>) =>
    req<{ job_id: string; count: number }>(`/api/cel-anime/jobs/${encodeURIComponent(jobId)}/shots`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(shots),
    }),
  celAnimeUploadShotFrame: (jobId: string, shotIndex: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ job_id: string; shot_index: number; path: string }>(
      `/api/cel-anime/jobs/${encodeURIComponent(jobId)}/shots/${shotIndex}/frame`,
      { method: "POST", body: fd },
    );
  },
  celAnimeRender: (jobId: string, payload: { shots: Array<{ id: string; prompt?: string; frame_path?: string }>; aspect: string; out_dir?: string }) =>
    req<{ job_id: string; status: string }>(`/api/cel-anime/jobs/${encodeURIComponent(jobId)}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  celAnimeStatus: (jobId: string) =>
    req<{ status: string; stage?: string; result?: { final: string; thumbnail: string }; video_url?: string; thumbnail_url?: string }>(
      `/api/cel-anime/jobs/${encodeURIComponent(jobId)}/status`,
    ),

  // --- v3.1: autonomous series pipeline + review gate
  getSeries: (channelId: string) =>
    req<SeriesConfig>(`/api/series/${encodeURIComponent(channelId)}`),
  updateSeries: (
    channelId: string,
    payload: {
      series_name?: string;
      theme_prompt?: string;
      default_cast?: string[];
      preferred_time_ist?: string;
      daily_cap?: number;
      quality?: string;
      render_mode?: string;
    },
  ) =>
    req<SeriesConfig>(`/api/series/${encodeURIComponent(channelId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  generateSeriesScripts: (channelId: string, payload: { count?: number; theme_override?: string }) =>
    req<{ ok: boolean; generated_episode_ids: string[]; model: string; series: SeriesConfig }>(
      `/api/series/${encodeURIComponent(channelId)}/generate-scripts`,
      jsonInit(payload),
    ),
  uploadSeriesScripts: (
    channelId: string,
    payload: {
      scripts: Array<{ title?: string; premise?: string; script_text: string } | string>;
      queue_immediately?: boolean;
    },
  ) =>
    req<{ ok: boolean; added_episode_ids: string[]; series: SeriesConfig }>(
      `/api/series/${encodeURIComponent(channelId)}/upload-scripts`,
      jsonInit(payload),
    ),
  runSeriesQueue: (
    channelId: string,
    payload: { episode_ids?: string[]; quality?: string; render_mode?: string },
  ) =>
    req<{ ok: boolean; queued_jobs: Array<{ episode_id: string; job_id: string }>; series: SeriesConfig }>(
      `/api/series/${encodeURIComponent(channelId)}/run-queue`,
      jsonInit(payload),
    ),
  approveSeriesEpisode: (
    channelId: string,
    episodeId: string,
    payload: {
      platforms?: SocialPlatform[];
      preferred_time_ist?: string;
      use_native_schedule?: boolean;
    },
  ) =>
    req<{
      ok: boolean;
      episode_id: string;
      scheduled_at: string;
      schedule_items: ScheduledUploadItem[];
      series: SeriesConfig;
    }>(`/api/series/${encodeURIComponent(channelId)}/episodes/${encodeURIComponent(episodeId)}/approve`, jsonInit(payload)),
  rejectSeriesEpisode: (
    channelId: string,
    episodeId: string,
    payload: { note: string; requeue?: boolean },
  ) =>
    req<{ ok: boolean; episode_id: string; status: string; series: SeriesConfig }>(
      `/api/series/${encodeURIComponent(channelId)}/episodes/${encodeURIComponent(episodeId)}/reject`,
      jsonInit(payload),
    ),
};

export interface SeriesEpisode {
  episode_id: string;
  number: number;
  title: string;
  premise: string;
  script_text: string;
  job_id?: string | null;
  status:
    | "todo"
    | "scripted"
    | "queued"
    | "rendering"
    | "needs_review"
    | "approved"
    | "rejected"
    | "published";
  qa_summary?: Record<string, unknown>;
  director_score?: DirectorScore | null;
  seo?: PublishPack | null;
  review_note?: string;
  schedule_item_ids?: string[];
  created_at?: number;
  updated_at?: number;
  has_video?: boolean;
  video_url?: string | null;
  thumbnail_url?: string | null;
  job_stage?: string | null;
  job_progress?: number | null;
}

export interface SeriesConfig {
  channel_id: string;
  series_name: string;
  theme_prompt: string;
  default_cast: string[];
  preferred_time_ist: string;
  daily_cap: number;
  quality: string;
  render_mode: string;
  episodes: SeriesEpisode[];
  needs_review_count: number;
  queued_count: number;
  updated_at?: number;
}
