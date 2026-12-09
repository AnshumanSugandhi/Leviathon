import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  api,
  type ChannelId,
  type InsightsSnapshot,
  type JobMetrics,
  type LiveInsightsSnapshot,
  type StudioJob,
} from "../api/client";
import { Bar, Btn, Card, Empty, Pill, Spinner, fmtAgo, fmtTime } from "../components/ui";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

const LAYER_LABELS: Array<{ key: string; name: string }> = [
  { key: "story", name: "01 · Story & Hooks" },
  { key: "voice", name: "02 · Voice & Timing" },
  { key: "visuals", name: "03 · Visuals & 3D" },
  { key: "thumbnail", name: "04 · Thumbnail" },
  { key: "publish", name: "05 · Publish Pack" },
];

function computeFallbackInsights(
  jobs: StudioJob[],
  channelId: string,
  channelPresets: Record<ChannelId, { label: string; engine: string }>,
): InsightsSnapshot {
  const scoped = channelId === "all" ? jobs : jobs.filter((j) => (j.channel_id || "chupchaap") === channelId);
  const ready = scoped.filter((j) => j.status === "done" || j.has_video).length;
  const running = scoped.filter((j) => j.status === "running" || j.status === "queued").length;
  const failed = scoped.filter((j) => j.status === "error").length;
  const draft = scoped.filter((j) => j.status === "draft").length;
  const denom = ready + failed;
  const hdCount = scoped.filter((j) => (j.options?.quality || "hd").toLowerCase() === "hd").length;
  const totalVoiceSec = scoped.reduce((acc, j) => acc + Number(j.layers?.voice?.duration || 0), 0);
  const voicedCount = scoped.filter((j) => Number(j.layers?.voice?.duration || 0) > 0).length;
  const totalScenes = scoped.reduce((acc, j) => acc + (j.script?.scenes?.length || 0), 0);
  const seoReady = scoped.filter((j) => Boolean(j.seo?.youtube?.title || j.seo?.instagram?.first_line)).length;
  const thumbReady = scoped.filter((j) => Boolean(j.has_thumbnail)).length;

  const layers: InsightsSnapshot["layers"] = {};
  const story_models: Record<string, number> = {};
  const voice_engines: Record<string, number> = {};
  const visual_engines: Record<string, number> = {};
  const seo_models: Record<string, number> = {};

  for (const { key } of LAYER_LABELS) {
    layers[key] = { done: 0, running: 0, error: 0, pending: 0, engines: {} };
  }

  let totalViews = 0;
  let totalLikes = 0;
  let totalComments = 0;
  let totalShares = 0;

  for (const j of scoped) {
    for (const { key } of LAYER_LABELS) {
      const ld = j.layers?.[key] || {};
      const st = String(ld.status || "pending").toLowerCase();
      if (st === "done" || st === "running" || st === "error" || st === "pending") {
        layers[key][st] += 1;
      } else {
        layers[key].pending += 1;
      }
      const eng = String(ld.engine || ld.model || "").trim();
      if (eng) {
        layers[key].engines[eng] = (layers[key].engines[eng] || 0) + 1;
        if (key === "story") story_models[eng] = (story_models[eng] || 0) + 1;
        if (key === "voice") voice_engines[eng] = (voice_engines[eng] || 0) + 1;
        if (key === "visuals") visual_engines[eng] = (visual_engines[eng] || 0) + 1;
        if (key === "publish") seo_models[eng] = (seo_models[eng] || 0) + 1;
      }
    }
    if (j.metrics) {
      totalViews += j.metrics.views || 0;
      totalLikes += j.metrics.likes || 0;
      totalComments += j.metrics.comments || 0;
      totalShares += j.metrics.shares || 0;
    }
  }

  const by_channel = (["chupchaap", "deadlock", "clipper"] as ChannelId[]).map((cid) => {
    const list = jobs.filter((j) => (j.channel_id || "chupchaap") === cid);
    const chReady = list.filter((j) => j.status === "done" || j.has_video).length;
    const chFailed = list.filter((j) => j.status === "error").length;
    const chRunning = list.filter((j) => j.status === "running" || j.status === "queued").length;
    const chDenom = chReady + chFailed;
    return {
      channel_id: cid,
      label: channelPresets[cid]?.label || cid,
      engine: channelPresets[cid]?.engine || "",
      total: list.length,
      ready: chReady,
      running: chRunning,
      failed: chFailed,
      success_rate: chDenom > 0 ? Math.round((chReady / chDenom) * 100) : 0,
      seo_ready: list.filter((j) => Boolean(j.seo?.youtube?.title || j.seo?.instagram?.first_line)).length,
      views: list.reduce((acc, j) => acc + Number(j.metrics?.views || 0), 0),
    };
  });

  return {
    channel_id: channelId,
    summary: {
      total: scoped.length,
      ready,
      running,
      failed,
      draft,
      success_rate: denom > 0 ? Math.round((ready / denom) * 100) : 0,
      hd_count: hdCount,
      draft_quality_count: scoped.length - hdCount,
      total_voice_sec: Math.round(totalVoiceSec),
      avg_voice_sec: voicedCount > 0 ? Math.round((totalVoiceSec / voicedCount) * 10) / 10 : 0,
      total_scenes: totalScenes,
      seo_ready: seoReady,
      thumbnail_ready: thumbReady,
      total_views: totalViews,
      total_likes: totalLikes,
      total_comments: totalComments,
      total_shares: totalShares,
    },
    by_channel,
    layers,
    engines: { story_models, voice_engines, visual_engines, seo_models },
    recent_errors: scoped
      .filter((j) => j.status === "error")
      .slice(0, 8)
      .map((j) => ({
        id: j.id,
        channel_id: j.channel_id,
        title: j.title,
        stage: j.stage,
        error: String(j.error || "").slice(0, 240),
        created: j.created,
      })),
    publish_ready: scoped
      .filter((j) => j.has_video)
      .map((j) => ({
        id: j.id,
        channel_id: j.channel_id,
        title: j.title,
        created: j.created,
        quality: (j.options?.quality || "hd").toUpperCase(),
        has_thumbnail: Boolean(j.has_thumbnail),
        has_youtube_seo: Boolean(j.seo?.youtube?.title),
        has_instagram_seo: Boolean(j.seo?.instagram?.first_line),
        metrics: j.metrics || { views: 0, likes: 0, comments: 0, shares: 0, youtube_url: "", instagram_url: "" },
        video_url: j.video_url || "",
      })),
  };
}

export const InsightsPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeChannel, setActiveChannel, channelLabel, channelPresets } = useChannel();
  const { jobs, setActiveJobId, refreshJobs, notify } = useStudio();

  const [snapshot, setSnapshot] = useState<InsightsSnapshot | null>(null);
  const [liveData, setLiveData] = useState<LiveInsightsSnapshot | null>(null);
  const [liveDays, setLiveDays] = useState<number>(28);
  const [liveLoading, setLiveLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [editingId, setEditingId] = useState<string>("");
  const [metricsDraft, setMetricsDraft] = useState<JobMetrics>({
    views: 0,
    likes: 0,
    comments: 0,
    shares: 0,
    youtube_url: "",
    instagram_url: "",
  });
  const [savingMetrics, setSavingMetrics] = useState(false);

  const loadInsights = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.insights(activeChannel);
      setSnapshot(res);
    } catch {
      setSnapshot(computeFallbackInsights(jobs, activeChannel, channelPresets));
    } finally {
      setLoading(false);
    }
  }, [activeChannel, jobs, channelPresets]);

  const loadLiveInsights = useCallback(
    async (refresh = false) => {
      setLiveLoading(true);
      try {
        const ch = activeChannel || "all";
        const res = await api.liveInsights(ch, liveDays, refresh);
        setLiveData(res);
      } catch {
        // Keep existing or fallback silently
      } finally {
        setLiveLoading(false);
      }
    },
    [activeChannel, liveDays],
  );

  useEffect(() => {
    loadInsights();
  }, [loadInsights]);

  useEffect(() => {
    loadLiveInsights(false);
  }, [loadLiveInsights]);

  const data = useMemo(
    () => snapshot || computeFallbackInsights(jobs, activeChannel, channelPresets),
    [snapshot, jobs, activeChannel, channelPresets],
  );

  const openMetricsEditor = (jobId: string, existing: JobMetrics) => {
    if (editingId === jobId) {
      setEditingId("");
      return;
    }
    setEditingId(jobId);
    setMetricsDraft({
      views: existing.views || 0,
      likes: existing.likes || 0,
      comments: existing.comments || 0,
      shares: existing.shares || 0,
      youtube_url: existing.youtube_url || "",
      instagram_url: existing.instagram_url || "",
    });
  };

  const saveMetrics = async (jobId: string) => {
    setSavingMetrics(true);
    try {
      await api.saveJobMetrics(jobId, metricsDraft);
      notify("Saved post-publish performance metrics.", "ok");
      setEditingId("");
      await refreshJobs();
      await loadInsights();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSavingMetrics(false);
    }
  };

  const renderEnginePills = (map: Record<string, number>, emptyText: string) => {
    const entries = Object.entries(map).sort((a, b) => b[1] - a[1]);
    if (entries.length === 0) return <span className="tiny">{emptyText}</span>;
    return (
      <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
        {entries.map(([name, count]) => (
          <Pill key={name} tone="accent">
            {name} · {count}
          </Pill>
        ))}
      </div>
    );
  };

  return (
    <div>
      {/* Live YouTube Analytics & Instagram Insights Card */}
      <Card
        title="Live Channel Analytics (YouTube & Instagram)"
        sub={
          liveData
            ? `Source: ${liveData.source.toUpperCase()} · Last ${liveData.days}d${
                liveData.totals.best_posting_hour_ist
                  ? ` · Best IST Window: ${liveData.totals.best_posting_hour_ist}`
                  : ""
              }`
            : "Real-time views, retention, engagement, and top videos from connected accounts."
        }
        right={
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <select
              value={liveDays}
              onChange={(e) => setLiveDays(Number(e.target.value))}
              style={{ width: 96 }}
            >
              <option value={7}>Last 7d</option>
              <option value={28}>Last 28d</option>
              <option value={90}>Last 90d</option>
            </select>
            <Btn variant="ghost" sm onClick={() => loadLiveInsights(true)} disabled={liveLoading}>
              {liveLoading ? (
                <>
                  <Spinner /> Syncing…
                </>
              ) : (
                "Refresh Live"
              )}
            </Btn>
          </div>
        }
        style={{ marginBottom: 14 }}
      >
        {liveData?.needs_reauth && (
          <div
            style={{
              padding: "10px 14px",
              marginBottom: 12,
              borderRadius: 10,
              border: "1px solid var(--warn)",
              background: "rgba(245, 158, 11, 0.12)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              flexWrap: "wrap",
            }}
          >
            <div style={{ fontSize: 12.5 }}>
              <strong>Reconnect {liveData.reauth_platforms.join(" & ")} to enable Analytics</strong> — your current token
              lacks Analytics / Insights read scopes.
            </div>
            <Btn variant="primary" sm onClick={() => navigate("/settings")}>
              Open Settings →
            </Btn>
          </div>
        )}

        <div className="stat-grid" style={{ marginBottom: 12 }}>
          <div className="stat-card">
            <div className="stat-val" style={{ color: "var(--brand)" }}>
              {(liveData?.totals.views ?? 0).toLocaleString()}
            </div>
            <div className="stat-lbl">
              Live Views / Plays
              {liveData?.platforms.youtube.account_name ? ` · YT: ${liveData.platforms.youtube.account_name}` : ""}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-val" style={{ color: "var(--good)" }}>
              {liveData?.totals.avg_view_percentage ? `${liveData.totals.avg_view_percentage}%` : "—"}
            </div>
            <div className="stat-lbl">
              Avg Retention ({liveData?.totals.avg_view_duration_sec ?? 0}s avg duration)
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-val">
              {(liveData?.totals.likes ?? 0).toLocaleString()} / {(liveData?.totals.shares ?? 0).toLocaleString()}
            </div>
            <div className="stat-lbl">
              Likes / Shares ({(liveData?.totals.saves ?? 0).toLocaleString()} saves ·{" "}
              {(liveData?.totals.comments ?? 0).toLocaleString()} comments)
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-val" style={{ color: "var(--accent)" }}>
              +{(liveData?.totals.subscribers_gained ?? 0).toLocaleString()}
            </div>
            <div className="stat-lbl">
              Subscribers Gained · Best Time: {liveData?.totals.best_posting_hour_ist || "13:00 IST"}
            </div>
          </div>
        </div>

        {liveData && liveData.top_videos.length > 0 ? (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border)", color: "var(--muted-fg)" }}>
                  <th style={{ padding: "6px 8px" }}>Episode / Reel</th>
                  <th style={{ padding: "6px 8px" }}>Platform</th>
                  <th style={{ padding: "6px 8px" }}>Views</th>
                  <th style={{ padding: "6px 8px" }}>Retention</th>
                  <th style={{ padding: "6px 8px" }}>Likes</th>
                  <th style={{ padding: "6px 8px" }}>Shares</th>
                  <th style={{ padding: "6px 8px" }}>Saves</th>
                </tr>
              </thead>
              <tbody>
                {liveData.top_videos.slice(0, 12).map((v) => {
                  const retVal = v.retention ?? v.avg_view_percentage;
                  const isPending = retVal === null || retVal === undefined;
                  return (
                    <tr key={`${v.platform}-${v.id}`} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td style={{ padding: "8px" }}>
                        <div className="row" style={{ gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                          {v.url ? (
                            <a href={v.url} target="_blank" rel="noreferrer" style={{ fontWeight: 600 }}>
                              {v.title}
                            </a>
                          ) : (
                            <span style={{ fontWeight: 600 }}>{v.title}</span>
                          )}
                          {v.is_new && <Pill tone="ok">NEW</Pill>}
                        </div>
                      </td>
                      <td style={{ padding: "8px" }}>
                        <Pill tone={v.platform === "youtube" ? "err" : "accent"}>{v.platform}</Pill>
                      </td>
                      <td style={{ padding: "8px", fontWeight: 700 }}>{v.views.toLocaleString()}</td>
                      <td style={{ padding: "8px" }}>
                        {isPending ? (
                          v.platform === "youtube" ? <Pill tone="warn">Pending</Pill> : "—"
                        ) : (
                          `${retVal}% (${v.avg_view_duration_sec ?? 0}s)`
                        )}
                      </td>
                      <td style={{ padding: "8px" }}>{v.likes.toLocaleString()}</td>
                      <td style={{ padding: "8px" }}>{v.shares.toLocaleString()}</td>
                      <td style={{ padding: "8px" }}>{v.saves.toLocaleString()}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>
            {liveData?.source === "disconnected"
              ? "No YouTube or Instagram account mapped to this channel yet. Connect accounts in Settings to pull live analytics."
              : "No recent video analytics returned for this window yet."}
          </Empty>
        )}
      </Card>

      {/* Top KPI Row */}
      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-val">{data.summary.total}</div>
          <div className="stat-lbl">Total Episodes · {channelLabel(activeChannel)}</div>
        </div>
        <div className="stat-card">
          <div className="stat-val" style={{ color: "var(--good)" }}>{data.summary.success_rate}%</div>
          <div className="stat-lbl">
            Completion Rate ({data.summary.ready} ready / {data.summary.failed} failed)
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-val">{fmtTime(data.summary.total_voice_sec)}</div>
          <div className="stat-lbl">
            Voiced Runtime (avg {data.summary.avg_voice_sec}s · {data.summary.total_scenes} scenes)
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-val" style={{ color: "var(--brand)" }}>
            {data.summary.total_views.toLocaleString()}
          </div>
          <div className="stat-lbl">
            Logged Views ({data.summary.total_likes.toLocaleString()} likes · {data.summary.seo_ready} SEO packs)
          </div>
        </div>
      </div>

      {/* Per-Channel Comparison */}
      <Card
        title="Channel Performance Comparison"
        sub="Side-by-side breakdown across all 3 channels. Click a channel to filter insights."
        right={
          <div className="row" style={{ gap: 8 }}>
            {loading && <Spinner />}
            {activeChannel !== "all" && (
              <Btn variant="ghost" sm onClick={() => setActiveChannel("all")}>
                Reset Filter
              </Btn>
            )}
          </div>
        }
      >
        <div className="grid-3">
          {data.by_channel.map((ch) => {
            const selected = activeChannel === ch.channel_id;
            return (
              <button
                key={ch.channel_id}
                type="button"
                className={`layout-card${selected ? " active" : ""}`}
                onClick={() => setActiveChannel(selected ? "all" : ch.channel_id)}
              >
                <div className="row-between" style={{ width: "100%" }}>
                  <strong style={{ fontSize: 13.5 }}>{ch.label}</strong>
                  <Pill tone="accent">{ch.total} jobs</Pill>
                </div>
                <div className="tiny">Engine: <code>{ch.engine}</code></div>
                <div className="kv" style={{ width: "100%", marginTop: 6 }}>
                  <span>Success Rate</span>
                  <span>{ch.success_rate}% ({ch.ready} ready)</span>
                  <span>SEO Ready</span>
                  <span>{ch.seo_ready} / {ch.total}</span>
                  <span>Logged Views</span>
                  <span>{ch.views.toLocaleString()}</span>
                </div>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Layer Health & Engine Distribution */}
      <div className="grid-2" style={{ marginTop: 14 }}>
        <Card
          title="5-Layer Pipeline Health"
          sub="Completion vs failure ratio across Story, Voice, Visuals, Thumbnail, and Publish."
        >
          {LAYER_LABELS.map(({ key, name }) => {
            const st = data.layers[key] || { done: 0, running: 0, error: 0, pending: 0, engines: {} };
            const total = Math.max(1, st.done + st.running + st.error + st.pending);
            const ratio = st.done / total;
            return (
              <div key={key} style={{ marginBottom: 14 }}>
                <div className="row-between" style={{ marginBottom: 5 }}>
                  <strong style={{ fontSize: 12.5 }}>{name}</strong>
                  <div className="row" style={{ gap: 6 }}>
                    <Pill tone="ok">{st.done} done</Pill>
                    {st.error > 0 && <Pill tone="err">{st.error} err</Pill>}
                    <span className="tiny">{Math.round(ratio * 100)}%</span>
                  </div>
                </div>
                <Bar value={ratio} />
              </div>
            );
          })}
        </Card>

        <Card
          title="Models & Engines Breakdown"
          sub="Observed usage across LLM providers, voice engines, and render targets."
        >
          <div style={{ marginBottom: 12 }}>
            <div className="tiny" style={{ fontWeight: 700, marginBottom: 5 }}>Story Models (Layer 01)</div>
            {renderEnginePills(data.engines.story_models, "No story runs recorded yet.")}
          </div>
          <div style={{ marginBottom: 12 }}>
            <div className="tiny" style={{ fontWeight: 700, marginBottom: 5 }}>Voice Engines (Layer 02)</div>
            {renderEnginePills(data.engines.voice_engines, "No voice runs recorded yet.")}
          </div>
          <div style={{ marginBottom: 12 }}>
            <div className="tiny" style={{ fontWeight: 700, marginBottom: 5 }}>Visual Engines (Layer 03)</div>
            {renderEnginePills(data.engines.visual_engines, "No render runs recorded yet.")}
          </div>
          <div style={{ marginBottom: 12 }}>
            <div className="tiny" style={{ fontWeight: 700, marginBottom: 5 }}>SEO Models (Layer 05)</div>
            {renderEnginePills(data.engines.seo_models, "No publish pack runs recorded yet.")}
          </div>
          <div className="kv" style={{ marginTop: 8 }}>
            <span>Quality Split</span>
            <span>{data.summary.hd_count} HD · {data.summary.draft_quality_count} Draft</span>
            <span>Thumbnails Ready</span>
            <span>{data.summary.thumbnail_ready} / {data.summary.total}</span>
          </div>
        </Card>
      </div>

      {/* Post-Publish Performance & Readiness */}
      <Card
        title={`Post-Publish Performance & Readiness · ${data.publish_ready.length}`}
        sub="Log YouTube Shorts & Instagram Reels metrics on rendered exports to track real channel performance."
        style={{ marginTop: 14 }}
      >
        {data.publish_ready.length === 0 ? (
          <Empty>No rendered videos in this channel scope yet.</Empty>
        ) : (
          data.publish_ready.map((item) => {
            const isEditing = editingId === item.id;
            return (
              <div key={item.id} className="job-card" style={{ display: "block" }}>
                <div className="row-between" style={{ flexWrap: "wrap", gap: 10 }}>
                  <div style={{ minWidth: 0 }}>
                    <div className="job-title">{item.title}</div>
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                      <Pill tone="accent">{channelLabel(item.channel_id)}</Pill>
                      <Pill>{item.quality}</Pill>
                      <Pill tone={item.has_youtube_seo ? "ok" : "warn"}>
                        YT SEO {item.has_youtube_seo ? "✓" : "—"}
                      </Pill>
                      <Pill tone={item.has_instagram_seo ? "ok" : "warn"}>
                        IG SEO {item.has_instagram_seo ? "✓" : "—"}
                      </Pill>
                      <Pill tone={item.has_thumbnail ? "ok" : "warn"}>
                        Thumb {item.has_thumbnail ? "✓" : "—"}
                      </Pill>
                      <span className="tiny">
                        {item.metrics.views.toLocaleString()} views · {item.metrics.likes.toLocaleString()} likes
                      </span>
                    </div>
                  </div>
                  <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => openMetricsEditor(item.id, item.metrics)}
                    >
                      {isEditing ? "Cancel" : "Log Metrics"}
                    </Btn>
                    <Btn
                      variant="primary"
                      sm
                      onClick={() => {
                        setActiveJobId(item.id);
                        navigate(`/editor/${item.id}`);
                      }}
                    >
                      Frame Editor
                    </Btn>
                  </div>
                </div>

                {isEditing && (
                  <div
                    style={{
                      marginTop: 12,
                      paddingTop: 12,
                      borderTop: "1px solid var(--line)",
                    }}
                  >
                    <div className="grid-3" style={{ gap: 10 }}>
                      <div>
                        <label className="tiny">Views</label>
                        <input
                          type="number"
                          min={0}
                          value={metricsDraft.views}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, views: Number(e.target.value) || 0 }))
                          }
                        />
                      </div>
                      <div>
                        <label className="tiny">Likes</label>
                        <input
                          type="number"
                          min={0}
                          value={metricsDraft.likes}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, likes: Number(e.target.value) || 0 }))
                          }
                        />
                      </div>
                      <div>
                        <label className="tiny">Comments</label>
                        <input
                          type="number"
                          min={0}
                          value={metricsDraft.comments}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, comments: Number(e.target.value) || 0 }))
                          }
                        />
                      </div>
                    </div>
                    <div className="grid-3" style={{ gap: 10, marginTop: 8 }}>
                      <div>
                        <label className="tiny">Shares</label>
                        <input
                          type="number"
                          min={0}
                          value={metricsDraft.shares}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, shares: Number(e.target.value) || 0 }))
                          }
                        />
                      </div>
                      <div>
                        <label className="tiny">YouTube Shorts URL</label>
                        <input
                          value={metricsDraft.youtube_url || ""}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, youtube_url: e.target.value }))
                          }
                          placeholder="https://youtube.com/shorts/..."
                        />
                      </div>
                      <div>
                        <label className="tiny">Instagram Reel URL</label>
                        <input
                          value={metricsDraft.instagram_url || ""}
                          onChange={(e) =>
                            setMetricsDraft((m) => ({ ...m, instagram_url: e.target.value }))
                          }
                          placeholder="https://instagram.com/reel/..."
                        />
                      </div>
                    </div>
                    <div className="row" style={{ justifyContent: "flex-end", marginTop: 10 }}>
                      <Btn
                        variant="primary"
                        sm
                        onClick={() => saveMetrics(item.id)}
                        disabled={savingMetrics}
                      >
                        {savingMetrics ? <Spinner /> : "Save Metrics"}
                      </Btn>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </Card>

      {/* Failure Diagnostics */}
      <Card
        title={`Failure Diagnostics · ${data.recent_errors.length}`}
        sub="Recent failed or interrupted jobs with stage and root-cause error snippets."
        style={{ marginTop: 14 }}
      >
        {data.recent_errors.length === 0 ? (
          <Empty>No failed jobs in this channel filter.</Empty>
        ) : (
          data.recent_errors.map((err) => (
            <div key={err.id} className="job-card" style={{ display: "block" }}>
              <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  <strong>{err.title}</strong>
                  <Pill tone="accent">{channelLabel(err.channel_id)}</Pill>
                  <Pill tone="err">{err.stage}</Pill>
                  <span className="tiny">{fmtAgo(err.created)}</span>
                </div>
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => {
                    localStorage.setItem("leviathon.studioJobId", err.id);
                    navigate("/studio");
                  }}
                >
                  Open in Studio
                </Btn>
              </div>
              {err.error && (
                <div className="tiny" style={{ color: "var(--bad)", marginTop: 6 }}>
                  {err.error}
                </div>
              )}
            </div>
          ))
        )}
      </Card>
    </div>
  );
};
