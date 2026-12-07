import React from "react";

export const Card: React.FC<{
  title?: React.ReactNode;
  sub?: React.ReactNode;
  children: React.ReactNode;
  right?: React.ReactNode;
  style?: React.CSSProperties;
  className?: string;
}> = ({ title, sub, children, right, style, className = "" }) => (
  <section className={`card ${className}`.trim()} style={style}>
    {(title || right) && (
      <div className="row-between" style={{ marginBottom: sub ? 4 : 12 }}>
        <h3 className="card-title">{title}</h3>
        {right}
      </div>
    )}
    {sub && <p className="card-sub">{sub}</p>}
    {children}
  </section>
);

export const Field: React.FC<{ label: string; children: React.ReactNode; hint?: string }> = ({ label, children, hint }) => (
  <div className="form-block">
    <label className="field">{label}</label>
    {children}
    {hint && <div className="tiny" style={{ marginTop: 5 }}>{hint}</div>}
  </div>
);

export const Btn: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "ok" | "danger"; sm?: boolean }
> = ({ variant, sm, className = "", ...rest }) => (
  <button
    {...rest}
    className={`btn ${variant ? `btn-${variant}` : ""} ${sm ? "btn-sm" : ""} ${className}`.trim()}
  />
);

export const Pill: React.FC<{ tone?: "ok" | "warn" | "err" | "accent"; children: React.ReactNode }> = ({ tone, children }) => (
  <span className={`pill ${tone || ""}`.trim()}>{children}</span>
);

export const Dot: React.FC<{ state?: "ok" | "warn" | "err" | "" }> = ({ state }) => (
  <span className={`dot ${state || ""}`} />
);

export const Bar: React.FC<{ value: number; label?: string }> = ({ value, label }) => (
  <div>
    <div className="bar">
      <span style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} />
    </div>
    {label && <div className="tiny" style={{ marginTop: 6 }}>{label}</div>}
  </div>
);

export const statusClass = (status?: string): "ok" | "warn" | "err" => {
  if (status === "done" || status === "connected") return "ok";
  if (status === "error") return "err";
  return "warn";
};

export const layerNames: Array<[string, string]> = [
  ["story", "Layer 1 · Story & Hooks"],
  ["voice", "Layer 2 · Cast Voiceover"],
  ["visuals", "Layer 3 · 3D Render"],
  ["thumbnail", "Layer 4 · Thumbnail"],
  ["publish", "Layer 5 · Publish Pack"],
];

export const LayerRail: React.FC<{ layers: Record<string, { status?: string }> }> = ({ layers }) => (
  <div className="rail">
    {layerNames.map(([key, label], i) => {
      const st = layers?.[key]?.status || "pending";
      return (
        <div key={key} className={`rail-step ${st === "done" ? "done" : st === "running" ? "running" : ""}`}>
          <span className="rail-num">{st === "done" ? "✓" : i + 1}</span>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 12.5, fontWeight: 600 }}>{label}</div>
            <div className="tiny" style={{ textTransform: "capitalize" }}>{st}</div>
          </div>
        </div>
      );
    })}
  </div>
);

export const Empty: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="preview-empty">{children}</div>
);

export const Spinner: React.FC = () => (
  <span
    style={{
      display: "inline-block",
      width: 12,
      height: 12,
      borderRadius: "50%",
      border: "2px solid rgba(31, 23, 18, 0.2)",
      borderTopColor: "currentColor",
      animation: "spin 0.7s linear infinite",
    }}
  />
);

export const fmtTime = (sec?: number): string => {
  const s = Math.max(0, Math.round(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

export const fmtAgo = (epoch?: number): string => {
  if (!epoch) return "—";
  const diff = Math.max(0, Date.now() / 1000 - epoch);
  if (diff < 60) return `${Math.round(diff)}s ago`;
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  return `${Math.round(diff / 86400)}d ago`;
};
