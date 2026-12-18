/**
 * InfoCard — crisp thick-black-bordered 2D graphic card over a solid /
 * subtly-striped colored backdrop, for `info_card` beats.
 *
 * Supported layouts:
 *   split_compare  — two labelled columns with a VS badge ("2 SAAL OVERTIME
 *                    -> 5%" vs "RIVAL OFFER -> +40%")
 *   ledger_math    — ruled ledger rows + emphasized total
 *   calendar_check — mini month grid with ticked days
 *   stamp_verdict  — verdict text + slammed StampOverlay
 *   law_title      — giant LAW #N title card
 *
 * Entry: card springs up (scale 0.82 -> 1, y +70 -> 0) with a hard offset
 * shadow block. No filters anywhere.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { CardBackdrop } from "../sets/CardBackdrop";
import { StampOverlay } from "./StampOverlay";
import { INK, TAG_THEME_COLORS } from "../spec";
import type { ChupBackdrop, ChupInfoCardSpec, ChupInfoCardLayout } from "../types";

export interface InfoCardProps {
  layout: ChupInfoCardLayout;
  card: ChupInfoCardSpec;
  backdrop: ChupBackdrop;
  frame: number;
  beatLocalFrame: number;
  beatFrames: number;
}

const CARD_W = 900;

const cardShell: React.CSSProperties = {
  position: "relative",
  background: "#F4E4C1",
  border: `12px solid ${INK}`,
  borderRadius: 26,
  boxShadow: `16px 18px 0 ${INK}`,
  padding: "44px 40px",
};

const labelStyle: React.CSSProperties = {
  fontFamily: "Poppins, sans-serif",
  fontWeight: 800,
  fontSize: 34,
  color: "#5C4666",
  letterSpacing: 2,
  textTransform: "uppercase",
};

const valueStyle: React.CSSProperties = {
  fontFamily: "BebasNeue, Poppins, sans-serif",
  fontSize: 118,
  fontWeight: 400,
  color: INK,
  lineHeight: 1,
};

export const InfoCard: React.FC<InfoCardProps> = ({
  layout,
  card,
  backdrop,
  frame,
  beatLocalFrame,
  beatFrames,
}) => {
  const { fps } = useVideoConfig();
  const rise = spring({
    frame: Math.max(0, beatLocalFrame),
    fps,
    config: { damping: 13, stiffness: 170, mass: 0.7 },
  });
  const scale = 0.82 + 0.18 * Math.min(1.06, rise);
  const translateY = 70 * (1 - Math.min(1.04, rise));

  const body = () => {
    switch (layout) {
      case "law_title":
        return (
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                fontFamily: "BebasNeue, Poppins, sans-serif",
                fontSize: 210,
                color: INK,
                lineHeight: 0.95,
                letterSpacing: 4,
              }}
            >
              {card.title || "LAW #8"}
            </div>
            <div
              style={{
                width: 420,
                height: 16,
                background: "#B9472F",
                margin: "26px auto 30px",
                borderRadius: 8,
                border: `5px solid ${INK}`,
              }}
            />
            {card.subtitle && (
              <div
                style={{
                  fontFamily: "Poppins, sans-serif",
                  fontWeight: 800,
                  fontSize: 44,
                  color: "#4B3A5C",
                  textTransform: "uppercase",
                  letterSpacing: 2,
                  lineHeight: 1.25,
                }}
              >
                {card.subtitle}
              </div>
            )}
          </div>
        );

      case "split_compare": {
        const left = card.left || { label: "", value: "" };
        const right = card.right || { label: "", value: "" };
        const col = (side: typeof left, theme: string) => (
          <div
            style={{
              flex: 1,
              background: (TAG_THEME_COLORS as Record<string, { fill: string }>)[theme]?.fill || "#FFFDF7",
              border: `8px solid ${INK}`,
              borderRadius: 18,
              padding: "30px 18px",
              textAlign: "center",
            }}
          >
            <div style={{ ...labelStyle, fontSize: 30 }}>{side.label}</div>
            <div style={{ ...valueStyle, marginTop: 14 }}>{side.value}</div>
          </div>
        );
        return (
          <div>
            {card.title && (
              <div
                style={{
                  fontFamily: "BebasNeue, Poppins, sans-serif",
                  fontSize: 74,
                  textAlign: "center",
                  color: INK,
                  marginBottom: 28,
                  letterSpacing: 3,
                }}
              >
                {card.title.toUpperCase()}
              </div>
            )}
            <div style={{ display: "flex", alignItems: "stretch", gap: 22, position: "relative" }}>
              {col(left, left.theme || "white")}
              {col(right, right.theme || "red")}
              {card.center_badge && (
                <div
                  style={{
                    position: "absolute",
                    left: "50%",
                    top: "50%",
                    transform: "translate(-50%, -50%) rotate(-8deg)",
                    background: INK,
                    color: "#FFD166",
                    fontFamily: "BebasNeue, Poppins, sans-serif",
                    fontSize: 52,
                    padding: "8px 26px",
                    borderRadius: 999,
                    border: `5px solid #FFD166`,
                  }}
                >
                  {card.center_badge.toUpperCase()}
                </div>
              )}
            </div>
          </div>
        );
      }

      case "ledger_math":
        return (
          <div>
            {card.title && (
              <div
                style={{
                  fontFamily: "BebasNeue, Poppins, sans-serif",
                  fontSize: 74,
                  textAlign: "center",
                  color: INK,
                  marginBottom: 24,
                  letterSpacing: 3,
                }}
              >
                {card.title.toUpperCase()}
              </div>
            )}
            {(card.rows || []).map((row, i) => (
              <div
                key={i}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  borderBottom: `5px dashed ${INK}55`,
                  padding: "18px 8px",
                }}
              >
                <span style={{ ...labelStyle, color: row.emphasis ? "#B9472F" : "#4B3A5C" }}>{row.label}</span>
                <span
                  style={{
                    fontFamily: "BebasNeue, Poppins, sans-serif",
                    fontSize: row.emphasis ? 92 : 72,
                    color: row.emphasis ? "#B9472F" : INK,
                  }}
                >
                  {row.value}
                </span>
              </div>
            ))}
            {card.total && (
              <div
                style={{
                  marginTop: 26,
                  background: INK,
                  borderRadius: 16,
                  padding: "18px 30px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                }}
              >
                <span style={{ ...labelStyle, color: "#FFD166" }}>TOTAL</span>
                <span style={{ fontFamily: "BebasNeue, Poppins, sans-serif", fontSize: 96, color: "#FFD166" }}>
                  {card.total}
                </span>
              </div>
            )}
          </div>
        );

      case "calendar_check": {
        const days = new Set(card.days || []);
        const cells = Array.from({ length: 28 }, (_, i) => i + 1);
        return (
          <div>
            {card.title && (
              <div
                style={{
                  fontFamily: "BebasNeue, Poppins, sans-serif",
                  fontSize: 74,
                  textAlign: "center",
                  color: INK,
                  marginBottom: 24,
                  letterSpacing: 3,
                }}
              >
                {card.title.toUpperCase()}
              </div>
            )}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 12 }}>
              {cells.map((d) => {
                const hit = days.has(d);
                return (
                  <div
                    key={d}
                    style={{
                      aspectRatio: "1 / 1",
                      background: hit ? "#B9472F" : "#FFFDF7",
                      border: `6px solid ${INK}`,
                      borderRadius: 12,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontFamily: "BebasNeue, Poppins, sans-serif",
                      fontSize: 52,
                      color: hit ? "#FFFDF7" : INK,
                    }}
                  >
                    {hit ? "✓" : d}
                  </div>
                );
              })}
            </div>
            {card.subtitle && (
              <div style={{ marginTop: 26, textAlign: "center", ...labelStyle, fontSize: 40, color: "#B9472F" }}>
                {card.subtitle.toUpperCase()}
              </div>
            )}
          </div>
        );
      }

      case "stamp_verdict":
      default:
        return (
          <div style={{ textAlign: "center", position: "relative", minHeight: 420 }}>
            <div style={{ ...labelStyle, fontSize: 40, marginBottom: 18 }}>VERDICT</div>
            <div
              style={{
                fontFamily: "BebasNeue, Poppins, sans-serif",
                fontSize: 120,
                color: INK,
                lineHeight: 1.02,
                letterSpacing: 3,
              }}
            >
              {(card.verdict || card.title || "").toUpperCase()}
            </div>
            {card.subtitle && (
              <div style={{ marginTop: 22, ...labelStyle, fontSize: 36, color: "#4B3A5C" }}>
                {card.subtitle.toUpperCase()}
              </div>
            )}
          </div>
        );
    }
  };

  return (
    <CardBackdrop color={backdrop} frame={frame}>
      <foreignObject x="0" y="0" width="1080" height="1920">
        <div
          style={{
            width: 1080,
            height: 1920,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontFamily: "Poppins, sans-serif",
          }}
        >
          <div
            style={{
              ...cardShell,
              width: CARD_W,
              transform: `translateY(${translateY.toFixed(1)}px) scale(${scale.toFixed(3)})`,
            }}
          >
            {body()}
            {layout === "stamp_verdict" && card.stamp && (
              <StampOverlay
                stamp={{ text: card.stamp, theme: "red", at_pct: 0.45, rotate: -10 }}
                beatLocalFrame={beatLocalFrame}
                beatFrames={beatFrames}
                centerYpct={0.56}
                scaleX={0.92}
              />
            )}
          </div>
        </div>
      </foreignObject>
    </CardBackdrop>
  );
};
