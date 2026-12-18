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
            {/* Animated green highlight circle */}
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
            {circle >= 1 && (
              <g transform={`translate(${(810 + Math.sin(beatLocalFrame / 5) * 8).toFixed(1)} 1080) rotate(24)`}>
                <line x1="0" y1="0" x2="110" y2="84" stroke="#5CE09A" strokeWidth="16" strokeLinecap="round" />
                <polygon points="110,84 76,80 98,52" fill="#5CE09A" stroke={INK} strokeWidth="4" />
              </g>
            )}
          </g>
        );
      }

      case "calendar_3days": {
        const circled = [3, 4, 5];
        const ring = drawOn(beatLocalFrame, 26, 18);
        return (
          <g>
            {Array.from({ length: 21 }, (_, i) => {
              const col = i % 7;
              const row = Math.floor(i / 7);
              const day = i + 1;
              const hit = circled.includes(day);
              const p = Math.min(1.1, cellPop(i));
              const cx = 190 + col * 118;
              const cy = 560 + row * 150;
              return (
                <g key={i} transform={`translate(${cx} ${cy}) scale(${p.toFixed(3)})`}>
                  <rect x="-52" y="-62" width="104" height="124" rx="14" fill={hit ? "#B9472F" : "#FFFDF7"} stroke={INK} strokeWidth="8" />
                  <text x="0" y="22" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="64" fill={hit ? "#FFFDF7" : INK}>
                    {day}
                  </text>
                </g>
              );
            })}
            {/* Red ring around the 3 deadline days */}
            <ellipse
              cx={190 + 3 * 118}
              cy={560 + 150}
              rx="250"
              ry="120"
              fill="none"
              stroke="#D64535"
              strokeWidth="14"
              strokeLinecap="round"
              strokeDasharray={1200}
              strokeDashoffset={1200 * (1 - ring)}
              transform="rotate(-4 546 710)"
            />
            {/* Calendar header */}
            <g transform={`translate(540 400) scale(${popScale.toFixed(3)})`}>
              <rect x="-330" y="-70" width="660" height="130" rx="16" fill="#F4E4C1" stroke={INK} strokeWidth="12" />
              <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="88" fill={INK} letterSpacing="4">
                CLIENT DEADLINE
              </text>
            </g>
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
