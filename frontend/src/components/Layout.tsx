import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";
import { playToingSound } from "../utils/soundAlerts";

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
  const navigate = useNavigate();
  const { activeChannel, channelLabel } = useChannel();
  const {
    jobs,
    activeJobsCount,
    theme,
    setTheme,
    toasts,
    dismissToast,
    setActiveJobId,
    soundMuted,
    toggleSoundMuted,
  } = useStudio();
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
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn ghost sm"
              onClick={toggleSoundMuted}
              title={soundMuted ? "Unmute completion alerts" : "Mute completion alerts"}
            >
              {soundMuted ? "🔇 Muted" : "🔊 Chime On"}
            </button>
            <button
              type="button"
              className="btn ghost sm"
              onClick={() => playToingSound(true)}
              title="Play completion toing sound"
            >
              ♪ Test Toing
            </button>
            <span className="pill accent">{channelLabel(activeChannel)}</span>
            <span className="pill">
              {activeJobsCount > 0 ? `${activeJobsCount} rendering` : `${visibleJobs.length} jobs`}
            </span>
          </div>
        </div>

        <div className={`content${meta.fullViewport ? " content-wide" : ""}`}>{children}</div>
      </main>

      <div className="toast-wrap" role="status" aria-live="polite">
        {toasts.map((t) => {
          const isPopup = Boolean(t.title || t.layerTag || t.sticky || t.actionTo || t.videoUrl);
          return (
            <div
              key={t.id}
              className={`toast ${isPopup ? "toast-popup " : ""}${t.kind === "err" ? "err" : t.kind === "ok" ? "ok" : ""}`}
            >
              {isPopup ? (
                <>
                  <div className="toast-popup-head">
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                      {t.layerTag && (
                        <span className={`pill ${t.kind === "err" ? "err" : t.kind === "ok" ? "ok" : "accent"}`}>
                          {t.layerTag}
                        </span>
                      )}
                      {typeof t.elapsedSec === "number" && (
                        <span className="tiny" style={{ fontVariantNumeric: "tabular-nums" }}>
                          {t.elapsedSec.toFixed(1)}s
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      className="toast-close"
                      onClick={() => dismissToast(t.id)}
                      aria-label="Close notification"
                    >
                      ×
                    </button>
                  </div>
                  {t.title && <div className="toast-popup-title">{t.title}</div>}
                  <div className="toast-popup-body">{t.msg}</div>
                  {(t.actionTo || t.videoUrl) && (
                    <div className="toast-popup-actions">
                      {t.actionTo && (
                        <button
                          type="button"
                          className="btn primary sm"
                          onClick={() => {
                            if (t.jobId) setActiveJobId(t.jobId);
                            navigate(t.actionTo!);
                            dismissToast(t.id);
                          }}
                        >
                          {t.actionLabel || "Jump to Preview"}
                        </button>
                      )}
                      {t.videoUrl && (
                        <a
                          className="btn ghost sm"
                          href={`${t.videoUrl}?download=1`}
                          download
                          onClick={() => dismissToast(t.id)}
                        >
                          Download MP4
                        </a>
                      )}
                    </div>
                  )}
                </>
              ) : (
                <div className="row-between" style={{ gap: 10 }}>
                  <span>{t.msg}</span>
                  <button
                    type="button"
                    className="toast-close"
                    onClick={() => dismissToast(t.id)}
                    aria-label="Close notification"
                  >
                    ×
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
