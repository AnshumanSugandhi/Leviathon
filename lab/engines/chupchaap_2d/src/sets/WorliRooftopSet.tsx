/**
 * WorliRooftopSet — golden-hour Worli Sea Link rooftop (1080x1920 SVG).
 *
 * Sunset gradient sky, cable-stayed bridge pylons + cable fans across the
 * band, warm string-light swags, glass railing, and a small chai table.
 * Top 20% (y < 384) stays clear of dressing so tags/bubbles never collide.
 * Flat fills + cheap linear gradients only — no filters.
 */
import React from "react";
import { INK } from "../spec";

export const WorliRooftopSet: React.FC<{ frame: number }> = ({ frame }) => {
  // String-light bulbs twinkle deterministically.
  const bulbs: Array<{ x: number; y: number }> = [];
  for (let swag = 0; swag < 2; swag++) {
    const x0 = swag === 0 ? 40 : 560;
    const x1 = swag === 0 ? 560 : 1060;
    const sag = 90 + swag * 26;
    for (let i = 0; i <= 8; i++) {
      const t = i / 8;
      const x = x0 + (x1 - x0) * t;
      const y = 420 + swag * 34 + Math.sin(Math.PI * t) * sag;
      bulbs.push({ x, y });
    }
  }
  // Slow sea shimmer line offset.
  const shimmer = Math.sin(frame / 26) * 26;

  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block" }}
    >
      <defs>
        <linearGradient id="wr-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#F2B33D" />
          <stop offset="0.42" stopColor="#F08A3C" />
          <stop offset="0.75" stopColor="#E07A6B" />
          <stop offset="1" stopColor="#B0607A" />
        </linearGradient>
        <linearGradient id="wr-sea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#7A5580" />
          <stop offset="1" stopColor="#4A3560" />
        </linearGradient>
        <linearGradient id="wr-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8A5A44" />
          <stop offset="1" stopColor="#6E4433" />
        </linearGradient>
      </defs>

      {/* Sky */}
      <rect x="0" y="0" width="1080" height="1240" fill="url(#wr-sky)" />
      {/* Sun */}
      <circle cx="760" cy="880" r="98" fill="#FFE9B0" />
      <circle cx="760" cy="880" r="130" fill="#FFE9B0" opacity="0.28" />
      {/* Distant city silhouette */}
      <g fill="#8A4B6E" opacity="0.85">
        <rect x="0" y="1020" width="90" height="120" />
        <rect x="100" y="980" width="60" height="160" />
        <rect x="170" y="1040" width="110" height="100" />
        <rect x="880" y="1000" width="70" height="140" />
        <rect x="960" y="1040" width="120" height="100" />
      </g>

      {/* Sea */}
      <rect x="0" y="1140" width="1080" height="260" fill="url(#wr-sea)" />
      {/* Sun reflection shimmer */}
      <g stroke="#FFD166" strokeLinecap="round" opacity="0.65">
        <line x1={700 + shimmer} y1="1180" x2={820 + shimmer} y2="1180" strokeWidth="8" />
        <line x1={720 - shimmer} y1="1220" x2={800 - shimmer} y2="1220" strokeWidth="6" />
        <line x1={740 + shimmer * 0.6} y1="1260" x2={790 + shimmer * 0.6} y2="1260" strokeWidth="5" />
      </g>

      {/* Worli Sea Link: deck + two A-pylons + cable fans */}
      <g>
        <rect x="0" y="1120" width="1080" height="26" fill="#3A2C48" />
        <line x1="0" y1="1120" x2="1080" y2="1120" stroke={INK} strokeWidth="6" />
        {[280, 800].map((px, pi) => (
          <g key={pi}>
            {/* A-shaped pylon */}
            <polygon
              points={`${px - 46},1146 ${px - 14},760 ${px + 14},760 ${px + 46},1146`}
              fill="#4A3560"
              stroke={INK}
              strokeWidth="8"
            />
            <rect x={px - 30} y={900} width="60" height="18" fill="#3A2C48" stroke={INK} strokeWidth="5" />
            {/* Cable fans */}
            <g stroke="#2B2647" strokeWidth="4" opacity="0.9">
              {[-1, 1].map((side) =>
                [0, 1, 2, 3, 4, 5].map((k) => (
                  <line
                    key={`${side}-${k}`}
                    x1={px + side * 10}
                    y1={772 + k * 12}
                    x2={px + side * (60 + k * 42)}
                    y2={1122}
                  />
                ))
              )}
            </g>
          </g>
        ))}
        {/* Pylon beacons */}
        <circle cx="280" cy="752" r="9" fill="#D64535" />
        <circle cx="800" cy="752" r="9" fill="#D64535" />
      </g>

      {/* Rooftop floor */}
      <rect x="0" y="1400" width="1080" height="520" fill="url(#wr-floor)" />
      <line x1="0" y1="1400" x2="1080" y2="1400" stroke={INK} strokeWidth="10" />
      {[220, 440, 660, 880].map((x) => (
        <line key={x} x1={x} y1="1400" x2={x - 50} y2="1920" stroke={INK} strokeWidth="4" opacity="0.25" />
      ))}

      {/* Glass railing (translucent flat panels, no filters) */}
      <g>
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <rect key={i} x={20 + i * 178} y={1250} width="160" height="150" fill="#BFE3E0" opacity="0.16" stroke="#E8F4F0" strokeWidth="4" />
        ))}
        <line x1="0" y1="1250" x2="1080" y2="1250" stroke="#E8F4F0" strokeWidth="10" opacity="0.75" />
        {[20, 198, 376, 554, 732, 910, 1060].map((x) => (
          <line key={x} x1={x} y1="1250" x2={x} y2="1400" stroke="#E8F4F0" strokeWidth="6" opacity="0.6" />
        ))}
      </g>

      {/* Warm string lights (below the clear top 20%) */}
      <g>
        <path d="M 40 420 Q 300 540 560 454" fill="none" stroke={INK} strokeWidth="5" opacity="0.8" />
        <path d="M 560 454 Q 810 570 1060 488" fill="none" stroke={INK} strokeWidth="5" opacity="0.8" />
        {bulbs.map((b, i) => {
          const tw = 0.65 + 0.35 * Math.abs(Math.sin(frame / 18 + i * 1.7));
          return (
            <g key={i}>
              <circle cx={b.x} cy={b.y + 10} r="10" fill="#FFD166" opacity={tw} />
              <circle cx={b.x} cy={b.y + 10} r="17" fill="#FFD166" opacity={tw * 0.22} />
            </g>
          );
        })}
      </g>

      {/* Chai table (left) with two cutting chai glasses + steam */}
      <g transform="translate(190 1560)">
        <ellipse cx="0" cy="150" rx="120" ry="20" fill={INK} opacity="0.3" />
        <rect x="-14" y="0" width="28" height="140" fill="#54291D" stroke={INK} strokeWidth="8" />
        <ellipse cx="0" cy="0" rx="130" ry="34" fill="#6B3A2A" stroke={INK} strokeWidth="10" />
        <ellipse cx="0" cy="-8" rx="130" ry="30" fill="#7C4430" stroke={INK} strokeWidth="8" />
        {[-52, 40].map((cx, i) => (
          <g key={i} transform={`translate(${cx} -34)`}>
            <path d={`M -6 -34 q 5 -9 0 -18 M 8 -34 q 5 -9 0 -18`} fill="none" stroke="#FFFDF7" strokeWidth="4" strokeLinecap="round" opacity={0.5 + 0.3 * Math.sin(frame / 14 + i)} />
            <path d="M -16 -30 L 16 -30 L 12 2 Q 0 8 -12 2 Z" fill="#F08A3C" stroke={INK} strokeWidth="6" strokeLinejoin="round" />
            <ellipse cx="0" cy="8" rx="22" ry="6" fill="#FFFDF7" stroke={INK} strokeWidth="5" />
          </g>
        ))}
      </g>

      {/* A couple of potted plants framing the right edge */}
      <g transform="translate(950 1520)">
        <g stroke={INK} strokeWidth="8" fill="#3F7D5A">
          <path d="M 0 0 Q -50 -80 -24 -150 Q 6 -96 4 -16 Z" />
          <path d="M 6 -8 Q 56 -86 38 -160 Q 4 -100 0 -20 Z" />
        </g>
        <path d="M -44 0 L 44 0 L 32 78 L -32 78 Z" fill="#B9472F" stroke={INK} strokeWidth="9" strokeLinejoin="round" />
      </g>
    </svg>
  );
};
