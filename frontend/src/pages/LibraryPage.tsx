import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type ChannelId, type StudioJob } from "../api/client";
import { PublishModal } from "../components/PublishModal";
import { Bar, Btn, Card, Empty, Pill, Spinner, fmtAgo, statusClass } from "../components/ui";
import { CHANNEL_LIST, useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

const STATUS_FILTERS = [
  { key: "all", label: "All" },
  { key: "running", label: "Rendering" },
  { key: "done", label: "Ready" },
  { key: "error", label: "Failed" },
  { key: "draft", label: "Draft" },
] as const;

function buildCaptionText(job: StudioJob): string {
  const ig = job.seo?.instagram;
  if (ig && (ig.first_line || ig.caption || ig.hashtags?.length)) {
    const tags = (ig.hashtags || [])
      .map((h) => h.replace(/^#/, "").trim())
      .filter(Boolean)
      .map((h) => `#${h}`)
      .join(" ");
    return [ig.first_line?.trim(), ig.caption?.trim(), tags].filter(Boolean).join("\n\n");
  }
  const yt = job.seo?.youtube;
  if (yt && (yt.title || yt.description)) {
    return [yt.title?.trim(), yt.description?.trim()].filter(Boolean).join("\n\n");
  }
  return job.title || "";
}

export const LibraryPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeChannel, channelPresets } = useChannel();
  const { jobs: globalJobs, activeJobId, setActiveJobId, refreshJobs, notify } = useStudio();

  const [channelTab, setChannelTab] = useState<string>(activeChannel);
  const [statusFilter, setStatusFilter] = useState<(typeof STATUS_FILTERS)[number]["key"]>("all");
  const [search, setSearch] = useState("");
  const [filteredJobs, setFilteredJobs] = useState<StudioJob[]>(globalJobs);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState("");
  const [publishTarget, setPublishTarget] = useState<StudioJob | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const deleteTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (deleteTimerRef.current) window.clearTimeout(deleteTimerRef.current);
    };
  }, []);

  useEffect(() => {
    setChannelTab(activeChannel);
  }, [activeChannel]);

  const applyLocalFilter = useCallback(
    (source: StudioJob[]) => {
      const q = search.trim().toLowerCase();
      return source.filter((j) => {
        const chId = j.channel_id || "chupchaap";
        const chOk = channelTab === "all" || chId === channelTab;
        const stOk =
          statusFilter === "all" ||
          (statusFilter === "running" && (j.status === "running" || j.status === "queued")) ||
          j.status === statusFilter;
        const qOk =
          !q ||
          j.title.toLowerCase().includes(q) ||
          (j.stage || "").toLowerCase().includes(q) ||
          j.id.toLowerCase().includes(q);
        return chOk && stOk && qOk;
      });
    },
    [channelTab, statusFilter, search],
  );

  const fetchFiltered = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listJobs({
        channel_id: channelTab,
        status: statusFilter,
        search,
      });
      setFilteredJobs(applyLocalFilter(res.jobs));
    } catch {
      setFilteredJobs(applyLocalFilter(globalJobs));
    } finally {
      setLoading(false);
    }
  }, [channelTab, statusFilter, search, globalJobs, applyLocalFilter]);

  useEffect(() => {
    const t = setTimeout(() => {
      fetchFiltered();
    }, 120);
    return () => clearTimeout(t);
  }, [fetchFiltered]);

  const rerender = async (job: StudioJob, quality: "draft" | "hd") => {
    setBusy(`${job.id}:${quality}`);
    try {
      await api.rerender(job.id, quality);
      notify(`${quality.toUpperCase()} re-render queued for "${job.title}".`, "ok");
      await refreshJobs();
      await fetchFiltered();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const changeJobChannel = async (job: StudioJob, next: ChannelId) => {
    if (next === (job.channel_id || "chupchaap")) return;
    setBusy(`${job.id}:channel`);
    try {
      const res = await api.updateJobChannel(job.id, next, true);
      const moved = res.upload_schedule_updated + res.instagram_schedule_updated;
      notify(
        `Moved "${job.title}" to ${channelPresets[next]?.label || next}${moved ? ` · ${moved} pending upload${moved === 1 ? "" : "s"} re-routed` : ""}.`,
        "ok",
      );
      await refreshJobs();
      await fetchFiltered();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const copyCaption = async (job: StudioJob) => {
    const text = buildCaptionText(job);
    if (!text) {
      notify("No caption or title available to copy yet.", "err");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      notify(`Copied caption for "${job.title}" to clipboard.`, "ok");
    } catch {
      notify("Clipboard copy failed — check browser permissions.", "err");
    }
  };

  const armDelete = (jobId: string) => {
    if (deleteTimerRef.current) window.clearTimeout(deleteTimerRef.current);
    setConfirmDeleteId(jobId);
    deleteTimerRef.current = window.setTimeout(() => {
      setConfirmDeleteId((cur) => (cur === jobId ? null : cur));
    }, 4000);
  };

  const cancelDelete = () => {
    if (deleteTimerRef.current) window.clearTimeout(deleteTimerRef.current);
    setConfirmDeleteId(null);
  };

  const handleDeleteJob = async (job: StudioJob) => {
    cancelDelete();
    setBusy(`${job.id}:delete`);
    try {
      await api.deleteJob(job.id);
      if (activeJobId === job.id) setActiveJobId("");
      if (localStorage.getItem("leviathon.studioJobId") === job.id) {
        localStorage.removeItem("leviathon.studioJobId");
      }
      await refreshJobs();
      await fetchFiltered();
      notify(`Deleted ${job.title}`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  return (
    <Card
      title={`Channel Library · ${filteredJobs.length}`}
      sub="All channel outputs sorted newest-first. Filter by channel, status, or keyword."
      right={
        <input
          placeholder="Search episodes…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ maxWidth: 260 }}
        />
      }
    >
      {/* Channel Tabs */}
      <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
        {CHANNEL_LIST.map((ch) => (
          <button
            key={ch.id}
            type="button"
            className={`chip ${channelTab === ch.id ? "active" : ""}`}
            onClick={() => setChannelTab(ch.id)}
          >
            {ch.label}
          </button>
        ))}
      </div>

      {/* Status Filter */}
      <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            className={`chip ${statusFilter === f.key ? "active" : ""}`}
            onClick={() => setStatusFilter(f.key)}
          >
            {f.label}
          </button>
        ))}
        {loading && <Spinner />}
      </div>

      {filteredJobs.length === 0 && <Empty>No jobs match this channel or filter.</Empty>}

      {filteredJobs.map((job) => {
        const quality = (job.options?.quality || "hd").toUpperCase();
        const running = job.status === "running" || job.status === "queued";
        return (
          <div key={job.id} className="job-card">
            {job.thumbnail_url ? (
              <img className="job-thumb" src={job.thumbnail_url} alt="" />
            ) : (
              <div className="job-thumb" />
            )}

            <div style={{ minWidth: 0 }}>
              <div className="job-title">{job.title}</div>
              <div className="row" style={{ gap: 6, marginBottom: 4, flexWrap: "wrap" }}>
                <select
                  aria-label={`Channel for ${job.title}`}
                  title={
                    job.published || job.status === "published"
                      ? "Published jobs cannot be reassigned"
                      : "Move this job to another channel"
                  }
                  value={job.channel_id || "chupchaap"}
                  onChange={(e) => void changeJobChannel(job, e.target.value as ChannelId)}
                  disabled={job.published || job.status === "published" || running || busy === `${job.id}:channel`}
                  style={{ width: "auto", minWidth: 120, padding: "2px 6px", fontSize: 12 }}
                >
                  {(["chupchaap", "deadlock", "clipper"] as ChannelId[]).map((cid) => (
                    <option key={cid} value={cid}>
                      {channelPresets[cid]?.label || cid}
                    </option>
                  ))}
                </select>
                <Pill tone={statusClass(job.status)}>{job.status}</Pill>
                <Pill>{quality}</Pill>
                <span className="tiny">{fmtAgo(job.created)}</span>
              </div>
              <div className="tiny" style={{ marginBottom: 6 }}>{job.stage}</div>
              {running && <Bar value={job.progress || 0} />}
              {job.error && (
                <div className="tiny" style={{ color: "var(--bad)", marginTop: 6 }}>
                  {job.error.slice(0, 180)}
                </div>
              )}
              {job.status === "done" && job.seo?.instagram?.first_line && (
                <div className="tiny" style={{ color: "var(--muted)", marginTop: 4 }}>
                  IG: {job.seo.instagram.first_line}
                </div>
              )}
            </div>

            <div
              className="row"
              style={{ gap: 6, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 380 }}
            >
              {job.has_video && (
                <>
                  <Btn
                    variant="primary"
                    sm
                    onClick={() => setPublishTarget(job)}
                  >
                    Publish
                  </Btn>
                  <Btn
                    variant="ghost"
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
                  <Btn variant="ghost" sm onClick={() => copyCaption(job)}>
                    Copy Caption
                  </Btn>
                  {quality === "DRAFT" ? (
                    <Btn
                      variant="ok"
                      sm
                      onClick={() => rerender(job, "hd")}
                      disabled={busy === `${job.id}:hd` || running}
                    >
                      {busy === `${job.id}:hd` ? <Spinner /> : "Upgrade HD"}
                    </Btn>
                  ) : (
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => rerender(job, "draft")}
                      disabled={busy === `${job.id}:draft` || running}
                    >
                      {busy === `${job.id}:draft` ? <Spinner /> : "Draft"}
                    </Btn>
                  )}
                </>
              )}
              {!job.has_video && (
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => {
                    localStorage.setItem("leviathon.studioJobId", job.id);
                    navigate("/studio");
                  }}
                >
                  Open in Studio
                </Btn>
              )}
              {!job.has_video && running && (
                <span className="tiny">{Math.round((job.progress || 0) * 100)}%</span>
              )}
              {confirmDeleteId === job.id ? (
                <>
                  <Btn
                    variant="danger"
                    sm
                    onClick={() => handleDeleteJob(job)}
                    disabled={busy === `${job.id}:delete` || running}
                  >
                    {busy === `${job.id}:delete` ? <Spinner /> : "Confirm Delete?"}
                  </Btn>
                  <Btn variant="ghost" sm onClick={cancelDelete}>
                    Cancel
                  </Btn>
                </>
              ) : (
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => armDelete(job.id)}
                  disabled={running || busy === `${job.id}:delete`}
                  style={{ color: "var(--bad)" }}
                >
                  Delete
                </Btn>
              )}
            </div>
          </div>
        );
      })}
      {publishTarget && (
        <PublishModal
          job={publishTarget}
          onClose={() => setPublishTarget(null)}
          onPublished={() => {
            refreshJobs();
            fetchFiltered();
          }}
          notify={notify}
        />
      )}
    </Card>
  );
};
