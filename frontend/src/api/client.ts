export interface SkillItem {
  id: string;
  name: string;
  category: string;
  badge: string;
  desc: string;
  layers: string[];
  visual_engine: string;
  source: string;
}

export interface StudioJob {
  id: string;
  title: string;
  status: "queued" | "running" | "done" | "error";
  stage: string;
  progress: number;
  error?: string | null;
  layers: Record<string, Record<string, unknown>>;
  seo?: {
    youtube?: { title: string; description: string; tags: string[] };
    instagram?: { first_line: string; caption: string; hashtags: string[] };
    pinned_comment?: string;
  } | null;
}

export interface ColabStatus {
  connected: boolean;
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
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  listSkills: () => req<{ skills: SkillItem[] }>("/api/skills"),
  uploadSkill: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean; skill: SkillItem }>("/api/skills/upload", { method: "POST", body: fd });
  },
  listJobs: () => req<{ jobs: StudioJob[] }>("/api/jobs"),
  createJob: (payload: Record<string, unknown>) =>
    req<{ ok: boolean; job: StudioJob }>("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  colabStatus: () => req<ColabStatus>("/api/colab/status"),
  colabStatusFresh: () => req<ColabStatus>("/api/colab/status?fresh=1"),
  colabDiagnose: () =>
    req<{ configured: boolean; url: string; host_kind?: string; timings?: Record<string, unknown>; health?: ColabStatus }>(
      "/api/colab/diagnose",
    ),
  saveColabUrl: (worker_url: string) =>
    req<{ ok: boolean; worker_url: string; health: ColabStatus }>("/api/colab/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ worker_url }),
    }),
};
