/**
 * SpeechBubble — comic speech bubble anchored cleanly above the speaking
 * actor's head for punchy dialogue lines. Cream fill, thick ink border,
 * hard offset shadow block, downward tail aimed at the head.
 *
 * Anchor math: actors are positioned with `anchor` as their feet line and a
 * ~0.53-frame-height rig, so the head sits ≈ 0.33-0.38 of frame height above
 * the anchor. We place the bubble tail tip at (anchor.x, anchor.y - 0.40),
 * clamped so the bubble never enters the top 8% safe zone.
 */
import React from "react";
import { spring, useVideoConfig } from "remotion";
import { INK } from "../spec";
import type { ChupActor, ChupSpeechBubble } from "../types";

export interface SpeechBubbleProps {
  bubble: ChupSpeechBubble;
  /** The actor the bubble is anchored to (must exist in the beat). */
  actor: ChupActor;
  beatLocalFrame: number;
  beatFrames: number;
  fps: number;
}

export const SpeechBubble: React.FC<SpeechBubbleProps> = ({
  bubble,
  actor,
  beatLocalFrame,
  beatFrames,
  fps,
}) => {
  const atFrame = Math.round((bubble.at_pct ?? 0.15) * beatFrames);
  const local = beatLocalFrame - atFrame;
  if (local < 0) return null;

  const pop = spring({
    frame: local,
    fps,
    config: { damping: 11, stiffness: 200, mass: 0.5 },
  });
  const scale = Math.max(0, Math.min(1.2, pop));

  const anchorX = Math.max(0.18, Math.min(0.82, actor.anchor?.x ?? 0.5));
  // Tail tip lands above the head; clamp keeps the bubble out of the top 8%.
  const tailY = Math.max(0.2, (actor.anchor?.y ?? 0.87) - 0.4);
  const leftPct = anchorX * 100;
  const topPct = (tailY - 0.16) * 100; // bubble body sits above its tail

  const text = String(bubble.text || "").toUpperCase();
  const wide = text.length > 18;

  return (
    <div
      style={{
        position: "absolute",
        left: `${leftPct}%`,
        top: `${topPct}%`,
        transform: `translate(-50%, -100%) scale(${scale.toFixed(3)})`,
        transformOrigin: "50% 100%",
        zIndex: 92,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          width: wide ? 640 : 500,
          background: "#FFFDF7",
          border: `9px solid ${INK}`,
          borderRadius: 34,
          padding: "26px 34px",
          boxShadow: `12px 14px 0 ${INK}`,
          textAlign: "center",
        }}
      >
        <span
          style={{
            fontFamily: "BebasNeue, Poppins, sans-serif",
            fontSize: wide ? 46 : 56,
            fontWeight: 400,
            color: INK,
            letterSpacing: 1.5,
            lineHeight: 1.12,
            display: "block",
          }}
        >
          {text}
        </span>
        {/* Tail: ink-outlined triangle pointing down at the head */}
        <svg
          width="72"
          height="52"
          viewBox="0 0 72 52"
          style={{
            position: "absolute",
            left: "50%",
            bottom: -43,
            transform: "translateX(-50%)",
            display: "block",
          }}
        >
          <polygon points="8,0 64,0 36,46" fill={INK} />
          <polygon points="16,0 56,0 36,36" fill="#FFFDF7" />
        </svg>
      </div>
    </div>
  );
};
