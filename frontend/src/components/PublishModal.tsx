import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  api,
  SOCIAL_STATUS_META,
  type ChannelBindingsMap,
  type ChannelId,
  type PublishPack,
  type PublishResultItem,
  type ScheduledUploadItem,
  type SocialAccount,
  type SocialPlatform,
  type StudioJob,
} from "../api/client";
import { istInputToUtcIso, presetIstInput, formatIstDisplay } from "../utils/scheduleTime";
import { Btn, Field, Pill, Spinner } from "./ui";

interface Props {
  job: StudioJob;
  seoOverride?: PublishPack;
  onClose: () => void;
  onPublished?: () => void;
  notify: (msg: string, kind?: "ok" | "err" | "info") => void;
}

function buildDefaultIgCaption(seo?: PublishPack | null, fallbackTitle = ""): string {
  const ig = seo?.instagram;
  if (ig && (ig.first_line || ig.caption || ig.hashtags?.length)) {
    const tags = (ig.hashtags || [])
      .map((h) => h.replace(/^#/, "").trim())
      .filter(Boolean)
      .map((h) => `#${h}`)
      .join(" ");
    return [ig.first_line?.trim(), ig.caption?.trim(), tags].filter(Boolean).join("\n\n");
  }
  return fallbackTitle;
}

export const PublishModal: React.FC<Props> = ({ job, seoOverride, onClose, onPublished, notify }) => {
  const navigate = useNavigate();
  const channelId: ChannelId = job.channel_id || "chupchaap";
  const effectiveSeo = seoOverride || job.seo;

  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [bindings, setBindings] = useState<ChannelBindingsMap | null>(null);
  const [loadingAccs, setLoadingAccs] = useState(true);

  const [useYt, setUseYt] = useState(true);
  const [useIg, setUseIg] = useState(false);
  const [ytAccountId, setYtAccountId] = useState("");
  const [igAccountId, setIgAccountId] = useState("");

  const [ytTitle, setYtTitle] = useState(effectiveSeo?.youtube?.title || job.title || "");
  const [ytDesc, setYtDesc] = useState(effectiveSeo?.youtube?.description || "");
  const [ytTags, setYtTags] = useState((effectiveSeo?.youtube?.tags || []).join(", "));
  const [ytPrivacy, setYtPrivacy] = useState<"unlisted" | "public" | "private">("unlisted");
  const [igCaption, setIgCaption] = useState(buildDefaultIgCaption(effectiveSeo, job.title || ""));

  const [publishing, setPublishing] = useState(false);
  const [results, setResults] = useState<PublishResultItem[] | null>(null);
  const [publishMode, setPublishMode] = useState<"now" | "schedule">("now");
  const [autoSpace, setAutoSpace] = useState(false);
  const [scheduledTime, setScheduledTime] = useState(() => presetIstInput(13, 0, false));
  const [useNativeYt, setUseNativeYt] = useState(true);
  const [scheduledItems, setScheduledItems] = useState<ScheduledUploadItem[] | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .listSocialAccounts()
      .then((res) => {
        if (!alive) return;
        const accs = res.accounts || [];
        setAccounts(accs);
        setBindings(res.bindings);
        const boundYt = res.bindings?.[channelId]?.youtube || accs.find((a) => a.platform === "youtube")?.id || "";
        const boundIg = res.bindings?.[channelId]?.instagram || accs.find((a) => a.platform === "instagram")?.id || "";
        setYtAccountId(boundYt);
        setIgAccountId(boundIg);
        setUseYt(Boolean(boundYt));
        setUseIg(Boolean(boundIg));
      })
      .catch(() => undefined)
      .finally(() => {
        if (alive) setLoadingAccs(false);
      });
    return () => {
      alive = false;
    };
  }, [channelId]);

  const ytAccounts = useMemo(() => accounts.filter((a) => a.platform === "youtube"), [accounts]);
  const igAccounts = useMemo(() => accounts.filter((a) => a.platform === "instagram"), [accounts]);

  const boundYtId = bindings?.[channelId]?.youtube || "";
  const boundIgId = bindings?.[channelId]?.instagram || "";

  // Health of the YouTube account that would actually be used for publishing.
  const selectedYtAccount =
    ytAccounts.find((a) => a.id === ytAccountId) || ytAccounts.find((a) => a.id === boundYtId) || null;
  const ytStatusMeta = selectedYtAccount?.status ? SOCIAL_STATUS_META[selectedYtAccount.status] : undefined;

  const handlePublish = async () => {
    const platforms: SocialPlatform[] = [];
    const accountIds: string[] = [];
    if (useYt && ytAccountId) {
      platforms.push("youtube");
      accountIds.push(ytAccountId);
    }
    if (useIg && igAccountId) {
      platforms.push("instagram");
      accountIds.push(igAccountId);
    }
    if (platforms.length === 0) {
      notify("Select at least one connected YouTube or Instagram account.", "err");
      return;
    }

    setPublishing(true);
    setResults(null);
    setScheduledItems(null);
    try {
      if (publishMode === "schedule") {
        const res = await api.createScheduledUpload({
          job_id: job.id,
          platforms,
          account_ids: accountIds,
          youtube_title: ytTitle.trim(),
          youtube_description: ytDesc.trim(),
          youtube_tags: ytTags
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
          youtube_privacy: ytPrivacy,
          instagram_caption: igCaption.trim(),
          scheduled_at: autoSpace ? "auto_space" : istInputToUtcIso(scheduledTime),
          auto_space: autoSpace,
          gap_minutes: 240,
          use_native_schedule: useNativeYt,
        });
        setScheduledItems(res.items || []);
        window.dispatchEvent(new Event("leviation:schedule-updated"));
        const okCount = (res.items || []).filter((x) => x.status !== "failed").length;
        const failCount = (res.items || []).filter((x) => x.status === "failed").length;
        if (okCount > 0 && failCount === 0) {
          notify(`Scheduled ${okCount} upload(s) cleanly!`, "ok");
        } else if (okCount > 0) {
          notify(`Scheduled ${okCount}, failed ${failCount}.`, "info");
        } else {
          notify(res.items?.[0]?.error || "Schedule failed.", "err");
        }
        onPublished?.();
        return;
      }

      const res = await api.publishJob(job.id, {
        platforms,
        account_ids: accountIds,
        youtube_title: ytTitle.trim(),
        youtube_description: ytDesc.trim(),
        youtube_tags: ytTags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        youtube_privacy: ytPrivacy,
        instagram_caption: igCaption.trim(),
      });
      setResults(res.results || []);
      const okCount = (res.results || []).filter((r) => r.status === "posted").length;
      const failCount = (res.results || []).filter((r) => r.status === "failed").length;
      if (okCount > 0 && failCount === 0) {
        notify(`Published to ${okCount} platform(s)!`, "ok");
      } else if (okCount > 0) {
        notify(`Published ${okCount} succeeded, ${failCount} failed.`, "info");
      } else {
        notify(res.results?.[0]?.error || "Publish failed.", "err");
      }
      onPublished?.();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setPublishing(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Publish Episode">
      <div className="modal-sheet">
        <div className="row-between" style={{ marginBottom: 10 }}>
          <div>
            <h3 style={{ margin: 0, fontSize: 16 }}>Publish Episode</h3>
            <div className="tiny">
              {job.title} · Channel: <strong>{channelId}</strong>
            </div>
          </div>
          <Btn variant="ghost" sm onClick={onClose} disabled={publishing}>
            ✕
          </Btn>
        </div>

        {loadingAccs ? (
          <div className="row" style={{ padding: "20px 0", gap: 8 }}>
            <Spinner />
            <span className="tiny">Loading connected accounts…</span>
          </div>
        ) : accounts.length === 0 ? (
          <div
            style={{
              padding: 16,
              borderRadius: 10,
              border: "1px solid var(--line)",
              background: "var(--bg)",
              marginBottom: 14,
            }}
          >
            <div style={{ fontWeight: 650, marginBottom: 6 }}>No social accounts connected yet</div>
            <div className="tiny" style={{ marginBottom: 12 }}>
              Connect your YouTube channel or Instagram Business/Creator account with 1 click in Settings, and bind it to{" "}
              <strong>{channelId}</strong>.
            </div>
            <Btn
              variant="primary"
              sm
              onClick={() => {
                onClose();
                navigate("/settings");
              }}
            >
              Open Connected Accounts Settings →
            </Btn>
          </div>
        ) : (
          <>
            {/* Platform & Account Targets */}
            <div className="grid-2" style={{ gap: 12, marginBottom: 12 }}>
              <div
                style={{
                  padding: 12,
                  borderRadius: 10,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                }}
              >
                <label className="row" style={{ gap: 8, cursor: "pointer", marginBottom: 8 }}>
                  <input
                    type="checkbox"
                    style={{ width: "auto" }}
                    checked={useYt}
                    disabled={ytAccounts.length === 0}
                    onChange={(e) => setUseYt(e.target.checked)}
                  />
                  <strong>YouTube Shorts</strong>
                  {boundYtId && <Pill tone="ok">Channel Bound</Pill>}
                </label>
                {ytAccounts.length === 0 ? (
                  <div className="tiny">
                    No YouTube account connected. YouTube uses Google OAuth — save the Google Client ID/Secret once in
                    Settings, then click <strong>1-Click Connect YouTube</strong>.
                    <div style={{ marginTop: 8 }}>
                      <Btn
                        variant="ghost"
                        sm
                        onClick={() => {
                          onClose();
                          navigate("/settings");
                        }}
                      >
                        Connect YouTube →
                      </Btn>
                    </div>
                  </div>
                ) : (
                  <>
                    <select value={ytAccountId} onChange={(e) => setYtAccountId(e.target.value)} disabled={!useYt}>
                      {ytAccounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                          {a.id === boundYtId ? " (Bound)" : ""}
                        </option>
                      ))}
                    </select>
                    {ytStatusMeta && (
                      <div className="row" style={{ gap: 6, marginTop: 8, flexWrap: "wrap" }}>
                        <Pill tone={ytStatusMeta.tone}>{ytStatusMeta.label}</Pill>
                        {selectedYtAccount?.status_note && (
                          <span className="tiny">{selectedYtAccount.status_note}</span>
                        )}
                        {ytStatusMeta.tone !== "ok" && (
                          <Btn
                            variant="ghost"
                            sm
                            onClick={() => {
                              onClose();
                              navigate("/settings");
                            }}
                          >
                            Reconnect →
                          </Btn>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>

              <div
                style={{
                  padding: 12,
                  borderRadius: 10,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                }}
              >
                <label className="row" style={{ gap: 8, cursor: "pointer", marginBottom: 8 }}>
                  <input
                    type="checkbox"
                    style={{ width: "auto" }}
                    checked={useIg}
                    disabled={igAccounts.length === 0}
                    onChange={(e) => setUseIg(e.target.checked)}
                  />
                  <strong>Instagram Reels</strong>
                  {boundIgId && <Pill tone="ok">Channel Bound</Pill>}
                </label>
                {igAccounts.length === 0 ? (
                  <div className="tiny">No Instagram account connected.</div>
                ) : (
                  <select value={igAccountId} onChange={(e) => setIgAccountId(e.target.value)} disabled={!useIg}>
                    {igAccounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                        {a.id === boundIgId ? " (Bound)" : ""}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </div>

            {useYt && ytAccounts.length > 0 && (
              <div style={{ marginBottom: 12 }}>
                <div className="grid-2" style={{ gap: 10 }}>
                  <Field label={`YouTube Shorts Title (${ytTitle.length}/100)`}>
                    <input value={ytTitle} onChange={(e) => setYtTitle(e.target.value)} maxLength={100} />
                  </Field>
                  <Field label="Privacy">
                    <select
                      value={ytPrivacy}
                      onChange={(e) => setYtPrivacy(e.target.value as "unlisted" | "public" | "private")}
                    >
                      <option value="unlisted">Unlisted</option>
                      <option value="public">Public</option>
                      <option value="private">Private</option>
                    </select>
                  </Field>
                </div>
                <Field label="YouTube Description">
                  <textarea rows={2} value={ytDesc} onChange={(e) => setYtDesc(e.target.value)} />
                </Field>
                <Field label="YouTube Tags (comma-separated)">
                  <input value={ytTags} onChange={(e) => setYtTags(e.target.value)} />
                </Field>
              </div>
            )}

            {useIg && igAccounts.length > 0 && (
              <Field label="Instagram Reels Caption & Hashtags">
                <textarea rows={3} value={igCaption} onChange={(e) => setIgCaption(e.target.value)} />
              </Field>
            )}

            <div
              style={{
                marginTop: 12,
                padding: 12,
                borderRadius: 10,
                border: "1px solid var(--line)",
                background: "var(--bg)",
              }}
            >
              <div className="row-between" style={{ marginBottom: publishMode === "schedule" ? 10 : 0, gap: 8, flexWrap: "wrap" }}>
                <span className="tiny" style={{ fontWeight: 650 }}>Release Timing</span>
                <div className="toggle">
                  <button
                    type="button"
                    className={publishMode === "now" ? "active" : ""}
                    onClick={() => setPublishMode("now")}
                  >
                    Publish Now
                  </button>
                  <button
                    type="button"
                    className={publishMode === "schedule" ? "active" : ""}
                    onClick={() => setPublishMode("schedule")}
                  >
                    Schedule for Later
                  </button>
                </div>
              </div>

              {publishMode === "schedule" && (
                <div style={{ display: "grid", gap: 10 }}>
                  <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="chip"
                      onClick={() => {
                        setAutoSpace(false);
                        setScheduledTime(presetIstInput(13, 0, false));
                      }}
                    >
                      1:00 PM IST
                    </button>
                    <button
                      type="button"
                      className="chip"
                      onClick={() => {
                        setAutoSpace(false);
                        setScheduledTime(presetIstInput(19, 0, false));
                      }}
                    >
                      7:00 PM IST
                    </button>
                    <button
                      type="button"
                      className={`chip ${autoSpace ? "active" : ""}`}
                      onClick={() => setAutoSpace((v) => !v)}
                    >
                      Auto-Space +4h
                    </button>
                  </div>

                  {!autoSpace ? (
                    <Field label="Scheduled Date & Time (IST · Asia/Kolkata)">
                      <input
                        type="datetime-local"
                        value={scheduledTime}
                        onChange={(e) => setScheduledTime(e.target.value)}
                      />
                    </Field>
                  ) : (
                    <div className="tiny">
                      Will automatically pick the next free slot (+4h gap, max 3 posts/day per account).
                    </div>
                  )}

                  {useYt && ytAccounts.length > 0 && (
                    <label className="row" style={{ gap: 8, cursor: "pointer", fontSize: 12.5 }}>
                      <input
                        type="checkbox"
                        style={{ width: "auto" }}
                        checked={useNativeYt}
                        onChange={(e) => setUseNativeYt(e.target.checked)}
                      />
                      <span>Use YouTube Native Schedule (publishes even when PC is off)</span>
                    </label>
                  )}
                </div>
              )}
            </div>
          </>
        )}

        {scheduledItems && (
          <div style={{ marginTop: 12, marginBottom: 12 }}>
            {scheduledItems.map((it) => (
              <div
                key={it.id}
                className="row-between"
                style={{
                  padding: "8px 10px",
                  borderRadius: 8,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                  marginBottom: 6,
                }}
              >
                <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                  <Pill tone={it.status === "failed" ? "err" : "ok"}>{it.platform}</Pill>
                  <span style={{ fontSize: 12.5 }}>{it.account_name}</span>
                  <span className="tiny">
                    {it.mode === "youtube_native" ? "Native Scheduled" : "Local Queue"} · {formatIstDisplay(it.scheduled_at)}
                  </span>
                  {it.error && <span className="tiny" style={{ color: "var(--bad)" }}>{it.error}</span>}
                </div>
                <div className="row" style={{ gap: 6 }}>
                  {it.post_url && (
                    <a className="btn btn-ok btn-sm" href={it.post_url} target="_blank" rel="noreferrer">
                      YouTube ↗
                    </a>
                  )}
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => {
                      onClose();
                      navigate("/publish");
                    }}
                  >
                    Queue →
                  </Btn>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Upload Results */}
        {results && (
          <div style={{ marginTop: 12, marginBottom: 12 }}>
            {results.map((r, i) => (
              <div
                key={`${r.platform}-${i}`}
                className="row-between"
                style={{
                  padding: "8px 10px",
                  borderRadius: 8,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                  marginBottom: 6,
                }}
              >
                <div className="row" style={{ gap: 8 }}>
                  <Pill tone={r.status === "posted" ? "ok" : "err"}>{r.platform}</Pill>
                  <span style={{ fontSize: 12.5 }}>{r.account_name}</span>
                  {r.error && (
                    <span className="tiny" style={{ color: "var(--bad)" }}>
                      {r.error}
                    </span>
                  )}
                </div>
                {r.url && (
                  <a className="btn btn-ok btn-sm" href={r.url} target="_blank" rel="noreferrer">
                    Open Post ↗
                  </a>
                )}
              </div>
            ))}
          </div>
        )}

        <div className="row-between" style={{ marginTop: 14 }}>
          <Btn
            variant="ghost"
            sm
            onClick={() => {
              onClose();
              navigate("/settings");
            }}
          >
            Manage Accounts
          </Btn>
          <div className="row" style={{ gap: 8 }}>
            <Btn variant="ghost" onClick={onClose} disabled={publishing}>
              Close
            </Btn>
            {accounts.length > 0 && (
              <Btn
                variant="primary"
                onClick={handlePublish}
                disabled={publishing || (!useYt && !useIg)}
              >
                {publishing ? (
                  <>
                    <Spinner /> {publishMode === "schedule" ? "Scheduling…" : "Uploading…"}
                  </>
                ) : publishMode === "schedule" ? (
                  "Confirm Schedule"
                ) : (
                  "Publish Now"
                )}
              </Btn>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
