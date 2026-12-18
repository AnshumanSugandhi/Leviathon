/**
 * CalloutTag — crisp, compact narrative overlays (QA redesign).
 *
 * The old oversized pointed luggage-tag + eyelet ribbon is GONE. Two clean
 * variants, both sized tightly to the text and hard-shadowed with a flat
 * `4px 4px 0 #1A161A` offset (no CSS blur anywhere):
 *
 *   "pill" (default) — rounded narrative badge: bold ink border, theme fill,
 *                       used for story callouts (2 SAAL OVERTIME, EK LIFAFA,
 *                       ROBERT GREENE, SMART YA BLUFF?, 5% PAR AKAD).
 *   "stat"           — compact angled stat chip with accent fill for numeric/
 *                       money punches (SIRF 5%?, 15% MANGA?).
 *
 * Pops in with the same springy snap at `at_pct` of the beat.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { INK, TAG_THEME_COLORS } from "../spec";
import type { ChupCalloutTag } from "../types";

export interface CalloutTagProps {
  tag: ChupCalloutTag;
  /** Frames elapsed since the beat started. */
  beatLocalFrame: number;
  /** Total frames in the beat (converts at_pct to frames). */
  beatFrames: number;
}

export const CalloutTag: React.FC<CalloutTagProps> = ({ tag, beatLocalFrame, beatFrames }) => {
  const { fps } = useVideoConfig();

  const atFrame = Math.round((tag.at_pct ?? 0.12) * beatFrames);
  const local = beatLocalFrame - atFrame;
  if (local < 0) return null;

  const pop = spring({
    frame: local,
    fps,
    config: { damping: 10, stiffness: 190, mass: 0.55 },
  });
  const scale = Math.max(0, Math.min(1.2, pop));
  const isStat = tag.variant === "stat";
  const { fill, text } = TAG_THEME_COLORS[tag.theme] || TAG_THEME_COLORS.yellow;
  const side = tag.side || "right";
  const topPct = Math.max(0.2, tag.y ?? 0.24) * 100;
  const chipTilt = isStat ? -4 : 0;

  return (
    <div
      style={{
        position: "absolute",
        top: `${topPct}%`,
        [side === "left" ? "left" : "right"]: "4%",
        transform: `scale(${scale.toFixed(3)})`,
        transformOrigin: side === "left" ? "10% 50%" : "90% 50%",
        zIndex: 90,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "inline-block",
          transform: `rotate(${chipTilt}deg)`,
          background: fill,
          color: text,
          border: `6px solid ${INK}`,
          borderRadius: isStat ? 14 : 999,
          padding: isStat ? "10px 30px" : "12px 34px",
          boxShadow: `4px 4px 0 ${INK}`,
          fontFamily: "BebasNeue, Poppins, sans-serif",
          fontSize: tag.text.length > 14 ? 50 : 58,
          letterSpacing: 2.5,
          whiteSpace: "nowrap",
          lineHeight: 1.05,
        }}
      >
        {tag.text}
      </div>
    </div>
  );
};
