import {
  Composition,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
} from "remotion";
import React from "react";
import { Chaipter2DProps, ChaipterScene, WordTiming } from "./types";

/** Warm paper/backdrop color palette */
const PALETTE = {
  cream: "#FFF8E7",
  chaiOrange: "#FF8C42",
  turmeric: "#FFB800",
  mehndiGreen: "#4CAF50",
  brick: "#C84B31",
  darkText: "#2B2229",
};

/** Parallax layer component */
const ParallaxLayer: React.FC<{
  layer: { asset: string; parallax_depth: number; x_drift: number };
  frame: number;
  fps: number;
  width: number;
  height: number;
}> = ({ layer, frame, fps, width, height }) => {
  const progress = frame / fps;
  const xOffset = layer.x_drift * progress;
  const parallaxX = interpolate(
    progress,
    [0, 1],
    [-xOffset * layer.parallax_depth, xOffset * layer.parallax_depth]
  );

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        transform: `translateX(${parallaxX}px)`,
        backgroundColor: PALETTE.cream,
        backgroundImage: `url(${layer.asset})`,
        backgroundSize: "cover",
        backgroundPosition: "center",
        zIndex: Math.floor(layer.parallax_depth * 10),
      }}
    />
  );
};

/** Kinetic caption bar component */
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
  };
}> = ({ words, frame, fps, width, captionStyle }) => {
  const currentTime = frame / fps;
  const activeWord = words.find(
    (w) => currentTime >= w.s && currentTime <= w.e
  );

  if (!activeWord) return null;

  const progressInWord = (currentTime - activeWord.s) / (activeWord.e - activeWord.s);
  const fontSize = captionStyle?.font_size_px || 52;
  const fontFamily = captionStyle?.font_family || "Poppins";
  const fontWeight = captionStyle?.font_weight || "700";
  const color = captionStyle?.color || PALETTE.darkText;
  const strokeColor = captionStyle?.stroke_color || PALETTE.cream;
  const strokeWidth = captionStyle?.stroke_width || 4;

  // Bold bounce animation
  const scale = captionStyle?.animation === "bold_bounce"
    ? interpolate(progressInWord, [0, 0.5, 1], [0.8, 1.1, 1])
    : 1;

  return (
    <div
      style={{
        position: "absolute",
        bottom: "20%",
        left: "50%",
        transform: `translateX(-50%) scale(${scale})`,
        zIndex: 100,
        textAlign: "center",
        maxWidth: width * 0.9,
        padding: "12px 24px",
        borderRadius: "16px",
        backgroundColor: "rgba(255, 248, 231, 0.95)",
        boxShadow: "0 4px 20px rgba(0,0,0,0.15)",
      }}
    >
      <span
        style={{
          fontFamily,
          fontWeight,
          fontSize: `${fontSize}px`,
          color,
          textShadow: `${strokeWidth}px ${strokeWidth}px 0 ${strokeColor}, -${strokeWidth}px ${strokeWidth}px 0 ${strokeColor}, ${strokeWidth}px -${strokeWidth}px 0 ${strokeColor}, -${strokeWidth}px -${strokeWidth}px 0 ${strokeColor}`,
          display: "inline-block",
        }}
      >
        {activeWord.w}
      </span>
    </div>
  );
};

/** Cutout character placeholder */
const CutoutCharacter: React.FC<{
  actor: { cast_id: string; layer: number; expression: string; action: string; facing: string };
  frame: number;
  fps: number;
  width: number;
  height: number;
}> = ({ actor, frame, fps, width, height }) => {
  const progress = frame / fps;
  const bobOffset = Math.sin(progress * 4) * 8; // subtle head bob

  return (
    <div
      style={{
        position: "absolute",
        bottom: "10%",
        left: "50%",
        transform: `translateX(-50%) translateY(${bobOffset}px)`,
        width: width * 0.4,
        height: height * 0.5,
        backgroundColor: PALETTE.chaiOrange,
        borderRadius: "50% 50% 20% 20%",
        zIndex: Math.floor(actor.layer * 10) + 50,
        opacity: 0.9,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: "14px",
        color: PALETTE.cream,
        fontWeight: "600",
        fontFamily: "Poppins",
      }}
    >
      {actor.cast_id} • {actor.expression} • {actor.action}
    </div>
  );
};

/** Main ChaipterShort composition */
export const ChaipterShort: React.FC<Chaipter2DProps> = (props) => {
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
        backgroundColor: PALETTE.cream,
        overflow: "hidden",
        position: "relative",
        fontFamily: "Poppins, Rajdhani, sans-serif",
      }}
    >
      {/* Parallax backdrop layers */}
      {currentShot.layers.map((layer) => (
        <ParallaxLayer
          key={layer.id}
          layer={layer}
          frame={frame}
          fps={fps}
          width={width}
          height={height}
        />
      ))}

      {/* Warm paper texture overlay */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width,
          height,
          backgroundImage: `
            radial-gradient(circle at 20% 30%, rgba(255, 140, 66, 0.08) 0%, transparent 50%),
            radial-gradient(circle at 80% 70%, rgba(255, 184, 0, 0.06) 0%, transparent 50%)
          `,
          pointerEvents: "none",
          zIndex: 10,
        }}
      />

      {/* Cutout stage placeholder - characters */}
      {currentShot.actors.map((actor, idx) => (
        <CutoutCharacter
          key={`${actor.cast_id}-${idx}`}
          actor={actor}
          frame={frame}
          fps={fps}
          width={width}
          height={height}
        />
      ))}

      {/* Synced kinetic caption bar */}
      <CaptionBar
        words={props.words}
        frame={frame}
        fps={fps}
        width={width}
        captionStyle={currentShot.caption_style}
      />

      {/* On-screen text headline (top 15%) */}
      {currentShot.on_screen_text && (
        <div
          style={{
            position: "absolute",
            top: "8%",
            left: "50%",
            transform: "translateX(-50%)",
            zIndex: 90,
            textAlign: "center",
            maxWidth: width * 0.85,
            padding: "10px 20px",
            borderRadius: "12px",
            backgroundColor: "rgba(40, 34, 41, 0.85)",
            color: PALETTE.cream,
            fontSize: "36px",
            fontWeight: "700",
            fontFamily: "Poppins, Rajdhani, sans-serif",
            textShadow: "2px 2px 0 #FF8C42",
          }}
        >
          {currentShot.on_screen_text}
        </div>
      )}

      {/* Title card at top */}
      <div
        style={{
          position: "absolute",
          top: "2%",
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: 95,
          textAlign: "center",
          padding: "6px 16px",
          borderRadius: "10px",
          backgroundColor: PALETTE.chaiOrange,
          color: PALETTE.cream,
          fontSize: "22px",
          fontWeight: "700",
          fontFamily: "Poppins, Rajdhani, sans-serif",
          letterSpacing: "0.5px",
        }}
      >
        {props.title}
      </div>
    </div>
  );
};

/** Root registration - composition ID: Chaipter2DShort */
export const Root: React.FC = () => {
  const fps = 30;
  const durationInFrames = 1800; // 60 seconds at 30fps
  const width = 1080;
  const height = 1920;

  return (
    <>
      <Composition
        id="Chaipter2DShort"
        component={ChaipterShort}
        width={width}
        height={height}
        fps={fps}
        durationInFrames={durationInFrames}
        defaultProps={{
          title: "Chaipter Episode",
          set_id: "indian_street_view",
          style: "deadlock_2d",
          visual_style: "deadlock_2d",
          visual_render_mode: "2d_vector",
          fps: 30,
          total_frames: 1800,
          aspect: "9:16",
          cast: [
            {
              id: "narrator",
              name: "Dadi",
              role: "narrator",
              outfit_style: "kurta",
              outfit_color: "#FF8C42",
              accent_color: "#FFB800",
              hair_style: "bun",
              hair_color: "#2b2229",
              accessories: ["glasses"],
              voice_id: "",
              scale: 1.0,
            },
            {
              id: "protagonist",
              name: "Rohan",
              role: "protagonist",
              outfit_style: "tshirt",
              outfit_color: "#4CAF50",
              accent_color: "#FFF8E7",
              hair_style: "messy",
              hair_color: "#2b2229",
              accessories: [],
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
              set_id: "indian_street_view",
              visual_style: "deadlock_2d",
              light: "golden",
              camera_preset: "static_parallax",
              layers: [
                { id: "bg", asset: "/assets/bg-street.svg", parallax_depth: 0.1, x_drift: 20 },
                { id: "mid", asset: "/assets/mid-stall.svg", parallax_depth: 0.4, x_drift: 50 },
                { id: "fg", asset: "/assets/fg-elements.svg", parallax_depth: 0.8, x_drift: 100 },
              ],
              actors: [
                { cast_id: "narrator", layer: 2, expression: "smile", action: "speak", facing: "right" },
                { cast_id: "protagonist", layer: 3, expression: "curious", action: "listen", facing: "left" },
              ],
              on_screen_text: "Ek chai ki kahani...",
              text_animation: "bold_bounce",
              text_position: "top",
              caption_style: {
                font_family: "Poppins",
                font_weight: "700",
                font_size_px: 52,
                color: "#2B2229",
                stroke_color: "#FFF8E7",
                stroke_width: 4,
                animation: "bold_bounce",
              },
            },
          ],
          director_score: {
            light: "Warm golden hour, soft chai-stall glow",
            texture: "Hand-drawn paper grain, ink bleed, watercolor edges",
            depth: "Parallax layers: bg slow, mid medium, fg fast — 2.5D",
            motion: "Ease-in-out parallax, char bob on talk, whip pan cuts",
            effects: "Dust motes, chai steam, vignette",
            sound: "Street ambience + chai pour + sitar loop",
          },
          words: [
            { w: "Ek", s: 0.5, e: 1.0 },
            { w: "chai", s: 1.0, e: 1.5 },
            { w: "ki", s: 1.5, e: 1.8 },
            { w: "kahani", s: 1.8, e: 2.5 },
          ],
        }}
      />
    </>
  );
};