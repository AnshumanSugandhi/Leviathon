import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  api,
  type ChannelId,
  type ClipperLayoutSpec,
  type ClipperMoment,
  type ClipperSession,
  type ClipperSessionSummary,
  type StudioJob,
} from "../api/client";
import { FONT_FAMILIES, captionFontStack } from "../captionPresets";
import { PublishModal } from "../components/PublishModal";
import { Bar, Btn, Card, Empty, Field, Pill, Spinner, fmtAgo, fmtTime } from "../components/ui";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";
import { requestDesktopNotificationPermission } from "../utils/soundAlerts";

const CLIPPER_SESSION_STORAGE = "leviathon.clipper.activeSessionId";

function sessionStatusLabel(s: ClipperSessionSummary): { label: string; tone: "ok" | "err" | "warn" | "accent" } {
  const pct = Math.round((s.progress || 0) * 100);
  if (s.status === "analyzing") {
    const low = (s.stage || "").toLowerCase();
    if (low.includes("whisper") || low.includes("transcrib")) {
      return { label: `Transcribing ${pct}%`, tone: "accent" };
    }
    if (low.includes("scor") || low.includes("moment")) {
      return { label: `AI Scoring ${pct}%`, tone: "accent" };
    }
    return { label: `Downloading ${pct}%`, tone: "accent" };
  }
  if (s.status === "rendering") {
    return { label: `Rendering ${pct}%`, tone: "accent" };
  }
  if (s.status === "ready") {
    return { label: `Ready (${s.moments_count} clips)`, tone: "ok" };
  }
  if (s.status === "done") {
    return { label: `Done (${s.rendered_count || s.moments_count} rendered)`, tone: "ok" };
  }
  if (s.status === "interrupted") {
    return { label: "Interrupted", tone: "warn" };
  }
  return { label: "Failed", tone: "err" };
}

const FALLBACK_LAYOUTS: ClipperLayoutSpec[] = [
  {
    id: "facecam_top",
    label: "Facecam Top",
    hint: "Auto-detects streamer cam (top 34%) stacked over gameplay / main action (bottom 66%)",
    boxes: [
      { flex: 34, label: "Facecam" },
      { flex: 66, label: "Main Action" },
    ],
  },
  {
    id: "podcast_split",
    label: "Podcast Split",
    hint: "2-speaker stacked 9:16 split (left half top, right half bottom)",
    boxes: [
      { flex: 50, label: "Host A" },
      { flex: 50, label: "Host B" },
    ],
  },
  {
    id: "blur",
    label: "Full + Blurred BG",
    hint: "16:9 widescreen centered cleanly over Gaussian-blurred 9:16 background",
    boxes: [
      { flex: 28, label: "Blur" },
      { flex: 44, label: "16:9 Frame" },
      { flex: 28, label: "Blur" },
    ],
  },
  {
    id: "crop",
    label: "Center 9:16 Crop",
    hint: "Full-bleed vertical punch-in crop filling the entire 1080x1920 frame",
    boxes: [{ flex: 100, label: "9:16 Full Bleed" }],
  },
  {
    id: "stack_split",
    label: "Stack Hook Split",
    hint: "Top hook reaction crop stacked above zoomed detail / gameplay panel",
    boxes: [
      { flex: 46, label: "Top Focus" },
      { flex: 54, label: "Bottom Detail" },
    ],
  },
];

interface EditableMoment extends ClipperMoment {
  selected: boolean;
  layout: string;
  caption_font?: string;
  caption_anim?: "pop" | "box" | "fill" | "none";
}

export const ClipperPage: React.FC = () => {
  const navigate = useNavigate();
  const { channelPresets } = useChannel();
  const { notify, showJobPopup, refreshJobs } = useStudio();
  const clipperPreset = channelPresets.clipper;

  const [layouts, setLayouts] = useState<ClipperLayoutSpec[]>(FALLBACK_LAYOUTS);
  const [sourceUrl, setSourceUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [targetChannel, setTargetChannel] = useState<ChannelId>("clipper");
  const [defaultLayout, setDefaultLayout] = useState<string>("facecam_top");
  const [clipCount, setClipCount] = useState(5);
  const [minSec, setMinSec] = useState(20);
  const [maxSec, setMaxSec] = useState(55);

  const [captionFont, setCaptionFont] = useState<string>(clipperPreset?.default_font || "Poppins Black");
  const [captionAnim, setCaptionAnim] = useState<"pop" | "box" | "fill" | "none">("pop");
  const [wordsPerLine, setWordsPerLine] = useState(3);
  const [highlightColor, setHighlightColor] = useState("#FACC15");

  const [submitting, setSubmitting] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [sessionsList, setSessionsList] = useState<ClipperSessionSummary[]>([]);
  const [session, setSession] = useState<ClipperSession | null>(null);
  const [editableMoments, setEditableMoments] = useState<EditableMoment[]>([]);
  const [publishJob, setPublishJob] = useState<StudioJob | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const persistSessionId = useCallback((sid: string) => {
    try {
      if (sid) localStorage.setItem(CLIPPER_SESSION_STORAGE, sid);
      else localStorage.removeItem(CLIPPER_SESSION_STORAGE);
    } catch {
      /* ignore */
    }
  }, []);

  const refreshSessions = useCallback(async (): Promise<ClipperSessionSummary[]> => {
    try {
      const res = await api.clipperListSessions();
      setSessionsList(res.sessions || []);
      return res.sessions || [];
    } catch {
      return [];
    }
  }, []);

  const selectSession = useCallback(
    async (sid: string) => {
      if (!sid) {
        persistSessionId("");
        setSession(null);
        setEditableMoments([]);
        setRendering(false);
        return;
      }
      try {
        const full = await api.clipperSession(sid);
        persistSessionId(full.session_id);
        setSession(full);
        setTargetChannel(full.channel_id || "clipper");
        setRendering(full.status === "rendering");
        if (full.moments?.length) {
          setEditableMoments(
            full.moments.map((m) => ({
              ...m,
              selected: true,
              layout: m.suggested_layout || defaultLayout,
            })),
          );
        } else {
          setEditableMoments([]);
        }
      } catch (e) {
        persistSessionId("");
        notify(String(e), "err");
      }
    },
    [defaultLayout, notify, persistSessionId],
  );

  useEffect(() => {
    api.clipperLayouts()
      .then((res) => {
        if (res.layouts?.length) setLayouts(res.layouts);
      })
      .catch(() => {});
  }, []);

  // On mount: load recent/active sessions and resume active or saved session cleanly.
  useEffect(() => {
    let alive = true;
    (async () => {
      const list = await refreshSessions();
      if (!alive || list.length === 0) return;
      const savedId = localStorage.getItem(CLIPPER_SESSION_STORAGE) || "";
      const activeOne = list.find((s) => s.status === "analyzing" || s.status === "rendering");
      const savedOne = savedId ? list.find((s) => s.session_id === savedId) : undefined;
      const pick = activeOne || savedOne;
      if (pick) {
        await selectSession(pick.session_id);
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (clipperPreset?.default_font) {
      setCaptionFont(clipperPreset.default_font);
    }
  }, [clipperPreset?.default_font]);

  // Poll live analysis or batch clip rendering until complete.
  useEffect(() => {
    if (!session?.session_id) return;
    if (session.status !== "analyzing" && session.status !== "rendering") return;

    let alive = true;
    const poll = async () => {
      try {
        const next = await api.clipperSession(session.session_id);
        if (!alive) return;
        setSession(next);
        void refreshSessions();
        if (next.status === "ready" && next.moments?.length && editableMoments.length === 0) {
          setEditableMoments(
            next.moments.map((m) => ({
              ...m,
              selected: true,
              layout: m.suggested_layout || defaultLayout,
            })),
          );
          showJobPopup({
            dedupeKey: `clipper:${next.session_id}:ready`,
            title: next.source_info?.title || "Viral Moments Ready",
            msg: `Discovered ${next.moments.length} viral clip candidate(s) via Groq Whisper + AI scoring.`,
            kind: "ok",
            layerTag: "Viral Clipper · Scan",
          });
        }
        if (next.status === "done") {
          setRendering(false);
          await refreshJobs();
          const firstClip = next.clips?.[0];
          showJobPopup({
            dedupeKey: `clipper:${next.session_id}:done`,
            title: next.source_info?.title || "Viral Clips Rendered",
            msg: `Finished rendering ${(next.clips || []).length} viral 9:16 clip(s).`,
            kind: "ok",
            layerTag: "Viral Clipper · MP4",
            sticky: true,
            jobId: firstClip?.job_id,
            videoUrl: firstClip?.video_url,
            actionLabel: "Jump to Preview / Download",
            actionTo: firstClip?.job_id ? `/editor/${firstClip.job_id}` : "/library",
          });
        }
        if (next.status === "error" || next.status === "interrupted") {
          setRendering(false);
          showJobPopup({
            dedupeKey: `clipper:${next.session_id}:err`,
            title: next.source_info?.title || "Clipper Stopped",
            msg: next.error || "Clipper session stopped.",
            kind: "err",
            layerTag: "Viral Clipper",
          });
        }
      } catch {
        /* ignore transient poll error */
      }
    };

    const id = window.setInterval(() => {
      void poll();
    }, 2000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [
    session?.session_id,
    session?.status,
    editableMoments.length,
    defaultLayout,
    notify,
    showJobPopup,
    refreshJobs,
    refreshSessions,
  ]);

  const handleFile = (f?: File) => {
    if (!f) return;
    setSelectedFile(f);
    setSourceUrl("");
    notify(`Staged "${f.name}" (${(f.size / (1024 * 1024)).toFixed(1)} MB) for ingestion.`, "info");
  };

  const handleAnalyze = async () => {
    const cleanUrl = sourceUrl.trim();
    if (!cleanUrl && !selectedFile) {
      notify("Paste a YouTube/stream URL or drop a source video file first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    setSubmitting(true);
    setEditableMoments([]);
    try {
      let res: ClipperSession;
      if (selectedFile) {
        const fd = new FormData();
        fd.append("file", selectedFile);
        fd.append("max_clips", String(clipCount));
        fd.append("min_sec", String(minSec));
        fd.append("max_sec", String(maxSec));
        fd.append("channel_id", targetChannel);
        res = await api.clipperAnalyzeUpload(fd);
      } else {
        res = await api.clipperAnalyzeUrl({
          url: cleanUrl,
          max_clips: clipCount,
          min_sec: minSec,
          max_sec: maxSec,
          channel_id: targetChannel,
        });
      }
      setSession(res);
      persistSessionId(res.session_id);
      void refreshSessions();
      notify("Source ingestion started (Download -> Groq Whisper -> AI Viral Scoring).", "info");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSubmitting(false);
    }
  };

  const selectedMoments = useMemo(
    () => editableMoments.filter((m) => m.selected),
    [editableMoments],
  );

  const patchMoment = (idx: number, patch: Partial<EditableMoment>) => {
    setEditableMoments((prev) => prev.map((m, i) => (i === idx ? { ...m, ...patch } : m)));
  };

  const handleRenderSelected = async () => {
    if (!session?.session_id) return;
    if (selectedMoments.length === 0) {
      notify("Select at least one viral moment card to render.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    setRendering(true);
    try {
      const updated = await api.clipperRender(session.session_id, {
        channel_id: targetChannel,
        caption_font: captionFont,
        caption_anim: captionAnim,
        words_per_line: wordsPerLine,
        highlight_color: highlightColor,
        caption_position: "bottom",
        moments: selectedMoments.map((m) => ({
          id: m.id,
          title: m.title,
          hook_banner: m.hook_banner,
          start_sec: Number(m.start_sec),
          end_sec: Number(m.end_sec),
          layout: m.layout || defaultLayout,
          caption_font: m.caption_font || captionFont,
          caption_anim: m.caption_anim || captionAnim,
          words_per_line: wordsPerLine,
          highlight_color: highlightColor,
          caption_position: "bottom",
          highlight_words: m.highlight_words || [],
          hashtags: m.hashtags || [],
          youtube_caption: m.youtube_caption || "",
          instagram_caption: m.instagram_caption || "",
          reason: m.reason || "",
        })),
      });
      setSession(updated);
      void refreshSessions();
      notify(`Queued ${selectedMoments.length} sequential 9:16 render(s) into ${channelPresets[targetChannel]?.label || targetChannel}.`, "ok");
    } catch (e) {
      setRendering(false);
      notify(String(e), "err");
    }
  };

  const handleDeleteSession = async (sid: string) => {
    try {
      await api.clipperDeleteSession(sid);
      if (session?.session_id === sid) {
        await selectSession("");
      }
      await refreshSessions();
      notify("Deleted clipper session.", "ok");
    } catch (e) {
      notify(String(e), "err");
    }
  };

  const isAnalyzing = session?.status === "analyzing";
  const isRenderingBatch = rendering || session?.status === "rendering";

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Active & Recent Sessions Bar */}
      <Card
        title={`Active & Recent Sessions · ${sessionsList.length}`}
        sub="Sessions persist across reloads. Resume any active download/render or inspect past viral moments."
        right={
          <Btn
            variant="ghost"
            sm
            onClick={() => {
              void selectSession("");
              setSourceUrl("");
              setSelectedFile(null);
            }}
          >
            + New Clip Source
          </Btn>
        }
      >
        {sessionsList.length === 0 ? (
          <div className="tiny">No saved clipper sessions yet. Paste a link or drop an MP4 below to start one.</div>
        ) : (
          <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
            {sessionsList.slice(0, 12).map((s) => {
              const active = session?.session_id === s.session_id;
              const badge = sessionStatusLabel(s);
              const isBusy = s.status === "analyzing" || s.status === "rendering";
              return (
                <div
                  key={s.session_id}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 8,
                    padding: "6px 10px",
                    borderRadius: 10,
                    border: active ? "1.5px solid var(--brand)" : "1px solid var(--line)",
                    background: active ? "var(--brand-soft)" : "var(--muted)",
                  }}
                >
                  <button
                    type="button"
                    onClick={() => void selectSession(s.session_id)}
                    style={{
                      background: "none",
                      border: "none",
                      padding: 0,
                      color: "var(--text)",
                      cursor: "pointer",
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 7,
                      font: "inherit",
                      fontSize: 12.5,
                    }}
                  >
                    <strong style={{ maxWidth: 190, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {s.source_title}
                    </strong>
                    <Pill tone={badge.tone}>{badge.label}</Pill>
                    <span className="tiny">{fmtAgo(s.updated_at || s.created_at)}</span>
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleDeleteSession(s.session_id)}
                    title={isBusy ? "Wait for active task to finish" : "Delete session"}
                    style={{
                      background: "none",
                      border: "none",
                      padding: "0 4px",
                      color: isBusy ? "var(--dim)" : "var(--bad)",
                      cursor: isBusy ? "not-allowed" : "pointer",
                      fontSize: 12,
                      fontWeight: 700,
                    }}
                  >
                    Delete
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Top 2-Col Source Ingest + PeakCut Default Layout & Caption Config */}
      <div className="grid-2" style={{ alignItems: "start" }}>
        <Card
          className="hero"
          title="1. Source Ingest (URL or Local Upload)"
          sub="Ingest a YouTube / Twitch / VOD link or upload a long MP4 -> Groq Whisper word sync -> AI Viral Moment Discovery."
          right={<Pill tone="accent">{channelPresets[targetChannel]?.label || targetChannel}</Pill>}
        >
          <Field label="YouTube / Twitch / VOD URL">
            <input
              value={sourceUrl}
              onChange={(e) => {
                setSourceUrl(e.target.value);
                if (e.target.value.trim()) setSelectedFile(null);
              }}
              placeholder="https://www.youtube.com/watch?v=..."
              disabled={submitting || isAnalyzing}
            />
          </Field>

          <div
            className={`dropzone${dragging ? " drag" : ""}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFile(e.dataTransfer.files?.[0]);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/*"
              style={{ display: "none" }}
              onChange={(e) => {
                handleFile(e.target.files?.[0]);
                e.currentTarget.value = "";
              }}
            />
            <div style={{ fontWeight: 700, marginBottom: 4 }}>
              {selectedFile ? selectedFile.name : "Drop long-form .mp4 / .mkv / .mov here or click to browse"}
            </div>
            <div className="tiny">
              {selectedFile
                ? `${(selectedFile.size / (1024 * 1024)).toFixed(1)} MB staged · Ready to analyze`
                : "Auto-chunks >24MB audio cleanly for Groq whisper-large-v3-turbo"}
            </div>
          </div>

          <div className="grid-4" style={{ marginTop: 12, gap: 10 }}>
            <Field label="Target Channel">
              <select value={targetChannel} onChange={(e) => setTargetChannel(e.target.value as ChannelId)}>
                <option value="clipper">Viral Clips #3</option>
                <option value="chupchaap">ChupChaap</option>
                <option value="deadlock">Deadlock.2D</option>
              </select>
            </Field>
            <Field label="Max Clips (3-8)">
              <input
                type="number"
                min={1}
                max={8}
                value={clipCount}
                onChange={(e) => setClipCount(Math.max(1, Math.min(8, Number(e.target.value) || 5)))}
              />
            </Field>
            <Field label="Min Sec">
              <input
                type="number"
                min={10}
                max={50}
                value={minSec}
                onChange={(e) => setMinSec(Math.max(10, Number(e.target.value) || 20))}
              />
            </Field>
            <Field label="Max Sec">
              <input
                type="number"
                min={15}
                max={90}
                value={maxSec}
                onChange={(e) => setMaxSec(Math.max(15, Number(e.target.value) || 55))}
              />
            </Field>
          </div>

          <div className="row-between" style={{ marginTop: 12, flexWrap: "wrap", gap: 10 }}>
            <span className="tiny">
              Discovered clips save as first-class jobs under <code>data/outputs/{targetChannel}/</code>
            </span>
            <Btn
              variant="primary"
              onClick={handleAnalyze}
              disabled={submitting || isAnalyzing || (!sourceUrl.trim() && !selectedFile)}
            >
              {submitting || isAnalyzing ? <Spinner /> : "Analyze & Find Viral Moments"}
            </Btn>
          </div>
        </Card>

        <Card
          title="2. PeakCut 9:16 Layout & Captions"
          sub="Choose your default vertical framing & burned-in PeakCut caption preset (customizable per moment card below)."
          right={<Pill tone="ok">{defaultLayout}</Pill>}
        >
          <div className="layout-preview-grid">
            {layouts.map((opt) => {
              const active = defaultLayout === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  className={`layout-card${active ? " active" : ""}`}
                  onClick={() => setDefaultLayout(opt.id)}
                >
                  <div className="layout-wireframe">
                    {opt.boxes.map((b, i) => (
                      <div
                        key={i}
                        className="layout-box"
                        style={{
                          flex: b.flex,
                          display: "grid",
                          placeItems: "center",
                          fontSize: 9,
                          fontWeight: 700,
                          color: "var(--side-text)",
                        }}
                      >
                        {b.label}
                      </div>
                    ))}
                  </div>
                  <div style={{ fontWeight: 700, fontSize: 12.5 }}>{opt.label}</div>
                  <div className="tiny" style={{ lineHeight: 1.35 }}>
                    {opt.hint}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="grid-3" style={{ gap: 10, marginTop: 12 }}>
            <Field label="PeakCut Caption Font (11 Built-in)">
              <select
                value={captionFont}
                onChange={(e) => setCaptionFont(e.target.value)}
                style={{ fontFamily: captionFontStack(captionFont) }}
              >
                {FONT_FAMILIES.map((f) => (
                  <option key={f} value={f} style={{ fontFamily: captionFontStack(f) }}>
                    {f}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Caption Animation">
              <select
                value={captionAnim}
                onChange={(e) => setCaptionAnim(e.target.value as "pop" | "box" | "fill" | "none")}
              >
                <option value="pop">Pop (Bouncy Scale)</option>
                <option value="box">Box (Word Pill Box)</option>
                <option value="fill">Fill (Karaoke Fill)</option>
                <option value="none">None (Clean Static)</option>
              </select>
            </Field>
            <Field label="Words/Line & Highlight">
              <div className="row" style={{ gap: 6 }}>
                <select
                  value={wordsPerLine}
                  onChange={(e) => setWordsPerLine(Number(e.target.value))}
                  style={{ flex: 1 }}
                >
                  {[1, 2, 3, 4].map((n) => (
                    <option key={n} value={n}>
                      {n} word{n > 1 ? "s" : ""}
                    </option>
                  ))}
                </select>
                <input
                  type="color"
                  value={highlightColor}
                  onChange={(e) => setHighlightColor(e.target.value)}
                  style={{ width: 42, height: 36, padding: 3 }}
                  title="Active caption highlight color"
                />
              </div>
            </Field>
          </div>
        </Card>
      </div>

      {/* Live Ingestion / Render Progress */}
      {session &&
        (isAnalyzing || session.status === "error" || session.status === "interrupted" || isRenderingBatch) && (
          <Card
            title={session.source_info?.title || "Clipper Pipeline"}
            sub={session.stage}
            right={
              <Pill tone={session.status === "error" ? "err" : session.status === "interrupted" ? "warn" : "accent"}>
                {session.status.toUpperCase()}
              </Pill>
            }
          >
          <Bar
            value={session.progress || 0}
            label={`${Math.round((session.progress || 0) * 100)}% · ${session.stage}`}
          />
          {session.error && (
            <div style={{ marginTop: 8, fontSize: 12, color: "var(--bad)" }}>{session.error}</div>
          )}
        </Card>
      )}

      {/* Discovered Viral Moments Grid */}
      {editableMoments.length > 0 && (
        <Card
          title={`3. Discovered Viral Moments · ${editableMoments.length} ranked`}
          sub={`Source: ${session?.source_info?.title || "Video"} (${fmtTime(session?.source_info?.duration || 0)}) · Language: ${session?.detected_lang || "en"} · Words: ${session?.words_count || 0}`}
          right={
            <div className="row" style={{ gap: 8 }}>
              <Btn
                variant="ghost"
                sm
                onClick={() =>
                  setEditableMoments((prev) =>
                    prev.map((m) => ({ ...m, selected: selectedMoments.length < prev.length })),
                  )
                }
              >
                {selectedMoments.length < editableMoments.length ? "Select All" : "Clear All"}
              </Btn>
              <Btn
                variant="primary"
                onClick={handleRenderSelected}
                disabled={isRenderingBatch || selectedMoments.length === 0}
              >
                {isRenderingBatch ? (
                  <Spinner />
                ) : (
                  `Render Selected Clips (9:16) · ${selectedMoments.length}`
                )}
              </Btn>
            </div>
          }
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
              gap: 14,
            }}
          >
            {editableMoments.map((m, idx) => {
              const dur = Math.max(0, Number(m.end_sec) - Number(m.start_sec));
              return (
                <div
                  key={m.id || idx}
                  style={{
                    border: m.selected ? "1.5px solid var(--brand)" : "1px solid var(--line)",
                    background: m.selected ? "var(--brand-soft)" : "var(--muted)",
                    borderRadius: 12,
                    padding: 14,
                    display: "flex",
                    flexDirection: "column",
                    gap: 10,
                  }}
                >
                  <div className="row-between" style={{ gap: 8 }}>
                    <label className="row" style={{ gap: 8, fontWeight: 700, fontSize: 13.5, cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={m.selected}
                        onChange={(e) => patchMoment(idx, { selected: e.target.checked })}
                        style={{ width: "auto" }}
                      />
                      #{idx + 1} · {m.title}
                    </label>
                    <Pill tone={m.virality_score >= 85 ? "ok" : "accent"}>{m.virality_score}/100</Pill>
                  </div>

                  <div className="tiny" style={{ lineHeight: 1.4 }}>
                    {m.reason}
                  </div>

                  <Field label="Top Hook Banner (burned on frame)">
                    <input
                      value={m.hook_banner}
                      onChange={(e) => patchMoment(idx, { hook_banner: e.target.value })}
                      placeholder="Short 4-6 word top hook banner..."
                    />
                  </Field>

                  <div className="grid-3" style={{ gap: 8 }}>
                    <Field label="Start (sec)">
                      <input
                        type="number"
                        step="0.5"
                        min={0}
                        value={m.start_sec}
                        onChange={(e) => patchMoment(idx, { start_sec: Number(e.target.value) })}
                      />
                    </Field>
                    <Field label="End (sec)">
                      <input
                        type="number"
                        step="0.5"
                        min={m.start_sec + 3}
                        value={m.end_sec}
                        onChange={(e) => patchMoment(idx, { end_sec: Number(e.target.value) })}
                      />
                    </Field>
                    <Field label="Duration">
                      <div style={{ paddingTop: 6 }}>
                        <Pill tone={dur <= 60 ? "ok" : "warn"}>{dur.toFixed(1)}s</Pill>
                      </div>
                    </Field>
                  </div>

                  <div className="grid-3" style={{ gap: 8 }}>
                    <Field label="Layout">
                      <select
                        value={m.layout}
                        onChange={(e) => patchMoment(idx, { layout: e.target.value })}
                      >
                        {layouts.map((l) => (
                          <option key={l.id} value={l.id}>
                            {l.label}
                          </option>
                        ))}
                      </select>
                    </Field>
                    <Field label="Font Override">
                      <select
                        value={m.caption_font || captionFont}
                        onChange={(e) => patchMoment(idx, { caption_font: e.target.value })}
                      >
                        {FONT_FAMILIES.map((f) => (
                          <option key={f} value={f}>
                            {f}
                          </option>
                        ))}
                      </select>
                    </Field>
                    <Field label="Anim">
                      <select
                        value={m.caption_anim || captionAnim}
                        onChange={(e) =>
                          patchMoment(idx, {
                            caption_anim: e.target.value as "pop" | "box" | "fill" | "none",
                          })
                        }
                      >
                        <option value="pop">pop</option>
                        <option value="box">box</option>
                        <option value="fill">fill</option>
                        <option value="none">none</option>
                      </select>
                    </Field>
                  </div>

                  {m.hashtags && m.hashtags.length > 0 && (
                    <div className="row" style={{ flexWrap: "wrap", gap: 5 }}>
                      {m.hashtags.map((tag) => (
                        <Pill key={tag}>#{tag}</Pill>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Rendered Clips & 1-Click Publish / Frame Editor Actions */}
      {session && session.clips && session.clips.length > 0 && (
        <Card
          title={`4. Rendered 9:16 Viral Clips (${session.clips.filter((c) => c.status === "done").length}/${session.clips.length})`}
          sub={`Saved directly into Channel: ${channelPresets[targetChannel]?.label || targetChannel} for Library, Frame Editor & Auto-Publish.`}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(290px, 1fr))",
              gap: 16,
            }}
          >
            {session.clips.map((cl, i) => (
              <div
                key={`${cl.id}_${i}`}
                style={{
                  border: "1px solid var(--line)",
                  borderRadius: 12,
                  padding: 12,
                  background: "var(--bg)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div className="row-between" style={{ gap: 8 }}>
                  <strong style={{ fontSize: 13 }}>{cl.title}</strong>
                  <Pill
                    tone={
                      cl.status === "done"
                        ? "ok"
                        : cl.status === "error"
                        ? "err"
                        : "accent"
                    }
                  >
                    {cl.status.toUpperCase()}
                  </Pill>
                </div>

                {cl.status === "done" && cl.video_url ? (
                  <video
                    src={cl.video_url}
                    controls
                    playsInline
                    style={{
                      width: "100%",
                      aspectRatio: "9 / 16",
                      borderRadius: 10,
                      background: "#000",
                      objectFit: "cover",
                    }}
                  />
                ) : (
                  <div
                    style={{
                      width: "100%",
                      aspectRatio: "9 / 16",
                      borderRadius: 10,
                      background: "var(--muted)",
                      display: "grid",
                      placeItems: "center",
                      padding: 12,
                      textAlign: "center",
                    }}
                  >
                    {cl.status === "error" ? (
                      <span style={{ color: "var(--bad)", fontSize: 12 }}>{cl.error}</span>
                    ) : (
                      <div style={{ display: "grid", placeItems: "center", gap: 8 }}>
                        <Spinner />
                        <span className="tiny">
                          {cl.status === "rendering" ? "Rendering 9:16 30fps..." : "Waiting in sequential queue..."}
                        </span>
                      </div>
                    )}
                  </div>
                )}

                <div className="tiny">
                  Layout: <strong>{cl.layout}</strong> · {(cl.end_sec - cl.start_sec).toFixed(1)}s
                </div>

                {cl.status === "done" && cl.job_id && (
                  <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
                    <Btn
                      variant="primary"
                      sm
                      onClick={() => cl.job && setPublishJob(cl.job)}
                      disabled={!cl.job}
                    >
                      Publish (YT / IG)
                    </Btn>
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => navigate(`/editor/${cl.job_id}`)}
                    >
                      Open in Frame Editor
                    </Btn>
                    <a
                      className="btn ghost sm"
                      href={`${cl.video_url}?download=1`}
                      download
                    >
                      Download MP4
                    </a>
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {session && session.status === "ready" && editableMoments.length === 0 && (
        <Card title="No Viral Moments Found">
          <Empty>Try loosening the Min/Max clip duration range or trying another source clip.</Empty>
        </Card>
      )}

      {publishJob && (
        <PublishModal
          job={publishJob}
          onClose={() => setPublishJob(null)}
          onPublished={() => refreshJobs()}
          notify={notify}
        />
      )}
    </div>
  );
};
