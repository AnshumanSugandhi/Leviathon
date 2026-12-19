/**
 * LateNightDeskSet — 100%-coded 2D late-night solo grind set (1080x1920).
 *
 *   LateNightDeskBackdrop — deep midnight indigo room, rain-streaked window
 *                           with city bokeh glow, glowing 2:47 AM wall clock,
 *                           corkboard with sticky notes + pinned notes behind
 *                           Bunty. Rendered BEHIND the character.
 *   LateNightDeskForeground — foreground desk rendered IN FRONT of lower
 *                           torsos: open glowing laptop, stacked notebooks,
 *                           steaming chai/coffee mug, warm desk-lamp cone.
 *
 * Pure SVG: flat fills + cheap gradients only — ZERO filters / blur / WebGL.
 */
import React from "react";
import { INK } from "../spec";

export const LateNightDeskBackdrop: React.FC<{ frame: number }> = ({ frame }) => {
  // Deterministic rain: streaks slide down and loop inside the window.
  const rain = Array.from({ length: 22 }, (_, i) => {
    const x = 620 + ((i * 53) % 360);
    const baseY = 380 + ((i * 97) % 620);
    const y = 380 + ((baseY - 380 + frame * (5 + (i % 4) * 2)) % 640);
    return { x, y, len: 26 + (i % 5) * 12, o: 0.18 + (i % 4) * 0.09 };
  });
  const glowPulse = 0.72 + 0.28 * Math.abs(Math.sin(frame / 18));

  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block" }}
    >
      <defs>
        <linearGradient id="ln-wall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#141A36" />
          <stop offset="0.55" stopColor="#10142B" />
          <stop offset="1" stopColor="#0B0E20" />
        </linearGradient>
        <linearGradient id="ln-window" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0C1230" />
          <stop offset="0.6" stopColor="#16214A" />
          <stop offset="1" stopColor="#243A62" />
        </linearGradient>
        <linearGradient id="ln-city" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0A102A" />
          <stop offset="1" stopColor="#060916" />
        </linearGradient>
        <radialGradient id="ln-screen-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#5CE09A" stopOpacity="0.22" />
          <stop offset="1" stopColor="#5CE09A" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="ln-lamp-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#FFD166" stopOpacity="0.34" />
          <stop offset="1" stopColor="#FFD166" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Midnight wall + floor */}
      <rect x="0" y="0" width="1080" height="1920" fill="url(#ln-wall)" />
      <rect x="0" y="1380" width="1080" height="540" fill="#0A0D1C" />
      <line x1="0" y1="1380" x2="1080" y2="1380" stroke={INK} strokeWidth="8" opacity="0.6" />
      {[180, 420, 660, 900].map((x) => (
        <line key={x} x1={x} y1="1380" x2={x - 60} y2="1920" stroke={INK} strokeWidth="4" opacity="0.22" />
      ))}

      {/* Rain-streaked midnight window (right) */}
      <g>
        <rect x="612" y="356" width="360" height="700" rx="18" fill="url(#ln-window)" stroke={INK} strokeWidth="12" />
        {/* City skyline silhouettes */}
        <g fill="url(#ln-city)">
          <rect x="632" y="760" width="74" height="270" />
          <rect x="716" y="680" width="66" height="350" />
          <rect x="792" y="800" width="82" height="230" />
          <rect x="884" y="720" width="70" height="310" />
        </g>
        {/* Warm city window dots */}
        <g fill="#FFD166">
          {[
            [646, 792], [670, 838], [652, 900], [734, 716], [758, 770], [738, 860],
            [810, 832], [838, 890], [814, 950], [902, 754], [928, 820], [904, 900],
          ].map(([x, y], i) => (
            <rect key={i} x={x} y={y} width="12" height="18" opacity={i % 3 === 0 ? 0.9 : 0.55} />
          ))}
        </g>
        {/* Rain streaks */}
        {rain.map((r, i) => (
          <line
            key={i}
            x1={r.x}
            y1={r.y}
            x2={r.x - 6}
            y2={r.y + r.len}
            stroke="#9FD0FF"
            strokeWidth="4"
            strokeLinecap="round"
            opacity={r.o}
          />
        ))}
        {/* Window mullions + sill */}
        <line x1="792" y1="360" x2="792" y2="1054" stroke={INK} strokeWidth="9" />
        <line x1="616" y1="704" x2="968" y2="704" stroke={INK} strokeWidth="8" opacity="0.75" />
        <rect x="598" y="1046" width="388" height="26" rx="8" fill="#1A2244" stroke={INK} strokeWidth="8" />
      </g>

      {/* Glowing 2:47 AM wall clock (upper right, clear of top tags) */}
      <g transform="translate(886 500)">
        <circle cx="0" cy="0" r="100" fill="#1E2542" stroke={INK} strokeWidth="12" />
        <circle cx="0" cy="0" r="84" fill="#F4E4C1" stroke="#FFD166" strokeWidth="8" opacity={0.96} />
        {[0, 90, 180, 270].map((a) => (
          <line
            key={a}
            x1={64 * Math.cos((a * Math.PI) / 180)}
            y1={64 * Math.sin((a * Math.PI) / 180)}
            x2={74 * Math.cos((a * Math.PI) / 180)}
            y2={74 * Math.sin((a * Math.PI) / 180)}
            stroke={INK}
            strokeWidth="6"
          />
        ))}
        {/* 2:47 hands: hour ~83.5deg, minute 282deg from 12 */}
        <line x1="0" y1="0" x2="30" y2="44" stroke={INK} strokeWidth="9" strokeLinecap="round" />
        <line x1="0" y1="0" x2="34" y2="-60" stroke={INK} strokeWidth="6" strokeLinecap="round" />
        <circle cx="0" cy="0" r="8" fill="#D64535" stroke={INK} strokeWidth="3" />
        {/* Digital plaque */}
        <rect x="-82" y="112" width="164" height="50" rx="12" fill="#141A36" stroke="#FFD166" strokeWidth="6" />
        <text
          x="0"
          y="147"
          textAnchor="middle"
          fontFamily="BebasNeue, Poppins, sans-serif"
          fontSize="38"
          fill="#FFD166"
          letterSpacing="3"
          opacity={glowPulse}
        >
          2:47 AM
        </text>
      </g>

      {/* Corkboard with sticky notes + pinned notes (behind Bunty) */}
      <g transform="translate(96 604)">
        <rect x="0" y="0" width="500" height="520" rx="16" fill="#7A5232" stroke={INK} strokeWidth="12" />
        <rect x="18" y="18" width="464" height="484" rx="10" fill="#9A6C43" stroke={INK} strokeWidth="6" opacity="0.85" />
        {/* Pinned note cards */}
        <g transform="translate(40 38) rotate(-4)">
          <rect x="0" y="0" width="150" height="176" rx="6" fill="#FFFDF7" stroke={INK} strokeWidth="7" />
          {[34, 62, 90, 118].map((y, i) => (
            <line key={y} x1="18" y1={y} x2={132 - i * 14} y2={y} stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.65" />
          ))}
          <circle cx="75" cy="12" r="9" fill="#D64535" stroke={INK} strokeWidth="4" />
        </g>
        <g transform="translate(226 44) rotate(5)">
          <rect x="0" y="0" width="160" height="200" rx="6" fill="#F4E4C1" stroke={INK} strokeWidth="7" />
          <rect x="20" y="28" width="94" height="16" rx="5" fill="#2C7A7B" />
          {[70, 98, 126, 154].map((y, i) => (
            <line key={y} x1="20" y1={y} x2={134 - i * 12} y2={y} stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.6" />
          ))}
          <circle cx="80" cy="12" r="9" fill="#2C7A7B" stroke={INK} strokeWidth="4" />
        </g>
        {/* Sticky notes */}
        <g transform="translate(64 270) rotate(4)">
          <rect x="0" y="0" width="136" height="136" rx="4" fill="#FFD166" stroke={INK} strokeWidth="7" />
          <line x1="20" y1="42" x2="112" y2="42" stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.7" />
          <line x1="20" y1="72" x2="96" y2="72" stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.7" />
          <line x1="20" y1="102" x2="104" y2="102" stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.7" />
        </g>
        <g transform="translate(232 280) rotate(-5)">
          <rect x="0" y="0" width="132" height="132" rx="4" fill="#FFB4A2" stroke={INK} strokeWidth="7" />
          <rect x="18" y="24" width="96" height="14" rx="5" fill="#B9472F" />
          <line x1="18" y1="58" x2="110" y2="58" stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.65" />
          <line x1="18" y1="88" x2="88" y2="88" stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.65" />
        </g>
        <g transform="translate(372 318) rotate(6)">
          <rect x="0" y="0" width="98" height="98" rx="4" fill="#BDE8C8" stroke={INK} strokeWidth="7" />
          <path d="M 18 50 L 42 72 L 78 28" fill="none" stroke={INK} strokeWidth="10" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      </g>

      {/* Ambient screen + lamp glow washes (cheap radial gradients, no blur) */}
      <ellipse cx="540" cy="1220" rx="540" ry="360" fill="url(#ln-screen-glow)" />
      <ellipse cx="880" cy="1280" rx="420" ry="320" fill="url(#ln-lamp-glow)" />
    </svg>
  );
};

/**
 * Foreground desk layer — rendered IN FRONT of lower torsos on late-night
 * solo beats: open glowing laptop, stacked notebooks, steaming mug, warm
 * desk-lamp cone. Kept low so faces and top tags stay clear.
 */
export const LateNightDeskForeground: React.FC<{ frame: number }> = ({ frame }) => {
  const steam = Math.sin(frame / 13) * 3;
  const screenPulse = 0.82 + 0.18 * Math.abs(Math.sin(frame / 11));
  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block", pointerEvents: "none" }}
    >
      <defs>
        <linearGradient id="ln-desk" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3B2E3F" />
          <stop offset="0.22" stopColor="#2B2030" />
          <stop offset="1" stopColor="#170F1C" />
        </linearGradient>
        <radialGradient id="ln-laptop-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#5CE09A" stopOpacity="0.30" />
          <stop offset="1" stopColor="#5CE09A" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Warm desk-lamp cone (flat translucent polygon, no blur) */}
      <polygon points="908,1110 1010,1110 760,1430 360,1430" fill="#FFD166" opacity="0.12" />
      <ellipse cx="650" cy="1390" rx="430" ry="150" fill="url(#ln-laptop-glow)" />

      {/* Desk top + dark front panel */}
      <rect x="30" y="1400" width="1020" height="58" rx="16" fill="url(#ln-desk)" stroke={INK} strokeWidth="12" />
      <rect x="42" y="1454" width="996" height="20" fill={INK} opacity="0.4" />
      <rect x="86" y="1472" width="908" height="448" rx="10" fill="#1B1320" stroke={INK} strokeWidth="10" />
      {[1540, 1640, 1740, 1840].map((y) => (
        <line key={y} x1="130" y1={y} x2="950" y2={y} stroke={INK} strokeWidth="4" opacity="0.25" />
      ))}

      {/* Open glowing laptop (left-of-center, screen below face line) */}
      <g transform="translate(300 1400)">
        <polygon points="-130,0 150,0 172,-20 -152,-20" fill="#C9D2DB" stroke={INK} strokeWidth="8" strokeLinejoin="round" />
        <polygon points="-124,-20 116,-20 96,-286 -104,-286" fill="#1B2430" stroke={INK} strokeWidth="10" strokeLinejoin="round" />
        <polygon points="-102,-38 94,-38 78,-268 -84,-268" fill="#0B211A" stroke="#2E7D4F" strokeWidth="5" strokeLinejoin="round" />
        {/* Glowing screen content: live chart + code lines */}
        <rect x="-74" y="-248" width="112" height="18" rx="5" fill="#2E7D4F" opacity={screenPulse} />
        <rect x="-74" y="-214" width="150" height="10" rx="4" fill="#5CE09A" opacity="0.8" />
        <rect x="-74" y="-192" width="112" height="10" rx="4" fill="#8FD9B6" opacity="0.55" />
        <rect x="-74" y="-170" width="132" height="10" rx="4" fill="#5CE09A" opacity="0.7" />
        <rect x="-74" y="-128" width="32" height="64" rx="4" fill="#2E7D4F" />
        <rect x="-30" y="-148" width="32" height="84" rx="4" fill="#3FA66A" />
        <rect x="14" y="-176" width="32" height="112" rx="4" fill="#5CE09A" />
        <polyline points="-58,-136 -14,-158 30,-190 78,-232" fill="none" stroke="#EAFBF2" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
      </g>

      {/* Stacked notebooks (right-of-center) */}
      <g transform="translate(720 1400)">
        <rect x="-104" y="-44" width="208" height="44" rx="8" fill="#B9472F" stroke={INK} strokeWidth="8" />
        <rect x="-92" y="-82" width="184" height="40" rx="8" fill="#2C7A7B" stroke={INK} strokeWidth="8" />
        <rect x="-80" y="-116" width="160" height="36" rx="8" fill="#F2B33D" stroke={INK} strokeWidth="8" />
        {[-96, -70].map((x, i) => (
          <line key={x} x1={x} y1="-104" x2={x + 70} y2="-104" stroke={INK} strokeWidth="4" opacity={i === 0 ? 0.55 : 0.4} />
        ))}
        <line x1="-100" y1="-66" x2="-30" y2="-66" stroke="#F4E4C1" strokeWidth="5" strokeLinecap="round" opacity="0.7" />
      </g>

      {/* Steaming chai/coffee mug */}
      <g transform="translate(560 1400)">
        <path
          d={`M -14 -58 q 8 -12 0 -26 M 12 -58 q 8 -12 0 -26`}
          fill="none"
          stroke="#FFFDF7"
          strokeWidth="5"
          strokeLinecap="round"
          opacity="0.6"
          transform={`translate(0 ${steam})`}
        />
        <path d="M -30 0 L 30 0 L 23 -52 L -23 -52 Z" fill="#F08A3C" stroke={INK} strokeWidth="8" strokeLinejoin="round" />
        <ellipse cx="0" cy="-54" rx="23" ry="6" fill="#5B2E20" stroke={INK} strokeWidth="4" />
        <path d="M 28 -40 q 20 6 12 22" fill="none" stroke={INK} strokeWidth="7" strokeLinecap="round" />
        <line x1="-14" y1="-22" x2="14" y2="-22" stroke={INK} strokeWidth="5" strokeLinecap="round" opacity="0.55" />
      </g>

      {/* Warm desk lamp (far right, aimed left across desk) */}
      <g transform="translate(950 1400)">
        <rect x="-28" y="-22" width="96" height="22" rx="9" fill="#2C7A7B" stroke={INK} strokeWidth="8" />
        <line x1="20" y1="-22" x2="20" y2="-196" stroke={INK} strokeWidth="10" strokeLinecap="round" />
        <line x1="20" y1="-196" x2="-74" y2="-250" stroke={INK} strokeWidth="10" strokeLinecap="round" />
        <polygon points="-98,-268 -42,-236 -82,-190 -142,-222" fill="#2C7A7B" stroke={INK} strokeWidth="8" strokeLinejoin="round" />
        <ellipse cx="-112" cy="-204" rx="44" ry="12" fill="#FFD166" opacity="0.92" transform="rotate(38 -112 -204)" />
      </g>
    </svg>
  );
};
