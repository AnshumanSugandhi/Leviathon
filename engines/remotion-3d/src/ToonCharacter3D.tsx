import React, { useMemo } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { ToonOutlineMesh, type ToonVec3 } from "./ToonOutlineMesh";

export type ToonPose = "idle" | "pointing" | "reaching" | "bracing";
export type ToonExpression = "neutral" | "worried" | "urgent";

const GEO = {
  head: new THREE.SphereGeometry(0.52, 14, 10),
  eye: new THREE.CapsuleGeometry(0.052, 0.12, 3, 6),
  eyeHighlight: new THREE.SphereGeometry(0.018, 6, 4),
  brow: new THREE.BoxGeometry(0.2, 0.035, 0.035),
  mouth: new THREE.SphereGeometry(0.095, 8, 6),
  beanie: new THREE.SphereGeometry(0.545, 14, 7, 0, Math.PI * 2, 0, Math.PI * 0.52),
  beanieRim: new THREE.TorusGeometry(0.46, 0.072, 6, 16),
  beanieRib: new THREE.BoxGeometry(0.026, 0.24, 0.025),
  torsoRing: new THREE.CylinderGeometry(0.43, 0.47, 0.29, 12),
  torsoSeam: new THREE.TorusGeometry(0.425, 0.045, 5, 12),
  limb: new THREE.CapsuleGeometry(0.125, 0.48, 3, 8),
  leg: new THREE.CapsuleGeometry(0.145, 0.48, 3, 8),
  mitten: new THREE.SphereGeometry(0.16, 9, 7),
  boot: new THREE.BoxGeometry(0.29, 0.18, 0.42),
};

function seedFrom(value: string): number {
  let hash = 0;
  for (let i = 0; i < value.length; i++) hash = (hash * 31 + value.charCodeAt(i)) | 0;
  return Math.abs(hash);
}

const Arm: React.FC<{
  side: -1 | 1;
  pose: ToonPose;
  primaryColor: string;
  skinColor: string;
}> = ({ side, pose, primaryColor, skinColor }) => {
  const isRight = side === 1;
  let rotation: ToonVec3 = [0, 0, side * 0.14];
  if (pose === "pointing" && isRight) rotation = [0, 0, 1.43];
  if (pose === "reaching") rotation = [-1.18, 0, side * 0.14];
  if (pose === "bracing") rotation = [-0.76, 0, side * 0.55];

  return (
    <group position={[side * 0.52, 1.48, 0]} rotation={rotation}>
      <ToonOutlineMesh geometry={GEO.limb} color={primaryColor} position={[0, -0.34, 0]} />
      <ToonOutlineMesh geometry={GEO.mitten} color={skinColor} position={[0, -0.72, 0.015]} scale={[0.9, 1.05, 0.86]} />
    </group>
  );
};

interface ToonCharacter3DProps {
  primaryColor?: string;
  accentColor?: string;
  skinColor?: string;
  position?: ToonVec3;
  rotationY?: number;
  pose?: ToonPose;
  expression?: ToonExpression | string;
  isSpeaking?: boolean;
  seed?: string;
  scale?: number;
}

/** Procedural low-poly survival actor; all motion is a pure function of the Remotion frame. */
export const ToonCharacter3D: React.FC<ToonCharacter3DProps> = ({
  primaryColor = "#D97706",
  accentColor = "#FACC15",
  skinColor = "#E9AD86",
  position = [0, 0, 0],
  rotationY = 0,
  pose = "idle",
  expression = "neutral",
  isSpeaking = false,
  seed = "partner",
  scale = 1,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const actorSeed = useMemo(() => seedFrom(seed), [seed]);
  const phase = frame + (actorSeed % 37);
  const blinkFrame = (phase + (actorSeed % 23)) % (86 + (actorSeed % 31));
  const blinkScale = blinkFrame < 2 ? 0.12 : blinkFrame < 4 ? 0.42 : 1;
  const bob = isSpeaking
    ? Math.sin(frame * 0.34) * 0.032
    : Math.sin((frame / Math.max(24, fps)) * 1.7 + actorSeed) * 0.012;
  const mouthOpen = isSpeaking ? 0.55 + Math.abs(Math.sin(frame * 0.46)) * 1.25 : 0.42;
  const normalizedExpression: ToonExpression = ["worried", "nervous", "scared", "confused", "awkward"].includes(expression)
    ? "worried"
    : ["urgent", "angry", "stern", "shocked", "panicked", "determined"].includes(expression)
      ? "urgent"
      : "neutral";
  const browTilt = normalizedExpression === "worried" ? 0.28 : normalizedExpression === "urgent" ? -0.24 : 0.02;
  const torsoColors = [primaryColor, primaryColor, accentColor, primaryColor];

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={scale}>
      <group position={[0, bob, 0]}>
        <ToonOutlineMesh geometry={GEO.head} color={skinColor} position={[0, 2.22, 0]} />

        <group position={[0, 2.28, 0.477]} scale={[1, blinkScale, 1]}>
          <ToonOutlineMesh geometry={GEO.eye} color="#111318" position={[-0.18, 0, 0]} outline={false} castShadow={false} />
          <ToonOutlineMesh geometry={GEO.eye} color="#111318" position={[0.18, 0, 0]} outline={false} castShadow={false} />
        </group>
        {blinkScale > 0.5 && (
          <>
            <ToonOutlineMesh geometry={GEO.eyeHighlight} color="#FFFFFF" position={[-0.164, 2.325, 0.527]} outline={false} castShadow={false} />
            <ToonOutlineMesh geometry={GEO.eyeHighlight} color="#FFFFFF" position={[0.196, 2.325, 0.527]} outline={false} castShadow={false} />
          </>
        )}

        <ToonOutlineMesh geometry={GEO.brow} color="#2A1B18" position={[-0.18, 2.46, 0.47]} rotation={[0, 0, -browTilt]} outline={false} />
        <ToonOutlineMesh geometry={GEO.brow} color="#2A1B18" position={[0.18, 2.46, 0.47]} rotation={[0, 0, browTilt]} outline={false} />
        <ToonOutlineMesh
          geometry={GEO.mouth}
          color={isSpeaking ? "#5B2027" : "#381B1B"}
          position={[0, 2.055, 0.49]}
          scale={[0.82, mouthOpen, 0.28]}
          outline={false}
          castShadow={false}
        />

        <ToonOutlineMesh geometry={GEO.beanie} color={accentColor} position={[0, 2.5, 0]} />
        <ToonOutlineMesh geometry={GEO.beanieRim} color={accentColor} position={[0, 2.5, 0]} rotation={[Math.PI / 2, 0, 0]} />
        {[-0.26, -0.13, 0, 0.13, 0.26].map((x) => (
          <ToonOutlineMesh
            key={x}
            geometry={GEO.beanieRib}
            color="#1F2937"
            position={[x, 2.72 - Math.abs(x) * 0.2, 0.46 - Math.abs(x) * 0.18]}
            rotation={[0, 0, -x * 0.65]}
            outline={false}
          />
        ))}

        <group>
          {[0, 1, 2, 3].map((idx) => {
            const y = 0.91 + idx * 0.28;
            const taper = 1 - idx * 0.025;
            return (
              <React.Fragment key={idx}>
                <ToonOutlineMesh
                  geometry={GEO.torsoRing}
                  color={torsoColors[idx]}
                  position={[0, y, 0]}
                  scale={[taper, 1, 0.88]}
                />
                <ToonOutlineMesh
                  geometry={GEO.torsoSeam}
                  color={primaryColor}
                  position={[0, y - 0.12, 0]}
                  rotation={[Math.PI / 2, 0, 0]}
                  scale={[taper, 0.88, 0.8]}
                  outline={false}
                />
              </React.Fragment>
            );
          })}
        </group>

        <Arm side={-1} pose={pose} primaryColor={primaryColor} skinColor={skinColor} />
        <Arm side={1} pose={pose} primaryColor={primaryColor} skinColor={skinColor} />

        <ToonOutlineMesh geometry={GEO.leg} color="#273449" position={[-0.22, 0.42, 0]} />
        <ToonOutlineMesh geometry={GEO.leg} color="#273449" position={[0.22, 0.42, 0]} />
        <ToonOutlineMesh geometry={GEO.boot} color="#171B23" position={[-0.22, 0.12, 0.09]} />
        <ToonOutlineMesh geometry={GEO.boot} color="#171B23" position={[0.22, 0.12, 0.09]} />
      </group>
    </group>
  );
};

export default ToonCharacter3D;
