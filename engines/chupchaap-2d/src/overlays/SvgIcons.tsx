/**
 * SvgIcons — crisp, flat vector icon badges for cards, macros and calendars.
 *
 * HARD RULE: zero Unicode emoji/checkmark glyphs anywhere in rendered output.
 * Colab's headless Linux image lacks emoji fonts and renders tofu boxes, so
 * every check / cross / bolt / chart / laptop cue is drawn as inline SVG with
 * a bold #1A161A ink outline. Pure SVG, no filters.
 */
import React from "react";
import { INK } from "../spec";
import type { ChupSvgIcon } from "../types";

export interface SvgIconBadgeProps {
  icon: ChupSvgIcon;
  /** Rendered square size in px. */
  size?: number;
  /** Optional aria/title text (unused visually). */
  label?: string;
}

/** Circular ink-outlined icon badge. Usable in HTML and nested inside <svg>. */
export const SvgIconBadge: React.FC<SvgIconBadgeProps> = ({ icon, size = 96 }) => {
  const kind = icon === "cross" || icon === "bolt" || icon === "chart" || icon === "laptop" ? icon : "check";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      style={{ display: "block", overflow: "visible" }}
    >
      {kind === "check" && (
        <>
          <circle cx="50" cy="50" r="42" fill="#3F9B6B" stroke={INK} strokeWidth="9" />
          <path d="M 27 52 L 43 68 L 74 33" fill="none" stroke={INK} strokeWidth="18" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M 27 52 L 43 68 L 74 33" fill="none" stroke="#FFFDF7" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" />
        </>
      )}
      {kind === "cross" && (
        <>
          <circle cx="50" cy="50" r="42" fill="#D64535" stroke={INK} strokeWidth="9" />
          <path d="M 33 33 L 67 67 M 67 33 L 33 67" fill="none" stroke={INK} strokeWidth="18" strokeLinecap="round" />
          <path d="M 33 33 L 67 67 M 67 33 L 33 67" fill="none" stroke="#FFF3E4" strokeWidth="9" strokeLinecap="round" />
        </>
      )}
      {kind === "bolt" && (
        <>
          <circle cx="50" cy="50" r="42" fill="#FFD166" stroke={INK} strokeWidth="9" />
          <polygon points="56,16 28,56 46,56 40,84 72,42 53,42" fill={INK} stroke={INK} strokeWidth="4" strokeLinejoin="round" />
        </>
      )}
      {kind === "chart" && (
        <>
          <circle cx="50" cy="50" r="42" fill="#2C7A7B" stroke={INK} strokeWidth="9" />
          <rect x="27" y="56" width="13" height="20" rx="3" fill="#FFFDF7" stroke={INK} strokeWidth="5" />
          <rect x="44" y="44" width="13" height="32" rx="3" fill="#FFD166" stroke={INK} strokeWidth="5" />
          <rect x="61" y="30" width="13" height="46" rx="3" fill="#FFFDF7" stroke={INK} strokeWidth="5" />
        </>
      )}
      {kind === "laptop" && (
        <>
          <circle cx="50" cy="50" r="42" fill="#3D4550" stroke={INK} strokeWidth="9" />
          <rect x="29" y="30" width="42" height="28" rx="5" fill="#FFFDF7" stroke={INK} strokeWidth="6" />
          <rect x="35" y="36" width="16" height="5" rx="2" fill="#3F9B6B" />
          <rect x="35" y="45" width="26" height="5" rx="2" fill="#B9472F" />
          <path d="M 20 66 L 80 66 L 72 78 L 28 78 Z" fill="#C9D2DB" stroke={INK} strokeWidth="6" strokeLinejoin="round" />
        </>
      )}
    </svg>
  );
};
