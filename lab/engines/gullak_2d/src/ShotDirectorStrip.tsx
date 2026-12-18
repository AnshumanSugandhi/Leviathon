/**
 * ShotDirectorStrip — preview-only review strip for L3 directing/QA.
 *
 * Not part of the final render: `showDirectorStrip` defaults to false.
 * Mirrors the per-shot expression / camera / TopCard cheat sheets used in
 * `lab/morning_batch/*.md`.
 */
import React from "react";
import type { GullakCameraPreset, GullakExpression, GullakShot } from "./types";

export interface ShotDirectorStripProps {
  shot: GullakShot;
  shotIndex: number;
  totalShots: number;
  activeExpression: GullakExpression;
  cameraPreset: GullakCameraPreset;
  topCardText: string;
  fxBadges: string[];
  frame: number;
  fps: number;
}

export const SHOT_DIRECTOR_STRIP_FIELDS = [
  "shot_index",
  "time_window",
  "camera_preset",
  "expression",
  "top_card",
  "fx_badges",
] as const;

export const ShotDirectorStrip: React.FC<ShotDirectorStripProps> = ({
  shot,
  shotIndex,
  totalShots,
  activeExpression,
  cameraPreset,
  topCardText,
  fxBadges,
  frame,
  fps,
}) => {
  const t = frame / Math.max(1, fps || 30);
  const cell: React.CSSProperties = {
    display: "flex",
    flexDirection: "column",
    gap: 3,
    minWidth: 0,
  };
  const label: React.CSSProperties = {
    fontSize: 15,
    letterSpacing: "0.9px",
    textTransform: "uppercase",
    color: "#FFD166",
    opacity: 0.92,
    fontWeight: 700,
  };
  const value: React.CSSProperties = {
    fontSize: 22,
    color: "#F8F1E4",
    fontWeight: 800,
    whiteSpace: "nowrap",
    overflow: "hidden",
    textOverflow: "ellipsis",
  };

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 0,
        height: 84,
        padding: "8px 22px",
        display: "flex",
        alignItems: "center",
        gap: 22,
        background: "rgba(11, 14, 26, 0.88)",
        borderTop: "2px solid rgba(255, 209, 102, 0.45)",
        fontFamily: "Poppins, system-ui, sans-serif",
        zIndex: 130,
        pointerEvents: "none",
      }}
    >
      <div style={cell}>
        <span style={label}>shot</span>
        <span style={value}>
          {shotIndex + 1}/{totalShots} · {shot.id}
        </span>
      </div>
      <div style={cell}>
        <span style={label}>window</span>
        <span style={value}>
          {shot.start_sec.toFixed(1)}–{shot.end_sec.toFixed(1)}s ({t.toFixed(1)}s)
        </span>
      </div>
      <div style={cell}>
        <span style={label}>camera</span>
        <span style={value}>{cameraPreset}</span>
      </div>
      <div style={cell}>
        <span style={label}>expression</span>
        <span style={value}>{activeExpression}</span>
      </div>
      <div style={{ ...cell, flex: 1 }}>
        <span style={label}>top card</span>
        <span style={value}>{topCardText || "—"}</span>
      </div>
      <div style={cell}>
        <span style={label}>fx</span>
        <span style={value}>{fxBadges.length ? fxBadges.join(" · ") : "—"}</span>
      </div>
    </div>
  );
};
