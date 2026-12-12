import React, { useEffect, useMemo } from "react";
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
  const geo = useMemo(() => new THREE.BoxGeometry(args[0], args[1], args[2]), [args[0], args[1], args[2]]);
  useEffect(() => () => { mat.dispose(); }, [mat]);
  useEffect(() => () => { geo.dispose(); }, [geo]);
  return (
    <group position={position} rotation={rotation}>
      <mesh geometry={geo} material={mat} castShadow receiveShadow />
      <mesh geometry={geo} material={INK_OUTLINE_MATERIAL} scale={outlineScale} />
    </group>
  );
};