import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type Annotation,
  type BlueprintShot,
  type CaptionConfig,
  type EpisodeBlueprint,
  type EpisodeFrames,
  type FxConfig,
  type StudioJob,
  type VisualAssetCatalog,
} from "../api/client";
import { Bar, Btn, Card, Empty, Field, Pill, Spinner, fmtTime } from "./ui";
import { AssetPreviewPicker, type ShotComposition } from "./AssetPreviewPicker";
import { PublishModal } from "./PublishModal";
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

const CAPTION_ANIM_MAP: Array<{ id: CaptionConfig["style"]; label: string; tag: string }> = [
  { id: "bold", label: "Pop", tag: "bold" },
  { id: "pill", label: "Box", tag: "pill" },
  { id: "karaoke", label: "Fill", tag: "karaoke" },
  { id: "minimal", label: "None", tag: "minimal" },
];

interface Props {
  jobs: StudioJob[];
  activeJobId: string;
  onSelectJob: (id: string) => void;
  onRefreshJobs?: () => Promise<void> | void;
  notify: (msg: string, kind?: "ok" | "err" | "info") => void;
}

export const FrameEditor: React.FC<Props> = ({
  jobs,
  activeJobId,
  onSelectJob,
  onRefreshJobs,
  notify,
}) => {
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
  const [working, setWorking] = useState<"" | "restyle" | "ai" | "hd" | "draft" | "blueprint">("");
  const [editorMode, setEditorMode] = useState<"inspector" | "stage" | "video">("inspector");
  const [safeZones, setSafeZones] = useState(true);
  const [showPublish, setShowPublish] = useState(false);
  const [editingShotIdx, setEditingShotIdx] = useState<number | null>(null);
  const [blueprintDraft, setBlueprintDraft] = useState<EpisodeBlueprint | null>(null);
  const [blueprintDirty, setBlueprintDirty] = useState(false);
  const [assetCatalog, setAssetCatalog] = useState<VisualAssetCatalog | null>(null);
  const [stageComp, setStageComp] = useState<ShotComposition>({
    set_id: "office_interior",
    character_id: "bunty",
    action: "talk",
    style: "roundfolk_3d",
    camera_preset: "medium_two_shot",
  });
  const [stageLight, setStageLight] = useState<"day" | "golden" | "night">("day");
  const stageRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const shotEditorRef = useRef<HTMLDivElement | null>(null);
  const lastSyncedJobIdRef = useRef<string>("");
  const lastSyncedBpRef = useRef<string>("");
  const lastVideoShotRef = useRef<number>(-1);
  const lastInspectorShotRef = useRef<string | undefined>(undefined);
  const fxBurstRafRef = useRef<number | null>(null);
  const fxRef = useRef<FxConfig>(DEFAULT_FX);
  fxRef.current = fx;

  const [liveFx, setLiveFx] = useState({ scale: 1, flash: 0, shakeX: 0, shakeY: 0, grainTick: 0 });

  const triggerCutBurst = useCallback(() => {
    if (fxBurstRafRef.current !== null) {
      cancelAnimationFrame(fxBurstRafRef.current);
      fxBurstRafRef.current = null;
    }
    const startMs = performance.now();
    const tick = (nowMs: number) => {
      const elapsed = nowMs - startMs;
      const curFx = fxRef.current;
      const scale =
        curFx.zoomPunch && elapsed < 250 ? 1 + 0.07 * Math.sin(Math.PI * (elapsed / 250)) : 1;
      const flash = curFx.flashOnCuts && elapsed < 150 ? 0.55 * (1 - elapsed / 150) : 0;
      const shakeMag = curFx.impactShake && elapsed < 220 ? 5 * (1 - elapsed / 220) : 0;
      const shakeX = shakeMag ? Math.sin(elapsed * 0.22) * shakeMag : 0;
      const shakeY = shakeMag ? Math.cos(elapsed * 0.31) * (shakeMag * 0.72) : 0;
      setLiveFx((prev) => ({ ...prev, scale, flash, shakeX, shakeY }));
      if (elapsed < 260) {
        fxBurstRafRef.current = requestAnimationFrame(tick);
      } else {
        setLiveFx((prev) => ({ ...prev, scale: 1, flash: 0, shakeX: 0, shakeY: 0 }));
        fxBurstRafRef.current = null;
      }
    };
    fxBurstRafRef.current = requestAnimationFrame(tick);
  }, []);

  useEffect(() => {
    return () => {
      if (fxBurstRafRef.current !== null) cancelAnimationFrame(fxBurstRafRef.current);
    };
  }, []);

  useEffect(() => {
    if (!fx.filmGrain) return;
    const t = window.setInterval(() => {
      setLiveFx((prev) => ({ ...prev, grainTick: (prev.grainTick + 1) % 60 }));
    }, 85);
    return () => window.clearInterval(t);
  }, [fx.filmGrain]);

  useEffect(() => {
    api.assetCatalog().then(setAssetCatalog).catch(() => {});
  }, []);

  useEffect(() => {
    const nextJobId = job?.id || "";
    const bpStr = job?.blueprint ? JSON.stringify(job.blueprint) : "";
    const jobChanged = nextJobId !== lastSyncedJobIdRef.current;

    if (jobChanged) {
      lastSyncedJobIdRef.current = nextJobId;
      lastSyncedBpRef.current = bpStr;
      setBlueprintDraft(job?.blueprint ? structuredClone(job.blueprint) : null);
      setBlueprintDirty(false);
      setEditingShotIdx(null);
      return;
    }

    if (!blueprintDirty && bpStr && bpStr !== lastSyncedBpRef.current) {
      lastSyncedBpRef.current = bpStr;
      setBlueprintDraft(structuredClone(job!.blueprint!));
    }
  }, [job?.id, job?.blueprint, blueprintDirty]);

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
    if (job?.id) void load(job.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id]);

  const frames = data?.frames || [];
  const current = frames[idx];
  const fps = Math.max(1, blueprintDraft?.fps || data?.fps || 30);

  useEffect(() => {
    if (editorMode !== "inspector") {
      lastInspectorShotRef.current = undefined;
      return;
    }
    const sid = current?.shot_id;
    if (lastInspectorShotRef.current !== undefined && sid && sid !== lastInspectorShotRef.current) {
      triggerCutBurst();
    }
    lastInspectorShotRef.current = sid;
  }, [editorMode, current?.shot_id, triggerCutBurst]);

  const timelineShots: BlueprintShot[] = useMemo(() => {
    if (blueprintDraft?.shots?.length) return blueprintDraft.shots;
    if (data?.shots?.length) {
      return data.shots.map((s) => ({
        id: s.id,
        a: s.a,
        b: s.b,
        set_id: blueprintDraft?.set_id || "office_interior",
        light: "day",
        camera_preset: s.camera_preset || "medium_two_shot",
        actors: (s.actors || []).map((a) => ({
          cast_id: a.cast_id,
          anchor: a.anchor,
          expression: a.expression,
          action: "talk",
          facing: "camera",
        })),
        beat_note: s.beat_note,
      }));
    }
    return [];
  }, [blueprintDraft, data?.shots]);

  useEffect(() => {
    if (editorMode !== "video") {
      lastVideoShotRef.current = -1;
      return;
    }
    let raf = 0;
    const pollVideo = () => {
      const vid = videoRef.current;
      if (vid && timelineShots.length > 0 && !vid.paused) {
        const curSec = vid.currentTime;
        const hitIdx = timelineShots.findIndex((s) => curSec >= s.a / fps && curSec < s.b / fps);
        if (hitIdx >= 0 && lastVideoShotRef.current >= 0 && hitIdx !== lastVideoShotRef.current) {
          triggerCutBurst();
        }
        if (hitIdx >= 0) lastVideoShotRef.current = hitIdx;
      }
      raf = requestAnimationFrame(pollVideo);
    };
    raf = requestAnimationFrame(pollVideo);
    return () => cancelAnimationFrame(raf);
  }, [editorMode, timelineShots, fps, triggerCutBurst]);

  const activeShotIdx = useMemo(() => {
    if (editingShotIdx !== null && timelineShots[editingShotIdx]) return editingShotIdx;
    if (!current?.shot_id || !timelineShots.length) return 0;
    const found = timelineShots.findIndex((s) => s.id === current.shot_id);
    return found >= 0 ? found : 0;
  }, [editingShotIdx, timelineShots, current?.shot_id]);

  const overlimitCount = useMemo(
    () => timelineShots.filter((s) => (s.b - s.a) / fps > 7.05).length,
    [timelineShots, fps],
  );

  useEffect(() => {
    const bpShot = timelineShots[activeShotIdx];
    const leadActor = bpShot?.actors?.[0];
    setStageComp({
      set_id: bpShot?.set_id || blueprintDraft?.set_id || "office_interior",
      character_id: leadActor?.cast_id || "bunty",
      action: leadActor?.action || "talk",
      style: blueprintDraft?.style || "roundfolk_3d",
      camera_preset: bpShot?.camera_preset || "medium_two_shot",
      props: bpShot?.props || [],
    });
    if (bpShot?.light === "night") setStageLight("night");
    else if (bpShot?.light === "golden") setStageLight("golden");
    else setStageLight("day");
  }, [job?.id, blueprintDraft?.set_id, blueprintDraft?.style, timelineShots, activeShotIdx]);

  const jumpToShot = (sIdx: number) => {
    setEditingShotIdx(sIdx);
    window.setTimeout(() => {
      shotEditorRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 30);
    const sh = timelineShots[sIdx];
    if (!sh || !frames.length) return;
    const midFrame = Math.round((sh.a + sh.b) / 2);
    const byId = frames.findIndex((f) => f.shot_id === sh.id);
    if (byId >= 0) {
      setIdx(byId);
      return;
    }
    let best = 0;
    let bestDist = Infinity;
    frames.forEach((f, fi) => {
      const d = Math.abs(f.frame - midFrame);
      if (d < bestDist) {
        bestDist = d;
        best = fi;
      }
    });
    setIdx(best);
  };

  const patchShot = (sIdx: number, updater: (shot: BlueprintShot) => BlueprintShot) => {
    setBlueprintDraft((prev) => {
      if (!prev) return prev;
      const nextShots = prev.shots.map((sh, i) => (i === sIdx ? updater(sh) : sh));
      return { ...prev, shots: nextShots };
    });
    setBlueprintDirty(true);
  };

  const splitLongShot = async (sIdx: number) => {
    if (!job || !blueprintDraft) return;
    const target = blueprintDraft.shots[sIdx];
    if (!target) return;
    const span = target.b - target.a;
    const maxFrames = Math.floor(fps * 6.5);
    if (span <= fps * 7.0) {
      notify(`${target.id} is already <= 7.0s.`, "info");
      return;
    }
    const parts = Math.max(2, Math.ceil(span / maxFrames));
    const step = Math.floor(span / parts);
    const newSlices: BlueprintShot[] = [];
    for (let k = 0; k < parts; k++) {
      const sa = target.a + k * step;
      const sb = k === parts - 1 ? target.b : target.a + (k + 1) * step;
      newSlices.push({
        ...structuredClone(target),
        id: `${target.id}_p${k + 1}`,
        a: sa,
        b: sb,
        camera_preset: k % 2 === 1 && target.camera_preset === "wide_establishing"
          ? "medium_two_shot"
          : target.camera_preset,
      });
    }
    const nextShots: BlueprintShot[] = [];
    blueprintDraft.shots.forEach((sh, i) => {
      if (i === sIdx) nextShots.push(...newSlices);
      else nextShots.push(sh);
    });
    nextShots.forEach((sh, i) => {
      sh.id = `shot_${String(i + 1).padStart(2, "0")}`;
    });
    const nextBp: EpisodeBlueprint = { ...blueprintDraft, shots: nextShots };
    setBlueprintDraft(nextBp);
    setBlueprintDirty(false);
    setWorking("blueprint");
    try {
      await api.saveBlueprint(job.id, nextBp);
      await onRefreshJobs?.();
      notify(`Split ${target.id} into ${parts} shots (each <=7s). Re-render Layer 3 when ready.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setWorking("");
    }
  };

  const saveBlueprintChanges = async (andRerender: boolean) => {
    if (!job || !blueprintDraft) return;
    setWorking("blueprint");
    try {
      await api.saveBlueprint(job.id, blueprintDraft);
      setBlueprintDirty(false);
      if (andRerender) {
        await api.layer3Render(job.id, {
          episode: blueprintDraft,
          quality: (data?.quality as "draft" | "hd") || "hd",
          caption_config: caption,
        });
        notify("Shot changes saved and Layer 3 re-render queued.", "ok");
      } else {
        await onRefreshJobs?.();
        notify("Shot blueprint changes saved.", "ok");
      }
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setWorking("");
    }
  };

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
      notify('Write a note on at least one pin first (e.g. "switch camera to closeup_eyes").', "err");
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
      <Card title="Frame Editor v2" sub="Render an episode first — the NLE inspector works on a finished MP4.">
        <Empty>No completed jobs yet. Launch one from the Studio tab.</Empty>
      </Card>
    );
  }

  const busyJob = job.status === "running" || job.status === "queued";
  const selectedShot = editingShotIdx !== null ? timelineShots[editingShotIdx] : null;
  const directorScore = job.director_score || blueprintDraft?.director_score;

  const renderLiveFxOverlays = () => (
    <>
      {fx.filmGrain && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 2,
            opacity: 0.085,
            mixBlendMode: "overlay",
            backgroundImage:
              "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/></filter><rect width='220' height='220' filter='url(%23n)' opacity='0.65'/></svg>\")",
            backgroundPosition: `${(liveFx.grainTick * 37) % 220}px ${(liveFx.grainTick * 53) % 220}px`,
          }}
        />
      )}
      {fx.vignette && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 3,
            background:
              "radial-gradient(ellipse at center, rgba(0,0,0,0) 40%, rgba(0,0,0,0.28) 72%, rgba(0,0,0,0.62) 100%)",
          }}
        />
      )}
      {liveFx.flash > 0 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 5,
            backgroundColor: "#ffffff",
            opacity: liveFx.flash,
          }}
        />
      )}
    </>
  );

  const renderSafeZones = () =>
    safeZones ? (
      <div className="safe-zone-overlay" aria-hidden="true">
        <div className="safe-zone-top">TOP SAFE · REELS/SHORTS HUD</div>
        <div className="safe-zone-right">ACTIONS</div>
        <div className="safe-zone-bottom">BOTTOM SAFE · CAPTION & TITLE</div>
      </div>
    ) : null;

  return (
    <div className="nle-shell">
      {/* Compact Full-Viewport NLE Header */}
      <div className="nle-topbar">
        <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
          <select value={job.id} onChange={(e) => onSelectJob(e.target.value)} style={{ minWidth: 220, maxWidth: 320 }}>
            {doneJobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title}
              </option>
            ))}
          </select>
          <div className="toggle" role="tablist" aria-label="NLE Stage Mode">
            <button
              type="button"
              className={editorMode === "inspector" ? "active" : ""}
              onClick={() => setEditorMode("inspector")}
            >
              Frame Pins
            </button>
            <button
              type="button"
              className={editorMode === "stage" ? "active" : ""}
              onClick={() => setEditorMode("stage")}
            >
              Live 3D Stage
            </button>
            <button
              type="button"
              className={editorMode === "video" ? "active" : ""}
              onClick={() => setEditorMode("video")}
            >
              MP4 Player
            </button>
          </div>
          <Btn
            variant={safeZones ? "primary" : "ghost"}
            sm
            onClick={() => setSafeZones((s) => !s)}
          >
            Safe Zones {safeZones ? "ON" : "OFF"}
          </Btn>
          <Btn
            variant="ghost"
            sm
            onClick={() => {
              const order = ["day", "golden", "night"] as const;
              const next = order[(order.indexOf(stageLight) + 1) % order.length];
              setStageLight(next);
              if (blueprintDraft && timelineShots[activeShotIdx]) {
                patchShot(activeShotIdx, (sh) => ({ ...sh, light: next }));
              }
            }}
          >
            Light: {stageLight === "day" ? "Day" : stageLight === "golden" ? "Golden" : "Night"}
          </Btn>
          {job.qa && (
            <Pill tone={job.qa.ok ? "ok" : "warn"}>
              {job.qa.ok
                ? "QA Pass"
                : `QA ${job.qa.warnings.length + job.qa.shot_warnings.length} warn`}
            </Pill>
          )}
          {overlimitCount > 0 && (
            <Pill tone="warn">{overlimitCount} shot(s) &gt; 7s</Pill>
          )}
        </div>

        <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
          <Btn variant="ghost" sm onClick={() => load(job.id, true)} disabled={loading}>
            {loading ? <Spinner /> : "Refresh"}
          </Btn>
          <Btn variant="ghost" sm onClick={() => rerender("draft")} disabled={!!working || busyJob}>
            {working === "draft" ? <Spinner /> : "Draft 0.5x"}
          </Btn>
          <Btn variant="ghost" sm onClick={() => rerender("hd")} disabled={!!working || busyJob}>
            {working === "hd" ? <Spinner /> : "Upgrade HD"}
          </Btn>
          <Btn variant="primary" sm onClick={() => setShowPublish(true)}>
            Publish
          </Btn>
        </div>
      </div>

      {busyJob && <Bar value={job.progress || 0} label={job.stage} />}

      {/* Center 9:16 Stage + Right NLE Inspector */}
      <div className="nle-workspace">
        <div className="nle-stage-panel">
          {editorMode === "stage" ? (
            <div className="grid-2" style={{ gap: 14, alignItems: "start" }}>
              <AssetPreviewPicker
                value={stageComp}
                castNames={Object.fromEntries(
                  (blueprintDraft?.cast || [])
                    .filter((c) => c.id && c.name)
                    .map((c) => [c.id, c.name!]),
                )}
                onRenameCast={(cid, newName) => {
                  if (!blueprintDraft) return;
                  const targets = cid === "viraj" ? ["viraj", "narrator"] : [cid];
                  setBlueprintDraft((prev) => {
                    if (!prev) return prev;
                    const nextCast = [...(prev.cast || [])];
                    targets.forEach((tid) => {
                      const idx = nextCast.findIndex((c) => c.id === tid);
                      if (idx >= 0) {
                        nextCast[idx] = { ...nextCast[idx], name: newName };
                      } else if (tid !== "narrator" || cid === "narrator") {
                        nextCast.push({
                          id: tid,
                          name: newName,
                          role: tid,
                          outfit_color: tid === "boss" ? "#2B4C7E" : tid === "coworker" ? "#2E8B57" : tid === "bunty" ? "#E05A36" : "#D97706",
                          hat: tid === "bunty" ? "curly" : "short",
                          scale: 1.0,
                        });
                      }
                    });
                    return { ...prev, cast: nextCast };
                  });
                  setBlueprintDirty(true);
                }}
                onChange={(patch) => {
                  setStageComp((prev) => ({ ...prev, ...patch }));
                  if (blueprintDraft && timelineShots[activeShotIdx]) {
                    patchShot(activeShotIdx, (sh) => ({
                      ...sh,
                      set_id: patch.set_id ?? sh.set_id,
                      camera_preset: patch.camera_preset ?? sh.camera_preset,
                      props: patch.props ?? sh.props,
                      actors: sh.actors?.length
                        ? sh.actors.map((a, idx2) =>
                            idx2 === 0
                              ? {
                                  ...a,
                                  cast_id: patch.character_id ?? a.cast_id,
                                  action: patch.action ?? a.action,
                                }
                              : a,
                          )
                        : sh.actors,
                    }));
                  }
                }}
              />
              <ShotPreviewStage
                set_id={stageComp.set_id}
                character_id={stageComp.character_id}
                characterLabel={
                  blueprintDraft?.cast?.find(
                    (c) =>
                      c.id === stageComp.character_id ||
                      (stageComp.character_id === "viraj" && c.id === "narrator"),
                  )?.name
                }
                action={stageComp.action}
                camera_preset={stageComp.camera_preset}
                light={stageLight}
                style={stageComp.style}
                props={stageComp.props}
                dialogue={job.script?.scenes?.[activeShotIdx]?.voiceover || job.title}
                captionFont={caption.fontFamily}
                highlightColor={caption.highlightColor}
                director_score={directorScore}
                jobId={job.id}
                shotIndex={activeShotIdx}
                onToggleLight={setStageLight}
                notify={notify}
              />
            </div>
          ) : editorMode === "video" ? (
            <div>
              <div className="row-between" style={{ marginBottom: 8 }}>
                <span className="tiny">
                  Final Render ({data?.quality?.toUpperCase() || "HD"}) · Safe Zones {safeZones ? "Visible" : "Hidden"}
                </span>
                <div className="row" style={{ gap: 8 }}>
                  <a className="btn ghost sm" href={job.video_url} target="_blank" rel="noreferrer">
                    Open MP4
                  </a>
                  <a className="btn ghost sm" href={`${job.video_url}?download=1`} download>
                    Download MP4
                  </a>
                </div>
              </div>
              <div className="nle-video-wrap" style={{ overflow: "hidden" }}>
                <video
                  ref={videoRef}
                  src={job.video_url}
                  controls
                  playsInline
                  onSeeked={() => {
                    const vid = videoRef.current;
                    if (!vid || !timelineShots.length) return;
                    const curSec = vid.currentTime;
                    lastVideoShotRef.current = timelineShots.findIndex(
                      (s) => curSec >= s.a / fps && curSec < s.b / fps,
                    );
                  }}
                  style={{
                    transform: `translate(${liveFx.shakeX.toFixed(1)}px, ${liveFx.shakeY.toFixed(1)}px) scale(${liveFx.scale.toFixed(4)})`,
                    transformOrigin: "center center",
                  }}
                />
                {renderLiveFxOverlays()}
                {renderSafeZones()}
              </div>
            </div>
          ) : (
            <div>
              <div className="row-between" style={{ marginBottom: 8 }}>
                <span className="tiny">
                  {current
                    ? `frame ${idx + 1}/${frames.length} · t=${current.t.toFixed(2)}s · shot ${current.shot_id || "—"}`
                    : "no frames"}
                </span>
                <span className="tiny">Click frame to pin AI edit markers · Drag scrubber below</span>
              </div>

              <div className="frame-stage" ref={stageRef} onClick={addPin}>
                {current ? (
                  <img
                    src={current.full_url}
                    alt={`frame ${idx}`}
                    draggable={false}
                    style={{
                      transform: `translate(${liveFx.shakeX.toFixed(1)}px, ${liveFx.shakeY.toFixed(1)}px) scale(${liveFx.scale.toFixed(4)})`,
                      transformOrigin: "center center",
                    }}
                  />
                ) : (
                  <div style={{ aspectRatio: "9 / 16", minHeight: 340, display: "grid", placeItems: "center" }}>
                    {loading ? <Spinner /> : <span className="tiny">No frames extracted yet.</span>}
                  </div>
                )}
                {renderLiveFxOverlays()}
                {renderSafeZones()}
                {pinsForFrame.map((pin) => (
                  <span
                    key={pin.id}
                    className={`marker ${selectedPin === pin.id ? "selected" : ""}`}
                    style={{ left: `${pin.x_pct * 100}%`, top: `${pin.y_pct * 100}%` }}
                  >
                    {pins.indexOf(pin) + 1}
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

              <div className="row" style={{ gap: 10 }}>
                <Btn variant="ghost" sm onClick={() => setIdx((i) => Math.max(0, i - 1))} disabled={idx === 0}>
                  ◀ Prev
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
                  Next ▶
                </Btn>
                <span className="tiny">{fmtTime(current?.t)}</span>
              </div>
            </div>
          )}
        </div>

        {/* Right NLE Inspector */}
        <div className="nle-inspector">
          <Card title="PeakCut Captions" sub="Live typography, animation preset & safe placement">
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <label className="row" style={{ gap: 7, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={caption.enabled}
                  onChange={(e) => setCaption((c) => ({ ...c, enabled: e.target.checked }))}
                  style={{ width: "auto" }}
                />
                Burned-in captions
              </label>
              <label className="row" style={{ gap: 6, fontSize: 12 }}>
                <input
                  type="checkbox"
                  checked={caption.uppercase}
                  onChange={(e) => setCaption((c) => ({ ...c, uppercase: e.target.checked }))}
                  style={{ width: "auto" }}
                />
                UPPERCASE
              </label>
            </div>

            <Field label="Animation Style (pop / box / fill / none)">
              <div className="toggle" style={{ width: "100%" }}>
                {CAPTION_ANIM_MAP.map((anim) => (
                  <button
                    key={anim.id}
                    type="button"
                    className={caption.style === anim.id ? "active" : ""}
                    onClick={() => setCaption((c) => ({ ...c, style: anim.id }))}
                  >
                    {anim.label}
                  </button>
                ))}
              </div>
            </Field>

            <div className="row" style={{ flexWrap: "wrap", gap: 6, margin: "8px 0 10px" }}>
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

            <Field label="PeakCut Font Family (11 Built-in)">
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

            <div className="grid-2" style={{ gap: 8 }}>
              <Field label="Words / Line">
                <div className="toggle">
                  {[1, 2, 3, 4].map((n) => (
                    <button
                      key={n}
                      type="button"
                      className={caption.wordsPerLine === n ? "active" : ""}
                      onClick={() => setCaption((c) => ({ ...c, wordsPerLine: n }))}
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </Field>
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
            </div>

            <div className="grid-2" style={{ gap: 8 }}>
              <Field label={`Size · ${caption.fontSize}px`}>
                <input
                  type="range"
                  min={28}
                  max={92}
                  value={caption.fontSize}
                  onChange={(e) => setCaption((c) => ({ ...c, fontSize: Number(e.target.value) }))}
                />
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

            <div className="grid-2" style={{ gap: 8 }}>
              <Field label={`Outline · ${caption.outlineWidth}px`}>
                <input
                  type="range"
                  min={0}
                  max={10}
                  value={caption.outlineWidth}
                  onChange={(e) => setCaption((c) => ({ ...c, outlineWidth: Number(e.target.value) }))}
                />
              </Field>
              <Field label="Highlight Color">
                <input
                  type="color"
                  value={caption.highlightColor}
                  onChange={(e) => setCaption((c) => ({ ...c, highlightColor: e.target.value }))}
                  style={{ height: 34, padding: 3 }}
                />
              </Field>
            </div>
          </Card>

          <Card title="Visual FX & Grade">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginBottom: 8 }}>
              {(
                [
                  ["vignette", "Vignette"],
                  ["filmGrain", "Film grain"],
                  ["zoomPunch", "Zoom punch"],
                  ["flashOnCuts", "Flash on cuts"],
                  ["impactShake", "Impact shake"],
                ] as Array<[keyof FxConfig, string]>
              ).map(([key, label]) => (
                <label key={key} className="row" style={{ gap: 6, fontSize: 12 }}>
                  <input
                    type="checkbox"
                    checked={fx[key]}
                    onChange={(e) => setFx((f) => ({ ...f, [key]: e.target.checked }))}
                    style={{ width: "auto" }}
                  />
                  {label}
                </label>
              ))}
            </div>
            {directorScore && (
              <div className="tiny" style={{ marginBottom: 8, lineHeight: 1.4 }}>
                <strong>6-Cue Score:</strong> {directorScore.light} · {directorScore.motion}
              </div>
            )}
            <Btn variant="primary" sm onClick={applyRestyle} disabled={!!working || busyJob} style={{ width: "100%" }}>
              {working === "restyle" ? <Spinner /> : "Apply Style & Re-render Layer 3"}
            </Btn>
          </Card>

          <Card title={`Pinned AI Edit Queue · ${pins.length}`} sub="Click any frame in the stage to pin notes">
            {pins.length === 0 && <Empty>No pins dropped yet.</Empty>}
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
                  <div className="tiny" style={{ marginBottom: 3 }}>
                    t={pin.time_sec.toFixed(2)}s · {pin.shot_id || "—"}
                  </div>
                  <input
                    value={pin.note}
                    placeholder='e.g. "closeup_eyes" / "expression -> shocked"'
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

            <Field label="Extra AI Direction">
              <textarea
                rows={2}
                value={aiNotes}
                onChange={(e) => setAiNotes(e.target.value)}
                placeholder="Keep ending loopable; zoom closer on punchline."
              />
            </Field>
            <Btn
              variant="primary"
              sm
              onClick={sendAiEdits}
              disabled={!!working || busyJob || pins.length === 0}
              style={{ width: "100%" }}
            >
              {working === "ai" ? <Spinner /> : "Run Pinned AI Edit Queue"}
            </Btn>
          </Card>
        </div>
      </div>

      {/* Bottom Scrubbable Shot Timeline Strip (>7.0s Split/Trim Guard & Shot Controls) */}
      <div className="nle-timeline-panel">
        <div className="row-between" style={{ flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
          <div className="row" style={{ gap: 8 }}>
            <strong style={{ fontSize: 13 }}>Shot Timeline ({timelineShots.length} shots)</strong>
            <span className="tiny">Click any shot to scrub & edit Set / Cast / Action / Camera / Light</span>
          </div>
          <div className="row" style={{ gap: 8 }}>
            {blueprintDirty && blueprintDraft && (
              <>
                <Btn variant="ghost" sm onClick={() => saveBlueprintChanges(false)} disabled={!!working || busyJob}>
                  {working === "blueprint" ? <Spinner /> : "Save Blueprint"}
                </Btn>
                <Btn variant="primary" sm onClick={() => saveBlueprintChanges(true)} disabled={!!working || busyJob}>
                  {working === "blueprint" ? <Spinner /> : "Save & Re-render Layer 3"}
                </Btn>
              </>
            )}
          </div>
        </div>

        <div className="nle-timeline-strip">
          {timelineShots.length === 0 && <span className="tiny">No directed shots available for this job.</span>}
          {timelineShots.map((sh, sIdx) => {
            const durSec = Math.max(0.1, (sh.b - sh.a) / fps);
            const isOver = durSec > 7.05;
            const isActive = sIdx === editingShotIdx || (editingShotIdx === null && sIdx === activeShotIdx);
            const lead = sh.actors?.[0];
            return (
              <div
                key={`${sh.id}_${sIdx}`}
                className={`nle-shot-card ${isActive ? "active" : ""} ${isOver ? "overlimit" : ""}`}
                onClick={() => jumpToShot(sIdx)}
                role="button"
                tabIndex={0}
              >
                <div className="row-between" style={{ gap: 6 }}>
                  <strong style={{ fontSize: 12 }}>{sh.id}</strong>
                  <Pill tone={isOver ? "warn" : "ok"}>{durSec.toFixed(1)}s</Pill>
                </div>
                <div className="tiny" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {sh.set_id || "set"} · {sh.light || "day"}
                </div>
                <div className="tiny" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {lead?.cast_id || "cast"} ({lead?.action || "talk"}) · {sh.camera_preset}
                </div>
                {isOver && (
                  <Btn
                    variant="primary"
                    sm
                    onClick={(e) => {
                      e.stopPropagation();
                      void splitLongShot(sIdx);
                    }}
                    disabled={!!working || busyJob}
                  >
                    Split / Trim ≤7s
                  </Btn>
                )}
              </div>
            );
          })}
        </div>

        {selectedShot && editingShotIdx !== null && blueprintDraft && (
          <div className="nle-shot-editor" ref={shotEditorRef}>
            <div className="row-between" style={{ marginBottom: 8 }}>
              <strong style={{ fontSize: 12.5 }}>Editing {selectedShot.id}</strong>
              <Btn variant="ghost" sm onClick={() => setEditingShotIdx(null)}>
                Close Shot Inspector
              </Btn>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
              <Field label="Set">
                <select
                  value={selectedShot.set_id || "office_interior"}
                  onChange={(e) => patchShot(editingShotIdx, (sh) => ({ ...sh, set_id: e.target.value }))}
                >
                  {(assetCatalog?.sets?.map((s) => s.id) || ["office_interior", "indian_street_view", "lab_interior", "city_street", "town_river", "stage_plaza"]).map((sid) => (
                    <option key={sid} value={sid}>{sid}</option>
                  ))}
                </select>
              </Field>
              <Field label="Lead Cast">
                <select
                  value={selectedShot.actors?.[0]?.cast_id || "bunty"}
                  onChange={(e) =>
                    patchShot(editingShotIdx, (sh) => ({
                      ...sh,
                      actors: sh.actors?.length
                        ? sh.actors.map((a, i) => (i === 0 ? { ...a, cast_id: e.target.value } : a))
                        : [{ cast_id: e.target.value, anchor: "center", expression: "neutral", action: "talk", facing: "camera" }],
                    }))
                  }
                >
                  {(assetCatalog?.characters?.map((c) => c.id) || ["bunty", "viraj", "boss", "coworker"]).map((cid) => (
                    <option key={cid} value={cid}>{cid}</option>
                  ))}
                </select>
              </Field>
              <Field label="Action">
                <select
                  value={selectedShot.actors?.[0]?.action || "talk"}
                  onChange={(e) =>
                    patchShot(editingShotIdx, (sh) => ({
                      ...sh,
                      actors: sh.actors?.length
                        ? sh.actors.map((a, i) => (i === 0 ? { ...a, action: e.target.value } : a))
                        : [{ cast_id: "bunty", anchor: "center", expression: "neutral", action: e.target.value, facing: "camera" }],
                    }))
                  }
                >
                  {["talk", "walk", "sit", "point", "shock", "jump", "idle"].map((act) => (
                    <option key={act} value={act}>{act}</option>
                  ))}
                </select>
              </Field>
              <Field label="Camera">
                <select
                  value={selectedShot.camera_preset || "medium_two_shot"}
                  onChange={(e) => patchShot(editingShotIdx, (sh) => ({ ...sh, camera_preset: e.target.value }))}
                >
                  {(assetCatalog?.cameras?.map((c) => c.id) || [
                    "wide_establishing",
                    "medium_two_shot",
                    "closeup_eyes",
                    "low_angle_power",
                    "over_shoulder",
                    "tracking_side",
                  ]).map((cam) => (
                    <option key={cam} value={cam}>{cam}</option>
                  ))}
                </select>
              </Field>
              <Field label="Lighting">
                <select
                  value={selectedShot.light || "day"}
                  onChange={(e) =>
                    patchShot(editingShotIdx, (sh) => ({ ...sh, light: e.target.value as "day" | "golden" }))
                  }
                >
                  <option value="day">day</option>
                  <option value="golden">golden</option>
                </select>
              </Field>
            </div>
          </div>
        )}
      </div>

      {showPublish && (
        <PublishModal
          job={job}
          onClose={() => setShowPublish(false)}
          onPublished={() => onRefreshJobs?.()}
          notify={notify}
        />
      )}
    </div>
  );
};
