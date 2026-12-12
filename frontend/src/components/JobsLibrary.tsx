import React, { useMemo, useRef, useState } from "react";
import { api, type StudioJob } from "../api/client";
import { Bar, Btn, Card, Empty, Pill, Spinner, fmtAgo, statusClass } from "./ui";

interface Props {
  jobs: StudioJob[];
  onOpenEditor: (id: string) => void;
  notify: (msg: string, kind?: "ok" | "err") => void;
  onChanged: () => void;
}

const FILTERS = [
  { key: "all", label: "All" },
  { key: "running", label: "Rendering" },
  { key: "done", label: "Ready" },
  { key: "error", label: "Failed" },
  { key: "draft", label: "Draft" },
  { key: "hd", label: "HD" },
] as const;

export const JobsLibrary: React.FC<Props> = ({ jobs, onOpenEditor, notify, onChanged }) => {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["key"]>("all");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState("");
  const [uploadJob, setUploadJob] = useState<StudioJob | null>(null);
  const customVideoInputRef = useRef<HTMLInputElement | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return jobs.filter((j) => {
      const quality = j.options?.quality || "hd";
      const match =
        filter === "all" ||
        (filter === "running" && (j.status === "running" || j.status === "queued")) ||
        filter === j.status ||
        filter === quality;
      const text = !q || j.title.toLowerCase().includes(q) || (j.stage || "").toLowerCase().includes(q);
      return match && text;
    });
  }, [jobs, filter, query]);

  const rerender = async (job: StudioJob, quality: "draft" | "hd") => {
    setBusy(`${job.id}:${quality}`);
    try {
      await api.rerender(job.id, quality);
      notify(`${quality.toUpperCase()} re-render queued for "${job.title}".`, "ok");
      onChanged();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const uploadCustomVideo = async (job: StudioJob, file: File) => {
    setBusy(`${job.id}:custom`);
    try {
      await api.uploadCustomVideo(job.id, file, true);
      notify(`Custom video attached to "${job.title}" — Publish unlocked.`, "ok");
      onChanged();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
      setUploadJob(null);
    }
  };

  return (
    <Card
      title={`Jobs Library · ${jobs.length}`}
      sub="Every render keeps its script, voiceover, episode JSON and frame cache, so any job can be restyled or upgraded without re-running the pipeline."
      right={<input placeholder="Search jobs…" value={query} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 240 }} />}
    >
      <input
        ref={customVideoInputRef}
        type="file"
        accept=".mp4,.mov,.mkv,.webm,video/mp4"
        style={{ display: "none" }}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file && uploadJob) void uploadCustomVideo(uploadJob, file);
        }}
      />
      <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
        {FILTERS.map((f) => (
          <button key={f.key} className={`chip ${filter === f.key ? "active" : ""}`} onClick={() => setFilter(f.key)}>
            {f.label}
          </button>
        ))}
      </div>

      {filtered.length === 0 && <Empty>No jobs match this filter.</Empty>}

      {filtered.map((job) => {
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
                <Pill tone={statusClass(job.status)}>{job.status}</Pill>
                <Pill tone="accent">{quality}</Pill>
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
              style={{ gap: 6, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 340 }}
            >
              <Btn
                variant="ghost"
                sm
                disabled={busy === `${job.id}:custom` || running}
                onClick={() => {
                  setUploadJob(job);
                  customVideoInputRef.current?.click();
                }}
                title="Attach a finished .mp4 as this job's final video"
              >
                {busy === `${job.id}:custom` ? <Spinner /> : "Upload Custom Video (.mp4)"}
              </Btn>
              {job.has_video && (
                <>
                  <Btn variant="primary" sm onClick={() => onOpenEditor(job.id)}>Open in Frame Editor</Btn>
                  <a className="btn btn-ghost btn-sm" href={job.video_url} download>MP4</a>
                  {quality === "DRAFT" ? (
                    <Btn
                      variant="ok"
                      sm
                      onClick={() => rerender(job, "hd")}
                      disabled={busy === `${job.id}:hd` || running}
                    >
                      {busy === `${job.id}:hd` ? <Spinner /> : "Upgrade to HD"}
                    </Btn>
                  ) : (
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => rerender(job, "draft")}
                      disabled={busy === `${job.id}:draft` || running}
                    >
                      {busy === `${job.id}:draft` ? <Spinner /> : "Draft preview"}
                    </Btn>
                  )}
                </>
              )}
              {!job.has_video && running && <span className="tiny">{Math.round((job.progress || 0) * 100)}%</span>}
            </div>
          </div>
        );
      })}
    </Card>
  );
};
