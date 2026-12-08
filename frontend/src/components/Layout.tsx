import React from "react";
import { useLocation } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

interface RouteMeta {
  title: string;
  sub: string;
  fullViewport?: boolean;
}

function getRouteMeta(pathname: string): RouteMeta {
  if (pathname === "/") {
    return {
      title: "Dashboard",
      sub: "Channel-filtered stats, live render queue, quick-launch workflows, and recent exports.",
    };
  }
  if (pathname.startsWith("/insights")) {
    return {
      title: "Channel Insights",
      sub: "Per-channel analytics, 5-layer health, engine usage, failure diagnostics, and post-publish metrics.",
    };
  }
  if (pathname.startsWith("/studio")) {
    return {
      title: "Shorts Studio",
      sub: "Step through all 5 layers interactively (01 Story → 05 Publish) or run every layer in one click.",
    };
  }
  if (pathname.startsWith("/clipper")) {
    return {
      title: "Viral Clipper (#5)",
      sub: "Turn long-form videos or streams into PeakCut-framed viral shorts.",
    };
  }
  if (pathname.startsWith("/editor")) {
    return {
      title: "Frame Editor",
      sub: "Review the finished render frame by frame, restyle captions and effects, or pin AI edit notes.",
      fullViewport: true,
    };
  }
  if (pathname.startsWith("/library")) {
    return {
      title: "Channel Library",
      sub: "Browse, filter, and search exports across ChupChaap, Deadlock.2D, and Viral Clips #3.",
    };
  }
  if (pathname.startsWith("/skills")) {
    return {
      title: "Skills & Styles",
      sub: "Composable Markdown skills and reference-video style replicator.",
    };
  }
  if (pathname.startsWith("/tools/watermark")) {
    return {
      title: "Tools · Watermark Remover",
      sub: "Delogo, blur, or crop any burned-in badge locally with FFmpeg.",
    };
  }
  if (pathname.startsWith("/settings")) {
    return {
      title: "Settings",
      sub: "API provider keys, channel presets, studio theme, and advanced options.",
    };
  }
  return {
    title: "Leviathon Studio",
    sub: "Multi-Channel AI Short-Form Studio",
  };
}

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const { activeChannel, channelLabel } = useChannel();
  const { jobs, activeJobsCount, theme, setTheme, toasts } = useStudio();
  const meta = getRouteMeta(location.pathname);

  const visibleJobs =
    activeChannel === "all"
      ? jobs
      : jobs.filter((j) => (j.channel_id || "chupchaap") === activeChannel);

  return (
    <div className="app">
      <Sidebar version="3.0" theme={theme} onTheme={setTheme} />

      <main className="main">
        <div className="topbar">
          <div>
            <h1 className="page-title">{meta.title}</h1>
            <p className="page-sub">{meta.sub}</p>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <span className="pill accent">{channelLabel(activeChannel)}</span>
            <span className="pill">
              {activeJobsCount > 0 ? `${activeJobsCount} rendering` : `${visibleJobs.length} jobs`}
            </span>
          </div>
        </div>

        <div className={`content${meta.fullViewport ? " content-wide" : ""}`}>{children}</div>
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
