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

export interface StudioJob {
  id: string;
  title: string;
  status: "queued" | "running" | "done" | "error";
  stage: string;
  progress: number;
  created?: number;
  error?: string | null;
  layers: Record<string, LayerState>;
  options?: {
    topic?: string;
    duration?: number;
    lang?: string;
    aspect?: string;
    skill_ids?: string[];
    render_mode?: string;
    quality?: string;
  };
  has_video?: boolean;
  has_episode?: boolean;
  video_url?: string;
  thumbnail_url?: string;
  seo?: {
    youtube?: { title: string; description: string; tags: string[] };
    instagram?: { first_line: string; caption: string; hashtags: string[] };
    pinned_comment?: string;
  } | null;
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
}

export interface FxConfig {
  vignette: boolean;
  filmGrain: boolean;
  zoomPunch: boolean;
  flashOnCuts: boolean;
  impactShake: boolean;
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
  deleteSkill: (id: string) => req<{ ok: boolean }>(`/api/skills/${id}`, { method: "DELETE" }),
  listJobs: () => req<{ jobs: StudioJob[] }>("/api/jobs"),
  getJob: (id: string) => req<StudioJob>(`/api/jobs/${id}`),
  createJob: (payload: Record<string, unknown>) =>
    req<{ ok: boolean; job: StudioJob }>("/api/jobs", jsonInit(payload)),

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
