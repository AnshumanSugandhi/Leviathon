import React from "react";
import * as THREE from "three";

export type ToonVec3 = [number, number, number];

let sharedGradient: THREE.DataTexture | null = null;

/** A single three-band, nearest-filtered ramp shared by every toon material. */
export function getToonGradientMap(): THREE.DataTexture {
  if (sharedGradient) return sharedGradient;
  // Dark shadow, mid-tone, and lit band. Nearest filtering keeps the cel steps crisp.
  const data = new Uint8Array([
    72, 72, 72, 255,
    164, 164, 164, 255,
    255, 255, 255, 255,
  ]);
  const texture = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat, THREE.UnsignedByteType);
  texture.minFilter = THREE.NearestFilter;
  texture.magFilter = THREE.NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  sharedGradient = texture;
  return texture;
}

export function createToonMaterial(
  color: string,
  options: {
    emissive?: string;
    emissiveIntensity?: number;
    transparent?: boolean;
    opacity?: number;
    side?: THREE.Side;
  } = {},
): THREE.MeshToonMaterial {
  return new THREE.MeshToonMaterial({
    color,
    gradientMap: getToonGradientMap(),
    emissive: options.emissive || "#000000",
    emissiveIntensity: options.emissiveIntensity ?? 0,
    transparent: options.transparent ?? false,
    opacity: options.opacity ?? 1,
    side: options.side ?? THREE.FrontSide,
  });
}

interface ToonOutlineMeshProps {
  geometry: THREE.BufferGeometry;
  color: string;
  position?: ToonVec3;
  rotation?: ToonVec3;
  scale?: ToonVec3 | number;
  outline?: boolean;
  outlineScale?: number;
  outlineColor?: string;
  emissive?: string;
  emissiveIntensity?: number;
  transparent?: boolean;
  opacity?: number;
  castShadow?: boolean;
  receiveShadow?: boolean;
}

/**
 * Lightweight cel-shaded mesh with an inverted ink hull, avoiding post-processing passes.
 * The same geometry is reused by both draws and all animated transforms live on the parent.
 */
export const ToonOutlineMesh: React.FC<ToonOutlineMeshProps> = ({
  geometry,
  color,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  scale = 1,
  outline = true,
  outlineScale = 1.045,
  outlineColor = "#090A0D",
  emissive,
  emissiveIntensity,
  transparent,
  opacity,
  castShadow = true,
  receiveShadow = true,
}) => {
  const resolvedScale = typeof scale === "number" ? ([scale, scale, scale] as ToonVec3) : scale;
  return (
    <group position={position} rotation={rotation} scale={resolvedScale}>
      <mesh geometry={geometry} castShadow={castShadow} receiveShadow={receiveShadow}>
        <meshToonMaterial
          color={color}
          gradientMap={getToonGradientMap()}
          emissive={emissive || "#000000"}
          emissiveIntensity={emissiveIntensity ?? 0}
          transparent={transparent ?? false}
          opacity={opacity ?? 1}
        />
      </mesh>
      {outline && (
        <mesh geometry={geometry} scale={outlineScale} castShadow={false} receiveShadow={false}>
          <meshBasicMaterial color={outlineColor} side={THREE.BackSide} toneMapped={false} />
        </mesh>
      )}
    </group>
  );
};

export default ToonOutlineMesh;
