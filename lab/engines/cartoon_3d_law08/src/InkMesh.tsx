/**
 * Ink-outline primitives for the cartoon_3d world — the same inverted-hull
 * cel technique as the production engine's ToonOutlineMesh (shared 3-band
 * toon ramp + BackSide ink hull), self-contained in this isolated lab engine.
 * No post-processing passes: zero-flicker-safe on the Colab T4 worker.
 */
import React, { useMemo } from "react";
import * as THREE from "three";

export type Vec3 = [number, number, number];

let sharedGradient: THREE.DataTexture | null = null;

/** A single three-band, nearest-filtered ramp shared by every toon material. */
export function getToonGradientMap(): THREE.DataTexture {
  if (sharedGradient) return sharedGradient;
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

export const INK_COLOR = "#0B0A10";

interface InkMeshProps {
  geometry: THREE.BufferGeometry;
  color: string;
  position?: Vec3;
  rotation?: Vec3;
  scale?: Vec3 | number;
  outline?: boolean;
  outlineScale?: number;
  outlineColor?: string;
  emissive?: string;
  emissiveIntensity?: number;
  transparent?: boolean;
  opacity?: number;
  side?: THREE.Side;
  castShadow?: boolean;
  receiveShadow?: boolean;
}

/** Cel-shaded mesh with an inverted ink hull; geometry shared by both draws. */
export const InkMesh: React.FC<InkMeshProps> = ({
  geometry,
  color,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  scale = 1,
  outline = true,
  outlineScale = 1.05,
  outlineColor = INK_COLOR,
  emissive,
  emissiveIntensity,
  transparent,
  opacity,
  side,
  castShadow = true,
  receiveShadow = true,
}) => {
  const resolvedScale: Vec3 = typeof scale === "number" ? [scale, scale, scale] : scale;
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
          side={side ?? THREE.FrontSide}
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

type PrimitiveProps = Omit<InkMeshProps, "geometry">;

/** Geometry-arg primitives (args arrays are static literals → stable useMemo). */

export const InkBox: React.FC<PrimitiveProps & { args: [number, number, number] }> = ({ args, ...rest }) => {
  const geometry = useMemo(() => new THREE.BoxGeometry(args[0], args[1], args[2]), [args[0], args[1], args[2]]);
  return <InkMesh geometry={geometry} {...rest} />;
};

export const InkSphere: React.FC<PrimitiveProps & { args: [number, number, number?, number?, number?, number?, number?] }> = ({
  args,
  ...rest
}) => {
  const geometry = useMemo(
    () =>
      new THREE.SphereGeometry(
        args[0],
        args[1] ?? 14,
        args[2] ?? 10,
        args[3] ?? 0,
        args[4] ?? Math.PI * 2,
        args[5] ?? 0,
        args[6] ?? Math.PI,
      ),
    [args[0], args[1], args[2], args[3], args[4], args[5], args[6]],
  );
  return <InkMesh geometry={geometry} {...rest} />;
};

export const InkCylinder: React.FC<
  PrimitiveProps & { args: [number, number, number, number?, number?, boolean?] }
> = ({ args, ...rest }) => {
  const geometry = useMemo(
    () => new THREE.CylinderGeometry(args[0], args[1], args[2], args[3] ?? 14, args[4] ?? 1, args[5] ?? false),
    [args[0], args[1], args[2], args[3], args[4], args[5]],
  );
  return <InkMesh geometry={geometry} {...rest} />;
};

export const InkCapsule: React.FC<PrimitiveProps & { args: [number, number, number?, number?] }> = ({ args, ...rest }) => {
  const geometry = useMemo(
    () => new THREE.CapsuleGeometry(args[0], args[1], args[2] ?? 4, args[3] ?? 10),
    [args[0], args[1], args[2], args[3]],
  );
  return <InkMesh geometry={geometry} {...rest} />;
};

export const InkCone: React.FC<PrimitiveProps & { args: [number, number, number?, number?, boolean?] }> = ({ args, ...rest }) => {
  const geometry = useMemo(
    () => new THREE.ConeGeometry(args[0], args[1], args[2] ?? 12, args[3] ?? 1, args[4] ?? false),
    [args[0], args[1], args[2], args[3], args[4]],
  );
  return <InkMesh geometry={geometry} {...rest} />;
};

export const InkTorus: React.FC<PrimitiveProps & { args: [number, number, number?, number?] }> = ({ args, ...rest }) => {
  const geometry = useMemo(
    () => new THREE.TorusGeometry(args[0], args[1], args[2] ?? 8, args[3] ?? 18),
    [args[0], args[1], args[2], args[3]],
  );
  return <InkMesh geometry={geometry} {...rest} />;
};

/** Flat plane (walls, glass, floors) — usually outline=false. */
export const InkPlane: React.FC<PrimitiveProps & { args: [number, number] }> = ({ args, ...rest }) => {
  const geometry = useMemo(() => new THREE.PlaneGeometry(args[0], args[1]), [args[0], args[1]]);
  return <InkMesh geometry={geometry} outline={false} {...rest} />;
};

/** Soft contact-shadow blob under an actor (radial-gradient canvas texture). */
let blobTexture: THREE.CanvasTexture | null = null;
function getBlobTexture(): THREE.CanvasTexture {
  if (blobTexture) return blobTexture;
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    const grad = ctx.createRadialGradient(size / 2, size / 2, 4, size / 2, size / 2, size / 2);
    grad.addColorStop(0, "rgba(10, 8, 16, 0.5)");
    grad.addColorStop(0.7, "rgba(10, 8, 16, 0.22)");
    grad.addColorStop(1, "rgba(10, 8, 16, 0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
  }
  blobTexture = new THREE.CanvasTexture(canvas);
  blobTexture.needsUpdate = true;
  return blobTexture;
}

export const ContactBlob: React.FC<{ position?: Vec3; size?: number }> = ({ position = [0, 0.02, 0], size = 1.5 }) => {
  const geometry = useMemo(() => new THREE.PlaneGeometry(size, size * 0.55), [size]);
  return (
    <mesh geometry={geometry} rotation={[-Math.PI / 2, 0, 0]} position={position}>
      <meshBasicMaterial map={getBlobTexture()} transparent depthWrite={false} toneMapped={false} />
    </mesh>
  );
};