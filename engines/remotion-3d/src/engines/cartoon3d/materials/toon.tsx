import React, { useMemo } from "react";
import * as THREE from "three";

export function createToonMaterial(color: string, emissive = "#000000") {
  return new THREE.MeshToonMaterial({
    color: new THREE.Color(color),
    emissive: new THREE.Color(emissive),
    emissiveIntensity: emissive === "#000000" ? 0 : 0.25,
  });
}

export const INK_OUTLINE_MATERIAL = new THREE.MeshBasicMaterial({
  color: "#0B0D14",
  side: THREE.BackSide,
});

interface ToonBoxProps {
  args: [number, number, number];
  color: string;
  position?: [number, number, number];
  rotation?: [number, number, number];
  outlineScale?: number;
}

/** Flat-shaded toon box with a crisp black ink silhouette. */
export const ToonBox: React.FC<ToonBoxProps> = ({
  args,
  color,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  outlineScale = 1.035,
}) => {
  const mat = useMemo(() => createToonMaterial(color), [color]);
  return (
    <group position={position} rotation={rotation}>
      <mesh material={mat} castShadow receiveShadow>
        <boxGeometry args={args} />
      </mesh>
      <mesh material={INK_OUTLINE_MATERIAL} scale={outlineScale}>
        <boxGeometry args={args} />
      </mesh>
    </group>
  );
};