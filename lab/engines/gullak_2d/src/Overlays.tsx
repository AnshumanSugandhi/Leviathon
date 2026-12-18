/**
 * Gullak 2D decoupled overlay stack.
 *
 * `TopCard`, `Captions`, and `FxLayer` each read their own config object
 * (`topCardConfig`, `captionConfig`, `fxConfig`) and render OUTSIDE the camera
 * rig, so text never shifts, tilts, or blurs with stage parallax.
 */
import React from "react";
import { AbsoluteFill } from "remotion";
import { clampTopCardWords, hexToRgba } from "./spec";
import type {
  GullakCaptionConfig,
  GullakExpression,
  GullakFxConfig,
  GullakShot,
  GullakShotFx,
  GullakTopCardConfig,
  GullakTopCardVariant,
  GullakVariant,
  WordTiming,
} from "./types";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export interface TopCardProps {
  shot: GullakShot;
  shotIndex: number;
  config: GullakTopCardConfig;
  localFrame: number;
  shotFrames: number;
  width: number;
  height: number;
}

const TOP_CARD_VARIANT_ACCENTS: Record<GullakTopCardVariant, string> = {
  horror: "#FFC857",
  law: "#FFD166",
  receipt: "#F2B33D",
  nostalgia: "#F08A3C",
};

/**
 * Per-variant pill colours (mirrors overlay_rules.top_card.variants in the
 * spec). Receipt/nostalgia shots get the crisp cream pill with dark ink text
 * instead of inheriting the dark law/horror config background.
 */
const TOP_CARD_VARIANT_STYLES: Partial<
  Record<GullakTopCardVariant, { background: string; text: string; border: string }>
> = {
  receipt: { background: "rgba(244, 228, 193, 0.96)", text: "#1B1725", border: "#B9472F" },
  nostalgia: { background: "rgba(244, 228, 193, 0.96)", text: "#1B1725", border: "#2C7A7B" },
};

/** Top safe-zone receipt card: <= 5 spoken words, zero engine jargon. */
export const TopCard: React.FC<TopCardProps> = ({
  shot,
  shotIndex,
  config,
  localFrame,
  shotFrames,
  width,
}) => {
  const rawText = shot.top_card?.text || shot.on_screen_text || "";
  const text = clampTopCardWords(rawText, Math.min(5, config.maxWords || 5));
  if (!config.enabled || !text) return null;

  const variant = shot.top_card?.variant || config.variant || "horror";
  const accent = TOP_CARD_VARIANT_ACCENTS[variant] || config.accent;
  // Per-shot variant wins for the pill face (receipt = cream pill, ink text).
  const variantStyle = TOP_CARD_VARIANT_STYLES[variant];
  const pillBackground = variantStyle?.background || config.backgroundColor;
  const pillText = variantStyle?.text || config.textColor;
  const pillBorder = variantStyle?.border || config.borderColor;
  const enterFrames = 10;
  const exitFrames = 8;
  const enter = clamp01(localFrame / enterFrames);
  const exitStart = Math.max(enterFrames, shotFrames - exitFrames);
  const exit = localFrame > exitStart ? 1 - clamp01((localFrame - exitStart) / exitFrames) : 1;
  const presence = enter * exit;
  const translateY = (1 - enter) * -14;
  const highlight = (shot.top_card?.highlight || "").trim().toLowerCase();
  const words = text.split(/\s+/).filter(Boolean);
  const fontSize = config.fontSize || 56;
  const maxWidth = width >= 1600 ? width * 0.62 : width * 0.84;

  const posStyle: React.CSSProperties =
    config.position === "center"
      ? { top: "42%", left: "50%", transform: `translate(-50%, -50%) translateY(${translateY.toFixed(2)}px)`, opacity: presence }
      : config.position === "bottom"
      ? { bottom: `${config.topPct}%`, left: "50%", transform: `translateX(-50%) translateY(${(1 - enter) * 14}px)`, opacity: presence }
      : { top: `${config.topPct}%`, left: "50%", transform: `translateX(-50%) translateY(${translateY.toFixed(2)}px)`, opacity: presence };

  return (
    <div
      style={{
        position: "absolute",
        maxWidth,
        display: "flex",
        alignItems: "center",
        gap: fontSize * 0.34,
        padding: `${fontSize * 0.34}px ${fontSize * 0.7}px`,
        // Ellery-style crisp rounded pill.
        borderRadius: 999,
        background: pillBackground,
        border: `3px solid ${pillBorder}`,
        boxShadow: `0 10px 0 ${hexToRgba(pillBorder, 0.45)}, 0 18px 34px ${hexToRgba("#000000", 0.35)}`,
        fontFamily: `${config.fontFamily}, Anton, Impact, sans-serif`,
        color: pillText,
        textTransform: "uppercase",
        letterSpacing: "0.6px",
        lineHeight: 1.02,
        zIndex: 100,
        ...posStyle,
      }}
    >
      {config.showIndex && (
        <span
          style={{
            flex: "0 0 auto",
            fontSize: fontSize * 0.72,
            color: accent,
            fontWeight: 800,
            opacity: 0.95,
          }}
        >
          {String(shotIndex + 1).padStart(2, "0")}
        </span>
      )}
      <span
        style={{
          fontSize,
          fontWeight: 800,
          whiteSpace: "nowrap",
          overflow: "hidden",
          textOverflow: "ellipsis",
        }}
      >
        {words.map((w, i) => {
          const isHi = highlight.length > 0 && w.toLowerCase().replace(/[^a-z0-9]/g, "") === highlight.replace(/[^a-z0-9]/g, "");
          return (
            <span
              key={`${w}-${i}`}
              style={{
                display: "inline-block",
                color: isHi ? accent : pillText,
                marginRight: i < words.length - 1 ? fontSize * 0.32 : 0,
              }}
            >
              {w}
            </span>
          );
        })}
      </span>
      <span
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: -3,
          height: 5,
          borderRadius: 4,
          background: `linear-gradient(90deg, transparent, ${accent}, transparent)`,
          opacity: 0.85,
        }}
      />
    </div>
  );
};

interface CaptionLine {
  words: WordTiming[];
  start: number;
  end: number;
}

function chunkWords(words: WordTiming[], wordsPerLine: number): CaptionLine[] {
  const size = Math.max(1, Math.min(6, Math.round(wordsPerLine || 3)));
  const lines: CaptionLine[] = [];
  for (let i = 0; i < words.length; i += size) {
    const chunk = words.slice(i, i + size);
    if (!chunk.length) continue;
    lines.push({
      words: chunk,
      start: Math.min(...chunk.map((w) => w.s)),
      end: Math.max(...chunk.map((w) => w.e)),
    });
  }
  return lines;
}

export interface CaptionsProps {
  words: WordTiming[];
  shot: GullakShot;
  config: GullakCaptionConfig;
  frame: number;
  fps: number;
  width: number;
  height: number;
}

/** Bottom safe-zone kinetic captions synced to words.json; active word pops. */
export const Captions: React.FC<CaptionsProps> = ({ words, shot, config, frame, fps, width }) => {
  if (!config.enabled) return null;
  const t = frame / Math.max(1, fps);
  const fontSize = config.fontSize || 54;

  if (!words || words.length === 0) {
    // Fallback: show up to 8 spoken words from the shot beat as a static line.
    const fallback = String(shot.beat_text || "").trim().split(/\s+/).filter(Boolean).slice(-8);
    if (!fallback.length) return null;
    return (
      <div
        style={{
          position: "absolute",
          left: "50%",
          bottom: `${config.bottomPct}%`,
          transform: "translateX(-50%)",
          maxWidth: width * 0.88,
          fontFamily: `${config.fontFamily}, Poppins, sans-serif`,
          fontWeight: 800,
          fontSize,
          color: "#FFF8E7",
          textTransform: config.uppercase ? "uppercase" : "none",
          textAlign: "center",
          WebkitTextStroke: `${config.outlineWidth}px #15111C`,
          paintOrder: "stroke fill",
          textShadow: "0 5px 0 rgba(0,0,0,0.45)",
          zIndex: 110,
        }}
      >
        {fallback.join(" ")}
      </div>
    );
  }

  const lines = chunkWords(words, config.wordsPerLine);
  let activeIdx = -1;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (t >= line.start - 0.06 && t <= line.end + 0.42) {
      // Prefer the line that already started; the later line wins inside overlap.
      if (activeIdx === -1 || t >= line.start) activeIdx = i;
    }
  }
  if (activeIdx === -1) return null;
  const line = lines[activeIdx];
  const activeWord =
    words.find((w) => t >= w.s && t < w.e) ||
    (t >= line.start && t <= line.end ? null : words[words.length - 1]);
  const isKaraoke = config.style === "karaoke";
  const isPill = config.style === "pill";
  const isMinimal = config.style === "minimal";
  const stroke = isMinimal ? undefined : `${config.outlineWidth}px #15111C`;

  return (
    <div
      style={{
        position: "absolute",
        left: "50%",
        bottom: `${config.bottomPct}%`,
        transform: "translateX(-50%)",
        maxWidth: width * 0.9,
        display: "flex",
        flexWrap: "nowrap",
        alignItems: "baseline",
        justifyContent: "center",
        // Horizontal airflow between words: scaling the active word must
        // never let glyphs collide with neighbours (NEHANSTEHUE / 5PERCENT).
        gap: fontSize * 0.42,
        fontFamily: `${config.fontFamily}, Poppins, sans-serif`,
        fontWeight: 800,
        fontSize,
        lineHeight: 1.05,
        textTransform: config.uppercase ? "uppercase" : "none",
        zIndex: 110,
        pointerEvents: "none",
      }}
    >
      {line.words.map((w, i) => {
        const isActive = activeWord ? w === activeWord : false;
        const spoken = t >= w.e;
        const wordDuration = Math.max(0.12, w.e - w.s);
        const local = clamp01((t - w.s) / wordDuration);
        const pop = isActive ? 1 + Math.sin(local * Math.PI) * 0.12 : 1;
        const highlightOn = isKaraoke ? isActive : isActive || spoken;
        const color = highlightOn ? config.highlightColor : "#FFF8E7";
        return (
          <span
            key={`${w.w}-${i}`}
            style={{
              display: "inline-block",
              flex: "0 0 auto",
              flexShrink: 0,
              color,
              WebkitTextStroke: stroke,
              paintOrder: "stroke fill",
              textShadow: isMinimal ? "none" : "0 4px 0 rgba(0,0,0,0.42)",
              transform: `translateY(${isActive ? -4 : 0}px) scale(${pop.toFixed(3)})`,
              transformOrigin: "50% 80%",
              // Reserved horizontal padding + active-word margin compensation:
              // the scaled glyphs grow into this space instead of neighbours.
              paddingLeft: fontSize * 0.14,
              paddingRight: fontSize * 0.14,
              marginLeft: isActive ? fontSize * 0.16 : 0,
              marginRight: isActive ? fontSize * 0.16 : 0,
              padding: isPill ? `${fontSize * 0.08}px ${fontSize * 0.24}px` : undefined,
              borderRadius: isPill ? fontSize * 0.3 : undefined,
              background: isPill
                ? isActive
                  ? hexToRgba(config.highlightColor, 0.94)
                  : "rgba(20, 16, 28, 0.78)"
                : undefined,
              opacity: isKaraoke && !spoken && !isActive ? 0.78 : 1,
            }}
          >
            {w.w}
          </span>
        );
      })}
    </div>
  );
};

export interface FxLayerProps {
  fxConfig: GullakFxConfig;
  shotFx?: GullakShotFx;
  variant: GullakVariant;
  frame: number;
  fps: number;
  localFrame: number;
  width: number;
  height: number;
}

/** Deterministic film grain, vignette, dust, fog, rain, and shot-cut flash. */
export const FxLayer: React.FC<FxLayerProps> = ({
  fxConfig,
  shotFx,
  variant,
  frame,
  fps,
  localFrame,
  width,
  height,
}) => {
  const t = frame / Math.max(1, fps || 30);
  const grainSeed = (Math.floor(frame / 4) % 89) + 1;
  const grainId = "gullak-grain";
  const grainOpacity = variant === "deadlock_gullak_horror" ? 0.14 : 0.1;
  const wantFog = fxConfig.fog || Boolean(shotFx?.fog) || variant === "deadlock_gullak_horror";
  const wantRain = fxConfig.rain || Boolean(shotFx?.rain);
  const flashOn = fxConfig.flashOnCuts && Boolean(shotFx?.flash_at_start) && localFrame < 5;
  const flashOpacity = flashOn ? 0.5 * (1 - localFrame / 5) : 0;

  return (
    <>
      {fxConfig.vignette && (
        <AbsoluteFill
          style={{
            background:
              variant === "deadlock_gullak_horror"
                ? "radial-gradient(ellipse at 50% 46%, rgba(0,0,0,0) 42%, rgba(5,6,14,0.42) 76%, rgba(3,4,10,0.82) 100%)"
                : "radial-gradient(ellipse at 50% 46%, rgba(0,0,0,0) 50%, rgba(27,23,37,0.18) 78%, rgba(27,23,37,0.44) 100%)",
            zIndex: 80,
            pointerEvents: "none",
          }}
        />
      )}

      {wantFog && (
        <AbsoluteFill style={{ zIndex: 82, pointerEvents: "none", overflow: "hidden" }}>
          {[0, 1, 2].map((i) => {
            const driftX = Math.sin(t * 0.16 + i * 2.1) * 46;
            const driftY = Math.cos(t * 0.11 + i * 1.4) * 18;
            const fogColor = variant === "deadlock_gullak_horror" ? "#8A93C8" : "#F4C88E";
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: `-10%`,
                  top: `${38 + i * 17}%`,
                  width: "120%",
                  height: "34%",
                  background: `radial-gradient(ellipse at ${30 + i * 20}% 50%, ${hexToRgba(fogColor, 0.23)} 0%, ${hexToRgba(fogColor, 0.1)} 42%, rgba(0,0,0,0) 72%)`,
                  transform: `translate(${driftX.toFixed(2)}px, ${driftY.toFixed(2)}px)`,
                  filter: "blur(14px)",
                }}
              />
            );
          })}
        </AbsoluteFill>
      )}

      {wantRain && (
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          style={{ position: "absolute", inset: 0, zIndex: 84, pointerEvents: "none" }}
        >
          {Array.from({ length: 46 }).map((_, i) => {
            const speed = 0.75 + (i % 5) * 0.16;
            const x = (i * 197 + 53) % width;
            const y = ((i * 311 + t * speed * 1250) % (height + 180)) - 120;
            const len = 38 + (i % 4) * 16;
            return (
              <line
                key={i}
                x1={x}
                y1={y}
                x2={x - len * 0.24}
                y2={y + len}
                stroke="#BFD6E8"
                strokeWidth={3}
                strokeLinecap="round"
                opacity={0.2 + (i % 3) * 0.08}
              />
            );
          })}
        </svg>
      )}

      {fxConfig.dustMotes && (
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          style={{ position: "absolute", inset: 0, zIndex: 83, pointerEvents: "none" }}
        >
          {Array.from({ length: 22 }).map((_, i) => {
            const baseX = (i * 173 + 29) % width;
            const baseY = (i * 251 + 61) % height;
            const dx = Math.sin(t * (0.28 + (i % 4) * 0.08) + i * 1.7) * (16 + (i % 5) * 5);
            const dy = Math.cos(t * (0.22 + (i % 3) * 0.07) + i * 1.1) * (12 + (i % 4) * 4);
            const r = 2.2 + (i % 4) * 1.3;
            const dawn = 0.2 + 0.24 * Math.sin(t * 0.9 + i * 0.7);
            const fill = variant === "deadlock_gullak_horror" ? "#FFD37A" : "#FFE7B0";
            return (
              <circle
                key={i}
                cx={baseX + dx}
                cy={baseY + dy}
                r={r}
                fill={fill}
                opacity={Math.max(0.08, dawn)}
              />
            );
          })}
        </svg>
      )}

      {fxConfig.filmGrain && (
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
          style={{ position: "absolute", inset: 0, zIndex: 85, opacity: grainOpacity, mixBlendMode: "overlay", pointerEvents: "none" }}
        >
          <defs>
            <filter id={grainId} x="0" y="0" width="100%" height="100%">
              <feTurbulence type="fractalNoise" baseFrequency="0.86" numOctaves={2} seed={grainSeed} stitchTiles="stitch" />
              <feColorMatrix type="saturate" values="0" />
            </filter>
          </defs>
          <rect x="0" y="0" width={width} height={height} filter={`url(#${grainId})`} />
        </svg>
      )}

      {flashOpacity > 0 && (
        <AbsoluteFill
          style={{
            zIndex: 88,
            backgroundColor: variant === "deadlock_gullak_horror" ? "#FFE9B8" : "#FFF6E2",
            opacity: flashOpacity,
            pointerEvents: "none",
          }}
        />
      )}
    </>
  );
};

export interface OverlayStackProps {
  shot: GullakShot;
  shotIndex: number;
  localFrame: number;
  shotFrames: number;
  frame: number;
  fps: number;
  width: number;
  height: number;
  variant: GullakVariant;
  words: WordTiming[];
  topCardConfig: GullakTopCardConfig;
  captionConfig: GullakCaptionConfig;
  fxConfig: GullakFxConfig;
  activeExpression?: GullakExpression;
}

/** Decoupled overlay stack: FX → TopCard → Captions (all outside camera rig). */
export const OverlayStack: React.FC<OverlayStackProps> = ({
  shot,
  shotIndex,
  localFrame,
  shotFrames,
  frame,
  fps,
  width,
  height,
  variant,
  words,
  topCardConfig,
  captionConfig,
  fxConfig,
}) => {
  return (
    <>
      <FxLayer
        fxConfig={fxConfig}
        shotFx={shot.fx}
        variant={variant}
        frame={frame}
        fps={fps}
        localFrame={localFrame}
        width={width}
        height={height}
      />
      <TopCard
        shot={shot}
        shotIndex={shotIndex}
        config={topCardConfig}
        localFrame={localFrame}
        shotFrames={shotFrames}
        width={width}
        height={height}
      />
      <Captions words={words} shot={shot} config={captionConfig} frame={frame} fps={fps} width={width} height={height} />
    </>
  );
};
