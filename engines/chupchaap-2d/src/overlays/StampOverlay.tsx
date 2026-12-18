/**
 * StampOverlay — slamming tilted rubber stamp ("5% HIKE", "+40% OFFER",
 * "LAW #8", "3 DAYS LEFT"). Double ink border, grunge-lite notches, and a
 * spring bounce: slams in from 2.4x scale with a low-damped spring so it
 * lands with a visible thud-wobble, then holds with a hair of jitter.
 *
 * Pure transforms — no blur, no shadows beyond a flat offset block.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { INK, STAMP_THEME_COLORS } from "../spec";
import type { ChupStampSpec } from "../types";

export interface StampOverlayProps {
  stamp: ChupStampSpec;
  beatLocalFrame: number;
  beatFrames: number;
  /** Extra vertical offset (e.g. center of an info card instead of mid-screen). */
  centerYpct?: number;
  scaleX?: number;
}

export const StampOverlay: React.FC<StampOverlayProps> = ({
  stamp,
  beatLocalFrame,
  beatFrames,
  centerYpct = 0.5,
  scaleX = 1,
}) => {
  const { fps } = useVideoConfig();
  const atFrame = Math.round((stamp.at_pct ?? 0.3) * beatFrames);
  const local = beatLocalFrame - atFrame;
  if (local < 0) return null;

  // Slam: big-to-1 scale with a bouncy landing.
  const slam = spring({
    frame: local,
    fps,
    config: { damping: 8.5, stiffness: 260, mass: 0.9 },
  });
  const scale = Math.max(0.4, 2.4 - 1.4 * Math.min(1.08, slam));
  const opacity = Math.min(1, local / 3);
  // Subtle post-landing wobble (deterministic decay).
  const wobble = local > 10 ? Math.sin(local / 3.2) * 0.5 * Math.exp(-(local - 10) / 14) : 0;
  // Clean -6deg default: scene stamps sit in the upper safe zone (never
  // over faces); info-card stamps pass their own centerYpct/scale.
  const rotate = (stamp.rotate ?? -6) + wobble;

  const color = STAMP_THEME_COLORS[stamp.theme || "red"] || STAMP_THEME_COLORS.red;
  const text = String(stamp.text || "").toUpperCase();
  const W = 640 * scaleX;

  return (
    <div
      style={{
        position: "absolute",
        left: "50%",
        top: `${centerYpct * 100}%`,
        transform: `translate(-50%, -50%) rotate(${rotate.toFixed(2)}deg) scale(${scale.toFixed(3)})`,
        opacity,
        zIndex: 95,
        pointerEvents: "none",
      }}
    >
      <svg width={W} height={190} viewBox={`0 0 ${W} 190`} style={{ display: "block", overflow: "visible" }}>
        {/* Double rubber-stamp border */}
        <rect x="10" y="10" width={W - 20} height={170} rx="18" fill="none" stroke={color} strokeWidth="14" opacity="0.92" />
        <rect x="34" y="34" width={W - 68} height={122} rx="10" fill="none" stroke={color} strokeWidth="6" opacity="0.92" />
        <text
          x={W / 2}
          y={95}
          textAnchor="middle"
          dominantBaseline="middle"
          fontFamily="BebasNeue, Poppins, sans-serif"
          fontSize={text.length > 10 ? 74 : 92}
          fontWeight="400"
          fill={color}
          letterSpacing="4"
          opacity="0.94"
        >
          {text}
        </text>
      </svg>
    </div>
  );
};
