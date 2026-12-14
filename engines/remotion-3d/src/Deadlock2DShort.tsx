import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Img,
  getStaticFiles,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { CaptionBar, useCaptionFont } from "./EpisodePlayer";
import {
  DEFAULT_CAPTION_CONFIG,
  DEFAULT_FX_CONFIG,
  type CaptionConfig,
  type EpisodeProps,
  type ShotSpec,
} from "./types";

/**
 * Deadlock2DShort — the 2D Frame Upload composition ("2d_frames" visual mode).
 *
 * Pure HTML/Remotion (no Three.js/WebGL): every blueprint shot shows its uploaded still
 * full-bleed with an alternating Ken Burns move, a dark graphic-novel vignette, and the
 * same flash/impact punctuation + kinetic captions as Cartoon3DShort. Still paths arrive
 * as `shot.frame_src` ("jobs/{jobId}/frames/{name}") stamped by the backend; shots without
 * a still (fewer uploads than shots, or pacing splits) hold the previous shot's frame.
 */

let staticFileNames: Set<string> | null = null;
function frameUrlIfExists(relPath: string): string | undefined {
  if (!staticFileNames) {
    try {
      staticFileNames = new Set(getStaticFiles().map((file) => file.name.replace(/\\/g, "/")));
    } catch {
      staticFileNames = new Set();
    }
  }
  const clean = relPath.replace(/^\/+/, "");
  return staticFileNames.has(clean) ? staticFile(clean) : undefined;
}

type OrderedShot = ShotSpec & { index: number };

function kenBurnsTransform(shot: OrderedShot, frame: number): string {
  const span = Math.max(1, shot.b - shot.a);
  const mode = Math.abs(shot.index) % 4;
  const zoomIn = interpolate(frame, [shot.a, shot.b], [1.02, 1.14], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  void span;
  switch (mode) {
    case 0: // slow push-in
      return `scale(${zoomIn})`;
    case 1: // slow pull-out
      return `scale(${interpolate(frame, [shot.a, shot.b], [1.14, 1.02], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })})`;
    case 2: // pan right-to-left
      return `scale(1.16) translateX(${interpolate(frame, [shot.a, shot.b], [2.2, -2.2], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}%)`;
    default: // pan left-to-right
      return `scale(1.16) translateX(${interpolate(frame, [shot.a, shot.b], [-2.2, 2.2], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}%)`;
  }
}

type KineticTextAnimation = "typewriter" | "bold_bounce" | "hype_pop" | "glitch" | "fade_slide" | "none";

const KINETIC_ACCENT_CYAN = "#22D3EE";
const KINETIC_ACCENT_GOLD = "#FACC15";

const KineticOnScreenText: React.FC<{
  text?: string;
  animation?: string;
  position?: "top" | "center" | string;
  shotStartFrame: number;
  shotDurationFrames: number;
  fontFamily?: string;
}> = ({ text, animation, position, shotStartFrame, shotDurationFrames, fontFamily }) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();
  const rawText = (text || "").trim();
  if (!rawText) return null;

  const fpsSafe = fps || 30;
  const localFrame = Math.max(0, frame - shotStartFrame);
  const anim: KineticTextAnimation = (
    ["typewriter", "bold_bounce", "hype_pop", "glitch", "fade_slide", "none"] as const
  ).includes((animation || "") as KineticTextAnimation)
    ? (animation as KineticTextAnimation)
    : "bold_bounce";
  const isCenter = position === "center";
  const scaleByHeight = Math.max(0.5, Math.min(1.15, (height || 1920) / 1920));
  const fontSize = Math.round(
    (rawText.length <= 18 ? 84 : rawText.length <= 28 ? 72 : rawText.length <= 40 ? 62 : 52) * scaleByHeight
  );

  const exitOpacity =
    shotDurationFrames > 12
      ? interpolate(
          localFrame,
          [shotDurationFrames - 7, shotDurationFrames - 1],
          [1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        )
      : 1;

  const bounceSpring = spring({
    frame: localFrame,
    fps: fpsSafe,
    config: { damping: 11, stiffness: 190, mass: 0.85 },
  });
  const bounceScale = interpolate(bounceSpring, [0, 0.55, 0.8, 1], [0.65, 1.08, 0.97, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const underlineScale = spring({
    frame: Math.max(0, localFrame - 4),
    fps: fpsSafe,
    config: { damping: 16, stiffness: 160, mass: 0.7 },
  });

  const fadeProgress = spring({
    frame: localFrame,
    fps: fpsSafe,
    config: { damping: 20, stiffness: 120, mass: 0.8 },
  });
  const fadeOpacity = interpolate(fadeProgress, [0, 1], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeTranslateY = interpolate(fadeProgress, [0, 1], [36, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const typewriterCount = Math.min(rawText.length, Math.floor(localFrame * 0.85) + 1);
  const typewriterText = rawText.slice(0, typewriterCount);
  const cursorVisible = Math.floor(localFrame / 8) % 2 === 0;
  const cursorColor = Math.floor(localFrame / 8) % 2 === 0 ? KINETIC_ACCENT_CYAN : KINETIC_ACCENT_GOLD;

  const glitchBurst =
    localFrame < 30
      ? Math.max(0, 1 - localFrame / 30)
      : localFrame % 54 < 5
        ? 0.35
        : localFrame % 54 < 9
          ? 0.18
          : 0;
  const glitchJitterX =
    glitchBurst > 0
      ? Math.sin(localFrame * 2.7) * 9 * glitchBurst + (localFrame % 3 === 0 ? 4 * glitchBurst : -3 * glitchBurst)
      : 0;
  const glitchOffset = Math.round(7 * glitchBurst);

  const baseTextStyle: React.CSSProperties = {
    fontFamily: `"${fontFamily || "Poppins ExtraBold"}", "Poppins ExtraBold", "Noto Sans Devanagari", Inter, system-ui, sans-serif`,
    fontWeight: 900,
    fontSize,
    lineHeight: 1.12,
    letterSpacing: 0.5,
    textTransform: "uppercase",
    color: "#FFFFFF",
    WebkitTextStroke: "2px rgba(0,0,0,0.9)",
    textShadow: "0 6px 0 rgba(0,0,0,0.85), 0 14px 34px rgba(0,0,0,0.9)",
    wordBreak: "break-word",
  };

  let content: React.ReactNode = rawText;
  let overlayOpacity = exitOpacity;
  let overlayTransform: string | undefined;

  if (anim === "typewriter") {
    content = (
      <>
        {typewriterText}
        <span style={{ color: cursorColor, opacity: cursorVisible ? 1 : 0 }}>▌</span>
      </>
    );
  } else if (anim === "bold_bounce") {
    overlayTransform = `scale(${bounceScale})`;
    content = (
      <>
        {rawText}
        <div
          style={{
            height: 8,
            marginTop: 14,
            borderRadius: 999,
            background: `linear-gradient(90deg, ${KINETIC_ACCENT_CYAN}, ${KINETIC_ACCENT_GOLD})`,
            boxShadow: `0 0 18px ${KINETIC_ACCENT_GOLD}AA, 0 0 34px ${KINETIC_ACCENT_CYAN}66`,
            transform: `scaleX(${Math.max(0, Math.min(1, underlineScale))})`,
            transformOrigin: "center",
          }}
        />
      </>
    );
  } else if (anim === "hype_pop") {
    content = rawText.split(/\s+/).filter(Boolean).map((word, idx) => {
      const wordSpring = spring({
        frame: Math.max(0, localFrame - idx * 4),
        fps: fpsSafe,
        config: { damping: 13, stiffness: 210, mass: 0.7 },
      });
      const wordScale = interpolate(wordSpring, [0, 1], [1.35, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      const wordRotate = interpolate(wordSpring, [0, 1], [idx % 2 === 0 ? 3 : -3, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      const wordOpacity = interpolate(wordSpring, [0, 0.4, 1], [0, 1, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      return (
        <span
          key={`${idx}-${word}`}
          style={{
            display: "inline-block",
            marginRight: idx === 0 ? 0 : "0.28em",
            transform: `scale(${wordScale}) rotate(${wordRotate}deg)`,
            opacity: wordOpacity,
          }}
        >
          {word}
        </span>
      );
    });
  } else if (anim === "glitch") {
    overlayTransform = `translateX(${glitchJitterX}px) skewX(${glitchBurst * 2.2}deg)`;
    content = (
      <span style={{ position: "relative", display: "inline-block" }}>
        <span
          aria-hidden
          style={{
            position: "absolute",
            inset: 0,
            color: KINETIC_ACCENT_CYAN,
            opacity: glitchBurst * 0.9,
            transform: `translateX(${-glitchOffset}px)`,
            pointerEvents: "none",
          }}
        >
          {rawText}
        </span>
        <span
          aria-hidden
          style={{
            position: "absolute",
            inset: 0,
            color: "#DC2626",
            opacity: glitchBurst * 0.85,
            transform: `translateX(${glitchOffset}px)`,
            pointerEvents: "none",
          }}
        >
          {rawText}
        </span>
        <span style={{ position: "relative" }}>{rawText}</span>
      </span>
    );
  } else if (anim === "fade_slide") {
    overlayOpacity = exitOpacity * fadeOpacity;
    overlayTransform = `translateY(${fadeTranslateY}px)`;
  }

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        display: "flex",
        justifyContent: "center",
        alignItems: isCenter ? "center" : "flex-start",
        paddingTop: isCenter ? 0 : Math.round(120 * scaleByHeight),
        paddingBottom: isCenter ? Math.round(260 * scaleByHeight) : 0,
        paddingLeft: 64,
        paddingRight: 64,
        boxSizing: "border-box",
      }}
    >
      <div
        style={{
          maxWidth: 880,
          textAlign: "center",
          background: "rgba(7, 10, 18, 0.78)",
          border: `3px solid ${KINETIC_ACCENT_GOLD}`,
          borderRadius: 24,
          padding: "26px 34px",
          boxShadow: "0 18px 48px rgba(0,0,0,0.75), inset 0 0 0 2px rgba(255,255,255,0.08)",
          opacity: overlayOpacity,
          transform: overlayTransform,
          ...baseTextStyle,
        }}
      >
        {content}
      </div>
    </AbsoluteFill>
  );
};

export const Deadlock2DShort: React.FC<EpisodeProps> = ({ blueprint, words, captionConfig, fxConfig }) => {
  const frame = useCurrentFrame();
  const { height, fps } = useVideoConfig();
  const cap: CaptionConfig = { ...DEFAULT_CAPTION_CONFIG, ...(captionConfig || {}) };
  useCaptionFont(cap.fontFamily);
  const fx = { ...DEFAULT_FX_CONFIG, ...(fxConfig || {}) };

  const orderedShots: OrderedShot[] = useMemo(() => {
    const sorted = [...(blueprint.shots || [])].sort((x, y) => x.a - y.a);
    return sorted.map((s, idx) => {
      const nextA = idx + 1 < sorted.length ? sorted[idx + 1].a : Math.max(s.b, blueprint.total_frames || s.b);
      return {
        ...s,
        index: idx,
        a: idx === 0 ? 0 : s.a,
        b: Math.max(s.a + 1, nextA),
      };
    });
  }, [blueprint.shots, blueprint.total_frames]);

  const activeShot: OrderedShot | undefined = useMemo(() => {
    const exact = orderedShots.find((s) => frame >= s.a && frame < s.b);
    if (exact) return exact;
    for (let i = orderedShots.length - 1; i >= 0; i--) {
      if (orderedShots[i].a <= frame) return orderedShots[i];
    }
    return orderedShots[0];
  }, [orderedShots, frame]);

  if (!activeShot) {
    return <AbsoluteFill style={{ background: "#0B0D14" }} />;
  }

  // Hold the last uploaded frame when a shot has no still of its own.
  let frameSrc: string | undefined;
  for (let i = activeShot.index; i >= 0; i--) {
    const rel = orderedShots[i]?.frame_src;
    if (rel) {
      frameSrc = frameUrlIfExists(rel);
      if (frameSrc) break;
    }
  }

  const localFrame = Math.max(0, frame - activeShot.a);
  const nowSec = frame / (fps || 30);

  const shakeX =
    activeShot.impact_kick && localFrame < 7
      ? (localFrame % 2 === 0 ? 1 : -1) * (1 - localFrame / 7) * 10
      : 0;
  const shakeY =
    activeShot.impact_kick && localFrame < 7 && localFrame % 3 === 0
      ? (1 - localFrame / 7) * 6
      : 0;
  const flashOpacity =
    activeShot.flash_at_start && localFrame < 4 ? (1 - localFrame / 4) * 0.55 : 0;

  const vignetteStrength = fx.vignette ? 0.72 : 0.55;

  return (
    <AbsoluteFill style={{ background: "#0B0D14", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          transform: `translate(${shakeX}px, ${shakeY}px)`,
        }}
      >
        {frameSrc ? (
          <Img
            src={frameSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: kenBurnsTransform(activeShot, frame),
              filter: "contrast(1.12) saturate(1.08) brightness(0.97)",
            }}
          />
        ) : (
          <AbsoluteFill
            style={{
              background:
                "radial-gradient(120% 90% at 50% 42%, #2A3045 0%, #141926 55%, #070A12 100%)",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                color: "rgba(255,255,255,0.82)",
                fontFamily: cap.fontFamily || "Poppins ExtraBold, sans-serif",
                fontSize: 44,
                letterSpacing: 2,
                textTransform: "uppercase",
                textAlign: "center",
                padding: "0 8%",
                textShadow: "0 4px 24px rgba(0,0,0,0.8)",
              }}
            >
              {blueprint.title || "Deadlock 2D"}
            </div>
          </AbsoluteFill>
        )}
      </AbsoluteFill>

      {/* Graphic-novel vignette + edge darkening (always on for the 2D look). */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background: `radial-gradient(115% 85% at 50% 45%, transparent 52%, rgba(0,0,0,${vignetteStrength}) 100%)`,
        }}
      />
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(to bottom, rgba(0,0,0,0.38) 0%, transparent 18%, transparent 78%, rgba(0,0,0,0.45) 100%)",
        }}
      />

      {flashOpacity > 0 && (
        <AbsoluteFill style={{ pointerEvents: "none", background: "#FFFFFF", opacity: flashOpacity }} />
      )}

      <KineticOnScreenText
        text={activeShot.on_screen_text}
        animation={activeShot.text_animation}
        position={activeShot.text_position}
        shotStartFrame={activeShot.a}
        shotDurationFrames={Math.max(1, activeShot.b - activeShot.a)}
        fontFamily={cap.fontFamily}
      />

      {/* CaptionBar springs the active spoken word (scale 1.0 -> 1.12) via remotion spring. */}
      {cap.enabled && <CaptionBar words={words || []} nowSec={nowSec} config={cap} height={height} />}
    </AbsoluteFill>
  );
};
