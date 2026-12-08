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

export interface StoryboardScene {
  chapter: string;
  speaker: string;
  voiceover: string;
  expr: string;
  action: string;
  light: string;
  prompt: string;
  duration: number;
  image_prompt?: string;
}

export interface ScriptData {
  title: string;
  description?: string;
  hashtags?: string[];
  thumbnail_prompt?: string;
  thumbnail_text?: string;
  hook_text?: string;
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
}

export interface BlueprintActor {
  cast_id: string;
  anchor: string;
  expression: string;
  action: string;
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

export interface BlueprintShot {
  id: string;
  a: number;
  b: number;
  set_id?: string;
  light: string;
  camera_preset: string;
  camera_roll_deg?: number;
  dof_blur_px?: number;
  xfade?: boolean;
  flash_at_start?: boolean;
  impact_kick?: boolean;
  foreground_prop?: string;
  crowd_mode?: string;
  actors: BlueprintActor[];
  sfx?: string[];
  beat_note?: string;
  hud_badge?: BlueprintHudBadge | null;
}

export interface BlueprintCastMember {
  id: string;
  role: string;
  outfit_color: string;
  hat?: string;
  scale?: number;
}

export interface EpisodeBlueprint {
  title: string;
  set_id: string;
  fps: number;
  total_frames: number;
  aspect?: string;
  cast: BlueprintCastMember[];
  shots: BlueprintShot[];
  _meta?: Record<string, unknown>;
}

export interface AssetCatalog {
  sets: Record<string, { desc: string; anchors: string[]; default_light?: string }>;
  lighting_presets: string[];
  expressions: string[];
  actions: string[];
  camera_presets: string[];
  sfx_cues: string[];
}

export interface PublishPack {
  youtube?: { title: string; description: string; tags: string[] };
  instagram?: { first_line: string; caption: string; hashtags: string[] };
  pinned_comment?: string;
}

export interface StudioJob {
  id: string;
  title: string;
  status: "queued" | "running" | "done" | "error" | "draft";
  stage: string;
  progress: number;
  created?: number;
  error?: string | null;
  layers: Record<string, LayerState>;
  options?: {
    topic?: string;
    duration?: number;
    scenes?: number;
    lang?: string;
    aspect?: string;
    chosen_hook?: string;
    skill_ids?: string[];
    render_mode?: string;
    quality?: string;
    tts_engine?: string;
    notes?: string;
    speaker_map?: Record<string, string>;
    caption_config?: Partial<CaptionConfig>;
  };
  script?: ScriptData | null;
  blueprint?: EpisodeBlueprint | null;
  speaker_map?: Record<string, string>;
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

export interface VoiceItem {
  name: string;
  speaker: string;
  emotion: string;
  path: string;
  size_kb: number;
  duration: number;
  modified?: number;
  synced?: boolean;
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
}

/** Layer 03 caption studio choice carried on job create / run / Layer 3 render calls. */
export interface CaptionStudioPayload {
  caption_config?: Partial<CaptionConfig>;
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
  }>;
  models: { story: string; director: string; seo: string };
  quality: { draft_scale: number; hd_scale: number };
  worker: WorkerSlot;
  env_file: string;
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
      preset: { set_id: string; light: string; camera_presets: string[]; captionConfig: Partial<CaptionConfig> };
    }>("/api/skills/from-reference", { method: "POST", body: fd });
  },
  deleteSkill: (id: string) => req<{ ok: boolean }>(`/api/skills/${id}`, { method: "DELETE" }),
  listJobs: () => req<{ jobs: StudioJob[] }>("/api/jobs"),
  getJob: (id: string) => req<StudioJob>(`/api/jobs/${id}`),
  createJob: (payload: Record<string, unknown> & CaptionStudioPayload) =>
    req<{ ok: boolean; job: StudioJob; draft?: boolean }>("/api/jobs", jsonInit(payload)),
  runJob: (jobId: string, payload: Record<string, unknown> & CaptionStudioPayload) =>
    req<{ ok: boolean; job: StudioJob }>(`/api/jobs/${jobId}/run`, jsonInit(payload)),
  hooks: (payload: Record<string, unknown>) =>
    req<{ hooks: HookOption[]; model: string; provider: string; tokens: number }>("/api/hooks", jsonInit(payload)),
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
  layer3Direct: (jobId: string, payload: Record<string, unknown>) =>
    req<{
      ok: boolean;
      job_id: string;
      blueprint: EpisodeBlueprint;
      shots: BlueprintShot[];
      set_id: string;
      total_frames: number;
      meta: Record<string, unknown>;
      catalog?: AssetCatalog;
    }>(`/api/jobs/${jobId}/layer3-direct`, jsonInit(payload)),
  layer3Render: (
    jobId: string,
    payload: { episode?: EpisodeBlueprint; quality?: string; render_mode?: string } & CaptionStudioPayload,
  ) =>
    req<{
      ok: boolean;
      job_id: string;
      quality: string;
      render_mode: string;
      scale: number;
      status: string;
      blueprint?: EpisodeBlueprint;
      video_url: string;
    }>(`/api/jobs/${jobId}/layer3-render`, jsonInit(payload)),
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

  // --- frame editor
  frames: (jobId: string, fps = 2, force = false) =>
    req<EpisodeFrames>(`/api/jobs/${jobId}/frames?fps=${fps}${force ? "&force=1" : ""}`),
  restyle: (jobId: string, payload: { captionConfig?: Partial<CaptionConfig>; fxConfig?: Partial<FxConfig>; quality?: string }) =>
    req<{ ok: boolean; quality: string }>(`/api/jobs/${jobId}/restyle`, jsonInit(payload)),
  aiEdits: (jobId: string, annotations: Annotation[], notes: string) =>
    req<{ ok: boolean; patched_shots: unknown[]; meta: Record<string, unknown> }>(
      `/api/jobs/${jobId}/ai-edits`,
      jsonInit({ annotations, notes }),
    ),
  rerender: (jobId: string, quality: "draft" | "hd") =>
    req<{ ok: boolean; quality: string; scale: number }>(`/api/jobs/${jobId}/rerender`, jsonInit({ quality })),
  clearFrames: (jobId: string) => req<{ ok: boolean }>(`/api/jobs/${jobId}/frames`, { method: "DELETE" }),

  // --- voices
  listVoices: () =>
    req<{
      voices: VoiceItem[];
      remote_only: string[];
      unsynced: string[];
      worker: { connected: boolean; kind: string; gpu: string; reason: string; url: string };
      hint: string;
    }>("/api/voices"),
  uploadVoice: (file: File, name: string, emotion: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", name);
    fd.append("emotion", emotion);
    return req<{
      ok: boolean;
      voice: VoiceItem;
      worker: { connected: boolean; error: string };
      voices: VoiceItem[];
    }>("/api/voices/upload", { method: "POST", body: fd });
  },
  deleteVoice: (name: string) => req<{ ok: boolean }>(`/api/voices/${name}`, { method: "DELETE" }),
  audition: async (payload: {
    text: string;
    speaker: string;
    emotion: string;
    lang: string;
    engine: string;
  }): Promise<{ url: string; engine: string }> => {
    const res = await fetch("/api/voices/audition", jsonInit(payload));
    if (!res.ok) {
      let detail = await res.text();
      try {
        detail = JSON.parse(detail).detail || detail;
      } catch {
        /* plain text */
      }
      throw new Error(detail || `HTTP ${res.status}`);
    }
    const blob = await res.blob();
    return { url: URL.createObjectURL(blob), engine: res.headers.get("X-Leviathon-TTS-Engine") || "" };
  },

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
  saveWorker: (worker_url: string, kind: "kaggle" | "colab") =>
    req<{ ok: boolean; worker_url: string; kind: string; slots: WorkerSlot; health: WorkerStatus }>(
      "/api/worker/config",
      jsonInit({ worker_url, kind }),
    ),
  diagnoseWorker: () =>
    req<{ slots: WorkerSlot; kind: string; url: string; health: WorkerStatus; hint: string }>(
      "/api/worker/diagnose",
    ),
  syncVoices: () =>
    req<{ ok: boolean; pushed: number; total: number; results: Array<{ name: string; pushed: boolean; error: string }> }>(
      "/api/worker/voices/sync",
      jsonInit({}),
    ),

  // --- settings
  settings: () => req<SettingsSnapshot>("/api/settings"),
  saveKey: (provider: string, value: string) =>
    req<{ ok: boolean; provider: string; configured: boolean; persisted: boolean; persist_error: string }>(
      "/api/settings/keys",
      jsonInit({ provider, value }),
    ),
};
