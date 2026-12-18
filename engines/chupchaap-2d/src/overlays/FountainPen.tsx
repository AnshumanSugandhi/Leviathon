/**
 * FountainPen — reusable detailed fountain-pen SVG component.
 *
 * Tapered nib, silver section, navy barrel, gold band + silver clip. The
 * nib tip sits exactly at local (0, 0) so callers can ride the tip along
 * any highlight-stroke perimeter (the pen "draws" the circle as the
 * stroke-dash draws on). Pure transforms — zero filters.
 *
 * Usage:
 *   <FountainPen x={penX} y={penY} angleDeg={penAngle} />
 * where angleDeg is degrees (0 = nib pointing straight down at the paper).
 */
import React from "react";
import { INK } from "../spec";

export interface FountainPenProps {
  /** Nib tip X in the parent SVG coordinate space. */
  x: number;
  /** Nib tip Y in the parent SVG coordinate space. */
  y: number;
  /** Rotation in degrees around the nib tip. */
  angleDeg: number;
}

export const FountainPen: React.FC<FountainPenProps> = ({ x, y, angleDeg }) => (
  <g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${angleDeg.toFixed(1)})`}>
    {/* Tapered nib */}
    <polygon points="0,0 -9,-34 9,-34" fill="#E8D9C0" stroke={INK} strokeWidth="5" strokeLinejoin="round" />
    <line x1="0" y1="-4" x2="0" y2="-26" stroke={INK} strokeWidth="3.5" />
    {/* Ink breather hole */}
    <circle cx="0" cy="-24" r="3.2" fill={INK} />
    {/* Silver section */}
    <rect x="-11" y="-58" width="22" height="26" rx="5" fill="#C7CDD4" stroke={INK} strokeWidth="5" />
    {/* Navy barrel */}
    <rect x="-14" y="-170" width="28" height="114" rx="9" fill="#22304A" stroke={INK} strokeWidth="6" />
    {/* Gold band */}
    <rect x="-14" y="-70" width="28" height="12" fill="#D9A86A" stroke={INK} strokeWidth="4" />
    {/* Silver clip */}
    <rect x="10" y="-160" width="7" height="66" rx="3.5" fill="#C7CDD4" stroke={INK} strokeWidth="4" />
    {/* Barrel cap end */}
    <rect x="-14" y="-182" width="28" height="14" rx="6" fill="#D9A86A" stroke={INK} strokeWidth="5" />
  </g>
);