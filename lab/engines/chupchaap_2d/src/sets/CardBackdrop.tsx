/**
 * CardBackdrop — bold flat / subtly-striped colored backdrops (teal,
 * mustard, crimson, slate) for `info_card` and `prop_macro` beats.
 *
 * Stripes are cheap SVG lines (no gradients-on-gradients, no filters) so
 * Colab CPU frames stay fast. A deterministic slow diagonal drift keeps the
 * backdrop alive without costing anything.
 */
import React from "react";
import { BACKDROP_COLORS, INK } from "../spec";
import type { ChupBackdrop } from "../types";

export const CardBackdrop: React.FC<{
  color: ChupBackdrop;
  frame: number;
  children?: React.ReactNode;
}> = ({ color, frame, children }) => {
  const { base, stripe } = BACKDROP_COLORS[color] || BACKDROP_COLORS.slate;
  const drift = ((frame * 0.8) % 120) - 60;

  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block" }}
    >
      <rect x="0" y="0" width="1080" height="1920" fill={base} />
      {/* Subtle diagonal stripes */}
      <g stroke={stripe} strokeWidth="46" opacity="0.5">
        {Array.from({ length: 16 }, (_, i) => {
          const x = -400 + i * 160 + drift;
          return <line key={i} x1={x} y1="-60" x2={x + 700} y2="1980" />;
        })}
      </g>
      {/* Thin ink frame keeps the card world crisp against the Short edges */}
      <rect x="14" y="14" width="1052" height="1892" fill="none" stroke={INK} strokeWidth="10" opacity="0.35" />
      {children}
    </svg>
  );
};
