/**
 * BeanHead — the 2D bean-head cartoon character living in 3D space.
 *
 * One procedural rig for the whole cast (Bunty / Boss / Kabir): oversized
 * bean head, rounded torso, capsule limbs, per-cast hair (curly / short /
 * messy), accessories (moustache, glasses, stubble), expression tokens
 * (brows / eyes / mouth), word-window lip sync, relaxed speaking gestures and
 * hand props attached to the arm that faces the counterpart.
 *
 * Coordinate contract: the character faces +z (camera). The arm at x = +0.5
 * appears on screen RIGHT. `pointSide = +1` uses that arm (Bunty points at
 * the Boss on the right); `-1` mirrors it. Every transform is a pure function
 * of `frame` — fully deterministic for the T4 render.
 */
import React from "react";
import { ContactBlob, InkBox, InkCapsule, InkCone, InkSphere, InkTorus } from "../InkMesh";
import { HandProp } from "./HandProps";
import { blinkScale, getExpressionTokens, type LipSyncState } from "../spec";
import type { CastMember, Law08Expression, Law08HandProp } from "../types";

type Vec3 = [number, number, number];

const TROUSERS = "#322A3E";
const BOOT = "#241E2C";
const MOUTH = "#4A1F26";
const EYE = "#14111C";
const FRAME_DARK = "#2A2430";

/** Deterministic curl positions for Bunty's curly hair. */
const CURLS: Vec3[] = [
  [0.4, 0.34, 0.18],
  [-0.4, 0.34, 0.18],
  [0.42, 0.3, -0.2],
  [-0.42, 0.3, -0.2],
  [0.18, 0.48, 0.3],
  [-0.18, 0.48, 0.3],
  [0.05, 0.55, -0.1],
  [-0.1, 0.5, -0.32],
  [0, 0.58, 0.05],
];

/** Deterministic spike positions for Kabir's messy hair. */
const SPIKES: Array<{ pos: Vec3; rot: Vec3 }> = [
  { pos: [0.3, 0.46, 0.14], rot: [0.2, 0, -0.55] },
  { pos: [-0.32, 0.44, 0.1], rot: [0.15, 0, 0.6] },
  { pos: [0.1, 0.55, -0.2], rot: [-0.5, 0, -0.2] },
  { pos: [-0.12, 0.53, -0.24], rot: [-0.55, 0, 0.25] },
  { pos: [0, 0.5, 0.3], rot: [0.65, 0, 0.05] },
];

interface BeanHeadProps {
  member: CastMember;
  expression: Law08Expression;
  action: string;
  talk: boolean;
  lip: LipSyncState;
  frame: number;
  position: Vec3;
  /** Body yaw from the 180° screen-direction lock. */
  yaw: number;
  /** Extra head yaw toward the counterpart (or 0 for solo shots). */
  lookYaw: number;
  /** Arm side that faces the counterpart: +1 = screen-right arm. */
  pointSide: 1 | -1;
  handProp?: Law08HandProp;
  scale?: number;
}

export const BeanHead: React.FC<BeanHeadProps> = ({
  member,
  expression,
  action,
  talk,
  lip,
  frame,
  position,
  yaw,
  lookYaw,
  pointSide,
  handProp,
  scale = 1,
}) => {
  const tokens = getExpressionTokens(expression);
  const shirt = member.outfit_color;
  const accent = member.accent_color;
  const skin = member.skin_color;
  const hair = member.hair_color;
  const isKurta = member.outfit_style === "kurta";
  const hasGlasses = member.accessories.includes("glasses");
  const hasStubble = member.accessories.includes("stubble");
  const hasMoustache = member.accessories.includes("moustache");

  // --- Motion channels (pure functions of frame) ----------------------------
  const seedPhase = member.id.length * 7;
  const blink = blinkScale(member.id, frame);
  const bob = talk
    ? Math.sin(frame * 0.34) * 0.03 * (0.4 + lip.gesture * 0.6)
    : Math.sin(frame * 0.05 + seedPhase) * 0.012;
  const sway = Math.sin(frame * 0.045 + seedPhase) * 0.02;

  // Mouth: word-window envelope wins over the expression's static openness.
  const mouthOpen = Math.min(1, Math.max(tokens.mouthOpen, lip.open * 0.95));
  const mouthScaleY = 0.22 + mouthOpen * 1.15;
  const mouthScaleX = expression === "shocked" ? 1.2 : 0.85 + tokens.mouthCurve * 0.12;
  const smirkX = expression === "smug" ? 0.035 : 0;
  const smirkRot = expression === "smug" ? 0.2 : tokens.mouthCurve * -0.08;

  // Eyes: expression openness × blink.
  const eyeScaleY = Math.max(0.08, tokens.eyeOpen * blink);

  // Brows.
  const browTiltRad = (tokens.browTiltDeg * Math.PI) / 180;
  const browY = 0.28 + tokens.browY;

  // Head: tilt + speaking nod + look-at yaw.
  const headTiltRad = (tokens.headTiltDeg * Math.PI) / 180;
  const nod = talk ? Math.sin(frame * 0.3) * 0.04 * lip.gesture : 0;

  // Arms: rest sway vs. gesture/point on the counterpart-facing side.
  const idleRotZ = (side: 1 | -1) => side * (0.12 + sway);
  const activeRotZ =
    action === "point"
      ? pointSide * 1.32
      : pointSide * (0.18 + lip.gesture * (0.72 + 0.18 * Math.sin(frame * 0.31)));
  const activeRotX = action === "point" ? -0.12 : -lip.gesture * 0.4;
  const armRot = (side: 1 | -1): Vec3 => {
    if (side === pointSide && (action === "point" || lip.gesture > 0.1 || talk)) {
      return [activeRotX, 0, activeRotZ];
    }
    return [0, 0, idleRotZ(side)];
  };
  const armL = armRot(1);
  const armR = armRot(-1);

  const torsoScale: Vec3 = isKurta ? [1.04, 1.4, 0.84] : [0.98, 1.18, 0.8];
  const torsoY = isKurta ? 1.0 : 1.06;

  return (
    <group position={position} rotation={[0, yaw, 0]} scale={scale}>
      <ContactBlob position={[0, 0.02, 0.05]} size={1.5} />

      {/* Legs + boots (planted; no treadmill) */}
      <InkCapsule args={[0.13, 0.3, 4, 10]} color={TROUSERS} position={[-0.18, 0.45, 0]} />
      <InkCapsule args={[0.13, 0.3, 4, 10]} color={TROUSERS} position={[0.18, 0.45, 0]} />
      <InkBox args={[0.24, 0.14, 0.36]} color={BOOT} position={[-0.18, 0.08, 0.05]} />
      <InkBox args={[0.24, 0.14, 0.36]} color={BOOT} position={[0.18, 0.08, 0.05]} />

      {/* Torso group (breathing / speaking bob) */}
      <group position={[0, bob, tokens.lean * 0.4]}>
        <InkSphere args={[0.5, 16, 12]} color={shirt} position={[0, torsoY, 0]} scale={torsoScale} />
        {isKurta ? (
          <>
            <InkBox args={[0.06, 0.86, 0.02]} color={accent} position={[0, torsoY + 0.08, 0.41]} outline={false} />
            <InkTorus args={[0.17, 0.035, 6, 14]} color={accent} position={[0, 1.62, 0]} rotation={[Math.PI / 2, 0, 0]} outline={false} />
          </>
        ) : (
          <>
            <InkTorus args={[0.17, 0.045, 6, 14]} color={accent} position={[0, 1.56, 0]} rotation={[Math.PI / 2, 0, 0]} outline={false} />
            {[1.28, 1.08, 0.88].map((y) => (
              <InkSphere key={y} args={[0.026, 6, 5]} color={accent} position={[0, y, 0.41]} outline={false} castShadow={false} />
            ))}
          </>
        )}

        {/* Arms: shoulder pivots; the counterpart-facing arm acts */}
        <group position={[0.5, 1.42, 0]} rotation={armL}>
          <InkCapsule args={[0.11, 0.4, 4, 10]} color={shirt} position={[0, -0.3, 0]} />
          <InkSphere args={[0.13, 9, 7]} color={skin} position={[0, -0.6, 0.02]} />
          {pointSide === 1 && handProp && (
            <group position={[0, -0.66, 0.1]} rotation={[0.2, 0, -0.3]}>
              <HandProp prop={handProp} />
            </group>
          )}
        </group>
        <group position={[-0.5, 1.42, 0]} rotation={armR}>
          <InkCapsule args={[0.11, 0.4, 4, 10]} color={shirt} position={[0, -0.3, 0]} />
          <InkSphere args={[0.13, 9, 7]} color={skin} position={[0, -0.6, 0.02]} />
          {pointSide === -1 && handProp && (
            <group position={[0, -0.66, 0.1]} rotation={[0.2, 0, 0.3]}>
              <HandProp prop={handProp} />
            </group>
          )}
        </group>

        {/* Head */}
        <group position={[0, 2.02, 0]} rotation={[nod, lookYaw, headTiltRad]}>
          <InkSphere args={[0.55, 18, 14]} color={skin} scale={[1, 1.06, 0.94]} />
          {/* Ears */}
          <InkSphere args={[0.09, 8, 6]} color={skin} position={[-0.54, -0.02, 0]} outline={false} />
          <InkSphere args={[0.09, 8, 6]} color={skin} position={[0.54, -0.02, 0]} outline={false} />

          {/* Eyes (word-synced blink + expression openness) */}
          <group position={[0.2, 0.08, 0.46]} scale={[1, eyeScaleY, 1]}>
            <InkCapsule args={[0.05, 0.09, 3, 8]} color={EYE} outline={false} castShadow={false} />
          </group>
          <group position={[-0.2, 0.08, 0.46]} scale={[1, eyeScaleY, 1]}>
            <InkCapsule args={[0.05, 0.09, 3, 8]} color={EYE} outline={false} castShadow={false} />
          </group>
          {eyeScaleY > 0.5 && (
            <>
              <InkSphere args={[0.016, 6, 5]} color="#FFFFFF" position={[0.22, 0.12, 0.5]} outline={false} castShadow={false} />
              <InkSphere args={[0.016, 6, 5]} color="#FFFFFF" position={[-0.18, 0.12, 0.5]} outline={false} castShadow={false} />
            </>
          )}

          {/* Brows: inner ends drop with browTiltDeg */}
          <InkBox args={[0.2, 0.042, 0.042]} color={hair} position={[0.2, browY, 0.45]} rotation={[0, 0, browTiltRad]} outline={false} />
          <InkBox args={[0.2, 0.042, 0.042]} color={hair} position={[-0.2, browY, 0.45]} rotation={[0, 0, -browTiltRad]} outline={false} />

          {/* Nose */}
          <InkSphere args={[0.07, 8, 6]} color={skin} position={[0, -0.05, 0.53]} outline={false} />

          {/* Mouth: word-window open × expression shape */}
          <group position={[smirkX, -0.26, 0.48]} rotation={[0, 0, smirkRot]}>
            <InkSphere args={[0.095, 10, 8]} color={MOUTH} scale={[mouthScaleX, mouthScaleY, 0.3]} outline={false} castShadow={false} />
          </group>

          {/* Moustache (Boss) */}
          {hasMoustache && (
            <>
              <InkBox args={[0.17, 0.055, 0.05]} color={hair} position={[0.095, -0.155, 0.5]} rotation={[0, 0, -0.22]} outline={false} />
              <InkBox args={[0.17, 0.055, 0.05]} color={hair} position={[-0.095, -0.155, 0.5]} rotation={[0, 0, 0.22]} outline={false} />
            </>
          )}

          {/* Glasses (Kabir) */}
          {hasGlasses && (
            <>
              <InkTorus args={[0.15, 0.018, 6, 16]} color={FRAME_DARK} position={[0.2, 0.08, 0.5]} outline={false} castShadow={false} />
              <InkTorus args={[0.15, 0.018, 6, 16]} color={FRAME_DARK} position={[-0.2, 0.08, 0.5]} outline={false} castShadow={false} />
              <InkBox args={[0.11, 0.022, 0.022]} color={FRAME_DARK} position={[0, 0.1, 0.52]} outline={false} castShadow={false} />
              <InkBox args={[0.02, 0.02, 0.3]} color={FRAME_DARK} position={[0.36, 0.09, 0.36]} rotation={[0, -0.5, 0]} outline={false} castShadow={false} />
              <InkBox args={[0.02, 0.02, 0.3]} color={FRAME_DARK} position={[-0.36, 0.09, 0.36]} rotation={[0, 0.5, 0]} outline={false} castShadow={false} />
            </>
          )}

          {/* Stubble shadow (Kabir) */}
          {hasStubble && (
            <mesh position={[0, -0.32, 0.45]}>
              <circleGeometry args={[0.24, 16]} />
              <meshBasicMaterial color="#2A2126" transparent opacity={0.26} depthWrite={false} toneMapped={false} />
            </mesh>
          )}

          {/* Hair per cast */}
          {member.hair_style === "curly" && (
            <>
              <InkSphere args={[0.57, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.52]} color={hair} position={[0, 0.04, 0]} scale={[1, 1.02, 0.97]} />
              {CURLS.map((p, i) => (
                <InkSphere key={i} args={[0.14, 8, 6]} color={hair} position={p} outline={false} />
              ))}
            </>
          )}
          {member.hair_style === "short" && (
            <>
              <InkSphere args={[0.575, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.5]} color={hair} position={[0, 0.05, 0]} scale={[1, 1.02, 0.97]} />
              <InkBox args={[0.06, 0.2, 0.14]} color={hair} position={[0.52, 0.02, 0.12]} outline={false} />
              <InkBox args={[0.06, 0.2, 0.14]} color={hair} position={[-0.52, 0.02, 0.12]} outline={false} />
            </>
          )}
          {member.hair_style === "messy" && (
            <>
              <InkSphere args={[0.57, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.55]} color={hair} position={[0, 0.04, 0]} scale={[1, 1.02, 0.97]} />
              {SPIKES.map((s, i) => (
                <InkCone key={i} args={[0.1, 0.26, 7]} color={hair} position={s.pos} rotation={s.rot} outline={false} />
              ))}
              <InkBox args={[0.52, 0.1, 0.08]} color={hair} position={[0, 0.4, 0.4]} rotation={[0.35, 0, 0]} outline={false} />
            </>
          )}
        </group>
      </group>
    </group>
  );
};