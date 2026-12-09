import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, type PropAssetItem } from "../api/client";
import { Btn, Card, Empty, Pill, Spinner } from "../components/ui";
import { useStudio } from "../context/StudioContext";

const isSprite = (prop: PropAssetItem) => prop.type === "sprite";
const isProcedural = (prop: PropAssetItem) => prop.type === "procedural";

/** Full-width 16:10 preview box so every card in a row lines up. */
const THUMB_STYLE: React.CSSProperties = {
  width: "100%",
  aspectRatio: "16 / 10",
  boxSizing: "border-box",
  borderRadius: "var(--r-sm)",
  display: "grid",
  placeItems: "center",
  overflow: "hidden",
  padding: 10,
};

const PropThumb: React.FC<{ prop: PropAssetItem }> = ({ prop }) => {
  if (isSprite(prop)) {
    return (
      <div
        style={{
          ...THUMB_STYLE,
          background:
            "repeating-conic-gradient(rgba(255,255,255,0.06) 0% 25%, rgba(255,255,255,0.02) 0% 50%) 50% / 18px 18px",
        }}
      >
        <img
          src={prop.url}
          alt={prop.name}
          style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain", display: "block" }}
        />
      </div>
    );
  }
  if (isProcedural(prop)) {
    return (
      <div
        style={{
          ...THUMB_STYLE,
          background: "linear-gradient(135deg, #121722, #1E2839)",
          border: "1px dashed var(--line-3)",
        }}
      >
        {prop.url ? (
          <img
            src={prop.url}
            alt={prop.name}
            loading="lazy"
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              borderRadius: 6,
              display: "block",
            }}
          />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
            <div style={{ fontSize: 26, lineHeight: 1, color: "var(--brand)" }}>⬡</div>
            <div
              className="tiny"
              style={{ letterSpacing: 0.8, lineHeight: 1.2, textAlign: "center", whiteSpace: "nowrap" }}
            >
              PROCEDURAL
            </div>
          </div>
        )}
      </div>
    );
  }
  return (
    <div
      style={{
        ...THUMB_STYLE,
        background: "linear-gradient(135deg, #161B28, #2D3B55)",
        border: "1px solid rgba(255,255,255,0.08)",
      }}
    >
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
        <div style={{ fontSize: 26, lineHeight: 1, color: "#E2E8F0" }}>◈</div>
        <div
          className="tiny"
          style={{ letterSpacing: 0.8, lineHeight: 1.2, textAlign: "center", color: "#CBD5E1", whiteSpace: "nowrap" }}
        >
          3D MODEL
        </div>
      </div>
    </div>
  );
};

const PropGrid: React.FC<{
  title: string;
  sub: string;
  props: PropAssetItem[];
  empty: string;
  busyId?: string;
  deletable?: boolean;
  onDelete?: (prop: PropAssetItem) => void;
}> = ({ title, sub, props, empty, busyId = "", deletable = true, onDelete }) => (
  <Card title={`${title} · ${props.length}`} sub={sub}>
    {props.length === 0 ? (
      <Empty>{empty}</Empty>
    ) : (
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(175px, 1fr))",
          gap: 10,
        }}
      >
        {props.map((prop) => (
          <div
            key={prop.id}
            className="asset-card"
            style={{ cursor: "default", height: "100%", display: "flex", flexDirection: "column" }}
          >
            <PropThumb prop={prop} />
            <strong
              title={prop.name}
              style={{
                width: "100%",
                marginTop: 8,
                fontSize: 13,
                lineHeight: 1.25,
                textAlign: "left",
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              {prop.name}
            </strong>
            <div className="row-between" style={{ width: "100%", marginTop: 4, gap: 6 }}>
              <span
                className="tiny"
                style={{
                  textAlign: "left",
                  minWidth: 0,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                }}
              >
                {prop.id}
              </span>
              <span style={{ flexShrink: 0, display: "flex" }}>
                <Pill tone={prop.type === "sprite" ? "accent" : prop.type === "procedural" ? "ok" : undefined}>
                  {prop.type.toUpperCase()}
                </Pill>
              </span>
            </div>
            {deletable ? (
              <Btn
                variant="ghost"
                sm
                onClick={() => onDelete?.(prop)}
                disabled={busyId === prop.id}
                style={{ color: "var(--bad)", width: "100%", marginTop: "auto" }}
              >
                {busyId === prop.id ? <Spinner /> : "Delete"}
              </Btn>
            ) : (
              <div
                className="tiny"
                style={{
                  width: "100%",
                  marginTop: "auto",
                  paddingTop: 8,
                  textAlign: "center",
                  color: "var(--dim)",
                  borderTop: "1px solid var(--line-2)",
                }}
              >
                Built-in · always available
              </div>
            )}
          </div>
        ))}
      </div>
    )}
  </Card>
);

export const PropsPage: React.FC = () => {
  const { notify } = useStudio();
  const [items, setItems] = useState<PropAssetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);

  const loadProps = useCallback(async () => {
    try {
      const res = await api.listProps();
      setItems(res.props || []);
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadProps();
  }, [loadProps]);

  const handleUpload = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    const ext = file.name.toLowerCase().split(".").pop();
    if (!["png", "svg", "glb"].includes(ext || "")) {
      notify("Props must be .png, .svg, or .glb files.", "err");
      return;
    }
    setUploading(true);
    try {
      const res = await api.uploadProp(file);
      notify(`Uploaded ${res.prop.name}.`, "ok");
      await loadProps();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const handleDelete = async (prop: PropAssetItem) => {
    if (!window.confirm(`Delete "${prop.name}"? This cannot be undone.`)) return;
    setBusyId(prop.id);
    try {
      await api.deleteProp(prop.id);
      setItems((prev) => prev.filter((p) => p.id !== prop.id));
      notify(`Deleted ${prop.name}.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyId("");
    }
  };

  const sprites = items.filter(isSprite);
  const models = items.filter((p) => p.type === "glb");
  const procedurals = items.filter(isProcedural);

  return (
    <div>
      <header className="page-head" style={{ marginBottom: "var(--sp-4)" }}>
        <div>
          <h1>Props Library</h1>
          <p>
            Reusable 2D cutouts, uploaded 3D GLB models and the engine's built-in procedural props, all
            available to Shorts Studio and Frame Editor. Pick up to three per shot from the scene asset
            picker.
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <input
            ref={inputRef}
            type="file"
            accept=".png,.svg,.glb"
            style={{ display: "none" }}
            onChange={(e) => handleUpload(e.target.files)}
          />
          <Btn variant="primary" onClick={() => inputRef.current?.click()} disabled={uploading}>
            {uploading ? <Spinner /> : "+ Upload Prop"}
          </Btn>
        </div>
      </header>

      <div style={{ display: "grid", gap: "var(--sp-4)" }}>
        <PropGrid
          title="2D Cutouts"
          sub="Transparent PNG/SVG art rendered on a 3D plane with alpha cutout."
          props={sprites}
          empty="No 2D cutouts yet. Upload a transparent .png or .svg prop."
          busyId={busyId}
          onDelete={handleDelete}
        />
        <PropGrid
          title="3D GLB Models"
          sub="Real .glb models loaded into the scene, with a procedural fallback when no model exists."
          props={models}
          empty="No .glb models yet. Upload a GLB prop to light up this shelf."
          busyId={busyId}
          onDelete={handleDelete}
        />
        <PropGrid
          title="Built-in 3D Procedural Props"
          sub="Geometry the engine draws itself when no model is loaded. Always available and never deletable."
          props={procedurals}
          empty="Procedural props are missing from the catalog."
          deletable={false}
        />
      </div>

      {loading && (
        <div style={{ marginTop: 12 }}>
          <Spinner />
        </div>
      )}
    </div>
  );
};

export default PropsPage;
