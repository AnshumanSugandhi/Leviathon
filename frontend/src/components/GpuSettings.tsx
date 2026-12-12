import React, { useEffect, useState } from "react";
import { api, type SettingsSnapshot, type WorkerStatus } from "../api/client";
import { Btn, Card, Dot, Field, Pill, Spinner } from "./ui";

interface Props {
  worker: WorkerStatus;
  onChanged: () => void;
  notify: (msg: string, kind?: "ok" | "err") => void;
  showApiKeys?: boolean;
}

export const GpuSettings: React.FC<Props> = ({ worker, onChanged, notify, showApiKeys = true }) => {
  const [kind, setKind] = useState<"kaggle" | "colab">(
    (worker.kind as "kaggle" | "colab") || "kaggle",
  );
  const [computeMode, setComputeMode] = useState<"cpu" | "gpu">(
    worker.compute_mode === "gpu" ? "gpu" : "cpu",
  );
  const [url, setUrl] = useState(worker.slots?.[((worker.kind as "kaggle" | "colab") || "kaggle")] || worker.url || "");
  const [saving, setSaving] = useState(false);
  const [diag, setDiag] = useState<Record<string, unknown> | null>(null);
  const [settings, setSettings] = useState<SettingsSnapshot | null>(null);
  const [keyInputs, setKeyInputs] = useState<Record<string, string>>({});
  const [keyBusy, setKeyBusy] = useState("");

  useEffect(() => {
    if (showApiKeys) {
      api.settings().then(setSettings).catch(() => undefined);
    }
  }, [worker.connected, showApiKeys]);

  useEffect(() => {
    const saved = worker.slots?.[kind];
    setUrl(saved || "");
  }, [kind, worker.slots]);

  const save = async () => {
    setSaving(true);
    try {
      const res = await api.saveWorker(url.trim(), kind, { compute_mode: computeMode });
      notify(
        res.health.connected
          ? `Connected to ${kind} · ${res.health.gpu || "GPU ready"}`
          : `${kind}: ${res.health.reason || "not connected"}`,
        res.health.connected ? "ok" : "err",
      );
      onChanged();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSaving(false);
    }
  };

  const diagnose = async () => {
    try {
      const res = await api.diagnoseWorker();
      setDiag(res as unknown as Record<string, unknown>);
      notify(res.health?.connected ? "Worker reachable." : res.health?.reason || "Worker unreachable.", res.health?.connected ? "ok" : "err");
    } catch (e) {
      notify(String(e), "err");
    }
  };

  const saveKey = async (provider: string) => {
    const value = (keyInputs[provider] || "").trim();
    if (!value) {
      notify("Paste a key first.", "err");
      return;
    }
    setKeyBusy(provider);
    try {
      const res = await api.saveKey(provider, value);
      setKeyInputs((prev) => ({ ...prev, [provider]: "" }));
      notify(
        res.persisted ? `${provider} key saved to .env` : `${provider} key active for this session only`,
        "ok",
      );
      setSettings(await api.settings());
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setKeyBusy("");
    }
  };

  const connected = Boolean(worker.connected);

  return (
    <div>
      <div className="grid-2">
        <Card
          className="hero"
          title="Remote Render Worker"
          sub="Connect a CPU-only (swangle) or GPU (angle-egl) remote render worker. Both speak the same worker protocol, so the pipeline just needs a reachable URL."
          right={
            <span className={`pill ${connected ? "ok" : "warn"}`}>
              <Dot state={connected ? "ok" : "warn"} />
              {connected ? `${worker.kind || "worker"} online` : "offline"}
            </span>
          }
        >
          <div className="row" style={{ marginBottom: 12, gap: 8 }}>
            {(["kaggle", "colab"] as const).map((k) => (
              <button key={k} className={`chip ${kind === k ? "active" : ""}`} onClick={() => setKind(k)}>
                {k === "kaggle" ? "Kaggle T4 x2 · 30h/wk" : "Google Colab T4"}
              </button>
            ))}
            <span className="spacer" />
            <span className="tiny">
              saved: kaggle {worker.slots?.kaggle ? "✓" : "—"} · colab {worker.slots?.colab ? "✓" : "—"}
            </span>
          </div>

          <div className="row" style={{ marginBottom: 12, gap: 8 }}>
            <span>Compute mode</span>
            <button
              className={`chip ${computeMode === "cpu" ? "active" : ""}`}
              onClick={() => setComputeMode("cpu")}
            >
              CPU Only (swangle)
            </button>
            <button
              className={`chip ${computeMode === "gpu" ? "active" : ""}`}
              onClick={() => setComputeMode("gpu")}
            >
              GPU (angle-egl)
            </button>
            <span className="tiny">default: CPU Only (swangle)</span>
          </div>

          <Field
            label="Worker URL"
            hint={
              kind === "kaggle"
                ? "kaggle/leviathon_kaggle_gpu_worker.ipynb → Cell 5 prints the trycloudflare URL."
                : "colab/leviathon_unified_colab_gpu_worker.ipynb → run Cell 5, then Cell 6 for the tunnel."
            }
          >
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://xxxx-xxxx.trycloudflare.com"
            />
          </Field>

          <div className="row">
            <Btn variant="primary" onClick={save} disabled={saving}>
              {saving ? <Spinner /> : "Save & test"}
            </Btn>
            <Btn variant="ghost" onClick={diagnose}>Diagnose</Btn>
            <Btn
              variant="ghost"
              onClick={async () => {
                onChanged();
                notify("Re-probing the worker…");
              }}
            >
              Refresh
            </Btn>
          </div>

          <div className="kv" style={{ marginTop: 16 }}>
            <span>Status</span>
            <span>{connected ? "Connected" : worker.checking ? "Probing…" : worker.reason || "Not configured"}</span>
            <span>Compute mode</span>
            <span>{computeMode === "cpu" ? "CPU Only (swangle)" : "GPU (angle-egl)"}</span>
            <span>GL</span>
            <span>{worker.gl || "—"}</span>
            <span>Render backend</span>
            <span>{worker.gl || (worker.remotion_ready ? "ready" : "—")}</span>
            <span>Remotion project</span>
            <span>{worker.remotion_ready === undefined ? "—" : worker.remotion_ready ? "ready" : "missing (run Cell 2)"}</span>
            <span>Active renders</span>
            <span>{worker.active_renders ?? 0}</span>
            <span>Latency</span>
            <span>
              {worker.elapsed_ms ? `${worker.elapsed_ms} ms` : "—"}
              {worker.age_s !== undefined ? ` · cached ${worker.age_s}s` : ""}
            </span>
          </div>

          {diag && (
            <pre className="diag">
              {JSON.stringify(diag, null, 2)}
            </pre>
          )}
        </Card>

        <div>
          {showApiKeys && (
            <Card title="API keys" sub="Values are written to .env and never echoed back.">
              {!settings && <div className="skeleton" style={{ height: 80 }} />}
              {settings && (
                <>
                  {(settings.keys || []).map((k) => (
                    <div key={k.provider} style={{ marginBottom: 14 }}>
                      <div className="row-between" style={{ marginBottom: 6 }}>
                        <span style={{ fontSize: 12.5, fontWeight: 600 }}>{k.label}</span>
                        {k.configured ? <Pill tone="ok">configured</Pill> : <Pill tone="warn">missing</Pill>}
                      </div>
                      <div className="row">
                        <input
                          type="password"
                          placeholder={k.configured ? `•••••••• (${k.length} chars)` : `Paste ${k.env_key}`}
                          value={keyInputs[k.provider] || ""}
                          onChange={(e) => setKeyInputs((prev) => ({ ...prev, [k.provider]: e.target.value }))}
                        />
                        <Btn
                          variant="ghost"
                          sm
                          onClick={() => saveKey(k.provider)}
                          disabled={keyBusy === k.provider}
                        >
                          {keyBusy === k.provider ? <Spinner /> : "Save"}
                        </Btn>
                      </div>
                    </div>
                  ))}
                  <div className="kv" style={{ marginTop: 8 }}>
                    <span>Story model</span>
                    <span>{settings.models.story}</span>
                    <span>Director model</span>
                    <span>{settings.models.director}</span>
                    <span>SEO model</span>
                    <span>{settings.models.seo}</span>
                    <span>Draft scale</span>
                    <span>{settings.quality.draft_scale}×</span>
                    <span>HD scale</span>
                    <span>{settings.quality.hd_scale}×</span>
                  </div>
                </>
              )}
            </Card>
          )}

          <Card title="Worker setup checklist">
            <div className="kv">
              <span>1 · Runtime</span>
              <span>Remote worker compute mode: CPU Only (swangle) by default; GPU (angle-egl) optional</span>
              <span>2 · Internet</span>
              <span>Kaggle needs it ON (phone-verified account)</span>
              <span>3 · Cell 1</span>
              <span>Node 20 + FFmpeg + cloudflared (CPU-only runtimes need no EGL/GPU libs)</span>
              <span>4 · Cell 2</span>
              <span>In-place git update + npm install (never deletes the repo)</span>
              <span>5 · Cell 4/5</span>
              <span>Writes worker.py, starts uvicorn, gates on /health</span>
              <span>6 · Tunnel</span>
              <span>Prints the public URL — paste it above</span>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
};
