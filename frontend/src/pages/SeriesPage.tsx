import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type SeriesConfig, type SeriesEpisode, type SocialPlatform } from "../api/client";
import { Bar, Btn, Card, Empty, Field, Pill, Spinner } from "../components/ui";
import { CHANNEL_LIST, useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

const STATUS_TONE: Record<SeriesEpisode["status"], "ok" | "warn" | "err" | "accent" | undefined> = {
  todo: undefined,
  scripted: "accent",
  queued: "warn",
  rendering: "warn",
  needs_review: "accent",
  approved: "ok",
  rejected: "err",
  published: "ok",
};

export const SeriesPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeChannel, setActiveChannel, channelLabel } = useChannel();
  const { notify, refreshJobs, refreshScheduleCount } = useStudio();

  const effectiveChannel = activeChannel === "all" ? "chupchaap" : activeChannel;

  const [series, setSeries] = useState<SeriesConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState<"queue" | "review">("queue");
  const [genCount, setGenCount] = useState(3);
  const [themeDraft, setThemeDraft] = useState("");
  const [prefTimeIst, setPrefTimeIst] = useState("13:00");
  const [dailyCap, setDailyCap] = useState(2);
  const [bulkPaste, setBulkPaste] = useState("");
  const [busyAction, setBusyAction] = useState("");

  // Review Gate state
  const [selectedReviewId, setSelectedReviewId] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [approvePlatforms, setApprovePlatforms] = useState<SocialPlatform[]>(["youtube", "instagram"]);

  const loadSeries = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getSeries(effectiveChannel);
      setSeries(data);
      setThemeDraft(data.theme_prompt || "");
      setPrefTimeIst(data.preferred_time_ist || "13:00");
      setDailyCap(data.daily_cap || 2);
      window.dispatchEvent(new CustomEvent("leviation:series-updated", { detail: data.needs_review_count }));
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setLoading(false);
    }
  }, [effectiveChannel, notify]);

  useEffect(() => {
    loadSeries();
  }, [loadSeries]);

  const reviewEpisodes = useMemo(
    () => (series?.episodes || []).filter((ep) => ep.status === "needs_review"),
    [series],
  );

  useEffect(() => {
    if (reviewEpisodes.length > 0 && !reviewEpisodes.some((e) => e.episode_id === selectedReviewId)) {
      setSelectedReviewId(reviewEpisodes[0].episode_id);
    }
  }, [reviewEpisodes, selectedReviewId]);

  const hasActiveQueue = useMemo(
    () => (series?.episodes || []).some((ep) => ep.status === "queued" || ep.status === "rendering"),
    [series],
  );

  // Poll live while queued or rendering runs autonomously
  useEffect(() => {
    if (!hasActiveQueue) return;
    const t = setInterval(() => {
      api
        .getSeries(effectiveChannel)
        .then((data) => {
          setSeries(data);
          window.dispatchEvent(new CustomEvent("leviation:series-updated", { detail: data.needs_review_count }));
        })
        .catch(() => undefined);
    }, 3000);
    return () => clearInterval(t);
  }, [hasActiveQueue, effectiveChannel]);

  const handleSaveConfig = async () => {
    setBusyAction("config");
    try {
      const updated = await api.updateSeries(effectiveChannel, {
        theme_prompt: themeDraft,
        preferred_time_ist: prefTimeIst,
        daily_cap: dailyCap,
      });
      setSeries(updated);
      notify("Series schedule settings saved.", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleGenerateScripts = async () => {
    setBusyAction("generate");
    try {
      const res = await api.generateSeriesScripts(effectiveChannel, {
        count: genCount,
        theme_override: themeDraft,
      });
      setSeries(res.series);
      notify(`Generated ${res.generated_episode_ids.length} non-repeating episode scripts.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleUploadText = async () => {
    if (!bulkPaste.trim()) {
      notify("Paste one or more scripts separated by --- or upload a file first.", "err");
      return;
    }
    setBusyAction("upload");
    try {
      const res = await api.uploadSeriesScripts(effectiveChannel, {
        scripts: [bulkPaste],
        queue_immediately: true,
      });
      setSeries(res.series);
      setBulkPaste("");
      notify(`Added ${res.added_episode_ids.length} episode(s) to queued scripts.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleFileUpload = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      setBusyAction("upload");
      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text);
        const list = Array.isArray(parsed) ? parsed : [parsed];
        const res = await api.uploadSeriesScripts(effectiveChannel, {
          scripts: list,
          queue_immediately: true,
        });
        setSeries(res.series);
        notify(`Imported ${res.added_episode_ids.length} JSON scripts into queue.`, "ok");
      } else {
        const res = await api.uploadSeriesScripts(effectiveChannel, {
          scripts: [text],
          queue_immediately: true,
        });
        setSeries(res.series);
        notify(`Imported ${res.added_episode_ids.length} text script(s) into queue.`, "ok");
      }
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
      ev.target.value = "";
    }
  };

  const handleRunQueue = async (episodeIds?: string[]) => {
    setBusyAction("run");
    try {
      const res = await api.runSeriesQueue(effectiveChannel, {
        episode_ids: episodeIds,
      });
      setSeries(res.series);
      await refreshJobs();
      if (res.queued_jobs.length === 0) {
        notify("No queued scripts ready to render yet.", "info");
      } else {
        notify(
          `Started ${res.queued_jobs.length} sequential episode job(s). Finished renders stop at Review Gate.`,
          "ok",
        );
      }
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const selectedReviewEp = useMemo(
    () => reviewEpisodes.find((e) => e.episode_id === selectedReviewId) || reviewEpisodes[0] || null,
    [reviewEpisodes, selectedReviewId],
  );

  const handleApprove = async (ep: SeriesEpisode) => {
    setBusyAction(`approve-${ep.episode_id}`);
    try {
      const res = await api.approveSeriesEpisode(effectiveChannel, ep.episode_id, {
        platforms: approvePlatforms.length ? approvePlatforms : ["youtube"],
        preferred_time_ist: prefTimeIst,
        use_native_schedule: true,
      });
      setSeries(res.series);
      window.dispatchEvent(new CustomEvent("leviation:series-updated", { detail: res.series.needs_review_count }));
      await refreshScheduleCount();
      notify(`Approved #${ep.number} "${ep.title}" & scheduled for ${res.scheduled_at}.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleReject = async (ep: SeriesEpisode, requeue: boolean) => {
    setBusyAction(`reject-${ep.episode_id}`);
    try {
      const res = await api.rejectSeriesEpisode(effectiveChannel, ep.episode_id, {
        note: reviewNote || (requeue ? "Re-queued for revision" : "Rejected at review gate"),
        requeue,
      });
      setSeries(res.series);
      window.dispatchEvent(new CustomEvent("leviation:series-updated", { detail: res.series.needs_review_count }));
      setReviewNote("");
      notify(requeue ? `Re-queued #${ep.number} with note.` : `Rejected #${ep.number}.`, "info");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const toggleApprovePlatform = (plat: SocialPlatform) => {
    setApprovePlatforms((prev) =>
      prev.includes(plat) ? prev.filter((x) => x !== plat) : [...prev, plat],
    );
  };

  const episodes = series?.episodes || [];
  const runnableCount = episodes.filter((e) => e.status === "scripted" || e.status === "queued").length;

  return (
    <div style={{ display: "grid", gap: "var(--sp-4)" }}>
      {/* Channel Strip & Tab Header */}
      <Card
        title={`Autonomous Series Pipeline · ${channelLabel(effectiveChannel)}`}
        sub="Batch-generate non-repeating episodes, render sequentially (1 job at a time for 8 GB RAM safety), and verify every cut at the mandatory Human Review Gate."
        right={
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            {loading && <Spinner />}
            {CHANNEL_LIST.filter((c) => c.id !== "all").map((ch) => (
              <button
                key={ch.id}
                type="button"
                className={`chip${effectiveChannel === ch.id ? " active" : ""}`}
                onClick={() => setActiveChannel(ch.id)}
              >
                {ch.label}
              </button>
            ))}
          </div>
        }
      >
        <div className="row-between" style={{ flexWrap: "wrap", gap: 10 }}>
          <div className="row" style={{ gap: 8 }}>
            <Btn variant={tab === "queue" ? "primary" : "ghost"} onClick={() => setTab("queue")}>
              Series & Script Queue ({episodes.length})
            </Btn>
            <Btn variant={tab === "review" ? "primary" : "ghost"} onClick={() => setTab("review")}>
              Review Gate{" "}
              {reviewEpisodes.length > 0 && (
                <Pill tone="accent">{reviewEpisodes.length} needs review</Pill>
              )}
            </Btn>
          </div>
          <div className="row" style={{ gap: 8 }}>
            {hasActiveQueue && <Pill tone="warn">Rendering Sequentially…</Pill>}
            <Btn
              variant="primary"
              onClick={() =>
                handleRunQueue(
                  episodes.filter((e) => e.status === "scripted" || e.status === "queued").map((e) => e.episode_id),
                )
              }
              disabled={Boolean(busyAction) || runnableCount === 0}
            >
              {busyAction === "run" ? <Spinner /> : null}
              Run Autonomous Queue ({runnableCount})
            </Btn>
          </div>
        </div>
      </Card>

      {tab === "queue" && (
        <div className="split-60-40">
          {/* Left Column: Episodes Tracker */}
          <Card
            title={`Episode Queue (${episodes.length})`}
            sub="Completed autonomous renders pause at Needs Review and never schedule without your explicit approval."
            right={
              <Btn variant="ghost" sm onClick={loadSeries}>
                Refresh
              </Btn>
            }
          >
            {episodes.length === 0 ? (
              <Empty>
                No episodes in this channel series yet. Generate scripts or paste batch scripts on the right.
              </Empty>
            ) : (
              <div style={{ display: "grid", gap: 10 }}>
                {[...episodes].reverse().map((ep) => (
                  <div key={ep.episode_id} className="job-card" style={{ display: "block" }}>
                    <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="row" style={{ gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                          <Pill>#{ep.number}</Pill>
                          <strong style={{ fontSize: 13.5 }}>{ep.title}</strong>
                          <Pill tone={STATUS_TONE[ep.status]}>{ep.status.replace(/_/g, " ")}</Pill>
                        </div>
                        {ep.premise && (
                          <div className="tiny" style={{ marginTop: 4 }}>
                            {ep.premise}
                          </div>
                        )}
                        {ep.job_stage && (ep.status === "queued" || ep.status === "rendering") && (
                          <div style={{ marginTop: 6 }}>
                            <div className="tiny" style={{ marginBottom: 4 }}>
                              {ep.job_stage} ({Math.round((ep.job_progress || 0) * 100)}%)
                            </div>
                            <Bar value={ep.job_progress || 0.05} />
                          </div>
                        )}
                        {ep.review_note && (
                          <div className="tiny" style={{ marginTop: 4, color: "var(--err)" }}>
                            Note: {ep.review_note}
                          </div>
                        )}
                      </div>
                      <div className="row" style={{ gap: 6, flexShrink: 0 }}>
                        {(ep.status === "scripted" || ep.status === "queued") && (
                          <Btn
                            variant="ghost"
                            sm
                            disabled={Boolean(busyAction)}
                            onClick={() => handleRunQueue([ep.episode_id])}
                          >
                            Render
                          </Btn>
                        )}
                        {ep.status === "needs_review" && (
                          <Btn
                            variant="primary"
                            sm
                            onClick={() => {
                              setSelectedReviewId(ep.episode_id);
                              setTab("review");
                            }}
                          >
                            Review →
                          </Btn>
                        )}
                        {ep.job_id && ep.has_video && (
                          <Btn variant="ghost" sm onClick={() => navigate(`/editor/${ep.job_id}`)}>
                            Edit
                          </Btn>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Right Column: Generator, Bulk Upload & Settings */}
          <div style={{ display: "grid", gap: "var(--sp-4)" }}>
            <Card title="Auto-Script Generator" sub="Avoids repeats against series history + cached insights.">
              <div style={{ display: "grid", gap: 10 }}>
                <div className="row" style={{ gap: 10, alignItems: "flex-end" }}>
                  <div style={{ width: 90 }}>
                    <Field label="Count">
                      <input
                        type="number"
                        min={1}
                        max={10}
                        value={genCount}
                        onChange={(e) => setGenCount(Math.max(1, Math.min(10, Number(e.target.value) || 3)))}
                      />
                    </Field>
                  </div>
                  <Btn variant="primary" onClick={handleGenerateScripts} disabled={Boolean(busyAction)}>
                    {busyAction === "generate" ? <Spinner /> : null}
                    Generate Next {genCount} Scripts
                  </Btn>
                </div>

                <Field label="Series Theme & Rules">
                  <textarea
                    rows={3}
                    value={themeDraft}
                    onChange={(e) => setThemeDraft(e.target.value)}
                    placeholder="Channel tone, signature conflict, recurring punchlines..."
                  />
                </Field>

                <div className="grid-2">
                  <Field label="Target Post Time (IST)">
                    <input
                      type="text"
                      value={prefTimeIst}
                      onChange={(e) => setPrefTimeIst(e.target.value)}
                      placeholder="13:00"
                    />
                  </Field>
                  <Field label="Daily Cap">
                    <input
                      type="number"
                      min={1}
                      max={10}
                      value={dailyCap}
                      onChange={(e) => setDailyCap(Math.max(1, Math.min(10, Number(e.target.value) || 2)))}
                    />
                  </Field>
                </div>
                <Btn variant="ghost" sm onClick={handleSaveConfig} disabled={Boolean(busyAction)}>
                  Save Series Schedule Defaults
                </Btn>
              </div>
            </Card>

            <Card title="Bulk Upload Scripts (.txt / .json)" sub="Separate multiple pasted scripts with a --- line.">
              <div style={{ display: "grid", gap: 10 }}>
                <textarea
                  rows={5}
                  value={bulkPaste}
                  onChange={(e) => setBulkPaste(e.target.value)}
                  placeholder={"Title: Appraisal Shock\n[Bunty] Sir, increment?\n[Boss] Chai piyo beta!\n---\nTitle: Client CC Trap\n[Rohan] ..."}
                />
                <div className="row-between" style={{ gap: 8, flexWrap: "wrap" }}>
                  <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                    Upload .txt / .json
                    <input
                      type="file"
                      accept=".txt,.json"
                      style={{ display: "none" }}
                      onChange={handleFileUpload}
                    />
                  </label>
                  <Btn variant="primary" sm onClick={handleUploadText} disabled={Boolean(busyAction)}>
                    Queue Pasted Scripts
                  </Btn>
                </div>
              </div>
            </Card>
          </div>
        </div>
      )}

      {tab === "review" && (
        <div className="split-inspector">
          {/* Left Pane: Review Queue + QA + SEO + Approve/Reject */}
          <div style={{ display: "grid", gap: "var(--sp-4)", minWidth: 0 }}>
            <Card
              title={`Pending Human Review (${reviewEpisodes.length})`}
              sub="Inspect rendered video, qa.py checks, 6-Cue Director Score, and SEO before auto-scheduling."
            >
              {reviewEpisodes.length === 0 ? (
                <Empty>No episodes currently waiting at the Review Gate.</Empty>
              ) : (
                <div className="row" style={{ gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
                  {reviewEpisodes.map((ep) => (
                    <button
                      key={ep.episode_id}
                      type="button"
                      className={`chip${selectedReviewEp?.episode_id === ep.episode_id ? " active" : ""}`}
                      onClick={() => setSelectedReviewId(ep.episode_id)}
                    >
                      #{ep.number} · {ep.title}
                    </button>
                  ))}
                </div>
              )}

              {selectedReviewEp && (
                <div style={{ display: "grid", gap: 12 }}>
                  <div className="row-between">
                    <div>
                      <strong style={{ fontSize: 15 }}>
                        #{selectedReviewEp.number} · {selectedReviewEp.title}
                      </strong>
                      <div className="tiny">{selectedReviewEp.premise}</div>
                    </div>
                    <Pill tone="accent">needs review</Pill>
                  </div>

                  {/* QA Checks */}
                  <div className="shot-card" style={{ margin: 0 }}>
                    <div className="tiny" style={{ fontWeight: 700, marginBottom: 6 }}>
                      Post-Render QA Summary
                    </div>
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                      {Object.entries(selectedReviewEp.qa_summary || {}).length > 0 ? (
                        Object.entries(selectedReviewEp.qa_summary || {}).map(([k, v]) => (
                          <Pill key={k} tone={v === true ? "ok" : v === false ? "err" : undefined}>
                            {k}: {String(v)}
                          </Pill>
                        ))
                      ) : (
                        <span className="tiny">QA passed cleanly.</span>
                      )}
                    </div>
                  </div>

                  {/* 6-Cue Director Score */}
                  {selectedReviewEp.director_score && (
                    <div className="shot-card" style={{ margin: 0 }}>
                      <div className="tiny" style={{ fontWeight: 700, marginBottom: 6 }}>
                        6-Cue Director's Score
                      </div>
                      <div className="kv">
                        {Object.entries(selectedReviewEp.director_score).map(([k, v]) => (
                          <React.Fragment key={k}>
                            <span>{k.toUpperCase()}</span>
                            <span>{String(v)}</span>
                          </React.Fragment>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* SEO Summary */}
                  {selectedReviewEp.seo && (
                    <div className="shot-card" style={{ margin: 0 }}>
                      <div className="tiny" style={{ fontWeight: 700, marginBottom: 6 }}>
                        Publish Pack (YouTube & Instagram)
                      </div>
                      <div className="kv">
                        <span>YT Title</span>
                        <span>{selectedReviewEp.seo.youtube?.title || selectedReviewEp.title}</span>
                        <span>IG Hook</span>
                        <span>{selectedReviewEp.seo.instagram?.first_line || "—"}</span>
                      </div>
                    </div>
                  )}

                  {/* Approve Platforms & Actions */}
                  <div className="shot-card" style={{ margin: 0, borderColor: "var(--brand)" }}>
                    <div className="row-between" style={{ marginBottom: 8, flexWrap: "wrap", gap: 8 }}>
                      <div className="row" style={{ gap: 8 }}>
                        <span className="tiny" style={{ fontWeight: 700 }}>Schedule Platforms:</span>
                        {(["youtube", "instagram"] as SocialPlatform[]).map((p) => (
                          <button
                            key={p}
                            type="button"
                            className={`chip${approvePlatforms.includes(p) ? " active" : ""}`}
                            onClick={() => toggleApprovePlatform(p)}
                          >
                            {p === "youtube" ? "YouTube" : "Instagram"}
                          </button>
                        ))}
                      </div>
                      <span className="tiny">Target Slot: {prefTimeIst} IST (cap {dailyCap}/day)</span>
                    </div>

                    <Field label="Reviewer Note (optional on reject)">
                      <input
                        type="text"
                        value={reviewNote}
                        onChange={(e) => setReviewNote(e.target.value)}
                        placeholder="e.g., Fix Shot 2 expression or tweak pacing"
                      />
                    </Field>

                    <div className="row" style={{ gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                      <Btn
                        variant="primary"
                        onClick={() => handleApprove(selectedReviewEp)}
                        disabled={Boolean(busyAction)}
                      >
                        Approve & Auto-Schedule ({prefTimeIst} IST)
                      </Btn>
                      <Btn
                        variant="ghost"
                        onClick={() => handleReject(selectedReviewEp, true)}
                        disabled={Boolean(busyAction)}
                      >
                        Reject & Re-Queue
                      </Btn>
                      <Btn
                        variant="danger"
                        onClick={() => handleReject(selectedReviewEp, false)}
                        disabled={Boolean(busyAction)}
                      >
                        Reject with Note
                      </Btn>
                    </div>
                  </div>
                </div>
              )}
            </Card>
          </div>

          {/* Right Sticky Pane: 9:16 Video Player */}
          <div className="sticky-pane" style={{ display: "grid", gap: "var(--sp-4)" }}>
            <Card title="9:16 Review Player" sub={selectedReviewEp ? selectedReviewEp.title : "Select an episode"}>
              {selectedReviewEp?.video_url ? (
                <div className="preview-frame" style={{ maxHeight: 540 }}>
                  <video key={selectedReviewEp.video_url} src={selectedReviewEp.video_url} controls playsInline />
                </div>
              ) : (
                <Empty>Select a rendered episode waiting for review to inspect its video output.</Empty>
              )}
              {selectedReviewEp?.job_id && (
                <div className="row-between" style={{ marginTop: 10 }}>
                  <Btn variant="ghost" sm onClick={() => navigate(`/editor/${selectedReviewEp.job_id}`)}>
                    Open Frame Editor
                  </Btn>
                  <a className="btn btn-ghost btn-sm" href={selectedReviewEp.video_url || "#"} download>
                    Download MP4
                  </a>
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
};
