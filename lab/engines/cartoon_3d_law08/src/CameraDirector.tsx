/**
 * CameraDirector — gliding 3D camera for the Law #8 rooftop-to-cabin flow.
 *
 * Every frame the rig recomputes position / lookAt / fov as a PURE function of
 * the frame (no springs, no noise libraries) so the Colab T4 render is
 * bit-stable and zero-flicker QA-clean. Presets mirror the blueprint's
 * camera_preset field; the final rooftop shot gets the requested pull-out
 * reveal of the Bandra-Worli Sea Link.
 */
import React, { useLayoutEffect } from "react";
import { useThree } from "@react-three/fiber";
import type { Law08CameraPreset, Law08FramingPreset } from "./types";
import { clamp01 } from "./spec";

type Vec3 = [number, number, number];

function cubicEaseInOut(t: number): number {
  const x = clamp01(t);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}

function smootherstep(t: number): number {
  const x = clamp01(t);
  return x * x * x * (x * (x * 6 - 15) + 10);
}

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export interface CameraPlan {
  preset: Law08CameraPreset;
  framing: Law08FramingPreset;
  /** 0..1 progress through the shot. */
  progress: number;
  localFrame: number;
  direction: number;
  intensity: number;
  /** Where the camera looks (actor group focus, feet-level). */
  focus: Vec3;
  /** Head-height look target for close-ups. */
  head: Vec3;
  isRooftop: boolean;
  /** True only for the final shot (rooftop pull-out reveal). */
  isFinalShot: boolean;
}

export interface CameraState {
  pos: Vec3;
  lookAt: Vec3;
  fov: number;
}

/** Pure camera path solver — exported for testability. */
export function computeCamera(plan: CameraPlan): CameraState {
  const { preset, framing, progress, localFrame, direction, intensity, focus, head, isRooftop, isFinalShot } = plan;
  const ease = cubicEaseInOut(progress);
  const s = smootherstep(progress);
  const dir = direction >= 0 ? 1 : -1;

  // Final shot on the rooftop: slow pull-out revealing the Sea Link.
  if (isRooftop && isFinalShot) {
    return {
      pos: [lerp(0, 0, ease), lerp(1.95, 2.75, ease), lerp(4.1, 8.9, ease)],
      lookAt: [0, lerp(1.75, 2.1, ease), lerp(0.2, -3.2, ease)],
      fov: lerp(38, 45, ease),
    };
  }

  switch (preset) {
    case "establishing_hold": {
      const dist = framing === "wide_2shot" ? 7.3 : isRooftop ? 6.3 : 6.1;
      const drift = Math.sin(progress * Math.PI * 0.9) * 0.2 * intensity;
      const lookAt: Vec3 =
        framing === "wide_2shot" ? [0, 1.72, 0] : [head[0], head[1] - 0.05, head[2]];
      return {
        pos: [lookAt[0] + drift, (isRooftop ? 2.1 : 2.2) - s * 0.12, dist - s * 0.35],
        lookAt,
        fov: framing === "wide_2shot" ? 43 : 40,
      };
    }

    case "parallax_pan": {
      // Lateral glide across the cast in the blueprint's direction; close-up
      // framings also dolly in and re-aim at the lead as the pan settles.
      const amp = 1.3 * intensity;
      const centerX = framing === "wide_2shot" ? 0 : head[0];
      const x = centerX - amp * dir + (amp * 2 * dir) * ease;
      const z = framing === "wide_2shot" ? 6.6 : 6.8 - 1.5 * ease;
      const lookX = framing === "wide_2shot" ? 0 : lerp(0, head[0], ease);
      return {
        pos: [x, 2.05, z],
        lookAt: [lookX, 1.72, 0],
        fov: 40,
      };
    }

    case "slow_dread_push": {
      const targetZ = framing === "wide_2shot" ? 4.7 : 3.9;
      const startZ = framing === "wide_2shot" ? 6.9 : 6.2;
      const lookAt: Vec3 =
        framing === "wide_2shot" ? [0, 1.7, 0] : [head[0], head[1] - 0.08, head[2]];
      return {
        pos: [lookAt[0] + 0.06 * dir, lerp(2.02, 1.86, s), lerp(startZ, targetZ, s)],
        lookAt,
        fov: lerp(41.5, framing === "wide_2shot" ? 38.5 : 36.5, s),
      };
    }

    case "handheld_tension": {
      // Deterministic micro-shake (sum of incommensurate sines — no RNG).
      const shakeX = Math.sin(localFrame * 0.9) * 0.035 + Math.sin(localFrame * 0.53) * 0.022;
      const shakeY = Math.cos(localFrame * 0.77) * 0.03 + Math.sin(localFrame * 0.41) * 0.014;
      const lookAt: Vec3 = [head[0] + shakeX * 0.4, head[1] + shakeY * 0.3, head[2]];
      return {
        pos: [head[0] + 0.18 * dir + shakeX, 1.98 + shakeY, 5.4],
        lookAt,
        fov: 40,
      };
    }

    case "whip_cut":
    default: {
      return {
        pos: [focus[0], 2.1, framing === "wide_2shot" ? 7.0 : 5.8],
        lookAt: [head[0], head[1] - 0.05, head[2]],
        fov: 41,
      };
    }
  }
}

/** Applies the solved camera to the R3F default camera every frame. */
export const CameraDirector: React.FC<{ plan: CameraPlan }> = ({ plan }) => {
  const camera = useThree((state) => state.camera);
  const state = computeCamera(plan);

  useLayoutEffect(() => {
    const cam = camera as import("three").PerspectiveCamera;
    cam.position.set(state.pos[0], state.pos[1], state.pos[2]);
    cam.lookAt(state.lookAt[0], state.lookAt[1], state.lookAt[2]);
    if (Math.abs(cam.fov - state.fov) > 1e-4) {
      cam.fov = state.fov;
      cam.updateProjectionMatrix();
    }
  }, [camera, state]);

  return null;
};