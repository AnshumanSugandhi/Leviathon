/**
 * ChupChaap2DShort — fast-paced pure-2D Remotion composition for ChupChaap
 * Shorts (`chupchaap_2d/v1` beat blueprints).
 *
 * Render order:
 *   scene:      CameraRig(set + actors) → screen-space overlays
 *               (CalloutTag / SpeechBubble / StampOverlay / punch caption)
 *   prop_macro: CardBackdrop + full-frame animated prop close-up
 *   info_card:  CardBackdrop + thick-bordered graphic card
 *
 * CPU-render rules honored: SVG + HTML/CSS only, no Three.js/WebGL, no CSS
 * blur()/drop-shadow(), no heavy multi-layer box-shadows (hard offset blocks
 * instead). All motion deterministic from frame number.
 */
import React from "react";
import { AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { CameraRig, evaluateCameraTransform } from "./CameraRig";
import { CharacterRig } from "./CharacterRig";
import { BossCabinBackdrop, BossCabinDesk } from "./sets/BossCabinSet";
import { WorliRooftopSet } from "./sets/WorliRooftopSet";
import { CalloutTag } from "./overlays/CalloutTag";
import { SpeechBubble } from "./overlays/SpeechBubble";
import { StampOverlay } from "./overlays/StampOverlay";
import { InfoCard } from "./overlays/InfoCard";
import { PropMacro } from "./overlays/PropMacro";
import { INK, clamp01, resolveBlueprint } from "./spec";
import type { ChupActor, ChupBeat, ChupChaap2DProps } from "./types";

function resolveAudioSrc(audio: string | undefined | null): string | null {
  const clean = String(audio || "").trim();
  if (!clean) return null;
  if (/^(https?:)?\/\//i.test(clean) || /^(data|blob):/i.test(clean)) return clean;
  const publicRel = clean.replace(/^public[\\/]/i, "").replace(/^[\\/]+/, "");
  return staticFile(publicRel);
}

/** Resolve actor.look_at (cast_id / left / right / camera) to a screen direction. */
function resolveLookAt(actor: ChupActor, actors: ChupActor[]): string {
  const raw = String(actor.look_at || "").trim();
  if (raw && raw !== "camera") {
    const target = actors.find((a) => a.cast_id === raw);
    if (target) {
      const ownX = actor.anchor?.x ?? 0.5;
      const targetX = target.anchor?.x ?? ownX;
      return targetX < ownX ? "left" : targetX > ownX ? "right" : "camera";
    }
    if (raw === "left" || raw === "right") return raw;
  }
  if (actors.length >= 2 && !raw) {
    const ownX = actor.anchor?.x ?? 0.5;
    return ownX < 0.5 ? "right" : ownX > 0.5 ? "left" : "camera";
  }
  return raw || "camera";
}

/** Solo close-up hiding: tight cameras drop every off-focus actor. */
function actorVisibleInCamera(actor: ChupActor, beat: ChupBeat): boolean {
  if (beat.camera === "tight_left") return (actor.anchor?.x ?? 0.5) < 0.5;
  if (beat.camera === "tight_right") return (actor.anchor?.x ?? 0.5) >= 0.5;
  return true;
}

const FONT_STYLE = `
@font-face {
  font-family: 'BebasNeue';
  src: url('${staticFile("fonts/BebasNeue-Regular.ttf")}') format('truetype');
  font-weight: 400;
  font-style: normal;
}
@font-face {
  font-family: 'Poppins';
  src: url('${staticFile("fonts/Poppins-ExtraBold.ttf")}') format('truetype');
  font-weight: 800;
  font-style: normal;
}
`;

/** Minimal 2-3 word bottom punch highlight (scene beats only). */
const PunchCaption: React.FC<{ text: string; beatLocalFrame: number; beatFrames: number }> = ({
  text,
  beatLocalFrame,
  beatFrames,
}) => {
  const appearAt = Math.round(beatFrames * 0.12);
  if (beatLocalFrame < appearAt) return null;
  return (
    <div
      style={{
        position: "absolute",
        bottom: "6.5%",
        left: "50%",
        transform: "translateX(-50%)",
        background: INK,
        color: "#FFD166",
        fontFamily: "BebasNeue, Poppins, sans-serif",
        fontSize: 64,
        letterSpacing: 3,
        padding: "14px 44px",
        borderRadius: 999,
        border: "6px solid #FFD166",
        zIndex: 88,
        whiteSpace: "nowrap",
      }}
    >
      {text.toUpperCase()}
    </div>
  );
};

export const ChupChaap2DShort: React.FC<ChupChaap2DProps> = (props) => {
  const frame = useCurrentFrame();
  const video = useVideoConfig();
  const fps = Math.max(1, video.fps || 30);
  const width = video.width || 1080;
  const height = video.height || 1920;

  const bp = resolveBlueprint(props);
  const beats = bp?.beats || [];
  const totalFrames = Math.max(1, bp?.total_frames || 1871);

  const voiceSrc = resolveAudioSrc(props.audio ?? bp?.audio);
  const sfxSrc = props.muteSfx ? null : resolveAudioSrc(props.sfxAudio ?? bp?.sfx_audio);
  const timeSec = frame / fps;

  const beat: ChupBeat | undefined =
    beats.find((b) => frame >= b.a && frame < b.b) || beats[beats.length - 1];

  if (!bp || !beat) {
    return (
      <AbsoluteFill style={{ backgroundColor: INK, justifyContent: "center", alignItems: "center" }}>
        <span style={{ color: "#FFD166", fontFamily: "Poppins, sans-serif", fontSize: 40 }}>
          No chupchaap_2d/v1 blueprint in props
        </span>
      </AbsoluteFill>
    );
  }

  const castById = new Map((bp.cast || []).map((c) => [c.id, c]));
  const beatFrames = Math.max(1, beat.b - beat.a);
  const beatLocalFrame = Math.max(0, frame - beat.a);
  const beatProgress = clamp01(beatLocalFrame / beatFrames);
  const words = bp.words || [];
  const backdrop = beat.backdrop || "slate";

  let content: React.ReactNode = null;

  if (beat.kind === "scene") {
    const actors = (beat.actors || []).filter((a) => actorVisibleInCamera(a, beat));
    const camera = evaluateCameraTransform({
      camera: beat.camera || "hold",
      progress: beatProgress,
      localFrame: beatLocalFrame,
    });
    const isCabin = beat.set !== "worli_rooftop";
    const bubbleActor = beat.speech_bubble
      ? (beat.actors || []).find((a) => a.cast_id === beat.speech_bubble?.cast_id)
      : undefined;

    content = (
      <>
        <CameraRig transform={camera}>
          {/* Background plate behind the cast */}
          {isCabin ? <BossCabinBackdrop frame={frame} /> : <WorliRooftopSet frame={frame} />}
          {actors.map((actor, idx) => (
            <CharacterRig
              key={`${actor.cast_id}-${idx}`}
              actor={{ ...actor, look_at: resolveLookAt(actor, beat.actors || []) }}
              cast={castById.get(actor.cast_id)}
              frame={frame}
              fps={fps}
              localFrame={beatLocalFrame}
              beatProgress={beatProgress}
              width={width}
              height={height}
              words={words}
              time={timeSec}
              totalActors={actors.length}
            />
          ))}
          {/* Cabin foreground: mahogany desk in FRONT of lower torsos/legs so
              Boss & Bunty read waist-up behind the desk (never on the drawers). */}
          {isCabin && <BossCabinDesk />}
        </CameraRig>

        {beat.callout_tag && (
          <CalloutTag tag={beat.callout_tag} beatLocalFrame={beatLocalFrame} beatFrames={beatFrames} />
        )}
        {beat.speech_bubble && bubbleActor && (
          <SpeechBubble
            bubble={beat.speech_bubble}
            actor={bubbleActor}
            beatLocalFrame={beatLocalFrame}
            beatFrames={beatFrames}
            fps={fps}
          />
        )}
        {beat.stamp && (
          /* Scene stamps live in the upper safe zone (15-22%) — never over faces. */
          <StampOverlay
            stamp={beat.stamp}
            beatLocalFrame={beatLocalFrame}
            beatFrames={beatFrames}
            centerYpct={0.18}
            scaleX={0.75}
          />
        )}
        {beat.punch_text && (
          <PunchCaption text={beat.punch_text} beatLocalFrame={beatLocalFrame} beatFrames={beatFrames} />
        )}
      </>
    );
  } else if (beat.kind === "prop_macro" && beat.prop_macro) {
    content = (
      <PropMacro
        kind={beat.prop_macro}
        backdrop={backdrop}
        frame={frame}
        beatLocalFrame={beatLocalFrame}
        beatFrames={beatFrames}
      />
    );
  } else if (beat.kind === "info_card" && beat.layout) {
    content = (
      <InfoCard
        layout={beat.layout}
        card={beat.card || {}}
        backdrop={backdrop}
        frame={frame}
        beatLocalFrame={beatLocalFrame}
        beatFrames={beatFrames}
      />
    );
  }

  return (
    <AbsoluteFill style={{ backgroundColor: INK, overflow: "hidden" }}>
      <style>{FONT_STYLE}</style>
      {voiceSrc && <Audio src={voiceSrc} />}
      {sfxSrc && <Audio src={sfxSrc} volume={0.85} />}
      {content}
    </AbsoluteFill>
  );
};
