import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type SkillItem, type StudioJob, type VoiceItem, type WorkerStatus } from "./api/client";
import { Sidebar, type Workspace } from "./components/Sidebar";
import { StudioWorkspace } from "./components/StudioWorkspace";
import { FrameEditor } from "./components/FrameEditor";
import { SkillsHub } from "./components/SkillsHub";
import { VoiceCloneStudio } from "./components/VoiceCloneStudio";
import { WatermarkRemover } from "./components/WatermarkRemover";
import { GpuSettings } from "./components/GpuSettings";
import { JobsLibrary } from "./components/JobsLibrary";
import { applyTheme, readStoredTheme, THEME_STORAGE_KEY, type ThemeId } from "./theme";

interface Toast {
  id: number;
  msg: string;
  kind: "ok" | "err" | "info";
}

const DEFAULT_SKILLS = ["cartoon_3d_short", "ig_reel", "youtube_shorts"];

const HEADINGS: Record<Workspace, { title: string; sub: string }> = {
  studio: {
    title: "Studio",
    sub: "Step through all 5 layers interactively (01 Story → 05 Publish) or run every layer in one click.",
  },
  editor: {
    title: "Frame Editor",
    sub: "Review the finished render frame by frame, restyle captions and effects, or pin AI edit notes.",
  },
  jobs: {
    title: "Jobs Library",
    sub: "Every episode with its layers, publish pack and re-render options.",
  },
  skills: {
    title: "Skills & Instagram Agent",
    sub: "Composable Markdown skills that steer the story, the director and the publish pack.",
  },
  voice: {
    title: "Voice Clone",
    sub: "Clone a character from a 6-10s clip and audition lines on the free GPU worker.",
  },
  watermark: {
    title: "Watermark Remover",
    sub: "Delogo, blur or crop any burned-in badge, locally, with FFmpeg.",
  },
  gpu: {
    title: "GPU Worker",
    sub: "Kaggle T4 x2 or Colab T4, one worker protocol, plus your provider keys.",
  },
};

export const App: React.FC = () => {
  const [workspace, setWorkspace] = useState<Workspace>(() => {
    const saved = localStorage.getItem("leviathon.workspace");
    return (saved as Workspace) || "studio";
  });
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [selectedSkills, setSelectedSkills] = useState<string[]>(DEFAULT_SKILLS);
  const [jobs, setJobs] = useState<StudioJob[]>([]);
  const [voices, setVoices] = useState<VoiceItem[]>([]);
  const [worker, setWorker] = useState<WorkerStatus>({ connected: false });
  const [activeJobId, setActiveJobId] = useState<string>(() => localStorage.getItem("leviathon.job") || "");
  const [theme, setTheme] = useState<ThemeId>(() => readStoredTheme());
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastSeq = useRef(0);

  const notify = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    const id = ++toastSeq.current;
    setToasts((prev) => [...prev.slice(-3), { id, msg, kind }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5200);
  }, []);

  const refreshSkills = useCallback(async () => {
    try {
      const res = await api.listSkills();
      setSkills(res.skills);
      setSelectedSkills((prev) => prev.filter((id) => res.skills.some((s) => s.id === id)));
    } catch {
      /* backend offline */
    }
  }, []);

  const refreshJobs = useCallback(async () => {
    try {
      const res = await api.listJobs();
      setJobs(res.jobs);
      setActiveJobId((prev) => {
        if (prev && res.jobs.some((j) => j.id === prev)) return prev;
        const firstDone = res.jobs.find((j) => j.has_video);
        return firstDone?.id || res.jobs[0]?.id || "";
      });
    } catch {
      /* backend offline */
    }
  }, []);

  const refreshVoices = useCallback(async () => {
    try {
      const res = await api.listVoices();
      setVoices(res.voices);
    } catch {
      /* backend offline */
    }
  }, []);

  const refreshWorker = useCallback(async () => {
    try {
      const res = await api.workerStatus();
      setWorker(res);
    } catch {
      setWorker({ connected: false, reason: "Backend unreachable." });
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshSkills(), refreshJobs(), refreshWorker()]);
  }, [refreshJobs, refreshSkills, refreshWorker]);

  useEffect(() => {
    refreshAll();
    refreshVoices();
    const jobTimer = setInterval(refreshJobs, 3000);
    const workerTimer = setInterval(refreshWorker, 15000);
    return () => {
      clearInterval(jobTimer);
      clearInterval(workerTimer);
    };
  }, [refreshAll, refreshJobs, refreshWorker, refreshVoices]);

  useEffect(() => {
    localStorage.setItem("leviathon.workspace", workspace);
  }, [workspace]);

  useEffect(() => {
    if (activeJobId) localStorage.setItem("leviathon.job", activeJobId);
  }, [activeJobId]);

  useEffect(() => {
    applyTheme(theme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      /* private mode / storage disabled */
    }
  }, [theme]);

  const activeJobs = useMemo(
    () => jobs.filter((j) => j.status === "running" || j.status === "queued").length,
    [jobs],
  );
  const latestJob = jobs[0];
  const heading = HEADINGS[workspace];

  const toggleSkill = (id: string) =>
    setSelectedSkills((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const openEditor = (jobId: string) => {
    setActiveJobId(jobId);
    setWorkspace("editor");
  };

  return (
    <div className="app">
      <Sidebar
        active={workspace}
        onSelect={setWorkspace}
        workerOnline={Boolean(worker.connected)}
        workerKind={worker.kind}
        activeJobs={activeJobs}
        version="2.1"
        theme={theme}
        onTheme={setTheme}
      />

      <main className="main">
        <div className="topbar">
          <div>
            <h1 className="page-title">{heading.title}</h1>
            <p className="page-sub">{heading.sub}</p>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <span className={`pill ${worker.connected ? "ok" : "warn"}`}>
              <span className={`dot ${worker.connected ? "ok" : "warn"}`} />
              {worker.connected ? worker.gpu || worker.kind || "GPU online" : "GPU offline"}
            </span>
            <span className="pill">
              {activeJobs > 0 ? `${activeJobs} rendering` : `${jobs.length} jobs`}
            </span>
          </div>
        </div>

        <div className="content">
        {workspace === "studio" && (
          <StudioWorkspace
            skills={skills}
            selectedSkills={selectedSkills}
            onToggleSkill={toggleSkill}
            voices={voices}
            worker={worker}
            jobs={jobs}
            latestJob={latestJob}
            onLaunched={(job) => {
              setActiveJobId(job.id);
              refreshJobs();
            }}
            onRefreshJobs={refreshJobs}
            onOpenEditor={openEditor}
            notify={notify}
          />
        )}

        {workspace === "editor" && (
          <FrameEditor
            jobs={jobs}
            activeJobId={activeJobId}
            onSelectJob={setActiveJobId}
            notify={notify}
          />
        )}

        {workspace === "skills" && (
          <SkillsHub
            skills={skills}
            selected={selectedSkills}
            onToggle={toggleSkill}
            onUpload={async (file) => {
              try {
                const res = await api.uploadSkill(file);
                notify(`Uploaded ${res.skill.name}`, "ok");
                await refreshSkills();
                setSelectedSkills((prev) => [...new Set([...prev, res.skill.id])]);
              } catch (e) {
                notify(String(e), "err");
              }
            }}
            onReplicateFromReference={async (file) => {
              try {
                const res = await api.replicateSkillFromReference(file);
                notify(
                  `Created skill "${res.skill.name}" (${res.preset.set_id} · ${res.preset.light})`,
                  "ok",
                );
                await refreshSkills();
                setSelectedSkills((prev) => [...new Set([...prev, res.skill.id])]);
              } catch (e) {
                notify(String(e), "err");
              }
            }}
            onDelete={async (id) => {
              try {
                await api.deleteSkill(id);
                notify(`Removed uploaded skill ${id}`, "ok");
                await refreshSkills();
              } catch (e) {
                notify(String(e), "err");
              }
            }}
          />
        )}

        {workspace === "voice" && (
          <VoiceCloneStudio
            voices={voices}
            worker={worker}
            onChanged={() => {
              refreshVoices();
              refreshWorker();
            }}
            notify={notify}
          />
        )}

        {workspace === "watermark" && <WatermarkRemover notify={notify} />}

        {workspace === "gpu" && (
          <GpuSettings
            worker={worker}
            onChanged={refreshWorker}
            notify={notify}
          />
        )}

        {workspace === "jobs" && (
          <JobsLibrary
            jobs={jobs}
            onOpenEditor={openEditor}
            notify={notify}
            onChanged={refreshJobs}
          />
        )}
        </div>
      </main>

      <div className="toast-wrap">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind === "err" ? "err" : t.kind === "ok" ? "ok" : ""}`}>
            {t.msg}
          </div>
        ))}
      </div>
    </div>
  );
};
