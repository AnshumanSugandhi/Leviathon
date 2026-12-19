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
import { SvgIconBadge } from "./SvgIcons";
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
        const badgeIcon = spec?.badge_icon;
        const badgeW = Math.max(380, badge.length * 38 + (badgeIcon ? 96 : 0) + 64);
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
                <rect x={-badgeW / 2} y="-52" width={badgeW} height="104" rx="14" fill="none" stroke={badgeColor} strokeWidth="12" />
                {badgeIcon ? (
                  <>
                    <g transform={`translate(${-badgeW / 2 + 66} 0)`}>
                      <SvgIconBadge icon={badgeIcon} size={72} />
                    </g>
                    <text x={30} y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="72" fill={badgeColor} letterSpacing="4">
                      {badge}
                    </text>
                  </>
                ) : (
                  <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="72" fill={badgeColor} letterSpacing="4">
                    {badge}
                  </text>
                )}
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

        // Short sprints (deadline <= 3): clean 3-day tracker with big equal
        // cards (24H / 48H / 72H), SVG tick badges on completed days and a
        // pinned red PITCH DAY / DEADLINE badge on Day 3 — never shrunken
        // tiles or red clipping. Deadlines > 3 keep the uniform 1-14 grid.
        if (DEADLINE > 0 && DEADLINE <= 3) {
          const CARD_W = 284;
          const CARD_GAP = 34;
          const CARD_X0 = 80;
          const CARD_Y = 600;
          const CARD_H = 560;
          const cards = [
            { day: 1, hours: 24 },
            { day: 2, hours: 48 },
            { day: 3, hours: 72 },
          ];
          return (
            <g>
              <g transform={`translate(540 372) scale(${popScale.toFixed(3)})`}>
                <rect x="-330" y="-70" width="660" height="130" rx="16" fill="#F4E4C1" stroke={INK} strokeWidth="12" />
                <text x="0" y="26" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="88" fill={INK} letterSpacing="4">
                  {header}
                </text>
              </g>
              <text
                x="540"
                y="516"
                textAnchor="middle"
                fontFamily="Poppins, sans-serif"
                fontWeight={800}
                fontSize="30"
                fill="#FFFDF7"
                stroke={INK}
                strokeWidth="5"
                paintOrder="stroke"
                letterSpacing="4"
              >
                SPRINT TRACKER
              </text>
              {cards.map((c, i) => {
                const x = CARD_X0 + i * (CARD_W + CARD_GAP);
                const cx = x + CARD_W / 2;
                const cy = CARD_Y + CARD_H / 2;
                const p = Math.min(1.08, cellPop(i));
                const isDeadline = c.day === 3;
                const ticked = TICKED.includes(c.day) || (TICKED.length === 0 && c.day < DEADLINE);
                return (
                  <g
                    key={c.day}
                    transform={`translate(${cx} ${cy}) scale(${p.toFixed(3)}) translate(${-cx} ${-cy})`}
                  >
                    <rect
                      x={x}
                      y={CARD_Y}
                      width={CARD_W}
                      height={CARD_H}
                      rx="26"
                      fill={isDeadline ? "#B9472F" : "#FFFDF7"}
                      stroke={INK}
                      strokeWidth="11"
                    />
                    <rect
                      x={x + 12}
                      y={CARD_Y + 12}
                      width={CARD_W - 24}
                      height="108"
                      rx="16"
                      fill={isDeadline ? "#8F2F22" : "#F4E4C1"}
                      stroke={INK}
                      strokeWidth="7"
                    />
                    <text
                      x={cx}
                      y={CARD_Y + 86}
                      textAnchor="middle"
                      fontFamily="BebasNeue, Poppins, sans-serif"
                      fontSize="76"
                      fill={isDeadline ? "#FFFDF7" : INK}
                      letterSpacing="2"
                    >
                      {`${c.hours}H`}
                    </text>
                    <text
                      x={cx}
                      y={CARD_Y + 198}
                      textAnchor="middle"
                      fontFamily="Poppins, sans-serif"
                      fontWeight={800}
                      fontSize="46"
                      fill={isDeadline ? "#FFE7B0" : "#5C4666"}
                      letterSpacing="3"
                    >
                      {`DAY ${c.day}`}
                    </text>
                    {isDeadline ? (
                      <>
                        <text
                          x={cx}
                          y={CARD_Y + 372}
                          textAnchor="middle"
                          fontFamily="BebasNeue, Poppins, sans-serif"
                          fontSize="210"
                          fill="#FFFDF7"
                        >
                          3
                        </text>
                        <g transform={`translate(${cx} ${CARD_Y + CARD_H - 112}) rotate(-5)`}>
                          <rect x="-134" y="-48" width="268" height="96" rx="16" fill="#FFD166" stroke={INK} strokeWidth="9" />
                          <text
                            x="0"
                            y="-2"
                            textAnchor="middle"
                            fontFamily="BebasNeue, Poppins, sans-serif"
                            fontSize="46"
                            fill={INK}
                            letterSpacing="2"
                          >
                            PITCH DAY
                          </text>
                          <text
                            x="0"
                            y="32"
                            textAnchor="middle"
                            fontFamily="Poppins, sans-serif"
                            fontWeight={800}
                            fontSize="24"
                            fill="#8F2F22"
                            letterSpacing="3"
                          >
                            DEADLINE
                          </text>
                        </g>
                      </>
                    ) : ticked ? (
                      <>
                        <g transform={`translate(${cx} ${CARD_Y + 320})`}>
                          <circle cx="0" cy="0" r="86" fill="#3F9B6B" stroke={INK} strokeWidth="10" />
                          <path
                            d="M -42 2 L -10 34 L 46 -34"
                            fill="none"
                            stroke={INK}
                            strokeWidth="26"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                          <path
                            d="M -42 2 L -10 34 L 46 -34"
                            fill="none"
                            stroke="#FFFDF7"
                            strokeWidth="14"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </g>
                        <text
                          x={cx}
                          y={CARD_Y + 488}
                          textAnchor="middle"
                          fontFamily="BebasNeue, Poppins, sans-serif"
                          fontSize="44"
                          fill="#2E7D4F"
                          letterSpacing="3"
                        >
                          DONE
                        </text>
                      </>
                    ) : (
                      <>
                        <text
                          x={cx}
                          y={CARD_Y + 392}
                          textAnchor="middle"
                          fontFamily="BebasNeue, Poppins, sans-serif"
                          fontSize="200"
                          fill={INK}
                        >
                          {c.day}
                        </text>
                        <text
                          x={cx}
                          y={CARD_Y + 488}
                          textAnchor="middle"
                          fontFamily="Poppins, sans-serif"
                          fontWeight={800}
                          fontSize="30"
                          fill="#5C4666"
                          letterSpacing="2"
                        >
                          IN PROGRESS
                        </text>
                      </>
                    )}
                  </g>
                );
              })}
            </g>
          );
        }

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

      case "dustbin_pull_page": {
        // Whisper twist: dark dramatic vignette, metallic dustbin bottom with
        // crumpled papers, one crisp glowing sheet rises with golden lines.
        const title = String(spec?.title || "1 PAGE · KEY IDEA").trim().toUpperCase();
        const lines = (spec?.lines || ["EK PAGE · EK IDEA", "BAKI SAB NOISE"]).slice(0, 2);
        const riseSpring = spring({
          frame: Math.max(0, beatLocalFrame - 5),
          fps,
          config: { damping: 13, stiffness: 88, mass: 0.9 },
        });
        const rise = Math.min(1.05, Math.max(0, riseSpring));
        const sheetY = 1310 - 480 * rise;
        const sheetTilt = -4 + (1 - Math.min(1, rise)) * 9;
        const glow = 0.55 + 0.45 * Math.abs(Math.sin(beatLocalFrame / 9));
        return (
          <g>
            <defs>
              <radialGradient id="dp-vignette" cx="0.5" cy="0.44" r="0.78">
                <stop offset="0" stopColor="#1E2438" />
                <stop offset="0.55" stopColor="#10131F" />
                <stop offset="1" stopColor="#04050A" />
              </radialGradient>
              <radialGradient id="dp-gold" cx="0.5" cy="0.5" r="0.5">
                <stop offset="0" stopColor="#FFD166" stopOpacity={0.5 * glow} />
                <stop offset="1" stopColor="#FFD166" stopOpacity="0" />
              </radialGradient>
            </defs>
            {/* Dark dramatic vignette */}
            <rect x="0" y="0" width="1080" height="1920" fill="url(#dp-vignette)" />
            <ellipse cx="540" cy={sheetY - 40} rx="420" ry="480" fill="url(#dp-gold)" />
            {/* Subtle dramatic spotlight rays */}
            <g stroke="#FFD166" strokeWidth="8" strokeLinecap="round" opacity={0.2 * glow}>
              <line x1="180" y1="360" x2="310" y2="620" />
              <line x1="900" y1="360" x2="770" y2="620" />
              <line x1="540" y1="250" x2="540" y2="560" />
            </g>

            {/* Rising crisp glowing sheet */}
            <g transform={`translate(540 ${sheetY.toFixed(2)}) rotate(${sheetTilt.toFixed(2)}) scale(${(0.72 + 0.3 * Math.min(1, rise)).toFixed(3)})`}>
              {/* Golden halo blocks (no blur) */}
              <rect x="-206" y="-282" width="412" height="564" rx="22" fill="#FFD166" opacity={0.22 * glow} />
              <rect x="-194" y="-270" width="388" height="540" rx="18" fill="#FFD166" opacity={0.24 * glow} />
              {/* Sheet + hard shadow */}
              <rect x="-182" y="-252" width="380" height="536" rx="16" fill="#0A0B10" opacity="0.65" transform="translate(14 16)" />
              <rect x="-190" y="-260" width="380" height="536" rx="16" fill="#FFFDF7" stroke={INK} strokeWidth="12" />
              <rect x="-174" y="-244" width="348" height="504" rx="9" fill="none" stroke="#FFD166" strokeWidth="7" />
              {/* Title highlight plate */}
              <rect x="-152" y="-214" width="304" height="66" rx="10" fill="#FFD166" stroke={INK} strokeWidth="5" />
              <text
                x="0"
                y="-170"
                textAnchor="middle"
                fontFamily="BebasNeue, Poppins, sans-serif"
                fontSize={title.length > 14 ? 38 : 44}
                fill={INK}
                letterSpacing="2"
              >
                {title}
              </text>
              {/* Golden highlight lines */}
              {[
                { y: -112, w: 284, c: "#FFD166" },
                { y: -64, w: 232, c: "#FFD166" },
                { y: -16, w: 264, c: "#FFD166" },
              ].map((ln, i) => (
                <rect key={i} x="-142" y={ln.y} width={ln.w} height="18" rx="9" fill={ln.c} stroke={INK} strokeWidth="4" />
              ))}
              {/* Body lines */}
              {lines.map((ln, i) => (
                <text
                  key={i}
                  x="0"
                  y={68 + i * 48}
                  textAnchor="middle"
                  fontFamily="BebasNeue, Poppins, sans-serif"
                  fontSize="36"
                  fill={INK}
                  letterSpacing="1.5"
                >
                  {String(ln).toUpperCase()}
                </text>
              ))}
              {/* Small golden bolt/spark glyph */}
              <path d="M 132 -238 L 102 -182 L 124 -182 L 112 -140 L 154 -198 L 130 -198 Z" fill="#FFD166" stroke={INK} strokeWidth="5" strokeLinejoin="round" />
            </g>

            {/* Crumpled papers around the bin rim */}
            {[
              { x: 304, y: 1480, r: -12, s: 1.0 },
              { x: 806, y: 1470, r: 16, s: 1.12 },
              { x: 920, y: 1430, r: 8, s: 0.82 },
            ].map((p, i) => (
              <g key={i} transform={`translate(${p.x} ${p.y}) rotate(${p.r}) scale(${p.s})`}>
                <polygon points="-48,-10 -32,-44 6,-54 42,-34 52,4 30,42 -14,48 -44,24" fill="#E8DCC4" stroke={INK} strokeWidth="7" strokeLinejoin="round" />
                <path d="M -26 -24 L 4 -10 L -8 18 M 22 -28 L 34 6 L 6 26" fill="none" stroke={INK} strokeWidth="5" strokeLinecap="round" opacity="0.65" />
              </g>
            ))}

            {/* Metallic dustbin (bottom, slightly open) */}
            <g transform="translate(540 1430)">
              <polygon points="-158,40 158,40 120,420 -120,420" fill="#46515C" stroke={INK} strokeWidth="14" strokeLinejoin="round" />
              {/* Metallic front highlight + ridges */}
              <polygon points="-130,58 -86,58 -66,400 -98,400" fill="#7C8994" opacity="0.55" />
              {[-80, 0, 80].map((x) => (
                <line key={x} x1={x} y1="66" x2={x * 0.78} y2="396" stroke={INK} strokeWidth="8" opacity="0.55" />
              ))}
              {/* Rim */}
              <rect x="-184" y="-4" width="368" height="58" rx="18" fill="#6C7884" stroke={INK} strokeWidth="13" />
              <ellipse cx="0" cy="24" rx="142" ry="16" fill="#12161E" opacity="0.55" />
              {/* Open lid leaning behind */}
              <path d="M 178 -12 Q 236 -92 196 -150 L 96 -140 Q 132 -86 142 -20 Z" fill="#55616D" stroke={INK} strokeWidth="12" strokeLinejoin="round" />
              <path d="M 160 -52 Q 200 -98 178 -134 L 134 -126 Q 152 -88 150 -44 Z" fill="#7C8994" opacity="0.5" />
            </g>
          </g>
        );
      }

      case "laptop_prototype": {
        // Bunty's 72-hour build: sleek coded 2D laptop showing a live animated
        // dashboard (climbing bars, green LIVE dot, code/metric tiles) plus a
        // crisp SVG-check "100% WORKING" badge. Zero paper, zero pen.
        const badgeText = String(spec?.badge || "100% WORKING").trim().toUpperCase();
        const title = String(spec?.title || "LIVE DEMO").trim().toUpperCase();
        const grow = Math.max(0, Math.min(1, (beatLocalFrame - 4) / 48));
        const pulse = 0.55 + 0.45 * Math.abs(Math.sin(beatLocalFrame / 7));
        const badgeT = Math.min(1.08, spring({
          frame: Math.max(0, beatLocalFrame - 24),
          fps,
          config: { damping: 10, stiffness: 220, mass: 0.6 },
        }));
        const badgeW = Math.max(430, badgeText.length * 31 + 150);
        const bars = [110, 160, 212, 272, 336].map((h, i) => ({
          h: Math.max(18, h * Math.max(0, Math.min(1, grow * 1.15 - i * 0.06))),
          x: 514 + i * 76,
          w: 54,
        }));
        const trend = bars
          .map((b, i) => `${b.x + b.w / 2},${968 - b.h - 10 - i * 3}`)
          .join(" ");
        return (
          <g transform={`translate(540 960) scale(${popScale.toFixed(3)}) translate(-540 -960)`}>
            {/* Laptop bezel + hard shadow */}
            <rect x="112" y="416" width="856" height="696" rx="40" fill={INK} transform="translate(18 20)" />
            <rect x="112" y="416" width="856" height="696" rx="40" fill="#151D27" stroke={INK} strokeWidth="14" />
            {/* Screen */}
            <rect x="150" y="462" width="780" height="604" rx="16" fill="#0A1D18" stroke="#2E7D4F" strokeWidth="6" />
            {/* Top status bar */}
            <rect x="150" y="462" width="780" height="72" rx="16" fill="#103A2C" />
            <rect x="150" y="518" width="780" height="16" fill="#103A2C" />
            <line x1="150" y1="534" x2="930" y2="534" stroke="#2E7D4F" strokeWidth="4" />
            <circle cx="194" cy="499" r="16" fill="#5CE09A" opacity={0.3 + 0.4 * pulse} />
            <circle cx="194" cy="499" r="9" fill="#5CE09A" />
            <text x="220" y="512" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="40" fill="#5CE09A" letterSpacing="3">
              {title}
            </text>
            <circle cx="905" cy="499" r="7" fill="#5CE09A" opacity={0.5 + 0.5 * pulse} />
            <text x="892" y="510" textAnchor="end" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="20" fill="#8FD9B6" letterSpacing="1">
              BUNTY.APP
            </text>

            {/* Code tile (left top) */}
            <rect x="172" y="556" width="270" height="238" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
            <text x="192" y="592" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="20" fill="#8FD9B6" letterSpacing="2">
              PROTOTYPE.JS
            </text>
            {[
              { y: 624, w: 170, c: "#5CE09A" },
              { y: 652, w: 216, c: "#EAFBF2" },
              { y: 680, w: 132, c: "#8FD9B6" },
              { y: 708, w: 196, c: "#5CE09A" },
              { y: 736, w: 154, c: "#FFD166" },
              { y: 764, w: 110, c: "#8FD9B6" },
            ].map((ln, i) => (
              <rect key={i} x={192 + (i % 2) * 18} y={ln.y} width={ln.w} height="12" rx="6" fill={ln.c} opacity="0.9" />
            ))}

            {/* Metric tiles (left bottom) */}
            <rect x="172" y="810" width="128" height="236" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
            <text x="236" y="858" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="42" fill="#EAFBF2" letterSpacing="1">
              0.8s
            </text>
            <text x="236" y="892" textAnchor="middle" fontFamily="Poppins, sans-serif" fontWeight={700} fontSize="16" fill="#8FD9B6" letterSpacing="1">
              LOAD TIME
            </text>
            <rect x="192" y="918" width="88" height="12" rx="6" fill="#2E7D4F" />
            <rect x="192" y="944" width="64" height="12" rx="6" fill="#2E7D4F" />
            <rect x="212" y="986" width="48" height="34" rx="8" fill="#5CE09A" stroke={INK} strokeWidth="4" />
            <rect x="314" y="810" width="128" height="236" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
            <text x="378" y="858" textAnchor="middle" fontFamily="BebasNeue, Poppins, sans-serif" fontSize="42" fill="#EAFBF2" letterSpacing="1">
              100%
            </text>
            <text x="378" y="892" textAnchor="middle" fontFamily="Poppins, sans-serif" fontWeight={700} fontSize="16" fill="#8FD9B6" letterSpacing="1">
              UPTIME
            </text>
            <rect x="334" y="918" width="88" height="12" rx="6" fill="#2E7D4F" />
            <rect x="334" y="944" width="72" height="12" rx="6" fill="#3FA66A" />
            <circle cx="378" cy="1004" r="26" fill="#3FA66A" stroke={INK} strokeWidth="5" />
            <path d="M 366 1004 L 375 1013 L 392 994" fill="none" stroke="#FFFDF7" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />

            {/* Live chart panel (right) */}
            <rect x="458" y="556" width="448" height="490" rx="14" fill="#10251F" stroke="#2E7D4F" strokeWidth="5" />
            <text x="482" y="594" fontFamily="Poppins, sans-serif" fontWeight={800} fontSize="20" fill="#8FD9B6" letterSpacing="2">
              LIVE TRACTION
            </text>
            {[670, 760, 850, 968].map((gy) => (
              <line key={gy} x1="482" y1={gy} x2="880" y2={gy} stroke="#1E4A3A" strokeWidth="3" strokeDasharray="10 10" />
            ))}
            {bars.map((b, i) => (
              <rect
                key={i}
                x={b.x}
                y={968 - b.h}
                width={b.w}
                height={b.h}
                rx="7"
                fill={i % 2 === 0 ? "#3FA66A" : "#5CE09A"}
                stroke={INK}
                strokeWidth="5"
              />
            ))}
            <line x1="482" y1="968" x2="884" y2="968" stroke="#3FA66A" strokeWidth="6" />
            <polyline points={trend} fill="none" stroke="#EAFBF2" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
            {bars.map((b, i) => (
              <circle
                key={i}
                cx={b.x + b.w / 2}
                cy={968 - b.h - 10 - i * 3}
                r="8"
                fill="#FFD166"
                stroke={INK}
                strokeWidth="4"
              />
            ))}

            {/* Laptop base / keyboard deck */}
            <polygon points="72,1112 1008,1112 928,1216 152,1216" fill="#C9D2DB" stroke={INK} strokeWidth="13" strokeLinejoin="round" />
            <line x1="136" y1="1150" x2="944" y2="1150" stroke={INK} strokeWidth="7" opacity="0.5" />
            {[0, 1, 2].map((row) => (
              <g key={row}>
                {Array.from({ length: 8 }, (_, i) => {
                  const kx = 208 + i * 84 - row * 12;
                  return (
                    <rect
                      key={i}
                      x={kx}
                      y={1128 + row * 22}
                      width="64"
                      height="14"
                      rx="4"
                      fill="#2B3644"
                      stroke={INK}
                      strokeWidth="4"
                    />
                  );
                })}
              </g>
            ))}

            {/* 100% WORKING SVG-check badge */}
            {badgeT > 0 && (
              <g transform={`translate(540 1310) rotate(-4) scale(${Math.max(0.001, 0.55 + 0.45 * badgeT).toFixed(3)})`}>
                <rect x={-badgeW / 2 + 10} y="-52" width={badgeW} height="104" rx="20" fill={INK} opacity="0.85" />
                <rect x={-badgeW / 2} y="-62" width={badgeW} height="104" rx="20" fill="#FFFDF7" stroke={INK} strokeWidth="10" />
                <g transform={`translate(${-badgeW / 2 + 58} -10)`}>
                  <SvgIconBadge icon="check" size={74} />
                </g>
                <text
                  x={36}
                  y="9"
                  textAnchor="middle"
                  fontFamily="BebasNeue, Poppins, sans-serif"
                  fontSize="60"
                  fill="#2E7D4F"
                  letterSpacing="3"
                >
                  {badgeText}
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
