import React, { useEffect, useRef, useState } from "react";
import { api, type PresetItem, type WatermarkUpload } from "../api/client";
import { Btn, Card, Empty, Field, Spinner } from "./ui";

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

interface Props {
  notify: (msg: string, kind?: "ok" | "err") => void;
}

export const WatermarkRemover: React.FC<Props> = ({ notify }) => {
  const [upload, setUpload] = useState<WatermarkUpload | null>(null);
  const [presets, setPresets] = useState<PresetItem[]>([]);
  const [methods, setMethods] = useState<Array<{ id: string; label: string; note: string }>>([]);
  const [method, setMethod] = useState("delogo");
  const [box, setBox] = useState<Box | null>(null);
  const [busy, setBusy] = useState<"" | "upload" | "run">("");
  const [result, setResult] = useState<{ url: string; kind: string; elapsed: number } | null>(null);
  const [dragging, setDragging] = useState<{ sx: number; sy: number } | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    api
      .watermarkPresets()
      .then((res) => {
        setPresets(res.presets);
        setMethods(res.methods);
      })
      .catch(() => undefined);
  }, []);

  const toSourcePx = (clientX: number, clientY: number): { x: number; y: number } => {
    const el = stageRef.current;
    if (!el || !upload) return { x: 0, y: 0 };
    const rect = el.getBoundingClientRect();
    const fx = upload.width / rect.width;
    const fy = upload.height / rect.height;
    return {
      x: Math.max(0, Math.min(upload.width, (clientX - rect.left) * fx)),
      y: Math.max(0, Math.min(upload.height, (clientY - rect.top) * fy)),
    };
  };

  const onUpload = async (file: File) => {
    setBusy("upload");
    setResult(null);
    setBox(null);
    try {
      const res = await api.watermarkUpload(file);
      setUpload(res);
      notify(`Loaded ${res.kind} · ${res.width}×${res.height}`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const applyPreset = (preset: PresetItem) => {
    if (!upload) return;
    setBox({
      x: Math.round(preset.x * upload.width),
      y: Math.round(preset.y * upload.height),
      w: Math.round(preset.w * upload.width),
      h: Math.round(preset.h * upload.height),
    });
  };

  const startDrag = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!upload) return;
    const p = toSourcePx(e.clientX, e.clientY);
    setDragging({ sx: p.x, sy: p.y });
    setBox({ x: Math.round(p.x), y: Math.round(p.y), w: 2, h: 2 });
  };

  const moveDrag = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const p = toSourcePx(e.clientX, e.clientY);
    setBox({
      x: Math.round(Math.min(dragging.sx, p.x)),
      y: Math.round(Math.min(dragging.sy, p.y)),
      w: Math.round(Math.abs(p.x - dragging.sx)),
      h: Math.round(Math.abs(p.y - dragging.sy)),
    });
  };

  const endDrag = () => setDragging(null);

  const run = async () => {
    if (!upload) return;
    if (!box || box.w < 6 || box.h < 6) {
      notify("Draw a box over the watermark first (or pick a preset).", "err");
      return;
    }
    setBusy("run");
    try {
      const res = await api.watermarkRemove({
        file_id: upload.file_id,
        method,
        x: box.x,
        y: box.y,
        w: box.w,
        h: box.h,
      });
      setResult({ url: `${res.result_url}?t=${Date.now()}`, kind: res.kind, elapsed: res.elapsed_s });
      notify(`Cleaned with ${res.method} in ${res.elapsed_s}s`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusy("");
    }
  };

  const overlayPct = upload && box
    ? {
        left: `${(box.x / upload.width) * 100}%`,
        top: `${(box.y / upload.height) * 100}%`,
        width: `${(box.w / upload.width) * 100}%`,
        height: `${(box.h / upload.height) * 100}%`,
      }
    : undefined;

  return (
    <div>
      <Card
        title="Watermark Remover"
        sub="Standalone FFmpeg pipeline: delogo inpainting, a blurred patch, or cropping the band the badge sits on. Upload, draw the box, run."
        right={
          <label className="btn btn-primary btn-sm" style={{ cursor: "pointer" }}>
            {busy === "upload" ? "Uploading…" : "Upload MP4 / PNG"}
            <input
              type="file"
              accept=".mp4,.mov,.mkv,.webm,.png,.jpg,.jpeg,.webp"
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onUpload(file);
                e.currentTarget.value = "";
              }}
            />
          </label>
        }
      >
        {!upload && (
          <div
            className="dropzone"
            onClick={() => undefined}
            style={{ cursor: "default" }}
          >
            Upload a clip or still with a burned-in badge (Veo, Sora, CapCut, a channel logo).
          </div>
        )}

        {upload && (
          <>
            <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
              {presets.map((p) => (
                <button key={p.id} className="chip" onClick={() => applyPreset(p)} title={`${Math.round(p.w * 100)}% × ${Math.round(p.h * 100)}%`}>
                  {p.label}
                </button>
              ))}
              <span className="spacer" />
              {box && (
                <span className="pill">
                  box {box.x},{box.y} · {box.w}×{box.h}
                </span>
              )}
            </div>

            <div className="grid-2">
              <div>
                <div className="field">Source — drag a rectangle over the watermark</div>
                <div
                  className="frame-stage"
                  ref={stageRef}
                  onMouseDown={startDrag}
                  onMouseMove={moveDrag}
                  onMouseUp={endDrag}
                  onMouseLeave={endDrag}
                  style={{ cursor: "crosshair", aspectRatio: `${upload.width} / ${upload.height}` }}
                >
                  <img src={upload.preview_url} alt="source preview" draggable={false} />
                  {box && (
                    <div
                      style={{
                        position: "absolute",
                        border: "2px solid var(--brand)",
                        background: "rgba(255,139,51,0.16)",
                        boxShadow: "0 0 0 9999px rgba(20,12,6,0.35)",
                        ...overlayPct,
                      }}
                    />
                  )}
                </div>
              </div>

              <div>
                <Field label="Method">
                  <select value={method} onChange={(e) => setMethod(e.target.value)}>
                    {methods.map((m) => (
                      <option key={m.id} value={m.id}>{m.label}</option>
                    ))}
                  </select>
                </Field>
                <div className="tiny" style={{ marginBottom: 12 }}>
                  {methods.find((m) => m.id === method)?.note}
                </div>

                <div className="grid-2" style={{ gap: 10 }}>
                  {(["x", "y", "w", "h"] as const).map((k) => (
                    <Field key={k} label={k.toUpperCase()}>
                      <input
                        type="number"
                        value={box ? box[k] : 0}
                        onChange={(e) =>
                          setBox((prev) => {
                            const base = prev || { x: 0, y: 0, w: 40, h: 40 };
                            return { ...base, [k]: Math.max(0, Number(e.target.value)) };
                          })
                        }
                      />
                    </Field>
                  ))}
                </div>

                <Btn variant="primary" onClick={run} disabled={busy === "run" || !box}>
                  {busy === "run" ? <Spinner /> : `Remove watermark · ${method}`}
                </Btn>

                {result && (
                  <div style={{ marginTop: 16 }}>
                    <div className="field">Result · {result.elapsed}s</div>
                    <div style={{ borderRadius: 12, overflow: "hidden", border: "1px solid var(--line-bright)" }}>
                      {result.kind === "video" ? (
                        <video src={result.url} controls style={{ width: "100%" }} />
                      ) : (
                        <img src={result.url} alt="cleaned" style={{ width: "100%" }} />
                      )}
                    </div>
                    <a className="btn btn-ghost btn-sm" href={result.url} download style={{ marginTop: 10 }}>
                      Download cleaned file
                    </a>
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
};
