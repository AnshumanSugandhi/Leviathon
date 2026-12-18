/**
 * BossCabinSet — stylized 100%-code Mumbai executive office (1080x1920 SVG),
 * split into two layers so characters stage naturally:
 *
 *   BossCabinBackdrop — cabin wall, twilight window skyline, wall clock,
 *                       framed growth chart (clipPath-guarded), potted
 *                       plant, floor. Rendered BEHIND the characters.
 *   BossCabinDesk     — foreground mahogany desk (top, drawers, lamp on the
 *                       left, BOSS nameplate on Boss's right side, clear of
 *                       Bunty). Rendered IN FRONT of characters' lower
 *                       torsos/legs so Boss/Bunty read waist-up behind desk.
 *
 * The top 20% (y < 384) stays clear of props/lamps. Flat fills + one cheap
 * radial glow only — no filters.
 */
import React from "react";
import { INK } from "../spec";

export const BossCabinBackdrop: React.FC<{ frame: number }> = ({ frame }) => {
  // Wall clock: second hand ticks deterministically (1 rev / 60s).
  const secondAngle = ((frame / 30) % 60) * 6;
  const minuteAngle = 210 + (frame / 30) * 0.5;

  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block" }}
    >
      <defs>
        <linearGradient id="bc-wall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5C4666" />
          <stop offset="0.55" stopColor="#4B3A5C" />
          <stop offset="1" stopColor="#3A2C48" />
        </linearGradient>
        <linearGradient id="bc-twilight" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6D5C86" />
          <stop offset="0.55" stopColor="#B06A6E" />
          <stop offset="0.82" stopColor="#F0A33C" />
          <stop offset="1" stopColor="#FFD166" />
        </linearGradient>
        <radialGradient id="bc-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#FFD166" stopOpacity="0.28" />
          <stop offset="1" stopColor="#FFD166" stopOpacity="0" />
        </radialGradient>
        {/* Chart interior guard: bars can never leak past the white frame */}
        <clipPath id="bc-chart-clip">
          <rect x="-72" y="-62" width="144" height="118" />
        </clipPath>
      </defs>

      {/* Wall + wainscot */}
      <rect x="0" y="0" width="1080" height="1920" fill="url(#bc-wall)" />
      <rect x="0" y="1240" width="1080" height="180" fill="#42334F" />
      <line x1="0" y1="1240" x2="1080" y2="1240" stroke={INK} strokeWidth="6" opacity="0.5" />
      {/* Floor */}
      <rect x="0" y="1420" width="1080" height="500" fill="#332639" />
      <line x1="0" y1="1420" x2="1080" y2="1420" stroke={INK} strokeWidth="8" opacity="0.6" />
      {[180, 420, 660, 900].map((x) => (
        <line key={x} x1={x} y1="1420" x2={x - 60} y2="1920" stroke={INK} strokeWidth="4" opacity="0.25" />
      ))}

      {/* Twilight window: Mumbai skyline (starts below the clear top 20%) */}
      <g>
        <rect x="150" y="430" width="780" height="470" rx="14" fill="url(#bc-twilight)" stroke={INK} strokeWidth="12" />
        {/* Skyline silhouettes */}
        <g fill="#2B2647">
          <rect x="180" y="640" width="90" height="260" />
          <rect x="285" y="580" width="70" height="320" />
          <rect x="370" y="680" width="110" height="220" />
          <rect x="500" y="540" width="80" height="360" />
          <rect x="595" y="620" width="95" height="280" />
          <rect x="705" y="560" width="70" height="340" />
          <rect x="790" y="660" width="110" height="240" />
          {/* Sea-link style cable stay in the far skyline */}
          <polygon points="480,540 505,470 530,540" />
        </g>
        {/* Lit windows */}
        <g fill="#FFD166">
          {[
            [196, 670], [226, 700], [240, 760], [300, 620], [322, 680], [300, 760],
            [392, 710], [430, 750], [452, 810], [516, 580], [544, 640], [516, 720],
            [612, 660], [650, 700], [630, 780], [720, 600], [744, 680], [720, 760],
            [810, 700], [852, 740], [830, 810],
          ].map(([x, y], i) => (
            <rect key={i} x={x} y={y} width="16" height="22" opacity={i % 3 === 0 ? 0.95 : 0.6} />
          ))}
        </g>
        {/* Window mullions */}
        <line x1="540" y1="430" x2="540" y2="900" stroke={INK} strokeWidth="10" />
        <line x1="150" y1="665" x2="930" y2="665" stroke={INK} strokeWidth="8" opacity="0.7" />
        <rect x="136" y="890" width="808" height="26" rx="8" fill="#3A2C48" stroke={INK} strokeWidth="8" />
      </g>

      {/* Warm lamp glow over the desk area (cheap radial gradient, no blur) */}
      <ellipse cx="540" cy="1330" rx="560" ry="330" fill="url(#bc-glow)" />

      {/* Wall clock (left) */}
      <g transform="translate(190 560)">
        <circle cx="0" cy="0" r="64" fill="#F4E4C1" stroke={INK} strokeWidth="10" />
        {[0, 90, 180, 270].map((a) => (
          <line
            key={a}
            x1={48 * Math.cos((a * Math.PI) / 180)}
            y1={48 * Math.sin((a * Math.PI) / 180)}
            x2={56 * Math.cos((a * Math.PI) / 180)}
            y2={56 * Math.sin((a * Math.PI) / 180)}
            stroke={INK}
            strokeWidth="6"
          />
        ))}
        <line x1="0" y1="0" x2="-24" y2="-30" stroke={INK} strokeWidth="8" strokeLinecap="round" />
        <line x1="0" y1="0" x2={44 * Math.cos((minuteAngle * Math.PI) / 180)} y2={44 * Math.sin((minuteAngle * Math.PI) / 180)} stroke={INK} strokeWidth="6" strokeLinecap="round" />
        <line
          x1="0"
          y1="0"
          x2={52 * Math.cos((secondAngle * Math.PI) / 180)}
          y2={52 * Math.sin((secondAngle * Math.PI) / 180)}
          stroke="#B9472F"
          strokeWidth="3.5"
          strokeLinecap="round"
        />
        <circle cx="0" cy="0" r="7" fill="#B9472F" stroke={INK} strokeWidth="3" />
      </g>

      {/* Framed growth chart (right wall) — clipped, bars grow UP from baseline */}
      <g transform="translate(880 540)">
        <rect x="-90" y="-80" width="180" height="160" rx="10" fill="#F4E4C1" stroke={INK} strokeWidth="10" />
        <g clipPath="url(#bc-chart-clip)">
          {/* Axes */}
          <line x1="-60" y1="44" x2="60" y2="44" stroke={INK} strokeWidth="5" />
          <line x1="-60" y1="44" x2="-60" y2="-50" stroke={INK} strokeWidth="5" />
          {/* Bars: every bar rises from baseline y=44, heights capped at 88 */}
          {[
            { x: -50, h: 26, c: "#8A7A5C" },
            { x: -22, h: 44, c: "#F08A3C" },
            { x: 6, h: 64, c: "#B9472F" },
            { x: 34, h: 86, c: "#3F7D5A" },
          ].map((bar, i) => (
            <rect key={i} x={bar.x} y={44 - bar.h} width="22" height={bar.h} fill={bar.c} stroke={INK} strokeWidth="4" />
          ))}
          {/* Trend line kept inside the frame */}
          <polyline points="-44,16 -16,-2 12,-22 40,-42" fill="none" stroke="#2C7A7B" strokeWidth="5" strokeLinecap="round" />
        </g>
      </g>

      {/* Potted plant (right corner, behind the cast) */}
      <g transform="translate(985 1290)">
        <g stroke={INK} strokeWidth="8" fill="#3F7D5A">
          <path d="M 0 0 Q -60 -90 -30 -170 Q 6 -110 4 -20 Z" />
          <path d="M 6 -10 Q 66 -100 44 -186 Q 4 -116 0 -24 Z" />
          <path d="M -6 -6 Q -14 -120 8 -196 Q 26 -116 10 -18 Z" />
        </g>
        <path d="M -52 0 L 52 0 L 38 96 L -38 96 Z" fill="#B9472F" stroke={INK} strokeWidth="10" strokeLinejoin="round" />
        <rect x="-58" y="-14" width="116" height="24" rx="8" fill="#D65B3F" stroke={INK} strokeWidth="8" />
      </g>

      {/* Subtle dust motes (deterministic, tiny, no filters) */}
      {[0, 1, 2, 3, 4].map((i) => {
        const x = 200 + i * 180 + Math.sin(frame / 40 + i * 2.1) * 30;
        const y = 1000 + ((frame * 0.6 + i * 220) % 500);
        return <circle key={i} cx={x} cy={y} r="4" fill="#FFD166" opacity="0.18" />;
      })}
    </svg>
  );
};

/**
 * Foreground desk layer — rendered IN FRONT of the characters in boss_cabin
 * beats. Lamp sits on the LEFT end (Bunty's side, low), BOSS nameplate on
 * Boss's RIGHT side of the desk, cleanly clear of Bunty.
 */
export const BossCabinDesk: React.FC = () => {
  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block", pointerEvents: "none" }}
    >
      <defs>
        <linearGradient id="bc-desk" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#7C4430" />
          <stop offset="0.12" stopColor="#6B3A2A" />
          <stop offset="1" stopColor="#54291D" />
        </linearGradient>
      </defs>

      {/* Clean mahogany desk */}
      <g>
        <rect x="60" y="1400" width="960" height="52" rx="14" fill="url(#bc-desk)" stroke={INK} strokeWidth="12" />
        <rect x="60" y="1452" width="960" height="18" fill={INK} opacity="0.35" />
        <rect x="110" y="1470" width="380" height="240" rx="10" fill="#5E3222" stroke={INK} strokeWidth="10" />
        <rect x="590" y="1470" width="380" height="240" rx="10" fill="#5E3222" stroke={INK} strokeWidth="10" />
        {[1560, 1660].map((y) => (
          <g key={y}>
            <rect x="150" y={y} width="300" height="66" rx="8" fill="#6B3A2A" stroke={INK} strokeWidth="7" />
            <rect x="630" y={y} width="300" height="66" rx="8" fill="#6B3A2A" stroke={INK} strokeWidth="7" />
            <circle cx="300" cy={y + 33} r="9" fill="#D9A86A" stroke={INK} strokeWidth="4" />
            <circle cx="780" cy={y + 33} r="9" fill="#D9A86A" stroke={INK} strokeWidth="4" />
          </g>
        ))}

        {/* Desk lamp — LEFT end (kept low, never in the top 20%) */}
        <g transform="translate(160 1400)">
          <rect x="-8" y="-120" width="16" height="120" fill={INK} />
          <path d="M -56 -120 L 56 -120 L 30 -178 L -30 -178 Z" fill="#2C7A7B" stroke={INK} strokeWidth="9" strokeLinejoin="round" />
          <ellipse cx="0" cy="-118" rx="40" ry="8" fill="#FFD166" opacity="0.85" />
          <ellipse cx="0" cy="4" rx="52" ry="12" fill={INK} />
        </g>

        {/* BOSS nameplate — Boss's right side of the desk, clear of Bunty */}
        <g transform="translate(900 1400)">
          <rect x="-110" y="-46" width="220" height="46" rx="8" fill="#D9A86A" stroke={INK} strokeWidth="8" />
          <text x="0" y="-12" textAnchor="middle" fontSize="30" fontWeight="800" fill={INK} fontFamily="BebasNeue, Poppins, sans-serif" letterSpacing="2">
            BOSS
          </text>
        </g>
      </g>
    </svg>
  );
};
