/**
 * PropMacro — full-frame animated close-ups of the five coded props:
 *   appraisal_5pct      the "5%" appraisal sheet + circling red highlight
 *   white_envelope_drop the wax-sealed white envelope spring-dropping onto
 *                        the mahogany desk
 *   offer_letter_40pct  rival "+40%" letter with an animated green circle
 *   calendar_3days      "3 DAYS" calendar grid with red-circled deadline
 *   dustbin_teaser      file sailing into a dustbin + LAW #9 teaser
 *
 * Every macro: punchy spring entry, deterministic frame-driven highlights
 * (stroke-dash draw-ons, bobbing arrows), zero filters.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { CardBackdrop } from "../sets/CardBackdrop";
import { INK } from "../spec";
import type { ChupBackdrop, ChupPropMacro } from "../types";

export interface PropMacroProps {
  kind: ChupPropMacro;
  backdrop: ChupBackdrop;
  frame: number;
  beatLocalFrame: number;
  beatFrames: number;
}

/** 0..1 draw-on progress for a highlight stroke starting `delay` frames in. */
function drawOn(local: number, delay: number, span: number): number {
  return Math.max(0, Math.min(1, (local - delay) / span));
}

const Caption: React.FC<{ text: string; top: number; color?: string }> = ({ text, top, color = "#FFFDF7" }) => (
  <div
    style={{
      position: "absolute",
      top: `${top}%`,
      width: "100%",
      textAlign: "center",
      fontFamily: "BebasNeue, Poppins, sans-serif",
      fontSize: 84,
      letterSpacing: 4,
      color,
      WebkitTextStroke: `3px ${INK}`,
    }}
  >
    {text}
  </div>
);

export const PropMacro: React.FC<PropMacroProps> = ({ kind, backdrop, frame, beatLocalFrame, beatFrames }) => {
  const { fps } = useVideoConfig();

  // Shared punchy entry springs.
  const pop = spring({
    frame: Math.max(0, beatLocalFrame),
    fps,
    config: { damping: 11, stiffness: 180, mass: 0.7 },
  });
  const popScale = 0.7 + 0.3 * Math.min(1.1, pop);

  // Envelope drop: falls from above with a bouncy landing.
  const drop = spring({
    frame: Math.max(0, beatLocalFrame - 4),
    fps,
    config: { damping: 9, stiffness: 130, mass: 0.9 },
  });
  const dropY = -900 * (1 - Math.min(1.06, drop));
  const landed = beatLocalFrame > 22;

  // Calendar cells pop in sequence.
  const cellPop = (i: number) =>
    spring({
      frame: Math.max(0, beatLocalFrame - 6 - i * 2),
      fps,
      config: { damping: 12, stiffness: 220, mass: 0.5 },
    });

  // Dustbin file arc.
  const tossT = Math.max(0, Math.min(1, (beatLocalFrame - 8) / 26));

  const body = () => {
    switch (kind) {
      case "appraisal_5pct": {
        const circle = drawOn(beatLocalFrame, 18, 20);
        const wiggle = landed2(beatLocalFrame) * Math.sin(beatLocalFrame / 4) * 1.4;
        return (
          <g transform={`translate(540 900) rotate(${(-4 + wiggle).toFixed(2)}) scale(${popScale.toFixed(3)}) translate(-540 -900)`}>
            {/* Sheet */}
            <rect x="270" y="470" width="540" height="760" rx="18" fill={INK} transform="translate(18 20)" />
            <rect x="270" y="470" width="540" height="760" rx="18" fill="#FFFDF7" stroke={INK} strokeWidth="14" />
            <rect x="320" y="530" width="300" height="52" rx="10" fill="#B9472F" stroke={INK} strokeWidth="8" />
            {[640, 700, 760].map((y, i) => (
              <line key={i} x1="320" y1={y} x2={760 - i * 70} y2={y} stroke={INK} strokeWidth="12" strokeLinecap="round" opacity="0.75" />
            ))}
            {/* Giant 5% */}
            <text x="540" y="1000" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="260" fill="#B9472F" stroke={INK} strokeWidth="6">
              5%
            </text>
            {/* Animated highlight circle (dash draw-on) */}
            <ellipse
              cx="540"
              cy="930"
              rx="230"
              ry="150"
              fill="none"
              stroke="#D64535"
              strokeWidth="14"
              strokeLinecap="round"
              strokeDasharray={1240}
              strokeDashoffset={1240 * (1 - circle)}
              transform="rotate(-8 540 930)"
            />
            {/* Pointing arrow */}
            {circle >= 1 && (
              <g transform={`translate(${(830 + Math.sin(beatLocalFrame / 5) * 8).toFixed(1)} 1130) rotate(28)`}>
                <line x1="0" y1="0" x2="120" y2="90" stroke="#FFD166" strokeWidth="16" strokeLinecap="round" />
                <polygon points="120,90 84,86 108,58" fill="#FFD166" stroke={INK} strokeWidth="4" />
              </g>
            )}
          </g>
        );
      }

      case "white_envelope_drop": {
        return (
          <g>
            {/* Desk surface */}
            <rect x="0" y="1180" width="1080" height="120" fill="#6B3A2A" stroke={INK} strokeWidth="12" />
            <rect x="0" y="1300" width="1080" height="620" fill="#54291D" />
            <line x1="0" y1="1300" x2="1080" y2="1300" stroke={INK} strokeWidth="10" />
            {/* Landing shock lines */}
            {landed && (
              <g stroke="#FFD166" strokeWidth="12" strokeLinecap="round" opacity={Math.max(0, 1 - (beatLocalFrame - 22) / 16)}>
                <line x1="290" y1="1150" x2="240" y2="1100" />
                <line x1="540" y1="1130" x2="540" y2="1064" />
                <line x1="790" y1="1150" x2="840" y2="1100" />
              </g>
            )}
            {/* Envelope */}
            <g transform={`translate(540 ${(940 + dropY).toFixed(1)}) rotate(${(-5 + dropY * -0.004).toFixed(2)}) scale(${popScale.toFixed(3)})`}>
              <rect x="-280" y="-170" width="560" height="340" rx="20" fill={INK} transform="translate(16 18)" />
              <rect x="-280" y="-170" width="560" height="340" rx="20" fill="#F3E5C3" stroke={INK} strokeWidth="14" />
              <path d="M -272 -160 L 0 60 L 272 -160" fill="none" stroke={INK} strokeWidth="12" strokeLinecap="round" />
              <rect x="196" y="-146" width="66" height="84" rx="8" fill="#2C7A7B" stroke={INK} strokeWidth="8" />
              <line x1="-220" y1="110" x2="-40" y2="110" stroke={INK} strokeWidth="10" strokeLinecap="round" opacity="0.7" />
              <line x1="-220" y1="150" x2="-100" y2="150" stroke={INK} strokeWidth="10" strokeLinecap="round" opacity="0.5" />
              {/* Wax seal */}
              <circle cx="0" cy="70" r="52" fill="#B9472F" stroke={INK} strokeWidth="10" />
              <circle cx="0" cy="70" r="22" fill="#F2B33D" stroke={INK} strokeWidth="5" />
            </g>
          </g>
        );
      }

      case "offer_letter_40pct": {
        const circle = drawOn(beatLocalFrame, 16, 22);
        // Detailed angled marker/fountain pen whose nib traces the green
        // circle: tip rides the ellipse perimeter as the dash draws on.
        const theta = -Math.PI / 2 + circle * Math.PI * 2;
        const ex = 220 * Math.cos(theta);
        const ey = 110 * Math.sin(theta);
        // Rotate the pen point into the circle's -6deg frame.
        const cosR = Math.cos((-6 * Math.PI) / 180);
        const sinR = Math.sin((-6 * Math.PI) / 180);
        const penX = 540 + ex * cosR - ey * sinR;
        const penY = 940 + ex * sinR + ey * cosR;
        const penAngle = (theta * 180) / Math.PI + 90; // radial-outward hold
        const penBob = circle >= 1 ? Math.sin(beatLocalFrame / 6) * 3 : 0;
        return (
          <g transform={`translate(540 900) rotate(3) scale(${popScale.toFixed(3)}) translate(-540 -900)`}>
            <rect x="280" y="440" width="520" height="720" rx="18" fill={INK} transform="translate(18 20)" />
            <rect x="280" y="440" width="520" height="720" rx="18" fill="#2B4C7E" stroke={INK} strokeWidth="14" />
            <rect x="304" y="464" width="472" height="672" rx="10" fill="none" stroke="#D9A86A" strokeWidth="7" />
            <rect x="350" y="520" width="380" height="60" rx="10" fill="#D9A86A" stroke={INK} strokeWidth="7" />
            {[640, 700, 760].map((y, i) => (
              <line key={i} x1="350" y1={y} x2={730 - i * 60} y2={y} stroke="#F4E4C1" strokeWidth="11" strokeLinecap="round" opacity="0.85" />
            ))}
            <rect x="390" y="880" width="300" height="120" rx="24" fill="#D9A86A" stroke={INK} strokeWidth="10" />
            <text x="540" y="968" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="96" fill={INK}>
              +40%
            </text>
            {/* Animated green highlight circle (drawn by the pen nib) */}
            <ellipse
              cx="540"
              cy="940"
              rx="220"
              ry="110"
              fill="none"
              stroke="#3FA66A"
              strokeWidth="14"
              strokeLinecap="round"
              strokeDasharray={1080}
              strokeDashoffset={1080 * (1 - circle)}
              transform="rotate(-6 540 940)"
            />
            {/* Fountain/marker pen: tapered nib, silver section, navy barrel,
                gold band + silver clip. Tip sits exactly at (0,0). */}
            <g transform={`translate(${penX.toFixed(1)} ${(penY + penBob).toFixed(1)}) rotate(${penAngle.toFixed(1)})`}>
              {/* Tapered nib */}
              <polygon points="0,0 -9,-34 9,-34" fill="#E8D9C0" stroke={INK} strokeWidth="5" strokeLinejoin="round" />
              <line x1="0" y1="-4" x2="0" y2="-26" stroke={INK} strokeWidth="3.5" />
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
          </g>
        );
      }

      case "calendar_3days": {
        // Proper uniform 7-column mini calendar: MON-SUN header, equal square
        // boxes 1-14. TODAY = 10 (gold), days 11-12 ticked, bold red deadline
        // ring + DEADLINE pin directly on date 13 (3 DIN DOOR).
        const TODAY = 10;
        const TICKED = [11, 12];
        const DEADLINE = 13;
        const GRID_X0 = 104;
        const CELL = 116;
        const GAP = 10;
        const ROW_Y = [620, 764];
        const cellCX = (i: number) => GRID_X0 + (i % 7) * (CELL + GAP) + CELL / 2;
        const cellCY = (i: number) => ROW_Y[Math.floor(i / 7)];
        const ring = drawOn(beatLocalFrame, 30, 16);
        const pinDrop = Math.min(1.1, spring({
          frame: Math.max(0, beatLocalFrame - 34),
          fps,
          config: { damping: 11, stiffness: 210, mass: 0.6 },
        }));
        const dlIdx = DEADLINE - 1;
        const dlX = cellCX(dlIdx);
        const dlY = cellCY(dlIdx);

        return (
          <g>
            {/* Calendar header */}
            <g transform={`translate(540 380) scale(${popScale.toFixed(3)})`}>
              <rect x="-330" y="-70" width="660" height="130" rx="16" fill="#F4E4C1" stroke={INK} strokeWidth="12" />
              <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="88" fill={INK} letterSpacing="4">
                CLIENT DEADLINE
              </text>
            </g>

            {/* MON-SUN weekday header row */}
            {["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"].map((d, i) => (
              <text
                key={d}
                x={GRID_X0 + i * (CELL + GAP) + CELL / 2}
                y={510}
                textAnchor="middle"
                fontFamily="Poppins, sans-serif"
                fontWeight={800}
                fontSize="34"
                fill="#FFFDF7"
                stroke={INK}
                strokeWidth="4"
                paintOrder="stroke"
                letterSpacing="1"
              >
                {d}
              </text>
            ))}

            {/* Uniform date boxes 1-14 */}
            {Array.from({ length: 14 }, (_, i) => {
              const day = i + 1;
              const isToday = day === TODAY;
              const isTicked = TICKED.includes(day);
              const isDeadline = day === DEADLINE;
              const p = Math.min(1.1, cellPop(i));
              return (
                <g key={i} transform={`translate(${cellCX(i)} ${cellCY(i)}) scale(${p.toFixed(3)})`}>
                  <rect
                    x={-CELL / 2}
                    y={-CELL / 2}
                    width={CELL}
                    height={CELL}
                    rx={12}
                    fill={isToday ? "#FFD166" : isDeadline ? "#B9472F" : "#FFFDF7"}
                    stroke={INK}
                    strokeWidth="7"
                  />
                  <text
                    x="0"
                    y={isToday || isDeadline ? 8 : 22}
                    textAnchor="middle"
                    fontFamily="BebasNeue, Poppins, sans-serif"
                    fontSize="58"
                    fill={isDeadline ? "#FFFDF7" : INK}
                  >
                    {day}
                  </text>
                  {isToday && (
                    <text x="0" y="40" textAnchor="middle" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="20" fill={INK} letterSpacing="1">
                      TODAY
                    </text>
                  )}
                  {isTicked && (
                    <g>
                      <circle cx={CELL / 2 - 20} cy={-CELL / 2 + 20} r="12" fill="#3F7D5A" stroke={INK} strokeWidth="4" />
                      <path d={`M ${CELL / 2 - 26} ${-CELL / 2 + 20} l 5 5 l 9 -10`} fill="none" stroke="#FFFDF7" strokeWidth="4" strokeLinecap="round" />
                    </g>
                  )}
                </g>
              );
            })}

            {/* Bold red deadline ring drawn directly on date 13 */}
            <ellipse
              cx={dlX}
              cy={dlY}
              rx={CELL / 2 + 16}
              ry={CELL / 2 + 14}
              fill="none"
              stroke="#FF3B2F"
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={430}
              strokeDashoffset={430 * (1 - ring)}
            />

            {/* DEADLINE marker pin dropping onto date 13 */}
            {pinDrop > 0 && (
              <g transform={`translate(${dlX + 46} ${dlY - 70 - 90 * (1 - Math.min(1, pinDrop))}) scale(${Math.max(0.001, pinDrop).toFixed(3)})`}>
                <line x1="0" y1="34" x2="0" y2="86" stroke={INK} strokeWidth="7" strokeLinecap="round" />
                <circle cx="0" cy="14" r="30" fill="#D64535" stroke={INK} strokeWidth="8" />
                <circle cx="-9" cy="4" r="8" fill="#FF8A7A" opacity="0.9" />
                <rect x="-96" y="-52" width="192" height="52" rx="10" fill="#D64535" stroke={INK} strokeWidth="7" />
                <text x="0" y="-14" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="40" fill="#FFFDF7" letterSpacing="3">
                  DEADLINE
                </text>
              </g>
            )}
          </g>
        );
      }

      case "dustbin_teaser":
      default: {
        const t = tossT;
        const fx = 220 + t * 560;
        const fy = 620 + Math.sin(Math.PI * t) * -180 + t * 380;
        const fr = t * 540;
        return (
          <g>
            {/* Dustbin */}
            <g transform={`translate(800 1180) scale(${popScale.toFixed(3)})`}>
              <path d="M -130 -60 L 130 -60 L 96 260 L -96 260 Z" fill="#4A5560" stroke={INK} strokeWidth="14" strokeLinejoin="round" />
              {[-70, 0, 70].map((x) => (
                <line key={x} x1={x} y1="-30" x2={x * 0.75} y2="230" stroke={INK} strokeWidth="8" opacity="0.6" />
              ))}
              <rect x="-150" y="-104" width="300" height="46" rx="14" fill="#5C6874" stroke={INK} strokeWidth="12" />
              <rect x="-40" y="-134" width="80" height="30" rx="12" fill="#5C6874" stroke={INK} strokeWidth="10" />
            </g>
            {/* Tossed file */}
            {t > 0 && t < 1.02 && (
              <g transform={`translate(${fx.toFixed(1)} ${fy.toFixed(1)}) rotate(${fr.toFixed(1)})`}>
                <rect x="-70" y="-90" width="140" height="180" rx="10" fill="#FFFDF7" stroke={INK} strokeWidth="10" />
                <rect x="-52" y="-70" width="104" height="22" rx="6" fill="#8A7A5C" />
                {[-24, 4, 32].map((y) => (
                  <line key={y} x1="-52" y1={y} x2="52" y2={y} stroke={INK} strokeWidth="8" strokeLinecap="round" opacity="0.7" />
                ))}
              </g>
            )}
            {/* Giant teaser question mark */}
            <g transform={`translate(320 640) scale(${popScale.toFixed(3)}) rotate(-8)`}>
              <text x="0" y="90" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="330" fill="#FFD166" stroke={INK} strokeWidth="10">
                ?
              </text>
            </g>
          </g>
        );
      }
    }
  };

  const captionText: Record<ChupPropMacro, { text: string; top: number; color?: string }> = {
    appraisal_5pct: { text: "SIRF 5% HIKE", top: 12, color: "#FFD166" },
    white_envelope_drop: { text: "EK SAFED LIFAFA", top: 12 },
    offer_letter_40pct: { text: "RIVAL OFFER: +40%", top: 12, color: "#5CE09A" },
    calendar_3days: { text: "3 DIN DOOR", top: 84, color: "#FFD166" },
    dustbin_teaser: { text: "LAW #9 ...", top: 84, color: "#FFD166" },
  };
  const cap = captionText[kind];

  return (
    <CardBackdrop color={backdrop} frame={frame}>
      <svg viewBox="0 0 1080 1920" width="1080" height="1920" style={{ position: "absolute", inset: 0, display: "block" }}>
        {body()}
      </svg>
      <foreignObject x="0" y="0" width="1080" height="1920">
        <div style={{ width: 1080, height: 1920, position: "relative" }}>
          <Caption text={cap.text} top={cap.top} color={cap.color} />
        </div>
      </foreignObject>
    </CardBackdrop>
  );
};

/** Small helper: settled flag used by the appraisal wiggle. */
function landed2(local: number): number {
  return local > 18 ? 1 : 0;
}
