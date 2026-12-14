import React, { useMemo, useState } from "react";
import { api, type FarmQueueItem, type FarmSnapshot, type FarmWorker } from "../api/client";
import { Bar, Btn, Pill } from "./ui";

export interface FarmSummary {
  vmCount: number;
  running: number;
  queued: number;
  label: string;
}

/** `Farm: 2 VMs · 1 running · 3 queued` — remote VMs count, local fallback only when alone. */
export function farmSummary(snapshot?: FarmSnapshot | null): FarmSummary {
  const workers = snapshot?.workers || [];
  const items = snapshot?.items || [];
  const remote = workers.filter((w) => !w.is_local);
  const vmCount = remote.length > 0 ? remote.length : workers.length;
  const running = items.filter((i) => i.status === "running").length;
  const queued = items.filter((i) => i.status === "queued").length;
  return {
    vmCount,
    running,
    queued,
    label: `Farm: ${vmCount} VM${vmCount === 1 ? "" : "s"} · ${running} running · ${queued} queued`,
  };
}

const STATUS_RANK: Record<FarmQueueItem["status"], number> = {
  running: 0,
  queued: 1,
  done: 2,
  error: 3,
  cancelled: 4,
};

function sortedItems(items: FarmQueueItem[]): FarmQueueItem[] {
  return [...items].sort((a, b) => {
    const rank = (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9);
    if (rank !== 0) return rank;
    return (a.created_at || 0) - (b.created_at || 0);
  });
}

function progressOf(item: FarmQueueItem): number {
  if (item.status === "done") return 1;
  if (item.frames_total > 0) return Math.max(0, Math.min(1, item.frames_rendered / item.frames_total));
  return item.status === "running" ? 0.1 : 0;
}

export interface RenderFarmDrawerProps {
  open: boolean;
  onClose: () => void;
  snapshot: FarmSnapshot;
  onRefresh: () => void | Promise<void>;
  currentJobId?: string;
  currentJobTitle?: string;
  canQueueCurrent?: boolean;
  onQueueCurrent?: (workerId: string) => void | Promise<void>;
  notify?: (msg: string, kind?: "ok" | "err" | "info") => void;
}

export const RenderFarmDrawer: React.FC<RenderFarmDrawerProps> = ({
  open,
  onClose,
  snapshot,
  onRefresh,
  currentJobTitle,
  canQueueCurrent = false,
  onQueueCurrent,
  notify,
}) => {
  const [newVmName, setNewVmName] = useState("");
  const [newVmUrl, setNewVmUrl] = useState("");
  const [addingVm, setAddingVm] = useState(false);
  const [busyId, setBusyId] = useState("");

  const workers = snapshot.workers || [];
  const items = snapshot.items || [];

  const suggestedVmName = useMemo(() => {
    const names = new Set(workers.map((w) => (w.name || w.worker_id || "").toLowerCase()));
    let n = 1;
    while (names.has(`vm${n}`)) n += 1;
    return `vm${n}`;
  }, [workers]);

  if (!open) return null;

  const handleDeleteItem = async (item: FarmQueueItem) => {
    setBusyId(item.queue_id);
    try {
      const res = await api.deleteFarmQueueItem(item.queue_id);
      notify?.(
        res.status === "cancelled" ? `Cancelled queued render "${item.episode_title}".` : `Removed render card "${item.episode_title}".`,
        "ok",
      );
      await onRefresh();
    } catch (e) {
      notify?.(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const handleRemoveWorker = async (worker: FarmWorker) => {
    if (worker.active_job_id) {
      notify?.(`${worker.name} is running a render — wait for it to finish first.`, "err");
      return;
    }
    if (!window.confirm(`Remove VM ${worker.name}? Its queued renders will be cancelled.`)) return;
    setBusyId(worker.worker_id);
    try {
      await api.deleteFarmWorker(worker.worker_id);
      notify?.(`Removed VM ${worker.name}.`, "ok");
      await onRefresh();
    } catch (e) {
      notify?.(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const handleAddVm = async () => {
    const url = newVmUrl.trim();
    if (!url) {
      notify?.("Paste the new VM tunnel URL (e.g. https://…trycloudflare.com) first.", "err");
      return;
    }
    setAddingVm(true);
    try {
      const res = await api.addFarmWorker({ name: newVmName.trim() || suggestedVmName, url });
      notify?.(
        res.worker.status === "offline"
          ? `Added ${res.worker.name} (offline — /health did not answer yet).`
          : `Added VM ${res.worker.name}${res.worker.gpu ? ` · ${res.worker.gpu}` : ""}.`,
        res.worker.status === "offline" ? "err" : "ok",
      );
      setNewVmName("");
      setNewVmUrl("");
      await onRefresh();
    } catch (e) {
      notify?.(String(e), "err");
    } finally {
      setAddingVm(false);
    }
  };

  const renderCard = (item: FarmQueueItem) => {
    const progress = progressOf(item);
    const isBusy = busyId === item.queue_id;
    return (
      <div
        key={item.queue_id}
        style={{
          border: "1px solid var(--line)",
          borderRadius: 10,
          padding: 10,
          background: item.status === "error" ? "var(--bad-bg, rgba(220,38,38,0.08))" : "var(--muted)",
          opacity: item.status === "cancelled" ? 0.65 : 1,
        }}
      >
        <div className="row-between" style={{ gap: 8, marginBottom: 4 }}>
          <strong style={{ fontSize: 13, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {item.episode_title || item.job_id}
          </strong>
          <Pill tone={item.status === "done" ? "ok" : item.status === "error" ? "err" : "warn"}>{item.status}</Pill>
        </div>
        <div className="tiny" style={{ marginBottom: 6 }}>
          {item.stage}
          {item.frames_total > 0 ? ` · ${item.frames_rendered}/${item.frames_total} frames` : ""}
          {item.composition_id ? ` · ${item.composition_id}` : ""}
        </div>
        {(item.status === "running" || item.status === "done") && (
          <Bar value={progress} label={`${Math.round(progress * 100)}%`} />
        )}
        {item.status === "error" && item.error && (
          <div style={{ fontSize: 11.5, color: "var(--bad)", marginBottom: 6 }}>{item.error}</div>
        )}
        <div className="row" style={{ gap: 6, marginTop: 8 }}>
          {item.status === "done" && item.output_url && (
            <a className="btn btn-primary btn-sm" href={item.output_url} download>
              Download MP4
            </a>
          )}
          {item.status !== "running" && (
            <Btn
              variant="ghost"
              sm
              disabled={isBusy}
              onClick={() => void handleDeleteItem(item)}
              title={item.status === "queued" ? "Cancel queued render" : "Remove this card"}
              aria-label={item.status === "queued" ? "Cancel queued render" : "Remove render card"}
            >
              🗑️
            </Btn>
          )}
        </div>
      </div>
    );
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Render Farm"
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 80,
        background: "rgba(10, 10, 18, 0.55)",
        display: "flex",
        alignItems: "flex-start",
        justifyContent: "center",
        padding: "24px 12px",
        overflowY: "auto",
      }}
    >
      <div
        className="card"
        onClick={(e) => e.stopPropagation()}
        style={{ width: "min(1180px, 96vw)", maxHeight: "calc(100vh - 48px)", overflow: "hidden", display: "flex", flexDirection: "column" }}
      >
        <div className="row-between" style={{ gap: 10, flexWrap: "wrap", marginBottom: 4 }}>
          <div>
            <h3 className="card-title">Render Farm</h3>
            <p className="card-sub">
              {farmSummary(snapshot).label} · renders run in parallel per VM, FIFO within each VM.
              {currentJobTitle ? ` Current job: ${currentJobTitle}.` : ""}
            </p>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <Btn variant="ghost" sm onClick={() => void onRefresh()}>
              Refresh
            </Btn>
            <Btn variant="ghost" sm onClick={onClose} aria-label="Close render farm">
              ✕ Close
            </Btn>
          </div>
        </div>

        <div style={{ display: "flex", gap: 12, overflowX: "auto", paddingBottom: 8, alignItems: "flex-start" }}>
          {workers.map((worker) => {
            const own = sortedItems(items.filter((i) => i.worker_id === worker.worker_id));
            const running = own.filter((i) => i.status === "running");
            const queued = own.filter((i) => i.status === "queued");
            const isBusyWorker = Boolean(worker.active_job_id) || running.length > 0;
            return (
              <section
                key={worker.worker_id}
                style={{
                  minWidth: 270,
                  flex: "1 0 270px",
                  maxWidth: 340,
                  border: "1px solid var(--line)",
                  borderRadius: 12,
                  padding: 12,
                  display: "grid",
                  gap: 8,
                  background: "var(--bg, transparent)",
                }}
              >
                <div className="row-between" style={{ gap: 8 }}>
                  <strong style={{ fontSize: 14 }}>{worker.name || worker.worker_id}</strong>
                  <div className="row" style={{ gap: 4 }}>
                    <Pill tone={worker.status === "online" ? "ok" : worker.status === "busy" ? "warn" : "err"}>
                      {worker.status}
                    </Pill>
                    {!worker.is_local && (
                      <Btn
                        variant="ghost"
                        sm
                        disabled={isBusyWorker || busyId === worker.worker_id}
                        onClick={() => void handleRemoveWorker(worker)}
                        title={isBusyWorker ? "VM is running — cannot remove" : "Remove VM"}
                        aria-label={`Remove VM ${worker.name}`}
                      >
                        ✕
                      </Btn>
                    )}
                  </div>
                </div>
                <div className="tiny" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={worker.url || ""}>
                  {worker.is_local ? "This PC (local render)" : worker.url || "—"}
                  {worker.gpu ? ` · ${worker.gpu}` : ""}
                </div>
                <div className="tiny">
                  {running.length} running · {queued.length} queued
                </div>
                {own.length === 0 ? <div className="tiny">No renders yet — press + to queue the open job here.</div> : own.map(renderCard)}
                <Btn
                  variant="primary"
                  disabled={!canQueueCurrent || !onQueueCurrent}
                  onClick={() => onQueueCurrent?.(worker.worker_id)}
                  title={canQueueCurrent ? `Queue the currently open job on ${worker.name}` : "Write a storyboard in Layer 01 first"}
                  style={{ width: "100%" }}
                >
                  + Queue current job on {worker.name || worker.worker_id}
                </Btn>
              </section>
            );
          })}

          <section
            style={{
              minWidth: 270,
              flex: "1 0 270px",
              maxWidth: 340,
              border: "1px dashed var(--line)",
              borderRadius: 12,
              padding: 12,
              display: "grid",
              gap: 8,
              alignContent: "start",
            }}
          >
            <strong style={{ fontSize: 14 }}>+ Add VM</strong>
            <div className="tiny">Paste a new Colab/Kaggle tunnel URL — it joins the farm as its own parallel queue.</div>
            <input
              aria-label="New VM name"
              placeholder={suggestedVmName}
              value={newVmName}
              onChange={(e) => setNewVmName(e.target.value)}
            />
            <input
              aria-label="New VM URL"
              placeholder="https://…trycloudflare.com"
              value={newVmUrl}
              onChange={(e) => setNewVmUrl(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleAddVm();
              }}
            />
            <Btn variant="primary" disabled={addingVm} onClick={() => void handleAddVm()}>
              {addingVm ? "Pinging /health…" : "+ Add VM"}
            </Btn>
          </section>
        </div>
      </div>
    </div>
  );
};
