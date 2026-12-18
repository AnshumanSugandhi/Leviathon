/**
 * ChupChaap 2D camera rig — fast, punchy 2D camera moves for 1.5-3.0s beats.
 *
 * CPU-render friendly: transforms only. NO `filter: blur()` whips — the
 * smear is faked with a fast eased slide + micro-rotation, which reads just
 * as snappy on a 30fps Short but costs the Colab CPU renderer nothing.
 *
 * Presets:
 *   hold        — micro settle drift (almost static, lets acting breathe)
 *   push_in     — slow confident zoom toward the actor
 *   pull_out    — reveal zoom-out (CTA / aftermath energy)
 *   whip_left   — 6-frame hard slide locking focus on the LEFT side
 *   whip_right  — mirror of whip_left (focus RIGHT)
 *   tight_left  — static 1.5x close-up framed on the left third
 *   tight_right — static 1.5x close-up framed on the right third
 */
import React from "react";
import { AbsoluteFill } from "remotion";
import { TIGHT_FRAMING, clamp01 } from "./spec";
import type { CameraTransform, ChupCamera } from "./types";

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

function easeInOutSine(t: number): number {
  return -(Math.cos(Math.PI * t) - 1) / 2;
}
function easeOutExpo(t: number): number {
  return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
}
function easeOutQuint(t: number): number {
  return 1 - Math.pow(1 - t, 5);
}

export interface EvaluateCameraOptions {
  camera: ChupCamera;
  /** Normalized 0..1 progress through the active beat. */
  progress: number;
  /** Frames elapsed since the active beat started. */
  localFrame: number;
}

export function evaluateCameraTransform(options: EvaluateCameraOptions): CameraTransform {
  const progress = clamp01(options.progress);
  const localFrame = Math.max(0, options.localFrame);

  let scale = 1;
  let translateXpct = 0;
  let translateYpct = 0;
  let rotateDeg = 0;

  switch (options.camera) {
    case "push_in": {
      const p = easeInOutSine(progress);
      scale = lerp(1.0, 1.09, p);
      translateYpct = lerp(0.4, -0.9, p);
      break;
    }
    case "pull_out": {
      const p = easeOutQuint(progress);
      scale = lerp(1.1, 1.0, p);
      translateYpct = lerp(-0.8, 0.2, p);
      break;
    }
    case "whip_left":
    case "whip_right": {
      // 6-frame hard slide + micro-rotation settle. No blur filter.
      const dir = options.camera === "whip_left" ? -1 : 1;
      const w = easeOutExpo(clamp01(localFrame / 6));
      scale = lerp(1.07, 1.0, w);
      translateXpct = lerp(11 * dir, 0, w);
      rotateDeg = lerp(0.7 * dir, 0, w);
      break;
    }
    case "tight_left":
    case "tight_right": {
      const f = TIGHT_FRAMING[options.camera];
      // Static tight frame with a whisper of drift so it never feels frozen.
      scale = f.scale + 0.012 * easeInOutSine(progress);
      translateXpct += -f.scale * (f.focalX - 0.5) * 100;
      translateYpct += -f.scale * 0.04 * 100;
      break;
    }
    case "hold":
    default: {
      const p = easeOutQuint(progress);
      scale = lerp(1.03, 1.0, p);
      translateYpct = lerp(0.2, 0, p);
      break;
    }
  }

  // Cut punctuation: tiny 4-frame settle kick on every beat boundary.
  if (localFrame < 4) {
    const decay = 1 - localFrame / 4;
    translateYpct += 0.3 * decay;
  }

  return {
    scale: Number(scale.toFixed(5)),
    translateXpct: Number(translateXpct.toFixed(4)),
    translateYpct: Number(translateYpct.toFixed(4)),
    rotateDeg: Number(rotateDeg.toFixed(4)),
  };
}

export const CameraRig: React.FC<{
  transform: CameraTransform;
  children: React.ReactNode;
}> = ({ transform, children }) => {
  const style: React.CSSProperties = {
    transform: `translate(${transform.translateXpct}%, ${transform.translateYpct}%) scale(${transform.scale}) rotate(${transform.rotateDeg}deg)`,
    transformOrigin: "50% 50%",
  };
  return <AbsoluteFill style={style}>{children}</AbsoluteFill>;
};
