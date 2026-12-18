/**
 * CalloutTag — pointed luggage / price-tag badge with a left eyelet circle,
 * thick black border and punchy color themes (yellow / green / red / white).
 *
 * Pops in with a springy scale + rotation snap at `at_pct` of the beat.
 * Placed in the upper third (never in the clear top 20% where headroom tags
 * live, and never colliding with set lamps in the lower half).
 */
import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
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
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const atFrame = Math.round((tag.at_pct ?? 0.12) * beatFrames);
  const local = beatLocalFrame - atFrame;
  if (local < 0) return null;

  const pop = spring({
    frame: local,
    fps,
    config: { damping: 10, stiffness: 190, mass: 0.55 },
  });
  const scale = Math.max(0, Math.min(1.25, pop));
  const rotate = -3 + (1 - Math.min(1, pop)) * 8;
  const { fill, text } = TAG_THEME_COLORS[tag.theme] || TAG_THEME_COLORS.yellow;
  const side = tag.side || "right";
  const topPct = Math.max(0.2, tag.y ?? 0.24) * 100;

  const W = 620;
  const H = 132;
  const NOTCH = 66;

  // Tag silhouette: pointed left end + eyelet hole (SVG path with evenodd).
  const bodyPath = `M ${NOTCH} 8 L ${W - 14} 8 Q ${W - 4} 8 ${W - 4} 18 L ${W - 4} ${H - 18} Q ${W - 4} ${H - 8} ${W - 14} ${H - 8} L ${NOTCH} ${H - 8} L 10 ${H / 2} Z`;
  const eyeletPath = `M 62 ${H / 2} m -20 0 a 20 20 0 1 0 40 0 a 20 20 0 1 0 -40 0 Z`;

  return (
    <div
      style={{
        position: "absolute",
        top: `${topPct}%`,
        [side === "left" ? "left" : "right"]: "3.5%",
        transform: `scale(${scale.toFixed(3)}) rotate(${rotate.toFixed(2)}deg)`,
        transformOrigin: side === "left" ? "12% 50%" : "88% 50%",
        zIndex: 90,
        pointerEvents: "none",
      }}
    >
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ display: "block", overflow: "visible" }}>
        {/* Hard offset shadow block — cheap 2D depth, no drop-shadow filter */}
        <path d={bodyPath} fill={INK} transform="translate(10 12)" />
        <path d={bodyPath} fill={fill} stroke={INK} strokeWidth="10" strokeLinejoin="round" />
        {/* Eyelet: punched hole + metal ring */}
        <path d={eyeletPath} fill="none" stroke={INK} strokeWidth="10" />
        <circle cx="62" cy={H / 2} r="27" fill="none" stroke="#8A7A5C" strokeWidth="6" />
        <text
          x={(NOTCH + W) / 2 + 16}
          y={H / 2 + 4}
          textAnchor="middle"
          dominantBaseline="middle"
          fontFamily="BebasNeue, Poppins, sans-serif"
          fontSize={tag.text.length > 14 ? 52 : 62}
          fontWeight="400"
          fill={text}
          letterSpacing="2"
        >
          {tag.text}
        </text>
      </svg>
    </div>
  );
};
