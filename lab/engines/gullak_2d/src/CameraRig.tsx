/**
 * Gullak 2D camera rig — smooth, deterministic 2D camera presets.
 *
 * Pure transform math lives in `evaluateCameraTransform()` so the parallax stage
 * can reuse the exact same camera values for depth offsets. The component applies
 * transform/filter to stage + characters only; overlays sit outside the rig.
 */
import React from "react";
import { AbsoluteFill } from "remotion";
import { FRAMING_PRESETS, isFramingPreset } from "./spec";
import type { CameraRigTransform, GullakCameraPreset, GullakFramingPreset } from "./types";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

function easeInOutSine(t: number): number {
  return -(Math.cos(Math.PI * t) - 1) / 2;
}
function easeInOutQuad(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}
function easeOutExpo(t: number): number {
  return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
}
function easeOutQuint(t: number): number {
  return 1 - Math.pow(1 - t, 5);
}

export interface EvaluateCameraOptions {
  preset: GullakCameraPreset;
  /** Normalized 0..1 progress through the active shot. */
  progress: number;
  /** Frames elapsed since the active shot started. */
  localFrame: number;
  fps: number;
  /** +1 = left-to-right, -1 = right-to-left (parallax_pan / whip_cut). */
  direction?: number;
  /** Optional per-shot intensity multiplier (default 1). */
  intensity?: number;
  impactKick?: boolean;
  zoomPunch?: boolean;
  /**
   * 2D framing preset (wide_2shot / closeup_*). Applied uniformly by the
   * outer CameraRig so plate + cast stay anchored; per-layer depth offsets
   * keep using the motion-only component returned alongside.
   */
  framing?: GullakFramingPreset | string;
}

function resolveFraming(options: EvaluateCameraOptions): GullakFramingPreset | undefined {
  if (isFramingPreset(options.framing)) return options.framing;
  if (isFramingPreset(options.preset)) return options.preset;
  return undefined;
}

export function evaluateCameraTransform(options: EvaluateCameraOptions): CameraRigTransform {
  const progress = clamp01(options.progress);
  const localFrame = Math.max(0, options.localFrame);
  const fps = Math.max(1, options.fps || 30);
  const intensity = Math.max(0.25, Math.min(2, options.intensity ?? 1));
  const direction = options.direction === -1 ? -1 : 1;

  let scale = 1;
  let translateXpct = 0;
  let translateYpct = 0;
  let rotateDeg = 0;
  let blurPx = 0;

  const framing = resolveFraming(options);
  // A framing name passed as `preset` gets the gentle establishing motion.
  const motionPreset: GullakCameraPreset = framing && isFramingPreset(options.preset) ? "establishing_hold" : options.preset;

  switch (motionPreset) {
    case "slow_dread_push": {
      const p = easeInOutSine(progress);
      scale = lerp(1.0, 1.0 + 0.14 * intensity, p);
      translateYpct = lerp(0.6 * intensity, -1.6 * intensity, p);
      break;
    }
    case "parallax_pan": {
      const p = easeInOutQuad(progress);
      scale = 1.06;
      translateXpct = lerp(-4.0 * intensity * direction, 4.0 * intensity * direction, p);
      translateYpct = lerp(0.2, -0.2, p);
      break;
    }
    case "whip_cut": {
      // Fast smeared slide-in over the first 8 frames, then a clean lock.
      const whipFrames = 8;
      const w = clamp01(localFrame / whipFrames);
      const e = easeOutExpo(w);
      scale = lerp(1.08, 1.0, e);
      translateXpct = lerp(14.0 * intensity * direction, 0, e);
      rotateDeg = lerp(0.8 * intensity * direction, 0, e);
      blurPx = lerp(16.0 * intensity, 0, e);
      break;
    }
    case "handheld_tension": {
      const t = localFrame / fps;
      const amp = 0.75 * intensity * (1 + progress * 0.35);
      const twoPi = Math.PI * 2;
      const wobbleX = Math.sin(t * twoPi * 0.7) + 0.5 * Math.sin(t * twoPi * 1.9 + 1.3) + 0.25 * Math.sin(t * twoPi * 4.3 + 0.4);
      const wobbleY = Math.sin(t * twoPi * 0.9 + 0.8) + 0.45 * Math.sin(t * twoPi * 2.3 + 2.1) + 0.2 * Math.sin(t * twoPi * 4.9 + 0.2);
      const wobbleR = Math.sin(t * twoPi * 0.55 + 1.7) + 0.4 * Math.sin(t * twoPi * 1.7 + 0.3);
      scale = lerp(1.03, 1.08, progress);
      translateXpct = (wobbleX / 1.75) * amp;
      translateYpct = lerp(0.0, 0.5, progress) + (wobbleY / 1.65) * amp * 0.6;
      rotateDeg = (wobbleR / 1.4) * 0.45 * intensity;
      break;
    }
    case "establishing_hold":
    default: {
      const p = easeOutQuint(progress);
      scale = lerp(1.025, 1.0, p);
      translateXpct = lerp(0, 0.7, p);
      translateYpct = lerp(0, -0.3, p);
      break;
    }
  }

  // Shot-cut punctuation (driven only by frame number → deterministic).
  if (options.impactKick && localFrame < 7) {
    const decay = 1 - localFrame / 7;
    translateXpct += (localFrame % 2 === 0 ? 1 : -1) * 0.75 * decay;
    if (localFrame % 3 === 0) translateYpct += 0.45 * decay;
    rotateDeg += (localFrame % 2 === 0 ? 1 : -1) * 0.35 * decay;
  }
  if (options.zoomPunch && localFrame < 6) {
    const decay = 1 - localFrame / 6;
    scale += 0.04 * decay;
  }

  // Motion-only values drive per-layer depth parallax (see Stage/actors).
  const parallaxScale = scale;
  const parallaxTranslateXpct = translateXpct;
  const parallaxTranslateYpct = translateYpct;

  // Framing: uniform zoom/pan so plate + cast move together and stay
  // anchored to the floor/desk. focal fraction -> screen centre:
  // t = -framingScale * (focal - 0.5) (in %).
  if (framing) {
    const f = FRAMING_PRESETS[framing];
    translateXpct += -f.scale * (f.focalX - 0.5) * 100;
    translateYpct += -f.scale * (f.focalY - 0.5) * 100;
    scale = scale * f.scale;
  }

  return {
    scale: Number(scale.toFixed(5)),
    translateXpct: Number(translateXpct.toFixed(4)),
    translateYpct: Number(translateYpct.toFixed(4)),
    rotateDeg: Number(rotateDeg.toFixed(4)),
    blurPx: Number(blurPx.toFixed(3)),
    parallaxScale: Number(parallaxScale.toFixed(5)),
    parallaxTranslateXpct: Number(parallaxTranslateXpct.toFixed(4)),
    parallaxTranslateYpct: Number(parallaxTranslateYpct.toFixed(4)),
  };
}

/**
 * Applies a precomputed CameraRigTransform to stage + characters.
 * Overlays are intentionally rendered outside this wrapper.
 */
export const CameraRig: React.FC<{
  transform: CameraRigTransform;
  children: React.ReactNode;
}> = ({ transform, children }) => {
  const style: React.CSSProperties = {
    transform: `translate(${transform.translateXpct}%, ${transform.translateYpct}%) scale(${transform.scale}) rotate(${transform.rotateDeg}deg)`,
    transformOrigin: "50% 50%",
    filter: transform.blurPx > 0.05 ? `blur(${transform.blurPx.toFixed(2)}px)` : undefined,
  };
  return <AbsoluteFill style={style}>{children}</AbsoluteFill>;
};
