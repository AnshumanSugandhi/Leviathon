/**
 * PropMacro — full-frame animated close-ups of coded props.
 *
 * Law #8 macros (hardcoded art):
 *   appraisal_5pct      the "5%" appraisal sheet + circling red highlight
 *                        traced by the detailed fountain pen
 *   white_envelope_drop the wax-sealed white envelope spring-dropping onto
 *                        the mahogany desk
 *   offer_letter_40pct  rival "+40%" letter with an animated green circle
 *                        traced by the fountain pen
 *   calendar_3days      "3 DAYS" calendar grid with red-circled deadline
 *   dustbin_teaser      file sailing into a dustbin + LAW #9 teaser
 *
 * Generic reusable macros (text/labels from `beat.prop_macro_spec`, so
 * Laws #9-#12 need zero hardcoded strings):
 *   document_sheet      letterhead document + circling highlight + badge slam
 *   dustbin_file        generic file tossed into a dustbin
 *   phone_alert         phone with a spring-sliding notification banner
 *   email_screen        inbox/email UI close-up (subject / sender / message)
 *   calendar_grid       generic month grid (today / ticked / deadline days)
 *
 * Every macro: punchy spring entry, deterministic frame-driven highlights
 * (stroke-dash draw-ons), zero filters.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { CardBackdrop } from "../sets/CardBackdrop";
import { FountainPen } from "./FountainPen";
import { INK } from "../spec";
import type { ChupBackdrop, ChupPropMacro, ChupPropMacroSpec } from "../types";

export interface PropMacroProps {
  kind: ChupPropMacro;
  backdrop: ChupBackdrop;
  frame: number;
  beatLocalFrame: number;
  beatFrames: number;
  /** Optional text/label overrides (generic macros read these). */
  spec?: ChupPropMacroSpec | null;
}

/** Wrap free text into <= maxLines short SVG-safe lines (no HTML wrapping). */
function wrapLines(text: string, maxChars = 26, maxLines = 4): string[] {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean);
  const out: string[] = [];
  let line = "";
  for (const w of words) {
    const candidate = line ? `${line} ${w}` : w;
    if (candidate.length <= maxChars || !line) {
      line = candidate;
    } else {
      out.push(line);
      line = w;
    }
  }
  if (line) out.push(line);
  if (out.length > maxLines) {
    const clipped = out.slice(0, maxLines);
    clipped[maxLines - 1] = clipped[maxLines - 1].replace(/[.,;:]+$/, "") + "…";
    return clipped;
  }
  return out;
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

export const PropMacro: React.FC<PropMacroProps> = ({ kind, backdrop, frame, beatLocalFrame, beatFrames, spec }) => {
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
        // Detailed fountain pen whose nib traces the red circle (replaces the
        // old small yellow pencil/arrow): tip rides the ellipse perimeter.
        const theta = -Math.PI / 2 + circle * Math.PI * 2;
        const ex = 230 * Math.cos(theta);
        const ey = 150 * Math.sin(theta);
        const cosR = Math.cos((-8 * Math.PI) / 180);
        const sinR = Math.sin((-8 * Math.PI) / 180);
        const penX = 540 + ex * cosR - ey * sinR;
        const penY = 930 + ex * sinR + ey * cosR;
        const penAngle = (theta * 180) / Math.PI + 90; // radial-outward hold
        const penBob = circle >= 1 ? Math.sin(beatLocalFrame / 6) * 3 : 0;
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
            {/* Fountain pen drawing the circle (replaces yellow pencil) */}
            <FountainPen x={penX} y={penY + penBob} angleDeg={penAngle} />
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
            {/* Fountain pen drawing the circle (shared reusable component) */}
            <FountainPen x={penX} y={penY + penBob} angleDeg={penAngle} />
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

      // ------------------------------------------------------------------
      // Generic reusable macros — all text/labels come from `spec`
      // (beat.prop_macro_spec) with neutral fallbacks, so Laws #9-#12
      // never need hardcoded Law #8 strings.
      // ------------------------------------------------------------------

      case "document_sheet": {
        const circle = drawOn(beatLocalFrame, 16, 22);
        const title = String(spec?.title || "OFFICIAL DOCUMENT").trim().toUpperCase();
        const lines = (spec?.lines || []).slice(0, 4);
        const badge = String(spec?.badge || "").trim().toUpperCase();
        const badgeColor = String(spec?.badge_color || "#B9472F").trim() || "#B9472F";
        const highlightColor = String(spec?.highlight_color || "#D64535").trim() || "#D64535";
        const showPen = Boolean(spec?.pen) && !(spec?.title || "").toUpperCase().includes("SINGLE PAGE");
        const badgeT = Math.min(1.08, spring({
          frame: Math.max(0, beatLocalFrame - 36),
          fps,
          config: { damping: 10, stiffness: 230, mass: 0.6 },
        }));
        const rows = Array.from({ length: 4 }, (_, i) => lines[i] || "");
        // Fountain pen rides the highlight ellipse (same math as offer_letter_40pct).
        const theta = -Math.PI / 2 + circle * Math.PI * 2;
        const ex = 240 * Math.cos(theta);
        const ey = 120 * Math.sin(theta);
        const cosR = Math.cos((-6 * Math.PI) / 180);
        const sinR = Math.sin((-6 * Math.PI) / 180);
        const penX = 540 + ex * cosR - ey * sinR;
        const penY = 880 + ex * sinR + ey * cosR;
        const penAngle = (theta * 180) / Math.PI + 90;
        const penBob = circle >= 1 ? Math.sin(beatLocalFrame / 6) * 3 : 0;
        return (
          <g transform={`translate(540 900) rotate(-3) scale(${popScale.toFixed(3)}) translate(-540 -900)`}>
            {/* Sheet + hard offset shadow */}
            <rect x="270" y="450" width="540" height="780" rx="18" fill={INK} transform="translate(18 20)" />
            <rect x="270" y="450" width="540" height="780" rx="18" fill="#FFFDF7" stroke={INK} strokeWidth="14" />
            {/* Letterhead */}
            <rect x="320" y="510" width="440" height="64" rx="10" fill="#2C7A7B" stroke={INK} strokeWidth="8" />
            <text x="540" y="556" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="42" fill="#FFFDF7" letterSpacing="2">
              {title}
            </text>
            {/* Body: override lines or ruled placeholders */}
            {rows.map((ln, i) => {
              const y = 650 + i * 62;
              return ln ? (
                <text key={i} x="320" y={y} fontFamily="Poppins, sans-serif" fontWeight={700} fontSize="34" fill={INK} opacity="0.85">
                  {ln}
                </text>
              ) : (
                <line key={i} x1="320" y1={y - 12} x2={760 - i * 60} y2={y - 12} stroke={INK} strokeWidth="10" strokeLinecap="round" opacity="0.55" />
              );
            })}
            {/* Circling highlight (dash draw-on) */}
            <ellipse
              cx="540"
              cy="880"
              rx="240"
              ry="120"
              fill="none"
              stroke={highlightColor}
              strokeWidth="13"
              strokeLinecap="round"
              strokeDasharray={1180}
              strokeDashoffset={1180 * (1 - circle)}
              transform="rotate(-6 540 880)"
            />
            {/* Optional fountain pen tracing the highlight (demo/deal prototypes) */}
            {showPen && (
              <FountainPen x={penX} y={penY + penBob} angleDeg={penAngle} />
            )}
            {/* Badge slam (e.g. REJECTED / APPROVED / 100% WORKING) */}
            {badge && badgeT > 0 && (
              <g transform={`translate(540 1130) rotate(-9) scale(${Math.max(0.001, 0.6 + 0.4 * badgeT).toFixed(3)})`}>
                <rect x="-190" y="-52" width="380" height="104" rx="14" fill="none" stroke={badgeColor} strokeWidth="12" />
                <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="72" fill={badgeColor} letterSpacing="4">
                  {badge}
                </text>
              </g>
            )}
          </g>
        );
      }

      case "dustbin_file": {
        const t = tossT;
        const fx = 220 + t * 560;
        const fy = 620 + Math.sin(Math.PI * t) * -180 + t * 380;
        const fr = t * 540;
        const label = String(spec?.file_label || "").trim().toUpperCase();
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
            {/* Tossed file with optional label */}
            {t > 0 && t < 1.02 && (
              <g transform={`translate(${fx.toFixed(1)} ${fy.toFixed(1)}) rotate(${fr.toFixed(1)})`}>
                <rect x="-70" y="-90" width="140" height="180" rx="10" fill="#FFFDF7" stroke={INK} strokeWidth="10" />
                {label ? (
                  <text x="0" y="-52" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="30" fill="#B9472F" letterSpacing="1">
                    {label}
                  </text>
                ) : (
                  <rect x="-52" y="-70" width="104" height="22" rx="6" fill="#8A7A5C" />
                )}
                {[-24, 4, 32].map((y) => (
                  <line key={y} x1="-52" y1={y} x2="52" y2={y} stroke={INK} strokeWidth="8" strokeLinecap="round" opacity="0.7" />
                ))}
              </g>
            )}
          </g>
        );
      }

      case "phone_alert": {
        const banner = Math.min(1.08, spring({
          frame: Math.max(0, beatLocalFrame - 10),
          fps,
          config: { damping: 11, stiffness: 190, mass: 0.7 },
        }));
        const bannerY = -84 * (1 - Math.min(1, banner));
        // Phone buzz: decaying wobble after the banner lands.
        const buzz =
          beatLocalFrame > 30
            ? Math.sin((beatLocalFrame - 30) / 1.8) * 1.1 * Math.exp(-(beatLocalFrame - 30) / 26)
            : 0;
        const appName = String(spec?.app_name || "NOTIFICATION").trim().toUpperCase();
        const msgLines = wrapLines(String(spec?.message || ""), 24, 2);
        return (
          <g transform={`translate(540 960) rotate(${buzz.toFixed(2)}) scale(${popScale.toFixed(3)}) translate(-540 -960)`}>
            {/* Phone body + hard shadow */}
            <rect x="330" y="530" width="420" height="840" rx="52" fill={INK} transform="translate(16 18)" />
            <rect x="330" y="530" width="420" height="840" rx="52" fill="#22304A" stroke={INK} strokeWidth="14" />
            {/* Screen */}
            <rect x="356" y="586" width="368" height="728" rx="30" fill="#FFFDF7" stroke={INK} strokeWidth="8" />
            {/* Speaker slit + status dot */}
            <rect x="490" y="552" width="100" height="14" rx="7" fill="#0E1420" />
            <circle cx="694" cy="620" r="7" fill={INK} opacity="0.5" />
            {/* Faded app rows behind the alert */}
            {[880, 980, 1080].map((y, i) => (
              <g key={i} opacity="0.45">
                <rect x="380" y={y} width="320" height="76" rx="16" fill="none" stroke={INK} strokeWidth="6" />
                <circle cx="416" cy={y + 38} r="18" fill="#8A7A5C" />
                <line x1="448" y1={y + 30} x2="660" y2={y + 30} stroke={INK} strokeWidth="8" strokeLinecap="round" opacity="0.5" />
                <line x1="448" y1={y + 52} x2="600" y2={y + 52} stroke={INK} strokeWidth="6" strokeLinecap="round" opacity="0.35" />
              </g>
            ))}
            {/* Notification banner (spring drop-in) */}
            <g transform={`translate(0 ${bannerY.toFixed(1)})`}>
              <rect x="380" y="650" width="320" height="160" rx="20" fill="#F4E4C1" stroke={INK} strokeWidth="9" />
              <rect x="380" y="650" width="14" height="160" rx="7" fill="#D64535" />
              <circle cx="424" cy="694" r="22" fill="#D64535" stroke={INK} strokeWidth="6" />
              <text x="462" y="704" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="30" fill={INK} letterSpacing="1">
                {appName}
              </text>
              {msgLines.map((ln, i) => (
                <text key={i} x="410" y={748 + i * 34} fontFamily="Poppins, sans-serif" fontWeight={600} fontSize="26" fill="#4B3A5C">
                  {ln}
                </text>
              ))}
            </g>
          </g>
        );
      }

      case "email_screen": {
        const appName = String(spec?.app_name || "INBOX").trim().toUpperCase();
        const subject = String(spec?.subject || spec?.title || "NEW MESSAGE").trim().toUpperCase();
        const sender = String(spec?.sender || "").trim();
        const msgLines = wrapLines(String(spec?.message || ""), 30, 4);
        const circle = drawOn(beatLocalFrame, 18, 20);
        const subjLines = wrapLines(subject, 22, 2);
        return (
          <g transform={`translate(540 940) rotate(2) scale(${popScale.toFixed(3)}) translate(-540 -940)`}>
            {/* Email card + hard shadow */}
            <rect x="170" y="470" width="740" height="900" rx="24" fill={INK} transform="translate(18 20)" />
            <rect x="170" y="470" width="740" height="900" rx="24" fill="#FFFDF7" stroke={INK} strokeWidth="14" />
            {/* Header bar */}
            <rect x="170" y="470" width="740" height="96" rx="24" fill="#2B4C7E" stroke={INK} strokeWidth="14" />
            <line x1="177" y1="566" x2="903" y2="566" stroke={INK} strokeWidth="14" />
            {["#D64535", "#F2B33D", "#3FA66A"].map((c, i) => (
              <circle key={i} cx={216 + i * 40} cy="518" r="13" fill={c} stroke={INK} strokeWidth="5" />
            ))}
            <text x="540" y="534" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="46" fill="#F4E4C1" letterSpacing="4">
              {appName}
            </text>
            {/* Subject (wrapped, circled) */}
            {subjLines.map((ln, i) => (
              <text key={i} x="540" y={680 + i * 72} textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="64" fill={INK} letterSpacing="2">
                {ln}
              </text>
            ))}
            <ellipse
              cx="540"
              cy={680 + (subjLines.length - 1) * 36 - 20}
              rx="330"
              ry={60 + (subjLines.length - 1) * 36}
              fill="none"
              stroke="#D64535"
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={1400}
              strokeDashoffset={1400 * (1 - circle)}
            />
            {/* Sender */}
            {sender && (
              <text x="220" y={790 + (subjLines.length - 1) * 72} fontFamily="Poppins, sans-serif" fontWeight={700} fontSize="34" fill="#5C4666">
                {sender}
              </text>
            )}
            <line x1="220" y1={820 + (subjLines.length - 1) * 72} x2="860" y2={820 + (subjLines.length - 1) * 72} stroke={INK} strokeWidth="6" strokeDasharray="14 12" opacity="0.5" />
            {/* Message preview */}
            {msgLines.map((ln, i) => (
              <text key={i} x="220" y={880 + (subjLines.length - 1) * 72 + i * 46} fontFamily="Poppins, sans-serif" fontWeight={600} fontSize="30" fill={INK} opacity="0.85">
                {ln}
              </text>
            ))}
          </g>
        );
      }

      case "calendar_grid": {
        // Parameterised twin of calendar_3days: header/today/ticked/deadline
        // all come from the blueprint (Law #9+ reuse the same art).
        const header = String(spec?.header || "CALENDAR").trim().toUpperCase();
        const TODAY = Number(spec?.today || 0);
        const TICKED = Array.isArray(spec?.ticked) ? spec.ticked.map(Number) : [];
        const DEADLINE = Number(spec?.deadline || 0);
        const GRID_X0 = 104;
        const CELL = 116;
        const GAP = 10;
        const ROW_Y = [620, 764];
        const cellCX = (i: number) => GRID_X0 + (i % 7) * (CELL + GAP) + CELL / 2;
        const cellCY = (i: number) => ROW_Y[Math.floor(i / 7)];
        const ring = DEADLINE > 0 ? drawOn(beatLocalFrame, 30, 16) : 0;
        const pinDrop =
          DEADLINE > 0
            ? Math.min(1.1, spring({
                frame: Math.max(0, beatLocalFrame - 34),
                fps,
                config: { damping: 11, stiffness: 210, mass: 0.6 },
              }))
            : 0;
        const dlIdx = DEADLINE > 0 ? DEADLINE - 1 : -1;
        const dlX = dlIdx >= 0 ? cellCX(dlIdx) : 0;
        const dlY = dlIdx >= 0 ? cellCY(dlIdx) : 0;

        return (
          <g>
            {/* Calendar header */}
            <g transform={`translate(540 380) scale(${popScale.toFixed(3)})`}>
              <rect x="-330" y="-70" width="660" height="130" rx="16" fill="#F4E4C1" stroke={INK} strokeWidth="12" />
              <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="88" fill={INK} letterSpacing="4">
                {header}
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
              const isToday = TODAY === day;
              const isTicked = TICKED.includes(day);
              const isDeadline = DEADLINE === day;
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

            {/* Bold red deadline ring + pin (only when a deadline day is set) */}
            {DEADLINE > 0 && (
              <>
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
              </>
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

  // Law #8 hardcoded captions (backward compat with the law08 blueprint).
  const law8Captions: Partial<Record<ChupPropMacro, { text: string; top: number; color?: string }>> = {
    appraisal_5pct: { text: "SIRF 5% HIKE", top: 12, color: "#FFD166" },
    white_envelope_drop: { text: "EK SAFED LIFAFA", top: 12 },
    offer_letter_40pct: { text: "RIVAL OFFER: +40%", top: 12, color: "#5CE09A" },
    calendar_3days: { text: "3 DIN DOOR", top: 84, color: "#FFD166" },
    dustbin_teaser: { text: "LAW #9 ...", top: 84, color: "#FFD166" },
  };
  const baseCap = law8Captions[kind];
  // Blueprint text overrides (generic macros + any macro) always win.
  const cap: { text: string; top: number; color?: string } | null =
    spec && typeof spec.caption === "string" && spec.caption.trim()
      ? {
          text: spec.caption.trim(),
          top: typeof spec.caption_top_pct === "number" ? spec.caption_top_pct : baseCap?.top ?? 84,
          color: spec.caption_color || baseCap?.color,
        }
      : baseCap || null;

  return (
    <CardBackdrop color={backdrop} frame={frame}>
      <svg viewBox="0 0 1080 1920" width="1080" height="1920" style={{ position: "absolute", inset: 0, display: "block" }}>
        {body()}
      </svg>
      <foreignObject x="0" y="0" width="1080" height="1920">
        <div style={{ width: 1080, height: 1920, position: "relative" }}>
          {cap && <Caption text={cap.text} top={cap.top} color={cap.color} />}
        </div>
      </foreignObject>
    </CardBackdrop>
  );
};

/** Small helper: settled flag used by the appraisal wiggle. */
function landed2(local: number): number {
  return local > 18 ? 1 : 0;
}
