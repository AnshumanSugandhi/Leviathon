import React, { useEffect, useMemo } from "react";
import { useLoader } from "@react-three/fiber";
import { staticFile } from "remotion";
import * as THREE from "three";

export type SpriteVec3 = [number, number, number];

interface SpritePropProps {
  /** Path relative to `public/`, e.g. `props/sprites/dog.png`. */
  src: string;
  position?: SpriteVec3;
  rotationY?: number;
  scale?: number;
  opacity?: number;
  tint?: string;
}

/**
 * Reusable 2D cutout placed inside the 3D world on a transparent plane.
 * Keeps PNG/SVG art crisp while still receiving the scene's camera perspective.
 */
export const SpriteProp: React.FC<SpritePropProps> = ({
  src,
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
  opacity = 1,
  tint,
}) => {
  const texture = useLoader(THREE.TextureLoader, staticFile(src));
  const aspect = useMemo(() => {
    const img = texture.image as { width?: number; height?: number } | undefined;
    return img?.width && img?.height ? img.width / img.height : 1;
  }, [texture]);

  useEffect(() => {
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
  }, [texture]);

  const height = 1.1 * scale;
  const width = height * aspect;

  return (
    <mesh position={position} rotation={[0, rotationY, 0]}>
      <planeGeometry args={[width, height]} />
      <meshBasicMaterial
        map={texture}
        color={tint || "#ffffff"}
        transparent
        alphaTest={0.5}
        opacity={opacity}
        side={THREE.DoubleSide}
        toneMapped={false}
        depthWrite
      />
    </mesh>
  );
};

export default SpriteProp;
