/**
 * BoardroomSet — sleek coded 2D glass conference room (1080x1920 SVG),
 * reusable across episodes. Two layers so characters stage naturally:
 *
 *   BoardroomBackdrop — teal-slate glass conference wall, ceiling track
 *                       lights (kept above the top tag safe zone), and a
 *                       large wall-mounted presentation screen whose content
 *                       switches with `screen`:
 *                         "boss_slides_x"    dull red-crossed bar slides
 *                         "bunty_live_demo"  glowing green live dashboard
 *   BoardroomTable    — foreground long dark-walnut conference table rendered
 *                       IN FRONT of lower torsos, with sleek laptop, coffee
 *                       cups and a leather contract folder on top.
 *
 * Pure SVG: flat fills + cheap gradients only — ZERO filters/blur.
 */
import React from "react";
import { INK } from "../spec";
import type { ChupBoardroomScreen } from "../types";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export interface BoardroomBackdropProps {
  frame: number;
  /** Frames since the active beat started (drives live-demo chart growth). */
  localFrame?: number;
  screen?: ChupBoardroomScreen;
}

export const BoardroomBackdrop: React.FC<BoardroomBackdropProps> = ({
  frame,
  localFrame = 0,
  screen = "boss_slides_x",
}) => {
  const livePulse = 0.55 + 0.45 * Math.abs(Math.sin(frame / 7));
  const grow = clamp01(0.28 + localFrame / 46);
  const bars = [120, 168, 212, 262, 316].map((h, i) => ({
    h: h * clamp01(grow - i * 0.05) + 18,
    x: 214 + i * 70,
    w: 48,
  }));
  const trendPoints = bars
    .map((b, i) => `${b.x + b.w / 2},${850 - b.h - 12 - i * 4}`)
    .join(" ");

  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block" }}
    >
      <defs>
        <linearGradient id="br-wall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#234A54" />
          <stop offset="0.5" stopColor="#1A3A44" />
          <stop offset="1" stopColor="#122933" />
        </linearGradient>
        <linearGradient id="br-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#14303A" />
          <stop offset="1" stopColor="#0C1C24" />
        </linearGradient>
        <linearGradient id="br-glass" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7FD6D6" stopOpacity="0.14" />
          <stop offset="1" stopColor="#7FD6D6" stopOpacity="0.03" />
        </linearGradient>
        <linearGradient id="br-screen" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#101A22" />
          <stop offset="1" stopColor="#0A1118" />
        </linearGradient>
        <radialGradient id="br-ambient" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#7FD6D6" stopOpacity="0.16" />
          <stop offset="1" stopColor="#7FD6D6" stopOpacity="0" />
        </radialGradient>
        <clipPath id="br-screen-clip">
          <rect x="136" y="446" width="808" height="528" rx="10" />
        </clipPath>
      </defs>

      {/* Glass conference wall */}
      <rect x="0" y="0" width="1080" height="1920" fill="url(#br-wall)" />

      {/* Glass partition sheen panels + mullions */}
      <rect x="0" y="150" width="86" height="1240" fill="url(#br-glass)" />
      <rect x="994" y="150" width="86" height="1240" fill="url(#br-glass)" />
      <polygon points="120,150 230,150 150,1390 40,1390" fill="#BFE3E0" opacity="0.05" />
      <polygon points="850,150 930,150 1010,1390 930,1390" fill="#BFE3E0" opacity="0.06" />
      {[86, 994].map((x) => (
        <line key={x} x1={x} y1="150" x2={x} y2="1390" stroke={INK} strokeWidth="8" opacity="0.55" />
      ))}
      <line x1="0" y1="150" x2="1080" y2="150" stroke={INK} strokeWidth="8" opacity="0.5" />

      {/* Ceiling band + track lights (kept high, clear of top tags at 20-30%) */}
      <rect x="0" y="0" width="1080" height="112" fill="#0D2028" />
      <line x1="0" y1="112" x2="1080" y2="112" stroke={INK} strokeWidth="8" opacity="0.65" />
      <rect x="120" y="70" width="840" height="14" rx="7" fill={INK} />
      {[220, 420, 620, 820].map((lx) => (
        <g key={lx} transform={`translate(${lx} 0)`}>
          <rect x="-9" y="60" width="18" height="26" fill={INK} />
          <rect x="-30" y="86" width="60" height="24" rx="9" fill="#23414B" stroke={INK} strokeWidth="6" />
          <rect x="-21" y="108" width="42" height="7" rx="3" fill="#FFD166" opacity="0.9" />
          <ellipse cx="0" cy="142" rx="34" ry="12" fill="#FFD166" opacity="0.14" />
        </g>
      ))}

      {/* Ambient teal wash around the presentation wall */}
      <ellipse cx="540" cy="760" rx="560" ry="420" fill="url(#br-ambient)" />

      {/* Presentation screen frame */}
      <rect x="106" y="416" width="868" height="588" rx="22" fill="#0A1319" stroke={INK} strokeWidth="14" />
      <rect x="136" y="446" width="808" height="528" rx="10" fill="url(#br-screen)" stroke="#2E4B56" strokeWidth="5" />
      {/* Wall bracket / led strip under screen */}
      <rect x="300" y="1018" width="480" height="16" rx="8" fill="#0C1C24" stroke={INK} strokeWidth="6" />

      <g clipPath="url(#br-screen-clip)">
        {screen === "bunty_live_demo" ? (
          <>
            {/* ---- LIVE APP DASHBOARD (Bunty's demo) ---- */}
            <rect x="136" y="446" width="808" height="528" fill="#0B1F1A" />
            {/* Top status bar */}
            <rect x="136" y="446" width="808" height="72" fill="#103A2C" />
            <line x1="136" y1="518" x2="944" y2="518" stroke="#2E7D4F" strokeWidth="4" />
            <circle cx="180" cy="482" r="15" fill="#5CE09A" opacity={0.3 + 0.4 * livePulse} />
            <circle cx="180" cy="482" r="9" fill="#5CE09A" />
            <text x="204" y="497" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="42" fill="#5CE09A" letterSpacing="3">
              LIVE DEMO
            </text>
            <text x="918" y="495" textAnchor="end" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="22" fill="#8FD9B6" letterSpacing="1">
              BUNTY.APP
            </text>

            {/* Chart panel */}
            <rect x="160" y="540" width="424" height="410" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
            {[640, 720, 800].map((gy) => (
              <line key={gy} x1="186" y1={gy} x2="558" y2={gy} stroke="#1E4A3A" strokeWidth="3" strokeDasharray="10 10" />
            ))}
            <line x1="186" y1="850" x2="558" y2="850" stroke="#3FA66A" strokeWidth="5" />
            {bars.map((b, i) => (
              <rect
                key={i}
                x={b.x}
                y={850 - b.h}
                width={b.w}
                height={b.h}
                rx="6"
                fill={i % 2 === 0 ? "#3FA66A" : "#5CE09A"}
                stroke={INK}
                strokeWidth="4"
              />
            ))}
            <polyline
              points={trendPoints}
              fill="none"
              stroke="#EAFBF2"
              strokeWidth="7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <text x="184" y="580" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="22" fill="#8FD9B6" letterSpacing="2">
              LIVE TRACTION
            </text>

            {/* Metric tiles */}
            {[
              { y: 540, big: "2.4K USERS", small: "LIVE TRAFFIC" },
              { y: 678, big: "0.8s LOAD", small: "CLIENT FLOW" },
              { y: 816, big: "100% UPTIME", small: "DEMO READY" },
            ].map((tile, i) => (
              <g key={i}>
                <rect x="608" y={tile.y} width="316" height="118" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
                <rect x="626" y={tile.y + 16} width="64" height="26" rx="7" fill={i === 2 ? "#5CE09A" : "#2E7D4F"} />
                <text x="626" y={tile.y + 88} fontFamily="BebasNeue, Poppins, sans-serif" fontSize="46" fill="#EAFBF2" letterSpacing="2">
                  {tile.big}
                </text>
                <text x="908" y={tile.y + 36} textAnchor="end" fontFamily="Poppins, sans-serif" fontWeight={700} fontSize="18" fill="#8FD9B6" letterSpacing="1">
                  {tile.small}
                </text>
              </g>
            ))}
          </>
        ) : (
          <>
            {/* ---- DULL BOSS SLIDES, RED-CROSSED ---- */}
            <rect x="136" y="446" width="808" height="528" fill="#2B3742" />
            <rect x="136" y="446" width="808" height="72" fill="#222D37" />
            <line x1="136" y1="518" x2="944" y2="518" stroke="#151E25" strokeWidth="4" />
            {["#8A959F", "#6F7B86", "#596773"].map((c, i) => (
              <circle key={i} cx={172 + i * 32} cy="482" r="9" fill={c} />
            ))}
            <text x="918" y="496" textAnchor="end" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="40" fill="#9AA7B4" letterSpacing="3">
              BOSS SLIDES
            </text>
            <text x="184" y="568" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="46" fill="#7D8994" letterSpacing="2">
              Q3 SYNERGY DECK
            </text>
            {/* Dull flat bars */}
            {[
              { x: 196, h: 170, c: "#596773" },
              { x: 336, h: 230, c: "#66727E" },
              { x: 476, h: 150, c: "#4E5B66" },
              { x: 616, h: 270, c: "#66727E" },
              { x: 756, h: 200, c: "#596773" },
            ].map((b, i) => (
              <rect key={i} x={b.x} y={900 - b.h} width={96} height={b.h} rx="6" fill={b.c} stroke="#151E25" strokeWidth="5" />
            ))}
            <line x1="174" y1="900" x2="900" y2="900" stroke="#151E25" strokeWidth="6" />
            {/* Dull slide bullet lines */}
            <rect x="660" y="556" width="230" height="16" rx="8" fill="#4E5B66" />
            <rect x="660" y="588" width="180" height="16" rx="8" fill="#44515B" />
            <rect x="660" y="620" width="204" height="16" rx="8" fill="#44515B" />
            {/* Bold red X crossing the whole deck */}
            <g strokeLinecap="round">
              <line x1="260" y1="590" x2="860" y2="900" stroke={INK} strokeWidth="42" />
              <line x1="860" y1="590" x2="260" y2="900" stroke={INK} strokeWidth="42" />
              <line x1="260" y1="590" x2="860" y2="900" stroke="#D64535" strokeWidth="24" />
              <line x1="860" y1="590" x2="260" y2="900" stroke="#D64535" strokeWidth="24" />
            </g>
            <text x="540" y="944" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="44" fill="#FF8A7A" letterSpacing="4">
              SLIDES BAND
            </text>
          </>
        )}
      </g>

      {/* Floor */}
      <rect x="0" y="1390" width="1080" height="530" fill="url(#br-floor)" />
      <line x1="0" y1="1390" x2="1080" y2="1390" stroke={INK} strokeWidth="9" opacity="0.65" />
      {[160, 380, 600, 820, 1020].map((x) => (
        <line key={x} x1={x} y1="1390" x2={x - 70} y2="1920" stroke={INK} strokeWidth="4" opacity="0.25" />
      ))}
      {/* Subtle teal floor reflection of the screen */}
      <rect x="300" y="1400" width="480" height="26" rx="13" fill="#7FD6D6" opacity="0.1" />
    </svg>
  );
};

/**
 * Foreground long dark-walnut conference table with sleek laptop, coffee
 * cups and a leather contract folder. Rendered IN FRONT of lower torsos.
 */
export const BoardroomTable: React.FC<{ frame?: number }> = ({ frame = 0 }) => {
  const steam = Math.sin(frame / 12) * 3;
  return (
    <svg
      viewBox="0 0 1080 1920"
      width="1080"
      height="1920"
      style={{ position: "absolute", inset: 0, display: "block", pointerEvents: "none" }}
    >
      <defs>
        <linearGradient id="br-table" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#4A2C1E" />
          <stop offset="0.25" stopColor="#35201A" />
          <stop offset="1" stopColor="#23140F" />
        </linearGradient>
      </defs>

      {/* Conference table top + front panel */}
      <rect x="30" y="1400" width="1020" height="58" rx="16" fill="url(#br-table)" stroke={INK} strokeWidth="12" />
      <rect x="42" y="1454" width="996" height="20" fill={INK} opacity="0.4" />
      <rect x="86" y="1472" width="908" height="448" rx="10" fill="#24150F" stroke={INK} strokeWidth="10" />
      <line x1="540" y1="1484" x2="540" y2="1904" stroke={INK} strokeWidth="5" opacity="0.35" />
      {/* Subtle wood grain */}
      {[1540, 1640, 1740, 1840].map((y) => (
        <line key={y} x1="130" y1={y} x2="950" y2={y} stroke={INK} strokeWidth="4" opacity="0.18" />
      ))}

      {/* Sleek laptop (left-of-center, small profile so it never blocks faces) */}
      <g transform="translate(360 1400)">
        <polygon points="-100,0 100,0 118,-18 -118,-18" fill="#C9D2DB" stroke={INK} strokeWidth="8" strokeLinejoin="round" />
        <polygon points="-92,-18 92,-18 78,-112 -78,-112" fill="#26303C" stroke={INK} strokeWidth="9" strokeLinejoin="round" />
        <polygon points="-74,-26 74,-26 64,-100 -64,-100" fill="#0F2A24" stroke="#2E7D4F" strokeWidth="4" strokeLinejoin="round" />
        {/* Tiny live dashboard on the laptop screen */}
        <circle cx="-48" cy="-82" r="5" fill="#5CE09A" />
        <rect x="-46" y="-56" width="14" height="24" fill="#3FA66A" />
        <rect x="-24" y="-64" width="14" height="32" fill="#5CE09A" />
        <rect x="-2" y="-72" width="14" height="40" fill="#3FA66A" />
        <polyline points="-46,-62 -24,-72 -2,-82 48,-90" fill="none" stroke="#EAFBF2" strokeWidth="4" strokeLinecap="round" />
      </g>

      {/* Coffee cup (left edge, low) */}
      <g transform="translate(128 1400)">
        <path d={`M -14 -26 q 6 -10 0 -20 M 10 -26 q 6 -10 0 -20`} fill="none" stroke="#FFFDF7" strokeWidth="4" strokeLinecap="round" opacity="0.55" transform={`translate(0 ${steam})`} />
        <path d="M -24 0 L 24 0 L 18 -40 L -18 -40 Z" fill="#F4E4C1" stroke={INK} strokeWidth="7" strokeLinejoin="round" />
        <ellipse cx="0" cy="-42" rx="18" ry="5" fill="#6B3A2A" stroke={INK} strokeWidth="4" />
        <path d="M 24 -30 q 16 4 10 16" fill="none" stroke={INK} strokeWidth="6" strokeLinecap="round" />
      </g>

      {/* Coffee cup (right-of-center) */}
      <g transform="translate(636 1400)">
        <path d={`M -12 -26 q 6 -10 0 -20 M 10 -26 q 6 -10 0 -20`} fill="none" stroke="#FFFDF7" strokeWidth="4" strokeLinecap="round" opacity="0.5" transform={`translate(0 ${-steam})`} />
        <path d="M -22 0 L 22 0 L 17 -38 L -17 -38 Z" fill="#2C7A7B" stroke={INK} strokeWidth="7" strokeLinejoin="round" />
        <ellipse cx="0" cy="-40" rx="17" ry="5" fill="#3A2018" stroke={INK} strokeWidth="4" />
        <path d="M -22 -28 q -16 4 -10 16" fill="none" stroke={INK} strokeWidth="6" strokeLinecap="round" />
      </g>

      {/* Dark leather contract folder flat on the table (far left balance) */}
      <g transform="translate(184 1414) rotate(-4)">
        <polygon points="-86,4 86,4 78,-14 -78,-14" fill="#3B1E28" stroke={INK} strokeWidth="7" strokeLinejoin="round" />
        <polygon points="-66,0 66,0 60,-11 -60,-11" fill="none" stroke="#D9A86A" strokeWidth="3" />
        <circle cx="0" cy="-6" r="9" fill="#D9A86A" stroke={INK} strokeWidth="3" />
      </g>
    </svg>
  );
};
