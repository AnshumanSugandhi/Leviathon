import React, { useMemo, useState } from "react";
import { api, type SkillItem, type StudioJob, type VoiceItem, type WorkerStatus } from "../api/client";
import { Bar, Btn, Card, Dot, Empty, Field, LayerRail, fmtTime, statusClass } from "./ui";

const CAST_ROLES: Array<{ id: string; label: string; hint: string }> = [
  { id: "bunty", label: "Bunty (protagonist)", hint: "Rust outfit · comic timing" },
  { id: "boss", label: "Boss (authority)", hint: "Navy outfit · pressure" },
  { id: "female", label: "Coworker", hint: "Green outfit · side character" },
  { id: "narrator", label: "Narrator", hint: "Voiceover / framing lines" },
];

const SKILL_GROUPS: Array<{ key: string; label: string }> = [
  { key: "animation", label: "Animation Engines" },
  { key: "instagram", label: "Instagram Agent" },
  { key: "youtube", label: "YouTube" },
];

interface Props {
  skills: SkillItem[];
  voices: VoiceItem[];
  worker: WorkerStatus;
  latestJob?: StudioJob;
  onLaunched: (job: StudioJob) => void;
  onOpenEditor: (jobId: string) => void;
  notify: (msg: string, kind?: "ok" | "err") => void;
}

export const StudioWorkspace: React.FC<Props> = ({
  skills,
  voices,
  worker,
  latestJob,
  onLaunched,
  onOpenEditor,
  notify,
}) => {
  const [topic, setTopic] = useState("");
  const [lang, setLang] = useState("hinglish");
  const [duration, setDuration] = useState(50);
  const [scenes, setScenes] = useState(9);
  const [renderMode, setRenderMode] = useState<"auto" | "local" | "kaggle" | "colab">("auto");
  const [quality, setQuality] = useState<"draft" | "hd">("draft");
  const [selected, setSelected] = useState<string[]>(["cartoon_3d_short", "ig_reel", "youtube_shorts"]);
  const [speakerMap, setSpeakerMap] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const speakers = useMemo(
    () => Array.from(new Set(voices.map((v) => v.speaker))).sort(),
    [voices],
  );

  const grouped = useMemo(() => {
    const out: Record<string, SkillItem[]> = {};
    for (const sk of skills) {
      const key = sk.category || "animation";
      (out[key] = out[key] || []).push(sk);
    }
    return out;
  }, [skills]);

  const toggle = (id: string) =>
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const launch = async () => {
    if (!topic.trim()) {
      notify("Write an episode topic first.", "err");
      return;
    }
    setBusy(true);
    try {
      const castVoices: Record<string, string> = {};
      for (const [role, speaker] of Object.entries(speakerMap)) {
        if (speaker) castVoices[role] = speaker;
      }
      const { job } = await api.createJob({
        topic,
        lang,
        duration,
        scenes,
        aspect: "9:16",
        skill_ids: selected,
        render_mode: renderMode,
        quality,
        speaker_map: castVoices,
      });
      onLaunched(job);
      notify(`Queued "${job.title}" · ${quality.toUpperCase()} render`, "ok");
      setTopic("");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy(false);
    }
  };

  const job = latestJob;
  const done = job?.status === "done";

  return (
    <div className="grid-2">
      <div>
        <Card
          className="hero"
          title="New 5-Layer Episode"
          sub="Layer 1 writes it, Layer 2 voices it, Layer 3 renders it. Draft renders at half resolution so you can review staging before spending HD time."
        >
          <Field label="Episode topic / story idea">
            <textarea
              rows={3}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Bunty corrects his boss in front of the whole office — Law 1: Never Outshine the Master"
            />
          </Field>

          <div className="grid-3">
            <Field label="Language">
              <select value={lang} onChange={(e) => setLang(e.target.value)}>
                <option value="hinglish">Hinglish</option>
                <option value="en">English</option>
                <option value="hi">Hindi (Devanagari)</option>
              </select>
            </Field>
            <Field label={`Duration · ${duration}s`}>
              <input
                type="range"
                min={15}
                max={90}
                step={5}
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
              />
            </Field>
            <Field label={`Scenes · ${scenes}`}>
              <input
                type="range"
                min={4}
                max={14}
                value={scenes}
                onChange={(e) => setScenes(Number(e.target.value))}
              />
            </Field>
          </div>

          <div className="row" style={{ gap: 18, flexWrap: "wrap", marginBottom: 14 }}>
            <div>
              <label className="field">Render quality</label>
              <div className="toggle">
                <button className={quality === "draft" ? "active" : ""} onClick={() => setQuality("draft")}>
                  Draft · 0.5x
                </button>
                <button className={quality === "hd" ? "active" : ""} onClick={() => setQuality("hd")}>
                  Final HD · 1.0x
                </button>
              </div>
            </div>
            <div style={{ minWidth: 220 }}>
              <label className="field">Worker</label>
              <select value={renderMode} onChange={(e) => setRenderMode(e.target.value as typeof renderMode)}>
                <option value="auto">Auto ({worker.connected ? `GPU ${worker.kind || ""}` : "local GPU-less"})</option>
                <option value="kaggle">Kaggle T4 x2 (requires URL)</option>
                <option value="colab">Google Colab T4 (requires URL)</option>
                <option value="local">This PC (ANGLE, CPU)</option>
              </select>
            </div>
            <div style={{ marginLeft: "auto", alignSelf: "flex-end" }}>
              <span className={`pill ${worker.connected ? "ok" : "warn"}`}>
                <Dot state={worker.connected ? "ok" : "warn"} />
                {worker.connected ? worker.gpu || "GPU ready" : "GPU offline"}
              </span>
            </div>
          </div>

          <div style={{ marginBottom: 16 }}>
            <div className="row-between" style={{ marginBottom: 8 }}>
              <span className="field" style={{ margin: 0 }}>
                Active composable skills · {selected.length}
              </span>
              <span className="tiny">Applies to Story, Director and Publish</span>
            </div>
            {SKILL_GROUPS.map((group) => (
              <div key={group.key} style={{ marginBottom: 10 }}>
                <div className="tiny" style={{ marginBottom: 6, letterSpacing: 0.8 }}>{group.label.toUpperCase()}</div>
                <div className="row" style={{ flexWrap: "wrap", gap: 7 }}>
                  {(grouped[group.key] || []).map((sk) => (
                    <button
                      key={sk.id}
                      className={`chip ${selected.includes(sk.id) ? "selected" : ""}`}
                      onClick={() => toggle(sk.id)}
                      title={sk.desc}
                    >
                      {sk.name}
                    </button>
                  ))}
                  {(grouped[group.key] || []).length === 0 && <span className="tiny">No skills in this group.</span>}
                </div>
              </div>
            ))}
          </div>

          <div style={{ marginBottom: 16 }}>
            <div className="field" style={{ marginBottom: 8 }}>Cast voices (cloned speakers)</div>
            <div className="grid-3">
              {CAST_ROLES.map((role) => (
                <div key={role.id}>
                  <label className="tiny" title={role.hint}>{role.label}</label>
                  <select
                    value={speakerMap[role.id] || ""}
                    onChange={(e) => setSpeakerMap((m) => ({ ...m, [role.id]: e.target.value }))}
                  >
                    <option value="">Default voice</option>
                    {speakers.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
            {speakers.length === 0 && (
              <div className="tiny" style={{ marginTop: 8 }}>
                No cloned voices yet — add 6-10s clips in the Voice Clone tab to clone a character.
              </div>
            )}
          </div>

          <div className="row">
            <Btn variant="primary" onClick={launch} disabled={busy}>
              {busy ? "Queueing…" : `Generate episode · ${quality.toUpperCase()}`}
            </Btn>
            <span className="tiny">
              {quality === "draft"
                ? "Draft ≈ 0.5x pixels: fast staging review, upgrade to HD from the Frame Editor."
                : "HD = 1080×1920 final upload master."}
            </span>
          </div>
        </Card>
      </div>

      <div>
        <Card
          title={job ? job.title : "Live render"}
          sub={job ? job.stage : "Nothing rendering yet — launch an episode to watch the 5 layers."}
          right={
            job && (
              <span className={`pill ${statusClass(job.status)}`}>{job.status.toUpperCase()}</span>
            )
          }
        >
          {job ? (
            <>
              <Bar
                value={job.progress || 0}
                label={`${Math.round((job.progress || 0) * 100)}% · ${job.options?.quality?.toUpperCase() || "HD"} · ${
                  job.options?.render_mode || "auto"
                }`}
              />
              <div style={{ marginTop: 14 }}>
                <LayerRail layers={job.layers || {}} />
              </div>
              {job.error && (
                <pre style={{ marginTop: 12, color: "var(--bad)", fontSize: 11.5, whiteSpace: "pre-wrap" }}>{job.error}</pre>
              )}
            </>
          ) : (
            <Empty>Layer progress will appear here.</Empty>
          )}

          <div className="preview-frame" style={{ marginTop: 16 }}>
            {done && job?.video_url ? (
              <video src={job.video_url} controls playsInline />
            ) : (
              <Empty>
                <div style={{ fontSize: 28, marginBottom: 8 }}>9:16</div>
                {job?.status === "running" ? "Rendering… the preview appears when the MP4 is ready." : "No render yet."}
              </Empty>
            )}
          </div>

          {done && (
            <div className="row" style={{ marginTop: 12 }}>
              <Btn variant="primary" sm onClick={() => onOpenEditor(job.id)}>
                Open in Frame Editor
              </Btn>
              <a className="btn btn-ghost btn-sm" href={job.video_url} download>
                Download MP4
              </a>
              <span className="tiny" style={{ marginLeft: "auto" }}>
                {job.layers?.voice?.duration ? fmtTime(Number(job.layers.voice.duration)) : ""}
              </span>
            </div>
          )}
        </Card>

        {done && job?.seo && (
          <Card title="Publish pack">
            <div className="kv">
              <span>YouTube title</span>
              <span>{job.seo.youtube?.title || "—"}</span>
              <span>IG first line</span>
              <span>{job.seo.instagram?.first_line || "—"}</span>
              <span>Hashtags</span>
              <span>{(job.seo.instagram?.hashtags || []).join(" ") || "—"}</span>
              <span>Pinned comment</span>
              <span>{job.seo.pinned_comment || "—"}</span>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
};
