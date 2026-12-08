import React from "react";
import { THEMES, type ThemeId } from "../theme";

export type Workspace =
  | "studio"
  | "editor"
  | "skills"
  | "voice"
  | "watermark"
  | "gpu"
  | "jobs";

interface NavSpec {
  id: Workspace;
  label: string;
  icon: React.ReactNode;
  group: "create" | "tools" | "system";
}

const S = { fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };

const icons: Record<Workspace, React.ReactNode> = {
  studio: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M10 9.2v5.6l4.4-2.8z" />
    </svg>
  ),
  editor: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="3" y="5" width="18" height="14" rx="2.5" />
      <path d="M3 9.5h18M7 5v-2M12 3v2M17 5v-2" />
      <circle cx="9" cy="14.5" r="1.6" />
      <path d="M14 13.2h4M14 16.2h2.5" />
    </svg>
  ),
  skills: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M12 3.2 14.6 9l6.2.6-4.7 4.1 1.4 6.1L12 16.7 6.5 19.8l1.4-6.1L3.2 9.6 9.4 9z" />
    </svg>
  ),
  voice: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6" />
    </svg>
  ),
  watermark: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M4 15.5 9 4l5 11.5" />
      <path d="M5.8 12h6.4" />
      <rect x="14" y="13" width="6.5" height="6.5" rx="1.6" strokeDasharray="3 2.6" />
    </svg>
  ),
  gpu: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="4" y="6" width="16" height="12" rx="2.5" />
      <rect x="8.5" y="9.5" width="7" height="5" rx="1.2" />
      <path d="M7 3.5v2.5M12 3.5v2.5M17 3.5v2.5M7 18v2.5M12 18v2.5M17 18v2.5" />
    </svg>
  ),
  jobs: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M4 7.5h16M4 12h16M4 16.5h10" />
      <circle cx="18.5" cy="16.5" r="2.2" />
    </svg>
  ),
};

const nav: NavSpec[] = [
  { id: "studio", label: "Studio", icon: icons.studio, group: "create" },
  { id: "editor", label: "Frame Editor", icon: icons.editor, group: "create" },
  { id: "jobs", label: "Jobs Library", icon: icons.jobs, group: "create" },
  { id: "skills", label: "Skills & IG Agent", icon: icons.skills, group: "tools" },
  { id: "voice", label: "Voice Clone", icon: icons.voice, group: "tools" },
  { id: "watermark", label: "Watermark Remover", icon: icons.watermark, group: "tools" },
  { id: "gpu", label: "GPU Worker", icon: icons.gpu, group: "system" },
];

const groupLabels: Record<string, string> = {
  create: "Create",
  tools: "Tools",
  system: "System",
};

export const Sidebar: React.FC<{
  active: Workspace;
  onSelect: (w: Workspace) => void;
  workerOnline: boolean;
  workerKind?: string;
  activeJobs: number;
  version: string;
  theme: ThemeId;
  onTheme: (theme: ThemeId) => void;
}> = ({ active, onSelect, workerOnline, workerKind, activeJobs, version, theme, onTheme }) => (
  <aside className="sidebar">
    <div className="brand">
      <div className="brand-mark">L</div>
      <div>
        <div className="brand-name">Leviathon Studio</div>
        <div className="brand-ver">v{version}</div>
      </div>
    </div>

    {(["create", "tools", "system"] as const).map((group) => (
      <React.Fragment key={group}>
        <div className="nav-group">{groupLabels[group]}</div>
        {nav
          .filter((n) => n.group === group)
          .map((item) => (
            <button
              key={item.id}
              className={`nav-item ${active === item.id ? "active" : ""}`}
              onClick={() => onSelect(item.id)}
              title={item.label}
            >
              {item.icon}
              <span>{item.label}</span>
              {item.id === "gpu" && <span className={`nav-dot ${workerOnline ? "ok" : ""}`} />}
              {item.id === "jobs" && activeJobs > 0 && (
                <span className="pill accent" style={{ marginLeft: "auto", padding: "1px 7px", fontSize: 10 }}>
                  {activeJobs}
                </span>
              )}
            </button>
          ))}
      </React.Fragment>
    ))}

    <div className="theme-bar">
      <span className="theme-label">Theme</span>
      <div className="theme-swatches" role="group" aria-label="Studio theme">
        {THEMES.map((t) => {
          const activeTheme = theme === t.id;
          return (
            <button
              key={t.id}
              type="button"
              className={`theme-swatch${activeTheme ? " active" : ""}`}
              style={{ background: t.swatch }}
              title={t.name}
              aria-label={t.name}
              aria-pressed={activeTheme}
              onClick={() => onTheme(t.id)}
            />
          );
        })}
      </div>
    </div>

    <div className="status-chip">
      <span className={`dot ${workerOnline ? "ok" : "err"}`} />
      <div style={{ minWidth: 0 }}>
        <div>{workerOnline ? "Worker online" : "Worker offline"}</div>
        <span className="status-chip-sub">
          {workerOnline
            ? `${(workerKind || "gpu").toUpperCase()} · ready`
            : "Local render · CPU"}
        </span>
      </div>
    </div>

    <div className="sidebar-foot">
      <div>5-layer pipeline</div>
      <div>Kaggle / Colab GPU · Remotion 3D</div>
    </div>
  </aside>
);
