import React, { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { THEMES, type ThemeId } from "../theme";
import { CHANNEL_LIST, useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";
import { FEATURE_FLAGS } from "../config/featureFlags";

interface NavSpec {
  to: string;
  label: string;
  icon: React.ReactNode;
  group: "create" | "manage" | "system";
  end?: boolean;
  matchPrefix?: string;
  badge?: number;
}

const S = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

const icons = {
  dashboard: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="3" y="3" width="7.5" height="8" rx="1.8" />
      <rect x="13.5" y="3" width="7.5" height="5.5" rx="1.8" />
      <rect x="13.5" y="11.5" width="7.5" height="9.5" rx="1.8" />
      <rect x="3" y="14" width="7.5" height="7" rx="1.8" />
    </svg>
  ),
  insights: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M4 19h16M7 15v-4M12 15V7M17 15v-6" />
    </svg>
  ),
  studio: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M10 9.2v5.6l4.4-2.8z" />
    </svg>
  ),
  cast: (
    <svg viewBox="0 0 24 24" {...S}>
      <circle cx="9" cy="8" r="3.2" />
      <path d="M3.5 19c.6-3 3-4.8 5.5-4.8s4.9 1.8 5.5 4.8" />
      <circle cx="17" cy="9.5" r="2.3" />
      <path d="M16.5 14.5c2 .3 3.6 1.8 4 4" />
    </svg>
  ),
  clipper: (
    <svg viewBox="0 0 24 24" {...S}>
      <circle cx="6.5" cy="7.5" r="2.5" />
      <circle cx="6.5" cy="16.5" r="2.5" />
      <path d="M8.6 9.1 20 17.5M8.6 14.9 20 6.5" />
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
  library: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M4 7.5h16M4 12h16M4 16.5h10" />
      <circle cx="18.5" cy="16.5" r="2.2" />
    </svg>
  ),
  uploads: (
    <svg viewBox="0 0 24 24" {...S}>
      <rect x="3" y="5" width="18" height="16" rx="2.5" />
      <path d="M8 3v4M16 3v4M3 10h18M12 13v5M9.5 15.5 12 13l2.5 2.5" />
    </svg>
  ),
  skills: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M12 3.2 14.6 9l6.2.6-4.7 4.1 1.4 6.1L12 16.7 6.5 19.8l1.4-6.1L3.2 9.6 9.4 9z" />
    </svg>
  ),
  tools: (
    <svg viewBox="0 0 24 24" {...S}>
      <path d="M4 15.5 9 4l5 11.5" />
      <path d="M5.8 12h6.4" />
      <rect x="14" y="13" width="6.5" height="6.5" rx="1.6" strokeDasharray="3 2.6" />
    </svg>
  ),
  settings: (
    <svg viewBox="0 0 24 24" {...S}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.09a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.09a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  ),
};

const groupLabels: Record<string, string> = {
  create: "Create",
  manage: "Manage",
  system: "System",
};

export const Sidebar: React.FC<{
  version?: string;
  theme: ThemeId;
  onTheme: (theme: ThemeId) => void;
}> = ({ version = "3.0", theme, onTheme }) => {
  const { activeChannel, setActiveChannel } = useChannel();
  const { activeJobId, activeJobsCount, scheduledUploadsCount } = useStudio();
  const location = useLocation();
  const [needsReviewCount, setNeedsReviewCount] = useState(0);

  useEffect(() => {
    const ch = activeChannel === "all" ? "chupchaap" : activeChannel;
    api
      .getSeries(ch)
      .then((res) => setNeedsReviewCount(res.needs_review_count || 0))
      .catch(() => undefined);

    const onUpdated = (ev: Event) => {
      const val = (ev as CustomEvent<number>).detail;
      if (typeof val === "number") {
        setNeedsReviewCount(val);
      }
    };
    window.addEventListener("leviation:series-updated", onUpdated);
    return () => window.removeEventListener("leviation:series-updated", onUpdated);
  }, [activeChannel, location.pathname]);

  const editorPath = activeJobId ? `/editor/${activeJobId}` : "/editor";

  const nav: NavSpec[] = [
    { to: "/", label: "Dashboard", icon: icons.dashboard, group: "create", end: true },
    { to: "/studio", label: "Shorts Studio", icon: icons.studio, group: "create" },
    {
      to: "/series",
      label: "Series Pipeline",
      icon: icons.studio,
      group: "create",
      badge: needsReviewCount > 0 ? needsReviewCount : undefined,
    },
    { to: "/cast", label: "Cast Studio", icon: icons.cast, group: "create" },
    { to: "/props", label: "Props Library", icon: icons.library, group: "create" },
    ...(FEATURE_FLAGS.SHOW_CLIPPING ? [{ to: "/clipper", label: "Viral Clipper", icon: icons.clipper, group: "create" as const }] : []),
    {
      to: editorPath,
      label: "Frame Editor",
      icon: icons.editor,
      group: "create",
      matchPrefix: "/editor",
    },
    {
      to: "/library",
      label: "Library",
      icon: icons.library,
      group: "manage",
      badge: activeJobsCount > 0 ? activeJobsCount : undefined,
    },
    {
      to: "/publish",
      label: "Publish & Schedule",
      icon: icons.uploads,
      group: "manage",
      badge: scheduledUploadsCount > 0 ? scheduledUploadsCount : undefined,
    },
    { to: "/insights", label: "Insights", icon: icons.insights, group: "manage" },
    { to: "/skills", label: "Skills & Styles", icon: icons.skills, group: "system" },
    { to: "/tools/watermark", label: "Watermark Remover", icon: icons.tools, group: "system" },
    { to: "/settings", label: "Settings", icon: icons.settings, group: "system" },
  ];

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">L</div>
        <div>
          <div className="brand-name">Leviathon Studio</div>
          <div className="brand-ver">v{version}</div>
        </div>
      </div>

      {/* Persistent Channel Switcher */}
      <div className="channel-switcher" role="group" aria-label="Channel Switcher">
        <div className="channel-switcher-label">Channel</div>
        <div className="channel-switcher-list">
          {CHANNEL_LIST.map((ch) => {
            const isActive = activeChannel === ch.id;
            return (
              <button
                key={ch.id}
                type="button"
                className={`channel-btn ${isActive ? "active" : ""}`}
                onClick={() => setActiveChannel(ch.id)}
                aria-pressed={isActive}
              >
                <span className="channel-dot" style={{ background: ch.color }} />
                <span>{ch.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {(["create", "manage", "system"] as const).map((group) => (
        <React.Fragment key={group}>
          <div className="nav-group">{groupLabels[group]}</div>
          {nav
            .filter((n) => n.group === group)
            .map((item) => {
              const prefixMatch = item.matchPrefix ? location.pathname.startsWith(item.matchPrefix) : false;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) => `nav-item ${isActive || prefixMatch ? "active" : ""}`}
                  title={item.label}
                >
                  {item.icon}
                  <span>{item.label}</span>
                  {item.badge !== undefined && (
                    <span className="pill accent" style={{ marginLeft: "auto", padding: "1px 7px", fontSize: 10 }}>
                      {item.badge}
                    </span>
                  )}
                </NavLink>
              );
            })}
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

      <div className="sidebar-foot">
        <div>Multi-channel 5-layer studio</div>
        <div>ChupChaap · Deadlock.2D · Clipper</div>
      </div>
    </aside>
  );
};
