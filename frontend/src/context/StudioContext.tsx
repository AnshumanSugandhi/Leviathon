import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, type SkillItem, type StudioJob } from "../api/client";
import { applyTheme, readStoredTheme, THEME_STORAGE_KEY, type ThemeId } from "../theme";
import {
  initAudioUnlock,
  isSoundMuted,
  playErrorSound,
  playToingSound,
  requestDesktopNotificationPermission,
  sendDesktopNotification,
  setSoundMuted as persistSoundMuted,
} from "../utils/soundAlerts";

export interface Toast {
  id: number;
  msg: string;
  kind: "ok" | "err" | "info";
  title?: string;
  layerTag?: string;
  elapsedSec?: number;
  sticky?: boolean;
  jobId?: string;
  videoUrl?: string;
  actionLabel?: string;
  actionTo?: string;
}

export interface JobPopupOptions {
  title: string;
  msg: string;
  kind?: "ok" | "err" | "info";
  layerTag?: string;
  elapsedSec?: number;
  sticky?: boolean;
  jobId?: string;
  videoUrl?: string;
  actionLabel?: string;
  actionTo?: string;
  playSound?: boolean;
  dedupeKey?: string;
}

export const SHOW_REMOTE_GPU_STORAGE_KEY = "leviathon.showRemoteGpu";
const DEFAULT_SKILLS = ["cartoon_3d_short", "ig_reel", "youtube_shorts"];

function readShowRemoteGpu(): boolean {
  try {
    return localStorage.getItem(SHOW_REMOTE_GPU_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

interface StudioContextValue {
  skills: SkillItem[];
  selectedSkills: string[];
  setSelectedSkills: React.Dispatch<React.SetStateAction<string[]>>;
  toggleSkill: (id: string) => void;
  jobs: StudioJob[];
  activeJobId: string;
  setActiveJobId: (id: string) => void;
  activeJobsCount: number;
  scheduledUploadsCount: number;
  refreshScheduleCount: () => Promise<void>;
  theme: ThemeId;
  setTheme: (theme: ThemeId) => void;
  showRemoteGpu: boolean;
  setShowRemoteGpu: (show: boolean) => void;
  toasts: Toast[];
  notify: (msg: string, kind?: "ok" | "err" | "info") => void;
  showJobPopup: (opts: JobPopupOptions) => void;
  dismissToast: (id: number) => void;
  markJobAlerted: (dedupeKey: string) => void;
  soundMuted: boolean;
  toggleSoundMuted: () => void;
  refreshJobs: () => Promise<void>;
  refreshSkills: () => Promise<void>;
}

const StudioContext = createContext<StudioContextValue | null>(null);

export const StudioProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [selectedSkills, setSelectedSkills] = useState<string[]>(DEFAULT_SKILLS);
  const [jobs, setJobs] = useState<StudioJob[]>([]);
  const [activeJobId, setActiveJobId] = useState<string>(() => localStorage.getItem("leviathon.job") || "");
  const [theme, setTheme] = useState<ThemeId>(() => readStoredTheme());
  const [showRemoteGpu, setShowRemoteGpuState] = useState<boolean>(() => readShowRemoteGpu());
  const [scheduledUploadsCount, setScheduledUploadsCount] = useState<number>(0);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [soundMuted, setSoundMutedState] = useState<boolean>(() => isSoundMuted());
  const toastSeq = useRef(0);

  // Job completion deduplication & elapsed timing across poll ticks
  const initialJobsLoadedRef = useRef(false);
  const prevJobStatusRef = useRef<Map<string, { status: string; startedAt: number }>>(new Map());
  const alertedKeysRef = useRef<Set<string>>(new Set());

  useEffect(() => initAudioUnlock(), []);

  const toggleSoundMuted = useCallback(() => {
    setSoundMutedState((prev) => {
      const next = !prev;
      persistSoundMuted(next);
      return next;
    });
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const markJobAlerted = useCallback((dedupeKey: string) => {
    if (dedupeKey) alertedKeysRef.current.add(dedupeKey);
  }, []);

  const notify = useCallback((msg: string, kind: "ok" | "err" | "info" = "ok") => {
    const id = ++toastSeq.current;
    setToasts((prev) => [...prev.slice(-3), { id, msg, kind }]);
    window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 6000);
  }, []);

  const showJobPopup = useCallback((opts: JobPopupOptions) => {
    if (opts.dedupeKey) {
      if (alertedKeysRef.current.has(opts.dedupeKey)) return;
      alertedKeysRef.current.add(opts.dedupeKey);
    }

    const kind = opts.kind || "ok";
    if (opts.playSound !== false) {
      if (kind === "err") {
        playErrorSound();
      } else {
        playToingSound();
      }
    }

    const id = ++toastSeq.current;
    const item: Toast = {
      id,
      msg: opts.msg,
      title: opts.title,
      kind,
      layerTag: opts.layerTag,
      elapsedSec: opts.elapsedSec,
      sticky: Boolean(opts.sticky),
      jobId: opts.jobId,
      videoUrl: opts.videoUrl,
      actionLabel: opts.actionLabel,
      actionTo: opts.actionTo,
    };
    setToasts((prev) => [...prev.slice(-3), item]);

    if (!item.sticky) {
      window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 6000);
    }

    sendDesktopNotification(
      item.title ? `${item.layerTag ? `[${item.layerTag}] ` : ""}${item.title}` : "Leviathon Studio",
      item.msg,
      item.jobId ? () => setActiveJobId(item.jobId!) : undefined,
    );
  }, []);

  const refreshSkills = useCallback(async () => {
    try {
      const res = await api.listSkills();
      setSkills(res.skills);
      setSelectedSkills((prev) => {
        const valid = prev.filter((id) => res.skills.some((s) => s.id === id));
        return valid.length > 0 ? valid : prev;
      });
    } catch {
      /* backend offline */
    }
  }, []);

  const refreshJobs = useCallback(async () => {
    try {
      const res = await api.listJobs();
      const list = res.jobs || [];
      setJobs(list);
      setActiveJobId((prev) => {
        if (prev && list.some((j) => j.id === prev)) return prev;
        const firstDone = list.find((j) => j.has_video);
        return firstDone?.id || list[0]?.id || "";
      });

      const now = Date.now();
      if (!initialJobsLoadedRef.current) {
        for (const j of list) {
          prevJobStatusRef.current.set(j.id, {
            status: j.status,
            startedAt: j.created ? j.created * 1000 : now,
          });
          if (j.status === "done" || j.status === "error") {
            alertedKeysRef.current.add(`${j.id}:${j.status}`);
          }
        }
        initialJobsLoadedRef.current = true;
        return;
      }

      for (const j of list) {
        const prev = prevJobStatusRef.current.get(j.id);
        const wasActive = prev?.status === "running" || prev?.status === "queued";
        const isActive = j.status === "running" || j.status === "queued";

        if (isActive && !wasActive) {
          requestDesktopNotificationPermission();
          prevJobStatusRef.current.set(j.id, { status: j.status, startedAt: now });
          continue;
        }

        if ((wasActive || !prev) && j.status === "done") {
          const startedAt = prev?.startedAt || (j.created ? j.created * 1000 : now);
          const elapsedSec = Math.max(0.5, Number(((now - startedAt) / 1000).toFixed(1)));
          showJobPopup({
            dedupeKey: `${j.id}:done`,
            title: j.title || "Render Complete",
            msg: j.has_video
              ? "Remotion 3D render finished cleanly and is ready to preview or publish."
              : "Background pipeline stage completed cleanly.",
            kind: "ok",
            layerTag: j.has_video ? "Final Render · MP4" : "Job Complete",
            elapsedSec,
            sticky: Boolean(j.has_video),
            jobId: j.id,
            videoUrl: j.video_url,
            actionLabel: j.has_video ? "Jump to Preview / Download" : "Open Studio",
            actionTo: j.has_video ? `/editor/${j.id}` : "/studio",
          });
        } else if ((wasActive || !prev) && j.status === "error") {
          const startedAt = prev?.startedAt || (j.created ? j.created * 1000 : now);
          const elapsedSec = Math.max(0.5, Number(((now - startedAt) / 1000).toFixed(1)));
          showJobPopup({
            dedupeKey: `${j.id}:error`,
            title: j.title || "Render Failed",
            msg: j.error || "Background job failed. Check diagnostics or job error log.",
            kind: "err",
            layerTag: "Job Failed",
            elapsedSec,
            sticky: false,
            jobId: j.id,
          });
        }

        prevJobStatusRef.current.set(j.id, {
          status: j.status,
          startedAt: prev?.startedAt || now,
        });
      }
    } catch {
      /* backend offline */
    }
  }, [showJobPopup]);

  const refreshScheduleCount = useCallback(async () => {
    try {
      const res = await api.listScheduledUploads();
      setScheduledUploadsCount(res.counts?.scheduled || 0);
    } catch {
      /* backend offline */
    }
  }, []);

  useEffect(() => {
    refreshSkills();
    refreshJobs();
    refreshScheduleCount();
    const jobTimer = setInterval(refreshJobs, 3000);
    const schedTimer = setInterval(refreshScheduleCount, 15000);
    const onSchedUpdated = () => refreshScheduleCount();
    window.addEventListener("leviation:schedule-updated", onSchedUpdated);
    return () => {
      clearInterval(jobTimer);
      clearInterval(schedTimer);
      window.removeEventListener("leviation:schedule-updated", onSchedUpdated);
    };
  }, [refreshJobs, refreshSkills, refreshScheduleCount]);

  useEffect(() => {
    try {
      if (activeJobId) {
        localStorage.setItem("leviathon.job", activeJobId);
      } else {
        localStorage.removeItem("leviathon.job");
      }
    } catch {
      /* ignore */
    }
  }, [activeJobId]);

  useEffect(() => {
    applyTheme(theme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const setShowRemoteGpu = useCallback((show: boolean) => {
    setShowRemoteGpuState(show);
    try {
      localStorage.setItem(SHOW_REMOTE_GPU_STORAGE_KEY, show ? "true" : "false");
    } catch {
      /* ignore */
    }
  }, []);

  const toggleSkill = useCallback(
    (id: string) =>
      setSelectedSkills((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id])),
    [],
  );

  const activeJobsCount = useMemo(
    () => jobs.filter((j) => j.status === "running" || j.status === "queued").length,
    [jobs],
  );

  return (
    <StudioContext.Provider
      value={{
        skills,
        selectedSkills,
        setSelectedSkills,
        toggleSkill,
        jobs,
        activeJobId,
        setActiveJobId,
        activeJobsCount,
        scheduledUploadsCount,
        refreshScheduleCount,
        theme,
        setTheme,
        showRemoteGpu,
        setShowRemoteGpu,
        toasts,
        notify,
        showJobPopup,
        dismissToast,
        markJobAlerted,
        soundMuted,
        toggleSoundMuted,
        refreshJobs,
        refreshSkills,
      }}
    >
      {children}
    </StudioContext.Provider>
  );
};

export function useStudio(): StudioContextValue {
  const ctx = useContext(StudioContext);
  if (!ctx) {
    throw new Error("useStudio must be used within a StudioProvider");
  }
  return ctx;
}
