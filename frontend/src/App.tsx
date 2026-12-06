import React, { useEffect, useState } from "react";
import { api, type ColabStatus, type SkillItem, type StudioJob } from "./api/client";

const cardStyle: React.CSSProperties = {
  background: "#131724",
  border: "1px solid #242b3d",
  borderRadius: 12,
  padding: 18,
  marginBottom: 16,
};

const btnStyle: React.CSSProperties = {
  background: "#6366f1",
  color: "#fff",
  border: "none",
  borderRadius: 8,
  padding: "10px 16px",
  fontWeight: 600,
  cursor: "pointer",
};

export const App: React.FC = () => {
  const [tab, setTab] = useState<"studio" | "skills" | "colab" | "jobs">("studio");
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [selectedSkills, setSelectedSkills] = useState<string[]>(["cartoon_3d_short", "ig_reel", "youtube_publishing"]);
  const [jobs, setJobs] = useState<StudioJob[]>([]);
  const [colab, setColab] = useState<ColabStatus>({ connected: false });
  const [colabInput, setColabInput] = useState("");
  const [diag, setDiag] = useState<Record<string, unknown> | null>(null);

  const [topic, setTopic] = useState("");
  const [lang, setLang] = useState("hinglish");
  const [duration, setDuration] = useState(60);
  const [renderMode, setRenderMode] = useState<"auto" | "colab" | "local">("auto");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const refresh = async () => {
    try {
      const [sk, jb, cb] = await Promise.all([api.listSkills(), api.listJobs(), api.colabStatus()]);
      setSkills(sk.skills);
      setJobs(jb.jobs);
      setColab(cb);
      // Only seed the field once; never overwrite what the user is typing.
      if (cb.url) setColabInput((prev) => prev || cb.url || "");
    } catch {
      /* backend offline */
    }
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, []);

  const toggleSkill = (id: string) => {
    setSelectedSkills((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const launchJob = async () => {
    if (!topic.trim()) return;
    setBusy(true);
    setNotice("");
    try {
      await api.createJob({
        topic,
        lang,
        duration,
        scenes: 8,
        aspect: "9:16",
        skill_ids: selectedSkills,
        render_mode: renderMode,
      });
      setTopic("");
      setTab("jobs");
      await refresh();
    } catch (e) {
      setNotice(String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleUploadSkill = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.uploadSkill(file);
      setNotice(`Uploaded skill: ${res.skill.name} (${res.skill.layers.join(", ")})`);
      await refresh();
    } catch (err) {
      setNotice(String(err));
    }
  };

  const saveColab = async () => {
    setColab((c) => ({ ...c, checking: true, reason: "" }));
    const res = await api.saveColabUrl(colabInput.trim());
    setColab(res.health);
    setNotice(
      res.health.connected
        ? `Connected to Colab GPU: ${res.health.gpu || "Ready"}`
        : `Colab: ${res.health.reason || "not connected"}`,
    );
  };

  return (
    <div style={{ maxWidth: 1040, margin: "0 auto", padding: "24px 18px" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 22 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22 }}>Leviathon Studio v2</h1>
          <div style={{ fontSize: 13, color: "#94a3b8" }}>
            5-Layer AI Video Pipeline · Composable Skills · Remotion 3D + Colab T4 GPU
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {(["studio", "skills", "colab", "jobs"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              style={{
                ...btnStyle,
                background: tab === t ? "#6366f1" : "#1e2436",
                padding: "8px 14px",
                textTransform: "capitalize",
              }}
            >
              {t === "colab" ? (colab.connected ? "Colab GPU ●" : "Colab GPU") : t}
            </button>
          ))}
        </div>
      </header>

      {notice && (
        <div style={{ ...cardStyle, borderColor: "#6366f1", background: "#181d33", padding: 12, fontSize: 13 }}>
          {notice}
        </div>
      )}

      {tab === "studio" && (
        <div style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>New 5-Layer Episode</h2>
          <textarea
            rows={3}
            placeholder="Episode topic or story idea (e.g. Bunty corrects his boss in front of the whole office — Law 1: Never Outshine the Master)"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            style={{
              width: "100%",
              boxSizing: "border-box",
              background: "#0b0d14",
              color: "#f8fafc",
              border: "1px solid #334155",
              borderRadius: 8,
              padding: 12,
              fontSize: 14,
              marginBottom: 14,
            }}
          />

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 16 }}>
            <label style={{ fontSize: 13 }}>
              Language
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                style={{ width: "100%", marginTop: 6, padding: 8, background: "#0b0d14", color: "#fff", borderRadius: 6, border: "1px solid #334155" }}
              >
                <option value="hinglish">Hinglish (Roman Hindi)</option>
                <option value="en">English</option>
                <option value="hi">Hindi (Devanagari)</option>
              </select>
            </label>
            <label style={{ fontSize: 13 }}>
              Target Duration (sec)
              <input
                type="number"
                value={duration}
                min={15}
                max={120}
                onChange={(e) => setDuration(Number(e.target.value))}
                style={{ width: "100%", boxSizing: "border-box", marginTop: 6, padding: 8, background: "#0b0d14", color: "#fff", borderRadius: 6, border: "1px solid #334155" }}
              />
            </label>
            <label style={{ fontSize: 13 }}>
              Layer 3 Render Mode
              <select
                value={renderMode}
                onChange={(e) => setRenderMode(e.target.value as "auto" | "colab" | "local")}
                style={{ width: "100%", marginTop: 6, padding: 8, background: "#0b0d14", color: "#fff", borderRadius: 6, border: "1px solid #334155" }}
              >
                <option value="auto">Auto (Colab GPU if connected, else Local)</option>
                <option value="colab">Google Colab T4 GPU Worker</option>
                <option value="local">Local Windows CPU/ANGLE</option>
              </select>
            </label>
          </div>

          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 13, color: "#94a3b8", marginBottom: 8 }}>
              Active Composable Skills (wired into Layer 1 Story, Layer 3 Director, and Layer 5 Publish):
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {skills.map((sk) => {
                const active = selectedSkills.includes(sk.id);
                return (
                  <button
                    key={sk.id}
                    onClick={() => toggleSkill(sk.id)}
                    style={{
                      padding: "8px 12px",
                      borderRadius: 8,
                      border: `1px solid ${active ? "#818cf8" : "#334155"}`,
                      background: active ? "#312e81" : "#0b0d14",
                      color: "#f8fafc",
                      cursor: "pointer",
                      fontSize: 12,
                    }}
                  >
                    <strong>{sk.name}</strong> · <span style={{ color: "#94a3b8" }}>{sk.layers.join("+")}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <button disabled={busy} onClick={launchJob} style={btnStyle}>
            {busy ? "Queueing..." : "Generate 5-Layer Episode"}
          </button>
        </div>
      )}

      {tab === "skills" && (
        <div style={cardStyle}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Skill Library ({skills.length})</h2>
            <label style={{ ...btnStyle, display: "inline-block", fontSize: 13 }}>
              Upload .md Skill
              <input type="file" accept=".md" onChange={handleUploadSkill} style={{ display: "none" }} />
            </label>
          </div>
          {skills.map((sk) => (
            <div key={sk.id} style={{ padding: 12, border: "1px solid #1e293b", borderRadius: 8, marginBottom: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <strong>{sk.name}</strong>
                <span style={{ fontSize: 12, color: "#818cf8" }}>
                  Layers: {sk.layers.join(", ")} · {sk.source}
                </span>
              </div>
              <div style={{ fontSize: 13, color: "#94a3b8", marginTop: 4 }}>{sk.desc}</div>
            </div>
          ))}
        </div>
      )}

      {tab === "colab" && (
        <div style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Google Colab T4 GPU Worker (TTS + Remotion 3D)</h2>
          <p style={{ fontSize: 13, color: "#94a3b8", marginTop: 0 }}>
            Run <code>colab/leviathon_unified_colab_gpu_worker.ipynb</code> on Google Colab with a free T4 GPU, then paste the
            Cloudflare Tunnel HTTPS URL below to offload XTTS-v2 voice cloning and Remotion 3D rendering off your laptop.
          </p>
          <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
            <input
              type="url"
              placeholder="https://xxxx-xxxx.trycloudflare.com"
              value={colabInput}
              onChange={(e) => setColabInput(e.target.value)}
              style={{ flex: 1, padding: 10, borderRadius: 8, background: "#0b0d14", color: "#fff", border: "1px solid #334155" }}
            />
            <button onClick={saveColab} style={btnStyle}>
              Save & Test GPU
            </button>
            <button
              onClick={async () => {
                setColab((c) => ({ ...c, checking: true }));
                try {
                  const d = await api.colabDiagnose();
                  setDiag(d);
                  if (d.health) setColab(d.health);
                } catch (e) {
                  setNotice(String(e));
                }
              }}
              style={{ ...btnStyle, background: "#1e2436" }}
            >
              Diagnose
            </button>
          </div>
          <div style={{ fontSize: 13 }}>
            Status:{" "}
            <strong
              style={{ color: colab.checking ? "#fbbf24" : colab.connected ? "#34d399" : "#f87171" }}
            >
              {colab.checking
                ? "Connecting…"
                : colab.connected
                  ? `Connected (${colab.gpu || "T4 GPU"})`
                  : `Offline (${colab.reason || "Not configured"})`}
            </strong>
            {colab.elapsed_ms !== undefined && (
              <span style={{ color: "#64748b" }}> · {colab.elapsed_ms} ms</span>
            )}
            {colab.connected && colab.voices && (
              <span style={{ color: "#64748b" }}> · {colab.voices.length} voice refs</span>
            )}
          </div>
          {diag && (
            <pre
              style={{
                marginTop: 12,
                marginBottom: 0,
                fontSize: 11,
                color: "#94a3b8",
                background: "#0b0d14",
                border: "1px solid #242b3d",
                borderRadius: 8,
                padding: 10,
                overflow: "auto",
              }}
            >
              {JSON.stringify(diag, null, 2)}
            </pre>
          )}
        </div>
      )}

      {tab === "jobs" && (
        <div>
          {jobs.length === 0 && <div style={cardStyle}>No render jobs yet. Start one from the Studio tab.</div>}
          {jobs.map((j) => (
            <div key={j.id} style={cardStyle}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong>{j.title}</strong>
                <span style={{ fontSize: 12, color: j.status === "done" ? "#34d399" : j.status === "error" ? "#f87171" : "#fbbf24" }}>
                  {j.status.toUpperCase()} · {Math.round((j.progress || 0) * 100)}%
                </span>
              </div>
              <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>{j.stage}</div>
              {j.error && <pre style={{ color: "#fca5a5", fontSize: 12, whiteSpace: "pre-wrap" }}>{j.error}</pre>}
              {j.status === "done" && (
                <div style={{ marginTop: 12, display: "grid", gridTemplateColumns: "240px 1fr", gap: 16 }}>
                  <video src={`/api/jobs/${j.id}/video`} controls style={{ width: "100%", borderRadius: 8 }} />
                  {j.seo && (
                    <div style={{ fontSize: 13 }}>
                      <div><strong>YouTube Title:</strong> {j.seo.youtube?.title}</div>
                      <div style={{ marginTop: 6 }}><strong>IG First Line:</strong> {j.seo.instagram?.first_line}</div>
                      <div style={{ marginTop: 6, color: "#cbd5e1" }}>{j.seo.instagram?.caption}</div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
