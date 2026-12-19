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
import type { ChupCalloutTag, ChupCamera, ChupSetId } from "../types";

export interface CalloutTagProps {
  tag: ChupCalloutTag;
  /** Frames elapsed since the beat started. */
  beatLocalFrame: number;
  /** Total frames in the beat (converts at_pct to frames). */
  beatFrames: number;
  /** Beat set (for wide-cabin anchor nudge). */
  sceneSet?: ChupSetId;
  /** Beat camera (tight_* cameras crop the wall decor away). */
  camera?: ChupCamera;
}

/**
 * Wide boss_cabin beats frame the right-wall growth chart (bottom edge
 * y≈620px = 32.3%) and the left wall clock (bottom edge y≈624px). The
 * default 0.24 anchor (460px) lands the pill right on top of them, so on
 * wide (non-tight) cabin shots the default drops to 0.34 (653px) — clean
 * of the chart, the clock, and speech-bubble tails (which end ≈647px),
 * while explicit `tag.y` overrides always win.
 */
const WIDE_CABIN_DEFAULT_Y = 0.34;
const DEFAULT_Y = 0.24;

export const CalloutTag: React.FC<CalloutTagProps> = ({
  tag,
  beatLocalFrame,
  beatFrames,
  sceneSet,
  camera,
}) => {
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
  const wideCabin =
    sceneSet === "boss_cabin" && camera !== "tight_left" && camera !== "tight_right";
  const defaultY = wideCabin ? WIDE_CABIN_DEFAULT_Y : DEFAULT_Y;
  const topPct = Math.max(0.2, tag.y ?? defaultY) * 100;
  const chipTilt = isStat ? -4 : 0;
  // Readable floor: short punchy tags (NA SHIKAYAT) keep a confident size,
  // longer lines step down gently without ever shrinking into a tiny chip.
  const textLen = String(tag.text || "").trim().length;
  const fontSize = Math.max(46, textLen > 22 ? 46 : textLen > 16 ? 50 : textLen > 10 ? 56 : 62);
  const padY = isStat ? 12 : 14;
  const padX = Math.max(34, Math.round(fontSize * 0.66));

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
          padding: `${padY}px ${padX}px`,
          minWidth: isStat ? 190 : 230,
          textAlign: "center",
          boxShadow: `4px 4px 0 ${INK}`,
          fontFamily: "BebasNeue, Poppins, sans-serif",
          fontSize,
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
