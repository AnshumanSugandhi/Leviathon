import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, type SkillItem, type StudioJob } from "../api/client";
import { applyTheme, readStoredTheme, THEME_STORAGE_KEY, type ThemeId } from "../theme";

export interface Toast {
  id: number;
  msg: string;
  kind: "ok" | "err" | "info";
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
  const toastSeq = useRef(0);

  const notify = useCallback((msg: string, kind: "ok" | "err" | "info" = "ok") => {
    const id = ++toastSeq.current;
    setToasts((prev) => [...prev.slice(-3), { id, msg, kind }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5200);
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
