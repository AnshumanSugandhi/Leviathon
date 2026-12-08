import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type Annotation,
  type CaptionConfig,
  type EpisodeFrames,
  type FxConfig,
  type StudioJob,
} from "../api/client";
import { Bar, Btn, Card, Empty, Field, Spinner, fmtTime } from "./ui";
import { AssetPreviewPicker, type ShotComposition } from "./AssetPreviewPicker";
import { ShotPreviewStage } from "./ShotPreviewStage";
import {
  CAPTION_PRESETS,
  FONT_FAMILIES,
  applyCaptionPreset,
  captionFontStack,
  presetIsActive,
} from "../captionPresets";

const DEFAULT_CAPTION: CaptionConfig = {
  enabled: true,
  position: "bottom",
  bottomPct: 15,
  style: "pill",
  fontSize: 52,
  highlightColor: "#FACC15",
  fontFamily: "Poppins ExtraBold",
  wordsPerLine: 3,
  uppercase: true,
  outlineWidth: 4,
};

const DEFAULT_FX: FxConfig = {
  vignette: false,
  filmGrain: false,
  zoomPunch: false,
  flashOnCuts: false,
  impactShake: true,
};

interface Props {
  jobs: StudioJob[];
  activeJobId: string;
  onSelectJob: (id: string) => void;
  notify: (msg: string, kind?: "ok" | "err" | "info") => void;
}

export const FrameEditor: React.FC<Props> = ({ jobs, activeJobId, onSelectJob, notify }) => {
  const doneJobs = useMemo(() => jobs.filter((j) => j.has_video), [jobs]);
  const job = jobs.find((j) => j.id === activeJobId) || doneJobs[0];

  const [data, setData] = useState<EpisodeFrames | null>(null);
  const [loading, setLoading] = useState(false);
  const [idx, setIdx] = useState(0);
  const [pins, setPins] = useState<Annotation[]>([]);
  const [selectedPin, setSelectedPin] = useState<string>("");
  const [caption, setCaption] = useState<CaptionConfig>(DEFAULT_CAPTION);
  const [fx, setFx] = useState<FxConfig>(DEFAULT_FX);
  const [aiNotes, setAiNotes] = useState("");
  const [working, setWorking] = useState<"" | "restyle" | "ai" | "hd" | "draft">("");
  const [editorMode, setEditorMode] = useState<"inspector" | "stage">("inspector");
  const [stageComp, setStageComp] = useState<ShotComposition>({
    set_id: "office_interior",
    character_id: "bunty",
    action: "talk",
    style: "roundfolk_3d",
    camera_preset: "medium_two_shot",
  });
  const [stageLight, setStageLight] = useState<"day" | "golden">("day");
  const stageRef = useRef<HTMLDivElement | null>(null);

  const load = useCallback(
    async (jobId: string, force = false) => {
      setLoading(true);
      try {
        const frames = await api.frames(jobId, 2, force);
        setData(frames);
        setCaption({ ...DEFAULT_CAPTION, ...(frames.captionConfig || {}) });
        setFx({ ...DEFAULT_FX, ...(frames.fxConfig || {}) });
        setIdx((prev) => Math.min(prev, Math.max(0, frames.count - 1)));
      } catch (e) {
        notify(String(e), "err");
        setData(null);
      } finally {
        setLoading(false);
      }
    },
    [notify],
  );

  useEffect(() => {
    if (job?.id) load(job.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id]);

  const frames = data?.frames || [];
  const current = frames[idx];

  const activeShotIdx = useMemo(() => {
    const shots = job?.blueprint?.shots || data?.shots || [];
    if (!current?.shot_id || !shots.length) return 0;
    const found = shots.findIndex((s) => s.id === current.shot_id);
    return found >= 0 ? found : 0;
  }, [job?.blueprint?.shots, data?.shots, current?.shot_id]);

  useEffect(() => {
    const bpShot = job?.blueprint?.shots?.[activeShotIdx];
    const frameShot = data?.shots?.[activeShotIdx];
    const leadActor = bpShot?.actors?.[0] || frameShot?.actors?.[0];
    setStageComp({
      set_id: bpShot?.set_id || job?.blueprint?.set_id || "office_interior",
      character_id: leadActor?.cast_id || "bunty",
      action: (bpShot?.actors?.[0]?.action as string) || "talk",
      style: job?.blueprint?.style || "roundfolk_3d",
      camera_preset: bpShot?.camera_preset || frameShot?.camera_preset || "medium_two_shot",
    });
    if (bpShot?.light === "golden") setStageLight("golden");
    else setStageLight("day");
  }, [job?.id, job?.blueprint, data?.shots, activeShotIdx]);

  const pinsForFrame = pins.filter((p) => p.frame === current?.frame);

  const addPin = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!current || !stageRef.current) return;
    const rect = stageRef.current.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const pin: Annotation = {
      id: `pin_${Date.now()}_${pins.length + 1}`,
      frame: current.frame,
      time_sec: current.t,
      shot_id: current.shot_id,
      x_pct: Number(x.toFixed(3)),
      y_pct: Number(y.toFixed(3)),
      note: "",
    };
    setPins((prev) => [...prev, pin]);
    setSelectedPin(pin.id);
  };

  const updatePin = (id: string, note: string) =>
    setPins((prev) => prev.map((p) => (p.id === id ? { ...p, note } : p)));

  const removePin = (id: string) => {
    setPins((prev) => prev.filter((p) => p.id !== id));
    if (selectedPin === id) setSelectedPin("");
  };

  const applyRestyle = async () => {
    if (!job) return;
    setWorking("restyle");
    try {
      await api.restyle(job.id, { captionConfig: caption, fxConfig: fx });
      notify("Restyle queued — Layer 3 is re-rendering (script + voice untouched).", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setWorking("");
    }
  };

  const sendAiEdits = async () => {
    if (!job) return;
    const usable = pins.filter((p) => p.note.trim());
    if (!usable.length) {
      notify("Write a note on at least one pin first (e.g. \"switch camera to closeup_eyes\").", "err");
      return;
    }
    setWorking("ai");
    try {
      const res = await api.aiEdits(job.id, usable, aiNotes);
      notify(`AI patched ${res.patched_shots.length} shot(s). Re-rendering Layer 3.`, "ok");
      setPins([]);
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setWorking("");
    }
  };

  const rerender = async (quality: "draft" | "hd") => {
    if (!job) return;
    setWorking(quality);
    try {
      await api.rerender(job.id, quality);
      notify(`${quality.toUpperCase()} re-render queued.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setWorking("");
    }
  };

  if (!job) {
    return (
      <Card title="Frame Editor" sub="Render an episode first — the inspector works on a finished MP4.">
        <Empty>No completed jobs yet. Launch one from the Studio tab.</Empty>
      </Card>
    );
  }

  const busyJob = job.status === "running" || job.status === "queued";

  return (
    <div>
      <Card
        className="hero"
        title="Post-render Frame Inspector"
        sub="Scrub the render, restyle captions and effects, or pin a note on a frame and let the Director LLM patch just those shots."
        right={
          <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
            <div className="toggle">
              <button
                className={editorMode === "inspector" ? "active" : ""}
                onClick={() => setEditorMode("inspector")}
              >
                Frame Inspector
              </button>
              <button
                className={editorMode === "stage" ? "active" : ""}
                onClick={() => setEditorMode("stage")}
              >
                Live Shot Stage
              </button>
            </div>
            <select value={job.id} onChange={(e) => onSelectJob(e.target.value)} style={{ minWidth: 240 }}>
              {doneJobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title}
                </option>
              ))}
            </select>
            <Btn variant="ghost" sm onClick={() => load(job.id, true)} disabled={loading}>
              {loading ? <Spinner /> : "Refresh frames"}
            </Btn>
          </div>
        }
      >
        {busyJob && (
          <div style={{ marginBottom: 14 }}>
            <Bar value={job.progress || 0} label={job.stage} />
          </div>
        )}

        {editorMode === "stage" && (
          <div className="grid-2" style={{ gap: 18, marginBottom: 18 }}>
            <AssetPreviewPicker
              value={stageComp}
              onChange={(patch) => setStageComp((prev) => ({ ...prev, ...patch }))}
            />
            <ShotPreviewStage
              set_id={stageComp.set_id}
              character_id={stageComp.character_id}
              action={stageComp.action}
              camera_preset={stageComp.camera_preset}
              light={stageLight}
              style={stageComp.style}
              dialogue={job.script?.scenes?.[activeShotIdx]?.voiceover || job.title}
              captionFont={caption.fontFamily}
              highlightColor={caption.highlightColor}
              director_score={job.director_score || job.blueprint?.director_score}
              jobId={job.id}
              shotIndex={activeShotIdx}
              onToggleLight={setStageLight}
              notify={notify}
            />
          </div>
        )}

        <div className="editor-grid">
          <div>
            <div className="row-between" style={{ marginBottom: 8 }}>
              <span className="tiny">
                {current
                  ? `frame ${idx + 1}/${frames.length} · t=${current.t.toFixed(2)}s · shot ${current.shot_id || "—"}`
                  : "no frames"}
              </span>
              <span className="tiny">click the frame to drop a numbered pin</span>
            </div>

            <div className="frame-stage" ref={stageRef} onClick={addPin}>
              {current ? (
                <img src={current.full_url} alt={`frame ${idx}`} draggable={false} />
              ) : (
                <div style={{ aspectRatio: "9 / 16", display: "grid", placeItems: "center" }}>
                  {loading ? <Spinner /> : <span className="tiny">No frames extracted yet.</span>}
                </div>
              )}
              {pinsForFrame.map((pin, i) => (
                <span
                  key={pin.id}
                  className={`marker ${selectedPin === pin.id ? "selected" : ""}`}
                  style={{ left: `${pin.x_pct * 100}%`, top: `${pin.y_pct * 100}%` }}
                >
                  {pins.indexOf(pin) + 1}
                  {i < 0 ? "" : ""}
                </span>
              ))}
            </div>

            <div className="filmstrip">
              {frames.map((f) => (
                <img
                  key={f.idx}
                  src={f.thumb_url}
                  alt={`t=${f.t}`}
                  className={f.idx === idx ? "active" : ""}
                  onClick={() => setIdx(f.idx)}
                />
              ))}
            </div>

            <div className="row" style={{ gap: 12 }}>
              <Btn variant="ghost" sm onClick={() => setIdx((i) => Math.max(0, i - 1))} disabled={idx === 0}>
                ◀ prev
              </Btn>
              <input
                type="range"
                min={0}
                max={Math.max(0, frames.length - 1)}
                value={idx}
                onChange={(e) => setIdx(Number(e.target.value))}
                style={{ flex: 1 }}
              />
              <Btn
                variant="ghost"
                sm
                onClick={() => setIdx((i) => Math.min(frames.length - 1, i + 1))}
                disabled={idx >= frames.length - 1}
              >
                next ▶
              </Btn>
              <span className="tiny">{fmtTime(current?.t)}</span>
            </div>

            <div className="row" style={{ marginTop: 14, flexWrap: "wrap" }}>
              <Btn sm onClick={() => rerender("draft")} disabled={!!working || busyJob}>
                {working === "draft" ? <Spinner /> : "Draft preview"}
              </Btn>
              <Btn sm onClick={() => rerender("hd")} disabled={!!working || busyJob}>
                {working === "hd" ? <Spinner /> : "Upgrade to HD"}
              </Btn>
              <span className="pill">{data?.quality?.toUpperCase() || "HD"} current</span>
              <a className="btn btn-ghost btn-sm" href={job.video_url} target="_blank" rel="noreferrer">
                Open MP4
              </a>
            </div>
          </div>

          <div>
            <Card title="Captions" style={{ marginBottom: 14 }}>
              <div className="row" style={{ marginBottom: 10 }}>
                <label className="row" style={{ gap: 7, fontSize: 12.5 }}>
                  <input
                    type="checkbox"
                    checked={caption.enabled}
                    onChange={(e) => setCaption((c) => ({ ...c, enabled: e.target.checked }))}
                    style={{ width: "auto" }}
                  />
                  Burned-in captions
                </label>
              </div>
              <Field label="Style">
                <select
                  value={caption.style}
                  onChange={(e) => setCaption((c) => ({ ...c, style: e.target.value as CaptionConfig["style"] }))}
                >
                  <option value="pill">Pill (dark rounded block)</option>
                  <option value="bold">Bold (thick outline)</option>
                  <option value="karaoke">Karaoke (word chips)</option>
                  <option value="minimal">Minimal (small, no box)</option>
                </select>
              </Field>

              <div className="row" style={{ flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
                {CAPTION_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`chip${presetIsActive(caption, preset) ? " active" : ""}`}
                    onClick={() => setCaption((c) => applyCaptionPreset(c, preset.id))}
                    title={preset.hint}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              <Field label="Font family · PeakCut">
                <select
                  value={caption.fontFamily}
                  onChange={(e) => setCaption((c) => ({ ...c, fontFamily: e.target.value }))}
                  style={{ fontFamily: captionFontStack(caption.fontFamily) }}
                >
                  {FONT_FAMILIES.map((family) => (
                    <option key={family} value={family} style={{ fontFamily: captionFontStack(family) }}>
                      {family}
                    </option>
                  ))}
                </select>
              </Field>
              <div className="grid-2" style={{ gap: 10 }}>
                <Field label="Position">
                  <select
                    value={caption.position}
                    onChange={(e) => setCaption((c) => ({ ...c, position: e.target.value as CaptionConfig["position"] }))}
                  >
                    <option value="bottom">Bottom</option>
                    <option value="middle">Middle</option>
                    <option value="top">Top</option>
                  </select>
                </Field>
                <Field label={`Inset · ${caption.bottomPct}%`}>
                  <input
                    type="range"
                    min={4}
                    max={40}
                    value={caption.bottomPct}
                    onChange={(e) => setCaption((c) => ({ ...c, bottomPct: Number(e.target.value) }))}
                  />
                </Field>
              </div>
              <div className="grid-2" style={{ gap: 10 }}>
                <Field label={`Size · ${caption.fontSize}px`}>
                  <input
                    type="range"
                    min={28}
                    max={92}
                    value={caption.fontSize}
                    onChange={(e) => setCaption((c) => ({ ...c, fontSize: Number(e.target.value) }))}
                  />
                </Field>
                <Field label="Highlight">
                  <input
                    type="color"
                    value={caption.highlightColor}
                    onChange={(e) => setCaption((c) => ({ ...c, highlightColor: e.target.value }))}
                    style={{ height: 36, padding: 4 }}
                  />
                </Field>
              </div>

              <div className="grid-2" style={{ gap: 10 }}>
                <Field label="Words per line">
                  <div className="toggle">
                    {[1, 2, 3, 4].map((n) => (
                      <button
                        key={n}
                        className={caption.wordsPerLine === n ? "active" : ""}
                        onClick={() => setCaption((c) => ({ ...c, wordsPerLine: n }))}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </Field>
                <Field label={`Outline · ${caption.outlineWidth}px`}>
                  <input
                    type="range"
                    min={0}
                    max={10}
                    value={caption.outlineWidth}
                    onChange={(e) => setCaption((c) => ({ ...c, outlineWidth: Number(e.target.value) }))}
                  />
                </Field>
              </div>

              <label className="row" style={{ gap: 7, fontSize: 12.5, marginTop: 6 }}>
                <input
                  type="checkbox"
                  checked={caption.uppercase}
                  onChange={(e) => setCaption((c) => ({ ...c, uppercase: e.target.checked }))}
                  style={{ width: "auto" }}
                />
                UPPERCASE captions
              </label>
            </Card>

            <Card title="Effects" style={{ marginBottom: 14 }}>
              {(
                [
                  ["vignette", "Vignette"],
                  ["filmGrain", "Film grain"],
                  ["zoomPunch", "Zoom punch on cuts"],
                  ["flashOnCuts", "Flash on every cut"],
                  ["impactShake", "Impact shake"],
                ] as Array<[keyof FxConfig, string]>
              ).map(([key, label]) => (
                <label key={key} className="row" style={{ gap: 8, fontSize: 12.5, marginBottom: 8 }}>
                  <input
                    type="checkbox"
                    checked={fx[key]}
                    onChange={(e) => setFx((f) => ({ ...f, [key]: e.target.checked }))}
                    style={{ width: "auto" }}
                  />
                  {label}
                </label>
              ))}
              <Btn variant="primary" sm onClick={applyRestyle} disabled={!!working || busyJob} style={{ marginTop: 6 }}>
                {working === "restyle" ? <Spinner /> : "Apply & re-render Layer 3"}
              </Btn>
            </Card>

            <Card title={`AI edit pins · ${pins.length}`} sub="Pins are sent with the current episode to the Director model.">
              {pins.length === 0 && <Empty>Click the frame above to pin a note.</Empty>}
              {pins.map((pin, i) => (
                <div
                  key={pin.id}
                  className={`note-item ${selectedPin === pin.id ? "selected" : ""}`}
                  onClick={() => {
                    setSelectedPin(pin.id);
                    const target = frames.findIndex((f) => f.frame === pin.frame);
                    if (target >= 0) setIdx(target);
                  }}
                >
                  <span className="note-num">{i + 1}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="tiny" style={{ marginBottom: 4 }}>
                      t={pin.time_sec.toFixed(2)}s · {pin.shot_id || "—"} · x{Math.round(pin.x_pct * 100)} y
                      {Math.round(pin.y_pct * 100)}
                    </div>
                    <input
                      value={pin.note}
                      placeholder='e.g. "move boss left" / "expression -> shocked"'
                      onChange={(e) => updatePin(pin.id, e.target.value)}
                      onClick={(e) => e.stopPropagation()}
                    />
                  </div>
                  <Btn
                    variant="danger"
                    sm
                    onClick={(e) => {
                      e.stopPropagation();
                      removePin(pin.id);
                    }}
                  >
                    ✕
                  </Btn>
                </div>
              ))}

              <Field label="Extra direction (optional)">
                <textarea
                  rows={2}
                  value={aiNotes}
                  onChange={(e) => setAiNotes(e.target.value)}
                  placeholder="Keep the ending loopable; do not change shots 1-2."
                />
              </Field>
              <Btn variant="primary" sm onClick={sendAiEdits} disabled={!!working || busyJob || pins.length === 0}>
                {working === "ai" ? <Spinner /> : "Send pins to AI Director"}
              </Btn>
            </Card>
          </div>
        </div>
      </Card>
    </div>
  );
};
