import {
  Composition,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
} from "remotion";
import React from "react";
import { CelAnimeProps, CelScene, WordTiming } from "./types";

/** Dark cel-anime color palette */
const PALETTE = {
  midnight: "#0D1117",
  blood: "#C83E3B",
  neonCyan: "#00FFFF",
  gold: "#FACC15",
  steel: "#4A5568",
  white: "#FFFFFF",
  deepBlack: "#0A0A0A",
};

/** Panel frame with bold ink border */
const PanelFrame: React.FC<{
  frame: number;
  fps: number;
  width: number;
  height: number;
  flashAtStart: boolean;
}> = ({ frame, fps, width, height, flashAtStart }) => {
  const progress = frame / fps;
  const flashProgress = progress * 30; // flash lasts ~1 second at 30fps
  const flashOpacity = flashAtStart && flashProgress < 1
    ? interpolate(flashProgress, [0, 0.3, 1], [1, 0.5, 0])
    : 0;

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        border: "4px solid #1A1A1A",
        boxSizing: "border-box",
        boxShadow: `
          inset 0 0 60px rgba(0, 0, 0, 0.8),
          0 0 40px rgba(0, 255, 255, 0.1),
          inset 0 0 0 2px #00FFFF
        `,
        zIndex: 50,
        pointerEvents: "none",
      }}
    >
      {flashAtStart && flashProgress < 1 && (
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width,
            height,
            backgroundColor: "white",
            opacity: flashOpacity,
            pointerEvents: "none",
            zIndex: 100,
          }}
        />
      )}
    </div>
  );
};

/** Rim lighting glow effect */
const RimLight: React.FC<{
  frame: number;
  fps: number;
  width: number;
  height: number;
}> = ({ frame, fps, width, height }) => {
  const progress = frame / fps;
  const pulse = Math.sin(progress * 2) * 0.3 + 0.7;

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        background: `
          radial-gradient(ellipse at 50% 20%, rgba(0, 255, 255, ${0.08 * pulse}) 0%, transparent 60%),
          radial-gradient(ellipse at 50% 80%, rgba(200, 62, 59, ${0.06 * pulse}) 0%, transparent 50%)
        `,
        pointerEvents: "none",
        zIndex: 10,
      }}
    />
  );
};

/** Impact flash cut */
const ImpactFlash: React.FC<{
  frame: number;
  fps: number;
  width: number;
  height: number;
  impactKick: boolean;
}> = ({ frame, fps, width, height, impactKick }) => {
  const progress = frame / fps;
  // Simple impact flash every ~2 seconds for demo
  const cycleProgress = (progress % 2) / 2;
  const flashOpacity = impactKick && cycleProgress < 0.1
    ? interpolate(cycleProgress, [0, 0.05, 0.1], [0, 0.9, 0])
    : 0;

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        backgroundColor: "white",
        opacity: flashOpacity,
        pointerEvents: "none",
        zIndex: 90,
      }}
    />
  );
};

/** Kinetic caption bar with glitch effect */
const CaptionBar: React.FC<{
  words: WordTiming[];
  frame: number;
  fps: number;
  width: number;
  captionStyle?: {
    font_family: string;
    font_weight: string;
    font_size_px: number;
    color: string;
    stroke_color: string;
    stroke_width: number;
    animation: string;
    glitch_intensity?: number;
  };
}> = ({ words, frame, fps, width, captionStyle }) => {
  const currentTime = frame / fps;
  const activeWord = words.find(
    (w) => currentTime >= w.s && currentTime <= w.e
  );

  if (!activeWord) return null;

  const progressInWord = (currentTime - activeWord.s) / (activeWord.e - activeWord.s);
  const fontSize = captionStyle?.font_size_px || 56;
  const fontFamily = captionStyle?.font_family || "Orbitron";
  const fontWeight = captionStyle?.font_weight || "700";
  const color = captionStyle?.color || PALETTE.neonCyan;
  const strokeColor = captionStyle?.stroke_color || PALETTE.deepBlack;
  const strokeWidth = captionStyle?.stroke_width || 3;
  const glitchIntensity = captionStyle?.glitch_intensity || 0.3;

  // Glitch animation
  const glitchOffsetX = captionStyle?.animation === "glitch"
    ? Math.sin(currentTime * 50) * glitchIntensity * 4
    : 0;
  const glitchOffsetY = captionStyle?.animation === "glitch"
    ? Math.cos(currentTime * 47) * glitchIntensity * 2
    : 0;

  // Hype pop animation
  const scale = captionStyle?.animation === "hype_pop"
    ? interpolate(progressInWord, [0, 0.3, 1], [0.5, 1.2, 1])
    : captionStyle?.animation === "bold_bounce"
    ? interpolate(progressInWord, [0, 0.5, 1], [0.8, 1.15, 1])
    : 1;

  return (
    <div
      style={{
        position: "absolute",
        top: "45%",
        left: "50%",
        transform: `translateX(-50%) translateY(-50%) scale(${scale}) translate(${glitchOffsetX}px, ${glitchOffsetY}px)`,
        zIndex: 100,
        textAlign: "center",
        maxWidth: width * 0.85,
        padding: "16px 32px",
        borderRadius: "8px",
        backgroundColor: "rgba(13, 17, 23, 0.9)",
        border: `2px solid ${PALETTE.neonCyan}`,
        boxShadow: `
          0 0 20px rgba(0, 255, 255, 0.3),
          inset 0 0 20px rgba(0, 255, 255, 0.1)
        `,
        clipPath: "polygon(10% 0, 100% 0, 100% 70%, 90% 100%, 0 100%, 0 30%)",
      }}
    >
      <span
        style={{
          fontFamily,
          fontWeight,
          fontSize: `${fontSize}px`,
          color,
          textShadow: `
            ${strokeWidth}px ${strokeWidth}px 0 ${strokeColor},
            -${strokeWidth}px ${strokeWidth}px 0 ${strokeColor},
            ${strokeWidth}px -${strokeWidth}px 0 ${strokeColor},
            -${strokeWidth}px -${strokeWidth}px 0 ${strokeColor},
            0 0 10px ${color}
          `,
          display: "inline-block",
          letterSpacing: "2px",
          textTransform: "uppercase",
        }}
      >
        {activeWord.w}
      </span>
    </div>
  );
};

/** Cel-shaded character placeholder */
const CelCharacter: React.FC<{
  actor: {
    cast_id: string;
    anchor: string;
    expression: string;
    action: string;
    facing: string;
    pov_action?: string;
  };
  frame: number;
  fps: number;
  width: number;
  height: number;
}> = ({ actor, frame, fps, width, height }) => {
  const progress = frame / fps;

  return (
    <div
      style={{
        position: "absolute",
        bottom: "15%",
        left: "50%",
        transform: "translateX(-50%)",
        width: width * 0.35,
        height: height * 0.45,
        background: `
          linear-gradient(180deg, #1A1A2E 0%, #0D0D0D 100%)
        `,
        border: "3px solid #00FFFF",
        borderRadius: "20px 20px 8px 8px",
        zIndex: 30,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: "8px",
        fontSize: "12px",
        color: PALETTE.neonCyan,
        fontWeight: "600",
        fontFamily: "Orbitron, Rajdhani, sans-serif",
        textTransform: "uppercase",
        letterSpacing: "1px",
        boxShadow: `
          0 0 30px rgba(0, 255, 255, 0.2),
          inset 0 0 20px rgba(0, 255, 255, 0.05)
        `,
        clipPath: "polygon(15% 0, 100% 0, 100% 100%, 0 100%, 0 15%)",
      }}
    >
      <div>{actor.cast_id}</div>
      <div style={{ fontSize: "10px", color: PALETTE.gold }}>{actor.expression}</div>
      <div style={{ fontSize: "10px", color: PALETTE.blood }}>{actor.action}</div>
      {actor.pov_action && (
        <div style={{ fontSize: "9px", color: PALETTE.steel }}>POV: {actor.pov_action}</div>
      )}
    </div>
  );
};

/** Speed lines for impact */
const SpeedLines: React.FC<{
  frame: number;
  fps: number;
  width: number;
  height: number;
  impactKick: boolean;
}> = ({ frame, fps, width, height, impactKick }) => {
  const progress = frame / fps;
  const cycleProgress = (progress % 1.5) / 1.5;
  const opacity = impactKick && cycleProgress < 0.3
    ? interpolate(cycleProgress, [0, 0.15, 0.3], [0, 0.6, 0])
    : 0;

  if (opacity === 0) return null;

  const lines = Array.from({ length: 12 }, (_, i) => i);

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        pointerEvents: "none",
        zIndex: 40,
        opacity,
      }}
    >
      {lines.map((i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            top: "50%",
            left: "50%",
            width: "2px",
            height: height * 0.8,
            background: `linear-gradient(180deg, transparent, ${PALETTE.neonCyan}, transparent)`,
            transformOrigin: "center center",
            transform: `rotate(${i * 30}deg) translateY(-50%)`,
            opacity: 0.5 + Math.sin(i) * 0.3,
          }}
        />
      ))}
    </div>
  );
};

/** Main CelAnimeShort composition */
export const CelAnimeShort: React.FC<CelAnimeProps> = (props) => {
  const { width, height, fps } = useVideoConfig();
  const frame = useCurrentFrame();

  // Find current shot based on frame
  const currentTime = frame / fps;
  const currentShot = props.shots.find(
    (s) => currentTime >= s.start_sec && currentTime <= s.end_sec
  ) || props.shots[0];

  return (
    <div
      style={{
        width,
        height,
        backgroundColor: PALETTE.midnight,
        overflow: "hidden",
        position: "relative",
        fontFamily: "Orbitron, Rajdhani, sans-serif",
      }}
    >
      {/* Deep black base with subtle texture */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width,
          height,
          backgroundImage: `
            radial-gradient(ellipse at 50% 50%, rgba(200, 62, 59, 0.05) 0%, transparent 70%),
            url("data:image/svg+xml,%3Csvg viewBox='0 0 400 400' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E")
          `,
          backgroundSize: "cover",
          opacity: 0.03,
          pointerEvents: "none",
          zIndex: 1,
        }}
      />

      {/* Rim lighting glow */}
      <RimLight frame={frame} fps={fps} width={width} height={height} />

      {/* Panel frame with bold ink border */}
      <PanelFrame
        frame={frame}
        fps={fps}
        width={width}
        height={height}
        flashAtStart={currentShot.flash_at_start}
      />

      {/* Impact flash cut */}
      <ImpactFlash
        frame={frame}
        fps={fps}
        width={width}
        height={height}
        impactKick={currentShot.impact_kick}
      />

      {/* Speed lines on impact */}
      <SpeedLines
        frame={frame}
        fps={fps}
        width={width}
        height={height}
        impactKick={currentShot.impact_kick}
      />

      {/* Cel-shaded characters */}
      {currentShot.actors.map((actor, idx) => (
        <CelCharacter
          key={`${actor.cast_id}-${idx}`}
          actor={actor}
          frame={frame}
          fps={fps}
          width={width}
          height={height}
        />
      ))}

      {/* Synced kinetic caption bar with glitch */}
      <CaptionBar
        words={props.words}
        frame={frame}
        fps={fps}
        width={width}
        captionStyle={currentShot.caption_style}
      />

      {/* On-screen text headline (center-weighted) */}
      {currentShot.on_screen_text && (
        <div
          style={{
            position: "absolute",
            top: "30%",
            left: "50%",
            transform: "translateX(-50%)",
            zIndex: 80,
            textAlign: "center",
            maxWidth: width * 0.8,
            padding: "12px 24px",
            borderRadius: "4px",
            backgroundColor: "rgba(13, 17, 23, 0.95)",
            border: `2px solid ${PALETTE.blood}`,
            color: PALETTE.neonCyan,
            fontSize: "32px",
            fontWeight: "700",
            fontFamily: "Orbitron, Rajdhani, sans-serif",
            letterSpacing: "3px",
            textTransform: "uppercase",
            textShadow: `
              0 0 10px ${PALETTE.neonCyan},
              2px 2px 0 ${PALETTE.deepBlack}
            `,
            clipPath: "polygon(12% 0, 100% 0, 100% 75%, 88% 100%, 0 100%, 0 25%)",
          }}
        >
          {currentShot.on_screen_text}
        </div>
      )}

      {/* Title card at top */}
      <div
        style={{
          position: "absolute",
          top: "3%",
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: 95,
          textAlign: "center",
          padding: "8px 20px",
          borderRadius: "4px",
          backgroundColor: PALETTE.deepBlack,
          border: `2px solid ${PALETTE.gold}`,
          color: PALETTE.gold,
          fontSize: "20px",
          fontWeight: "700",
          fontFamily: "Orbitron, Rajdhani, sans-serif",
          letterSpacing: "4px",
          textTransform: "uppercase",
          clipPath: "polygon(10% 0, 100% 0, 100% 100%, 0 100%, 0 10%)",
        }}
      >
        {props.title}
      </div>
    </div>
  );
};

/** Root registration - composition ID: CelAnimeShort */
export const Root: React.FC = () => {
  const fps = 30;
  const durationInFrames = 1800; // 60 seconds at 30fps
  const width = 1080;
  const height = 1920;

  return (
    <>
      <Composition
        id="CelAnimeShort"
        component={CelAnimeShort}
        width={width}
        height={height}
        fps={fps}
        durationInFrames={durationInFrames}
        defaultProps={{
          title: "CEL ANIME EPISODE",
          set_id: "dark_apartment",
          style: "pov_toon_3d",
          visual_style: "pov_toon_3d",
          visual_render_mode: "cel_shaded",
          fps: 30,
          total_frames: 1800,
          aspect: "9:16",
          cast: [
            {
              id: "protagonist",
              name: "Arjun",
              role: "protagonist",
              outfit_style: "coat",
              outfit_color: "#1A1A2E",
              accent_color: "#C83E3B",
              hair_style: "messy",
              hair_color: "#0D0D0D",
              accessories: [],
              voice_id: "",
              scale: 1.0,
            },
            {
              id: "antagonist",
              name: "The Voice",
              role: "radio",
              outfit_style: "coat",
              outfit_color: "#0A0A0A",
              accent_color: "#00FFFF",
              hair_style: "slick",
              hair_color: "#0D0D0D",
              accessories: ["headphones"],
              voice_id: "",
              scale: 1.0,
            },
          ],
          shots: [
            {
              id: "shot-1",
              trigger_word_index: 0,
              start_sec: 0,
              end_sec: 60,
              set_id: "dark_apartment",
              visual_style: "pov_toon_3d",
              light: "dramatic_dim",
              camera_preset: "dutch_angle_push_in",
              camera_roll_deg: 5,
              dof_blur_px: 8,
              flash_at_start: true,
              impact_kick: true,
              lighting_mode: "dramatic_dim",
              pov_action: "hold_phone",
              actors: [
                {
                  cast_id: "protagonist",
                  anchor: "center",
                  expression: "shocked",
                  action: "react",
                  actions: ["flinch", "stare"],
                  facing: "camera",
                  pov_action: "hold_phone",
                },
                {
                  cast_id: "antagonist",
                  anchor: "offscreen",
                  expression: "deadpan",
                  action: "speak",
                  facing: "left",
                  pov_action: "hold_radio",
                },
              ],
              props: ["smartphone", "shadow_figure"],
              on_screen_text: "THE CALL CHANGES EVERYTHING",
              text_animation: "glitch",
              text_position: "center",
              caption_style: {
                font_family: "Orbitron",
                font_weight: "700",
                font_size_px: 56,
                color: "#00FFFF",
                stroke_color: "#0A0A0A",
                stroke_width: 3,
                animation: "glitch",
                glitch_intensity: 0.4,
              },
              hero_prop: {
                type: "smartphone",
                title: "UNKNOWN CALLER",
                value: "00:00:00",
                accent: "#C83E3B",
              },
            },
          ],
          director_score: {
            light: "Harsh single-source key, deep crush blacks, neon cyan rim",
            texture: "Cel shading: flat base + 1-tone shadow, thick ink outlines (2-3px)",
            depth: "FG char pop, BG bokeh, dutch angle tension",
            motion: "Pose-to-pose, hold frames on impact, speed lines, freeze frames",
            effects: "Glitch text, screen shake, chromatic aberration, film grain",
            sound: "Low hum + heartbeat + sudden silence + impact booms",
          },
          words: [
            { w: "THE", s: 0.5, e: 0.9 },
            { w: "CALL", s: 0.9, e: 1.4 },
            { w: "CHANGES", s: 1.4, e: 2.0 },
            { w: "EVERYTHING", s: 2.0, e: 3.0 },
          ],
        }}
      />
    </>
  );
};