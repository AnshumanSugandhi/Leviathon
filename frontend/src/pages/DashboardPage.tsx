import React, { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import type { ChannelId } from "../api/client";
import { Bar, Btn, Card, Empty, Pill, fmtAgo, fmtTime, statusClass } from "../components/ui";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

const CHANNEL_IDS: ChannelId[] = ["chupchaap", "deadlock", "clipper"];

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeChannel, setActiveChannel, channelLabel, channelPresets } = useChannel();
  const { jobs, setActiveJobId } = useStudio();

  const channelJobs = useMemo(() => {
    if (activeChannel === "all") return jobs;
    return jobs.filter((j) => (j.channel_id || "chupchaap") === activeChannel);
  }, [jobs, activeChannel]);

  const activeQueue = useMemo(
    () => channelJobs.filter((j) => j.status === "running" || j.status === "queued"),
    [channelJobs],
  );

  const stats = useMemo(() => {
    const ready = channelJobs.filter((j) => j.status === "done" || j.has_video).length;
    const drafts = channelJobs.filter((j) => j.status === "draft").length;
    const failed = channelJobs.filter((j) => j.status === "error").length;
    const finishedOrFailed = ready + failed;
    const successRate = finishedOrFailed > 0 ? Math.round((ready / finishedOrFailed) * 100) : 0;
    const totalVoiceSec = channelJobs.reduce((acc, j) => acc + Number(j.layers?.voice?.duration || 0), 0);
    const hdCount = channelJobs.filter((j) => (j.options?.quality || "hd").toLowerCase() === "hd").length;
    const draftQualityCount = channelJobs.length - hdCount;
    const seoReadyCount = channelJobs.filter((j) => Boolean(j.seo?.youtube?.title || j.seo?.instagram?.first_line)).length;
    return {
      total: channelJobs.length,
      ready,
      rendering: activeQueue.length,
      draftsAndErrors: drafts + failed,
      successRate,
      totalVoiceSec,
      hdCount,
      draftQualityCount,
      seoReadyCount,
    };
  }, [channelJobs, activeQueue.length]);

  const channelBreakdown = useMemo(
    () =>
      CHANNEL_IDS.map((cid) => {
        const list = jobs.filter((j) => (j.channel_id || "chupchaap") === cid);
        const ready = list.filter((j) => j.status === "done" || j.has_video).length;
        const active = list.filter((j) => j.status === "running" || j.status === "queued").length;
        const failed = list.filter((j) => j.status === "error").length;
        const preset = channelPresets[cid];
        return {
          id: cid,
          label: preset?.label || cid,
          engine: preset?.engine || "",
          total: list.length,
          ready,
          active,
          failed,
        };
      }),
    [jobs, channelPresets],
  );

  const recentExports = useMemo(() => channelJobs.slice(0, 6), [channelJobs]);
  const presetSummary = activeChannel !== "all" ? channelPresets[activeChannel] : undefined;

  return (
    <div>
      {/* Channel-filtered Stats */}
      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-val">{stats.total}</div>
          <div className="stat-lbl">
            Episodes · {channelLabel(activeChannel)}
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-val" style={{ color: "var(--good)" }}>{stats.ready}</div>
          <div className="stat-lbl">
            Ready Exports ({stats.successRate}% success)
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-val" style={{ color: "var(--brand)" }}>{stats.rendering}</div>
          <div className="stat-lbl">Active Render Queue</div>
        </div>
        <div className="stat-card">
          <div className="stat-val">{stats.draftsAndErrors}</div>
          <div className="stat-lbl">Drafts &amp; Attention</div>
        </div>
      </div>

      {/* Quick-Launch Cards */}
      <div className="launch-grid">
        <div className="launch-card">
          <div>
            <div className="row-between" style={{ marginBottom: 6 }}>
              <strong style={{ fontSize: 15 }}>Shorts Studio</strong>
              <Pill tone="accent">5-Layer Pipeline</Pill>
            </div>
            <p className="tiny" style={{ margin: 0, lineHeight: 1.5 }}>
              Write viral hooks, synthesize ElevenLabs or Edge-TTS voiceovers (or upload custom VO),
              direct 3D/2D scenes, cook thumbnails, and publish.
            </p>
            {presetSummary && (
              <div className="row" style={{ gap: 6, marginTop: 10, flexWrap: "wrap" }}>
                <Pill>{presetSummary.engine}</Pill>
                {presetSummary.default_set && <Pill>{presetSummary.default_set}</Pill>}
                <Pill>{presetSummary.default_font}</Pill>
              </div>
            )}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <Btn variant="primary" onClick={() => navigate("/studio")}>
              Open Shorts Studio →
            </Btn>
            <Btn variant="ghost" onClick={() => navigate("/skills")}>
              Manage Skills
            </Btn>
          </div>
        </div>

        <div className="launch-card">
          <div>
            <div className="row-between" style={{ marginBottom: 6 }}>
              <strong style={{ fontSize: 15 }}>Viral Clipper (#5)</strong>
              <Pill tone="ok">PeakCut Layouts</Pill>
            </div>
            <p className="tiny" style={{ margin: 0, lineHeight: 1.5 }}>
              Drop a long-form video or URL to isolate viral clips with facecam framing
              (<code>facecam_top</code>) and punchy animated captions.
            </p>
            <div className="row" style={{ gap: 6, marginTop: 10, flexWrap: "wrap" }}>
              <Pill>{channelPresets.clipper.default_layout || "facecam_top"}</Pill>
              <Pill>{channelPresets.clipper.default_font}</Pill>
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <Btn variant="primary" onClick={() => navigate("/clipper")}>
              Launch Viral Clipper →
            </Btn>
            <Btn variant="ghost" onClick={() => navigate("/tools/watermark")}>
              Watermark Remover
            </Btn>
          </div>
        </div>
      </div>

      {/* Channel Insights & Pipeline Health */}
      <div className="grid-2" style={{ marginBottom: 16 }}>
        <Card
          title="Channel Breakdown Insights"
          sub="Click any channel card to filter the entire studio to that channel."
          right={
            activeChannel !== "all" ? (
              <Btn variant="ghost" sm onClick={() => setActiveChannel("all")}>
                Show All Channels
              </Btn>
            ) : undefined
          }
        >
          <div className="grid-3">
            {channelBreakdown.map((ch) => {
              const selected = activeChannel === ch.id;
              return (
                <button
                  key={ch.id}
                  type="button"
                  className={`layout-card${selected ? " active" : ""}`}
                  onClick={() => setActiveChannel(selected ? "all" : ch.id)}
                >
                  <div className="row-between" style={{ width: "100%" }}>
                    <strong style={{ fontSize: 13 }}>{ch.label}</strong>
                    <Pill tone="accent">{ch.total}</Pill>
                  </div>
                  <div className="tiny">{ch.engine}</div>
                  <div className="row" style={{ gap: 6, flexWrap: "wrap", marginTop: 4 }}>
                    <Pill tone="ok">{ch.ready} ready</Pill>
                    {ch.active > 0 && <Pill tone="warn">{ch.active} active</Pill>}
                    {ch.failed > 0 && <Pill tone="err">{ch.failed} err</Pill>}
                  </div>
                </button>
              );
            })}
          </div>
        </Card>

        <Card
          title={`Pipeline Insights · ${channelLabel(activeChannel)}`}
          sub="Render quality mix, audio runtime, and publish readiness."
        >
          <div className="kv">
            <span>Render Success Rate</span>
            <span>{stats.successRate}% ({stats.ready} ready)</span>
            <span>Quality Split</span>
            <span>{stats.hdCount} HD · {stats.draftQualityCount} Draft</span>
            <span>Total Voiced Runtime</span>
            <span>{fmtTime(stats.totalVoiceSec)}</span>
            <span>Publish Pack Ready</span>
            <span>{stats.seoReadyCount} / {stats.total} episodes</span>
          </div>
        </Card>
      </div>

      {/* Active Render Queue */}
      {activeQueue.length > 0 && (
        <Card
          title={`Active Render Queue · ${activeQueue.length}`}
          sub="Live jobs currently queued or rendering."
          style={{ marginBottom: 14 }}
        >
          {activeQueue.map((job) => (
            <div key={job.id} className="job-card">
              <div className="job-thumb" />
              <div style={{ minWidth: 0 }}>
                <div className="job-title">{job.title}</div>
                <div className="row" style={{ gap: 6, marginBottom: 6, flexWrap: "wrap" }}>
                  <Pill tone="accent">{channelLabel(job.channel_id)}</Pill>
                  <Pill tone={statusClass(job.status)}>{job.status}</Pill>
                  <span className="tiny">{job.stage}</span>
                </div>
                <Bar value={job.progress || 0} />
              </div>
              <div className="row" style={{ gap: 6 }}>
                <span className="tiny">{Math.round((job.progress || 0) * 100)}%</span>
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => {
                    localStorage.setItem("leviathon.studioJobId", job.id);
                    navigate("/studio");
                  }}
                >
                  Inspect
                </Btn>
              </div>
            </div>
          ))}
        </Card>
      )}

      {/* Recent Exports */}
      <Card
        title={`Recent Exports · ${channelLabel(activeChannel)}`}
        sub="Newest-first across your selected channel filter."
        right={
          <Btn variant="ghost" sm onClick={() => navigate("/library")}>
            View All in Library →
          </Btn>
        }
      >
        {recentExports.length === 0 ? (
          <Empty>
            No episodes found for <strong>{channelLabel(activeChannel)}</strong> yet. Launch Shorts Studio to create one.
          </Empty>
        ) : (
          recentExports.map((job) => (
            <div key={job.id} className="job-card">
              {job.thumbnail_url ? (
                <img className="job-thumb" src={job.thumbnail_url} alt="" />
              ) : (
                <div className="job-thumb" />
              )}
              <div style={{ minWidth: 0 }}>
                <div className="job-title">{job.title}</div>
                <div className="row" style={{ gap: 6, marginBottom: 4, flexWrap: "wrap" }}>
                  <Pill tone="accent">{channelLabel(job.channel_id)}</Pill>
                  <Pill tone={statusClass(job.status)}>{job.status}</Pill>
                  <Pill>{(job.options?.quality || "hd").toUpperCase()}</Pill>
                  <span className="tiny">{fmtAgo(job.created)}</span>
                </div>
                <div className="tiny">{job.stage}</div>
              </div>
              <div className="row" style={{ gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => {
                    localStorage.setItem("leviathon.studioJobId", job.id);
                    navigate("/studio");
                  }}
                >
                  Studio
                </Btn>
                {job.has_video && (
                  <>
                    <Btn
                      variant="primary"
                      sm
                      onClick={() => {
                        setActiveJobId(job.id);
                        navigate(`/editor/${job.id}`);
                      }}
                    >
                      Frame Editor
                    </Btn>
                    <a className="btn btn-ghost btn-sm" href={job.video_url} download>
                      Download
                    </a>
                  </>
                )}
              </div>
            </div>
          ))
        )}
      </Card>
    </div>
  );
};
