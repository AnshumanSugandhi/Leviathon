import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, type ScheduledUploadItem, type ScheduleCounts, type SocialPlatform, type StudioJob } from "../api/client";
import { Btn, Card, Empty, Field, Pill, Spinner, fmtAgo } from "../components/ui";
import { CHANNEL_LIST, useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";
import {
  formatCountdown,
  formatIstDisplay,
  istInputToUtcIso,
  presetIstInput,
  toIstInputValue,
} from "../utils/scheduleTime";

const FILTER_TABS = [
  { key: "upcoming", label: "Upcoming Queue" },
  { key: "published", label: "Published" },
  { key: "failed", label: "Failed" },
] as const;

function buildDefaultIgCaption(job?: StudioJob | null): string {
  const ig = job?.seo?.instagram;
  if (ig && (ig.first_line || ig.caption || ig.hashtags?.length)) {
    const tags = (ig.hashtags || [])
      .map((h) => h.replace(/^#/, "").trim())
      .filter(Boolean)
      .map((h) => `#${h}`)
      .join(" ");
    return [ig.first_line?.trim(), ig.caption?.trim(), tags].filter(Boolean).join("\n\n");
  }
  return job?.title || "";
}

export const UploadsPage: React.FC = () => {
  const { activeChannel, channelLabel } = useChannel();
  const { jobs, refreshScheduleCount, notify } = useStudio();

  const [statusTab, setStatusTab] = useState<(typeof FILTER_TABS)[number]["key"]>("upcoming");
  const [channelTab, setChannelTab] = useState<string>(activeChannel);
  const [items, setItems] = useState<ScheduledUploadItem[]>([]);
  const [counts, setCounts] = useState<ScheduleCounts>({ scheduled: 0, published_today: 0, failed: 0, total: 0 });
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState("");
  const [nowMs, setNowMs] = useState(() => Date.now());

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTimeVal, setEditTimeVal] = useState("");

  // Sticky Quick Schedule panel state
  const [selectedJobId, setSelectedJobId] = useState("");
  const [ytTitle, setYtTitle] = useState("");
  const [igCaption, setIgCaption] = useState("");
  const [drawerYt, setDrawerYt] = useState(true);
  const [drawerIg, setDrawerIg] = useState(false);
  const [drawerAutoSpace, setDrawerAutoSpace] = useState(false);
  const [drawerTimeVal, setDrawerTimeVal] = useState(() => presetIstInput(13, 0, false));
  const [drawerUseNativeYt, setDrawerUseNativeYt] = useState(true);
  const [drawerQueueing, setDrawerQueueing] = useState(false);

  useEffect(() => {
    setChannelTab(activeChannel);
  }, [activeChannel]);

  useEffect(() => {
    const tick = setInterval(() => setNowMs(Date.now()), 30_000);
    return () => clearInterval(tick);
  }, []);

  const readyJobs = useMemo<StudioJob[]>(
    () =>
      jobs.filter(
        (j) =>
          j.status === "done" &&
          j.has_video &&
          (channelTab === "all" || (j.channel_id || "chupchaap") === channelTab),
      ),
    [jobs, channelTab],
  );

  useEffect(() => {
    if ((!selectedJobId || !readyJobs.some((j) => j.id === selectedJobId)) && readyJobs.length > 0) {
      setSelectedJobId(readyJobs[0].id);
    }
  }, [readyJobs, selectedJobId]);

  const selectedJob = useMemo(
    () => readyJobs.find((j) => j.id === selectedJobId) || null,
    [readyJobs, selectedJobId],
  );

  useEffect(() => {
    if (!selectedJob) return;
    setYtTitle(selectedJob.seo?.youtube?.title || selectedJob.title || "");
    setIgCaption(buildDefaultIgCaption(selectedJob));
  }, [selectedJob?.id]);

  const fetchQueue = useCallback(async () => {
    try {
      const res = await api.listScheduledUploads({
        channel_id: channelTab,
        status: statusTab,
      });
      setItems(res.items || []);
      setCounts(res.counts || { scheduled: 0, published_today: 0, failed: 0, total: 0 });
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setLoading(false);
    }
  }, [channelTab, statusTab, notify]);

  useEffect(() => {
    setLoading(true);
    fetchQueue();
    const timer = setInterval(fetchQueue, 15_000);
    const onUpdated = () => fetchQueue();
    window.addEventListener("leviation:schedule-updated", onUpdated);
    return () => {
      clearInterval(timer);
      window.removeEventListener("leviation:schedule-updated", onUpdated);
    };
  }, [fetchQueue]);

  const handlePublishNow = async (item: ScheduledUploadItem) => {
    setBusyId(item.id);
    try {
      const res = await api.publishScheduledNow(item.id);
      if (res.item.status === "published") {
        notify(`Published "${item.title}" to ${item.platform}.`, "ok");
      } else {
        notify(res.item.error || "Publish attempt did not complete.", "err");
      }
      await refreshScheduleCount();
      await fetchQueue();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const handleDelete = async (item: ScheduledUploadItem) => {
    setBusyId(item.id);
    try {
      await api.deleteScheduledUpload(item.id);
      notify(`Removed "${item.title}" (${item.platform}) from queue.`, "ok");
      await refreshScheduleCount();
      await fetchQueue();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const startReschedule = (item: ScheduledUploadItem) => {
    setEditingId(item.id);
    setEditTimeVal(toIstInputValue((item.scheduled_unix || Date.now() / 1000) * 1000));
  };

  const saveReschedule = async (item: ScheduledUploadItem) => {
    if (!editTimeVal) return;
    setBusyId(item.id);
    try {
      await api.updateScheduledUpload(item.id, {
        scheduled_at: istInputToUtcIso(editTimeVal),
      });
      setEditingId(null);
      notify(`Rescheduled "${item.title}" to ${formatIstDisplay(istInputToUtcIso(editTimeVal))}.`, "ok");
      await refreshScheduleCount();
      await fetchQueue();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const handleQuickSchedule = async () => {
    if (!selectedJobId) {
      notify("Select a finished Short first.", "err");
      return;
    }
    const platforms: SocialPlatform[] = [];
    if (drawerYt) platforms.push("youtube");
    if (drawerIg) platforms.push("instagram");
    if (platforms.length === 0) {
      notify("Select at least YouTube or Instagram.", "err");
      return;
    }
    setDrawerQueueing(true);
    try {
      const res = await api.createScheduledUpload({
        job_id: selectedJobId,
        platforms,
        youtube_title: ytTitle.trim() || undefined,
        instagram_caption: igCaption.trim() || undefined,
        scheduled_at: drawerAutoSpace ? "auto_space" : istInputToUtcIso(drawerTimeVal),
        auto_space: drawerAutoSpace,
        gap_minutes: 240,
        use_native_schedule: drawerUseNativeYt,
      });
      window.dispatchEvent(new Event("leviation:schedule-updated"));
      const okCount = (res.items || []).filter((x) => x.status !== "failed").length;
      if (okCount > 0) {
        notify(`Scheduled ${okCount} upload(s) cleanly!`, "ok");
      } else {
        notify(res.items?.[0]?.error || "Could not schedule upload.", "err");
      }
      await refreshScheduleCount();
      await fetchQueue();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setDrawerQueueing(false);
    }
  };

  return (
    <div>
      <header className="page-head" style={{ marginBottom: "var(--sp-4)" }}>
        <div>
          <h1>Publish &amp; Schedule Hub</h1>
          <p>
            Schedule Shorts to YouTube natively via <code>publishAt</code> (publishes even when your PC is off) or queue
            Reels automatically · <strong>{channelLabel(channelTab)}</strong>
          </p>
        </div>
        <Btn variant="ghost" sm onClick={fetchQueue}>
          Refresh Queue
        </Btn>
      </header>

      {/* Top Summary Strip */}
      <div className="grid-3" style={{ marginBottom: "var(--sp-4)" }}>
        <Card>
          <div className="tiny">Scheduled Queue</div>
          <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4 }}>{counts.scheduled}</div>
          <div className="tiny">Waiting to publish</div>
        </Card>
        <Card>
          <div className="tiny">Published Today</div>
          <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: "var(--good)" }}>{counts.published_today}</div>
          <div className="tiny">Live today (IST)</div>
        </Card>
        <Card>
          <div className="tiny">Failed / Attention</div>
          <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: counts.failed > 0 ? "var(--bad)" : "inherit" }}>
            {counts.failed}
          </div>
          <div className="tiny">Needs retry or review</div>
        </Card>
      </div>

      {/* 2-Pane Split Inspector */}
      <div className="split-inspector">
        {/* Left Main Column: Queue Filter Bar & Cards */}
        <div style={{ display: "grid", gap: "var(--sp-4)", minWidth: 0 }}>
          <Card>
            <div className="row-between" style={{ flexWrap: "wrap", gap: 10 }}>
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                {FILTER_TABS.map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    className={`chip ${statusTab === t.key ? "active" : ""}`}
                    onClick={() => setStatusTab(t.key)}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className={`chip ${channelTab === "all" ? "active" : ""}`}
                  onClick={() => setChannelTab("all")}
                >
                  All
                </button>
                {CHANNEL_LIST.map((ch) => (
                  <button
                    key={ch.id}
                    type="button"
                    className={`chip ${channelTab === ch.id ? "active" : ""}`}
                    onClick={() => setChannelTab(ch.id)}
                  >
                    <span className="channel-dot" style={{ background: ch.color }} />
                    {ch.label}
                  </button>
                ))}
              </div>
            </div>
          </Card>

          {loading ? (
            <Card>
              <div className="row" style={{ gap: 8 }}>
                <Spinner />
                <span className="tiny">Loading scheduled uploads…</span>
              </div>
            </Card>
          ) : items.length === 0 ? (
            <Card>
              <Empty>No uploads in {FILTER_TABS.find((t) => t.key === statusTab)?.label}.</Empty>
            </Card>
          ) : (
            <div style={{ display: "grid", gap: "var(--sp-3)" }}>
              {items.map((item) => {
                const isBusy = busyId === item.id;
                const isEditing = editingId === item.id;
                const countdown = item.status === "scheduled" ? formatCountdown(item.scheduled_unix, nowMs) : "";
                const modeLabel =
                  item.platform === "youtube"
                    ? item.mode === "youtube_native"
                      ? "YouTube · Native Scheduled"
                      : "YouTube · Local Queue"
                    : "Instagram · Local Queue";
                const statusTone =
                  item.status === "published"
                    ? "ok"
                    : item.status === "failed"
                      ? "err"
                      : item.status === "uploading"
                        ? "accent"
                        : "warn";

                return (
                  <Card key={item.id}>
                    <div className="row-between" style={{ gap: 14, flexWrap: "wrap", alignItems: "center" }}>
                      <div className="row" style={{ gap: 12, alignItems: "center", flex: 1, minWidth: 240 }}>
                        <div
                          style={{
                            width: 50,
                            height: 80,
                            borderRadius: 8,
                            overflow: "hidden",
                            background: "var(--stage)",
                            border: "1px solid var(--stage-line)",
                            flexShrink: 0,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                          }}
                        >
                          {item.thumbnail_url ? (
                            <img
                              src={item.thumbnail_url}
                              alt={item.title}
                              style={{ width: "100%", height: "100%", objectFit: "cover" }}
                            />
                          ) : item.video_url ? (
                            <video src={item.video_url} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                          ) : (
                            <span style={{ fontSize: 18 }}>🎬</span>
                          )}
                        </div>

                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="row" style={{ gap: 6, flexWrap: "wrap", marginBottom: 4 }}>
                            <strong style={{ fontSize: 14 }}>{item.title || item.job_id}</strong>
                            <Pill>{channelLabel(item.channel_id)}</Pill>
                            <Pill tone={item.mode === "youtube_native" ? "accent" : undefined}>{modeLabel}</Pill>
                            <Pill tone={statusTone}>{item.status}</Pill>
                          </div>

                          <div className="tiny" style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                            <span>Account: {item.account_name}</span>
                            <span>· Scheduled: {formatIstDisplay(item.scheduled_at)}</span>
                            {countdown && <strong style={{ color: "var(--brand-deep)" }}>({countdown})</strong>}
                            {item.published_at && <span>· Published {fmtAgo(item.published_at)}</span>}
                          </div>

                          {item.error && (
                            <div className="tiny" style={{ color: "var(--bad)", marginTop: 4 }}>
                              Error: {item.error}
                            </div>
                          )}

                          {isEditing && (
                            <div className="row" style={{ gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                              <input
                                type="datetime-local"
                                value={editTimeVal}
                                onChange={(e) => setEditTimeVal(e.target.value)}
                                style={{ width: "auto" }}
                              />
                              <button type="button" className="chip" onClick={() => setEditTimeVal(presetIstInput(13, 0, false))}>
                                1:00 PM IST
                              </button>
                              <button type="button" className="chip" onClick={() => setEditTimeVal(presetIstInput(19, 0, false))}>
                                7:00 PM IST
                              </button>
                              <Btn variant="primary" sm disabled={isBusy} onClick={() => saveReschedule(item)}>
                                Save Time
                              </Btn>
                              <Btn variant="ghost" sm onClick={() => setEditingId(null)}>
                                Cancel
                              </Btn>
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                        {item.post_url && (
                          <a className="btn btn-ok btn-sm" href={item.post_url} target="_blank" rel="noreferrer">
                            {item.status === "published" ? "Live Link ↗" : "YouTube ↗"}
                          </a>
                        )}
                        {item.studio_url && item.status !== "published" && (
                          <a className="btn btn-ghost btn-sm" href={item.studio_url} target="_blank" rel="noreferrer">
                            Studio ↗
                          </a>
                        )}
                        {(item.status === "scheduled" || item.status === "failed") && (
                          <>
                            <Btn variant="primary" sm disabled={isBusy} onClick={() => handlePublishNow(item)}>
                              {isBusy ? <Spinner /> : "Publish Now"}
                            </Btn>
                            {!isEditing && (
                              <Btn variant="ghost" sm disabled={isBusy} onClick={() => startReschedule(item)}>
                                Reschedule
                              </Btn>
                            )}
                          </>
                        )}
                        {item.status !== "uploading" && (
                          <Btn variant="danger" sm disabled={isBusy} onClick={() => handleDelete(item)}>
                            {item.status === "scheduled" ? "Cancel" : "Delete"}
                          </Btn>
                        )}
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}
        </div>

        {/* Right Sticky Inspector (360px): Quick Schedule a Finished Short */}
        <div className="sticky-pane">
          <Card
            className="hero"
            title="Quick Schedule a Finished Short"
            sub="Pick a rendered Short, customize title/caption inline, and schedule in one click."
          >
            {readyJobs.length === 0 ? (
              <Empty>No completed Shorts with rendered MP4 found for {channelLabel(channelTab)} yet.</Empty>
            ) : (
              <div style={{ display: "grid", gap: "var(--sp-3)" }}>
                <Field label="Finished Short">
                  <select value={selectedJobId} onChange={(e) => setSelectedJobId(e.target.value)}>
                    {readyJobs.map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.title} ({channelLabel(j.channel_id || "chupchaap")})
                      </option>
                    ))}
                  </select>
                </Field>

                <Field label="Target Platforms">
                  <div className="row" style={{ gap: 14 }}>
                    <label className="row" style={{ gap: 6, cursor: "pointer", fontSize: 12.5 }}>
                      <input
                        type="checkbox"
                        style={{ width: "auto" }}
                        checked={drawerYt}
                        onChange={(e) => setDrawerYt(e.target.checked)}
                      />
                      <span>YouTube Shorts</span>
                    </label>
                    <label className="row" style={{ gap: 6, cursor: "pointer", fontSize: 12.5 }}>
                      <input
                        type="checkbox"
                        style={{ width: "auto" }}
                        checked={drawerIg}
                        onChange={(e) => setDrawerIg(e.target.checked)}
                      />
                      <span>Instagram Reels</span>
                    </label>
                  </div>
                </Field>

                {drawerYt && (
                  <Field label={`YouTube Title (${ytTitle.length}/100)`}>
                    <input value={ytTitle} onChange={(e) => setYtTitle(e.target.value)} maxLength={100} />
                  </Field>
                )}

                {drawerIg && (
                  <Field label="Instagram Caption">
                    <textarea rows={3} value={igCaption} onChange={(e) => setIgCaption(e.target.value)} />
                  </Field>
                )}

                <div style={{ display: "grid", gap: 6 }}>
                  <span className="tiny">Release Presets (IST)</span>
                  <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className={`chip ${!drawerAutoSpace && drawerTimeVal.endsWith("T13:00") ? "active" : ""}`}
                      onClick={() => {
                        setDrawerAutoSpace(false);
                        setDrawerTimeVal(presetIstInput(13, 0, false));
                      }}
                    >
                      1:00 PM IST
                    </button>
                    <button
                      type="button"
                      className={`chip ${!drawerAutoSpace && drawerTimeVal.endsWith("T19:00") ? "active" : ""}`}
                      onClick={() => {
                        setDrawerAutoSpace(false);
                        setDrawerTimeVal(presetIstInput(19, 0, false));
                      }}
                    >
                      7:00 PM IST
                    </button>
                    <button
                      type="button"
                      className={`chip ${drawerAutoSpace ? "active" : ""}`}
                      onClick={() => setDrawerAutoSpace((v) => !v)}
                    >
                      +4h Auto-Space
                    </button>
                  </div>
                </div>

                {!drawerAutoSpace ? (
                  <Field label="Scheduled Date & Time (IST)">
                    <input
                      type="datetime-local"
                      value={drawerTimeVal}
                      onChange={(e) => setDrawerTimeVal(e.target.value)}
                    />
                  </Field>
                ) : (
                  <div
                    className="tiny"
                    style={{
                      padding: "8px 10px",
                      borderRadius: 8,
                      background: "var(--bg)",
                      border: "1px solid var(--line)",
                    }}
                  >
                    Spaces 4 hours after each account&apos;s last queued or posted Short (max 3/day).
                  </div>
                )}

                {drawerYt && (
                  <label className="row" style={{ gap: 6, cursor: "pointer", fontSize: 12.5 }}>
                    <input
                      type="checkbox"
                      style={{ width: "auto" }}
                      checked={drawerUseNativeYt}
                      onChange={(e) => setDrawerUseNativeYt(e.target.checked)}
                    />
                    <span>YouTube Native Schedule (PC-off safe)</span>
                  </label>
                )}

                <Btn
                  variant="primary"
                  style={{ width: "100%" }}
                  disabled={drawerQueueing}
                  onClick={handleQuickSchedule}
                >
                  {drawerQueueing ? <Spinner /> : "Schedule Upload"}
                </Btn>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
