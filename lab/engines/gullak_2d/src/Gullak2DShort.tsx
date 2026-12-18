/**
 * Gullak2DShort — pure 2D Remotion composition for the `gullak_2d` style family.
 *
 * Composition order:
 *   CameraRig (stage back planes → character rig → stage foreground planes)
 *   → Decoupled overlay stack (FX → TopCard → Captions)
 *   → Optional ShotDirectorStrip (preview only)
 *
 * No Three.js, no 3D canvas, no external assets required: every plane and character
 * is procedural SVG driven deterministically by `frame`.
 */
import React from "react";
import { AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { CameraRig, evaluateCameraTransform } from "./CameraRig";
import { CharacterRig } from "./CharacterRig";
import { OverlayStack } from "./Overlays";
import { ParallaxStage } from "./Stage";
import { ShotDirectorStrip } from "./ShotDirectorStrip";
import {
  DEFAULT_CAPTION_CONFIG,
  DEFAULT_FX_CONFIG,
  DEFAULT_TOP_CARD_CONFIG,
  PARALLAX_DEPTHS,
  VARIANT_DEFAULTS,
  clampTopCardWords,
  isRawBlueprintProps,
  resolveFramingPreset,
  resolveGullakBlueprint,
  resolveShotExpression,
} from "./spec";
import type {
  Gullak2DProps,
  GullakActor,
  GullakBlueprint,
  GullakCameraPreset,
  GullakExpression,
  GullakLayer,
  GullakShot,
} from "./types";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** Resolve a blueprint/prop audio path to something Remotion <Audio> can play. */
export function resolveAudioSrc(audio: string | undefined | null): string | null {
  const clean = String(audio || "").trim();
  if (!clean) return null;
  if (/^(https?:)?\/\//i.test(clean) || /^(data|blob):/i.test(clean)) return clean;
  const publicRel = clean.replace(/^public[\\/]/i, "").replace(/^[\\/]+/, "");
  return staticFile(publicRel);
}

function inferPlane(layer: GullakLayer): string {
  if (layer.plane) return String(layer.plane);
  const parts = String(layer.asset || "").split(":");
  if (parts[0] === "proc" && parts[1]) return parts[1];
  return layer.id || "mid_architecture";
}

/** Map a raw prop name to a distinct pinned hand prop (most-specific first). */
export function handPropForShotProp(prop: string | undefined | null): string | undefined {
  const p = String(prop || "").toLowerCase();
  if (!p) return undefined;
  if (p.includes("offer")) return "offer_letter";
  if (p.includes("appraisal")) return "appraisal_paper";
  if (p.includes("envelope") || p.includes("lifafa")) return "white_envelope";
  if (p.includes("chai") || p.includes("cup") || p.includes("tea")) return "chai_cup";
  if (p.includes("paper") || p.includes("letter") || p.includes("resignation")) return "paper";
  return undefined;
}

/** Resolve actor.look_at (cast_id / left / right / camera) to a screen direction. */
function resolveLookAt(
  actor: GullakActor,
  actors: GullakActor[]
): string {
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

function isFrontLayer(layer: GullakLayer): boolean {
  const plane = inferPlane(layer);
  if (plane === "foreground_frame" || plane === "overlay") return true;
  const depth = layer.parallax_depth ?? PARALLAX_DEPTHS[plane] ?? 0.3;
  return plane === "characters" ? false : depth > 0.6;
}

function buildFallbackShot(totalFrames: number, variant: GullakBlueprint["variant"]): GullakShot {
  const duration = totalFrames / 30;
  return {
    id: "shot_01",
    index: 0,
    a: 0,
    b: totalFrames,
    start_sec: 0,
    end_sec: duration,
    trigger_word_index: 0,
    set_id: variant === "deadlock_gullak_horror" ? "deserted_classroom_night" : "office_evening",
    light: variant === "deadlock_gullak_horror" ? "sodium_lamp_night" : "lamp_lit_interior",
    camera_preset: "establishing_hold",
    camera: { preset: "establishing_hold", direction: 1, intensity: 1 },
    layers: [
      { id: "sky", plane: "sky", asset: "proc:sky:night", parallax_depth: 0.06, drift: 4, z: 0, base_scale: 1.04 },
      { id: "far_backdrop", plane: "far_backdrop", asset: "proc:far_backdrop:chawl", parallax_depth: 0.16, drift: 8, z: 10 },
      { id: "mid_architecture", plane: "mid_architecture", asset: "proc:mid_architecture:classroom", parallax_depth: 0.34, drift: 12, z: 20 },
      { id: "set_floor", plane: "set_floor", asset: "proc:set_floor:classroom", parallax_depth: 0.52, drift: 16, z: 30 },
      { id: "foreground_frame", plane: "foreground_frame", asset: "proc:foreground_frame:desk", parallax_depth: 0.88, drift: 22, z: 70 },
    ],
    actors: [
      {
        cast_id: "narrator",
        expression: "calm",
        action: "talk",
        facing: "camera",
        anchor: { x: 0.5, y: 0.9 },
        layer_depth: 0.66,
        talk: true,
        scale: 1,
      },
    ],
    props: [],
    expression_sequence: [
      { at_pct: 0, expression: "calm" },
      { at_pct: 0.65, expression: variant === "deadlock_gullak_horror" ? "dread" : "warm" },
    ],
    top_card: null,
    fx: { flash_at_start: false, impact_kick: false, zoom_punch: false, rain: false, fog: variant === "deadlock_gullak_horror" },
    beat_text: "",
  };
}

export const Gullak2DShort: React.FC<Gullak2DProps> = (props) => {
  const frame = useCurrentFrame();
  const video = useVideoConfig();
  const fps = Math.max(1, video.fps || 30);
  const width = video.width || 1080;
  const height = video.height || 1920;

  const bp = resolveGullakBlueprint(props);
  const variant = bp?.variant || "deadlock_gullak_horror";
  const defaults = VARIANT_DEFAULTS[variant] || VARIANT_DEFAULTS.deadlock_gullak_horror;
  const audioSrc = resolveAudioSrc(props.audio ?? bp?.audio);
  const timeSec = frame / fps;

  // Overlay configs stay fully decoupled from shot/camera state.
  // Precedence: variant defaults → direct props → blueprint config LAST.
  // The blueprint is authoritative for --props renders: shallow-merged
  // defaultProps can leave stale horror configs in props.* and they must
  // never override the real chupchaap_2d_film blueprint config.
  const isRaw = isRawBlueprintProps(props);
  const topCardConfig = { ...defaults.topCardConfig, ...(props.topCardConfig || {}), ...(bp?.topCardConfig || {}) };
  const captionConfig = { ...defaults.captionConfig, ...(props.captionConfig || {}), ...(bp?.captionConfig || {}) };
  const fxConfig = { ...defaults.fxConfig, ...(props.fxConfig || {}), ...(bp?.fxConfig || {}) };

  const totalFrames = Math.max(1, bp?.total_frames || Math.round((bp?.duration_sec || 6) * fps) || 180);
  const shots = Array.isArray(bp?.shots) && bp.shots.length > 0 ? bp.shots : [buildFallbackShot(totalFrames, variant)];
  const ordered = shots
    .map((shot, i) => ({ shot, i }))
    .sort((x, y) => (x.shot.a ?? 0) - (y.shot.a ?? 0));
  const activeEntry =
    ordered.find(({ shot }) => frame >= (shot.a ?? 0) && frame < (shot.b ?? totalFrames)) ||
    ordered[ordered.length - 1];
  const activeShot = activeEntry.shot;
  const shotIndex = activeEntry.i;
  const shotStart = activeShot.a ?? 0;
  const shotEnd = Math.max(shotStart + 1, activeShot.b ?? shotStart + 1);
  const shotFrames = Math.max(1, shotEnd - shotStart);
  const localFrame = Math.max(0, frame - shotStart);
  const shotProgress = clamp01(localFrame / shotFrames);

  const cameraPreset: GullakCameraPreset =
    activeShot.camera_preset || activeShot.camera?.preset || "establishing_hold";
  const activeExpression: GullakExpression = resolveShotExpression(activeShot, shotProgress);

  const framingPreset = resolveFramingPreset(activeShot);
  const camera = evaluateCameraTransform({
    preset: cameraPreset,
    progress: shotProgress,
    localFrame,
    fps,
    direction: activeShot.camera?.direction ?? 1,
    intensity: activeShot.camera?.intensity ?? 1,
    impactKick: fxConfig.impactShake && Boolean(activeShot.fx?.impact_kick),
    zoomPunch: fxConfig.zoomPunch && Boolean(activeShot.fx?.zoom_punch),
    framing: framingPreset,
  });

  const allLayers = activeShot.layers || [];
  const backLayers = allLayers.filter((l) => !isFrontLayer(l));
  const frontLayers = allLayers.filter((l) => isFrontLayer(l));

  const castById = new Map((bp?.cast || []).map((c) => [c.id, c]));
  // Support shot.cast as an alias for shot.actors in hand-authored blueprints.
  const actors: GullakActor[] = activeShot.actors || activeShot.cast || [];
  // Blueprint words win over stale merged defaultProps words (raw --props).
  const words = isRaw ? bp?.words ?? props.words ?? [] : props.words ?? bp?.words ?? [];

  const topCardText = clampTopCardWords(
    activeShot.top_card?.text || activeShot.on_screen_text || "",
    Math.min(5, topCardConfig.maxWords || 5)
  );
  const fxBadges: string[] = [];
  if (fxConfig.vignette) fxBadges.push("vignette");
  if (fxConfig.filmGrain) fxBadges.push("grain");
  if (fxConfig.fog || activeShot.fx?.fog) fxBadges.push("fog");
  if (fxConfig.rain || activeShot.fx?.rain) fxBadges.push("rain");
  if (fxConfig.flashOnCuts && activeShot.fx?.flash_at_start) fxBadges.push("flash");
  if (fxConfig.impactShake && activeShot.fx?.impact_kick) fxBadges.push("kick");
  if (fxConfig.zoomPunch && activeShot.fx?.zoom_punch) fxBadges.push("punch");

  const hasBackgroundPlate = Boolean(activeShot.background_image || activeShot.backgroundImage);

  return (
    <AbsoluteFill style={{ backgroundColor: variant === "deadlock_gullak_horror" ? "#0B0F20" : "#E8B37A", overflow: "hidden" }}>
      {audioSrc && <Audio src={audioSrc} />}
      <CameraRig transform={camera}>
        {(backLayers.length > 0 || hasBackgroundPlate) && (
          <ParallaxStage
            layers={backLayers}
            shot={activeShot}
            variant={variant}
            frame={frame}
            fps={fps}
            width={width}
            height={height}
            camera={camera}
          />
        )}

        {actors.map((actor, idx) => {
          // Solo close-ups: hide the off-focus actor entirely so no stray
          // eye/ear/hand photobombs the edge of the lead's clean close-up.
          const isSoloCloseup =
            (framingPreset === "closeup_left" || framingPreset === "closeup_right") && actors.length > 1;
          if (isSoloCloseup) {
            const byAnchorX = actors
              .map((a, i) => ({ i, x: a.anchor?.x ?? 0.5 }))
              .sort((a, b) => a.x - b.x);
            const leadIdx =
              framingPreset === "closeup_left"
                ? byAnchorX[0]?.i
                : byAnchorX[byAnchorX.length - 1]?.i;
            if (idx !== leadIdx) return null;
          }
          const depth = Math.max(0, Math.min(1, actor.layer_depth ?? PARALLAX_DEPTHS.characters));
          const resolvedExpr = idx === 0 && activeShot.expression_sequence?.length ? activeExpression : actor.expression;
          // Held props are explicit per actor (`actor.prop`, legacy
          // `hand_prop`): never inferred from shot.props / talk status here.
          const handProp = actor.prop || actor.hand_prop;
          const resolvedActor: GullakActor = {
            ...actor,
            expression: resolvedExpr,
            look_at: resolveLookAt(actor, actors),
            hand_prop: handProp,
          };
          // Depth parallax uses MOTION-only camera values: framing zoom/pan
          // is applied uniformly by CameraRig above, keeping cast anchored
          // to the plate/floor/desk. Explicit zIndex (40..55) sits above the
          // back stage (isolated at z 0) and below the front split (z 60)
          // and overlays (80+) — without it, back-layer child z-indexes
          // (mid wall z 20, floor z 30) painted over the cast (missing Boss/Bunty).
          const motionTX = camera.parallaxTranslateXpct ?? camera.translateXpct;
          const motionTY = camera.parallaxTranslateYpct ?? camera.translateYpct;
          const motionScale = camera.parallaxScale ?? camera.scale;
          const parallaxX = -motionTX * depth * 1.25;
          const parallaxY = -motionTY * depth * 1.25;
          const depthZoom = 1 + (motionScale - 1) * (0.12 + depth * 0.28);
          return (
            <AbsoluteFill
              key={`${actor.cast_id}-${idx}`}
              style={{
                zIndex: 40 + Math.round(depth * 15) + idx,
                transform: `translate(${parallaxX.toFixed(3)}%, ${parallaxY.toFixed(3)}%) scale(${depthZoom.toFixed(4)})`,
                transformOrigin: "50% 46%",
                pointerEvents: "none",
              }}
            >
              <CharacterRig
                actor={resolvedActor}
                cast={castById.get(actor.cast_id)}
                variant={variant}
                frame={frame}
                fps={fps}
                shotProgress={shotProgress}
                width={width}
                height={height}
                words={words}
                time={timeSec}
                totalActors={
                  (framingPreset === "closeup_left" || framingPreset === "closeup_right") && actors.length > 1
                    ? 1
                    : actors.length
                }
              />
            </AbsoluteFill>
          );
        })}

        {frontLayers.length > 0 && (
          <ParallaxStage
            layers={frontLayers}
            shot={activeShot}
            variant={variant}
            frame={frame}
            fps={fps}
            width={width}
            height={height}
            camera={camera}
            transparent
          />
        )}
      </CameraRig>

      <OverlayStack
        shot={activeShot}
        shotIndex={shotIndex}
        localFrame={localFrame}
        shotFrames={shotFrames}
        frame={frame}
        fps={fps}
        width={width}
        height={height}
        variant={variant}
        words={words}
        topCardConfig={topCardConfig ?? DEFAULT_TOP_CARD_CONFIG}
        captionConfig={captionConfig ?? DEFAULT_CAPTION_CONFIG}
        fxConfig={fxConfig ?? DEFAULT_FX_CONFIG}
        activeExpression={activeExpression}
      />

      {props.showDirectorStrip && (
        <ShotDirectorStrip
          shot={activeShot}
          shotIndex={shotIndex}
          totalShots={shots.length}
          activeExpression={activeExpression}
          cameraPreset={cameraPreset}
          topCardText={topCardText}
          fxBadges={fxBadges}
          frame={frame}
          fps={fps}
        />
      )}
    </AbsoluteFill>
  );
};
