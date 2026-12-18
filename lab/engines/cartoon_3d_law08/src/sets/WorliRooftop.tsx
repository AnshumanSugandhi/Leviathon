/**
 * Shot 7–8 set: Worli Sea Link rooftop terrace at golden twilight — 100%
 * code-built. Glass railing, catenary string lights, chai table with steaming
 * cups, and the Bandra-Worli Sea Link cable-stayed bridge silhouetted over
 * the harbour. Ink outlines on solids; silhouettes stay flat ink.
 *
 * Stage: terrace x ∈ [-6, 6], z ∈ [-3.5, 5]; railing at z -3.3; sea + bridge
 * beyond. Camera looks from +z toward -z.
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { ContactBlob, InkBox, InkCylinder, InkPlane, InkSphere, InkTorus } from "../InkMesh";

type Vec3 = [number, number, number];

const TILE = "#7A4A34";
const INK_DARK = "#171D33";
const SEA = "#2E4A70";
const WOOD = "#5C3A28";
const GLASS_TINT = "#BFE0EA";
const BULB = "#FFD166";

/** Catenary-ish strand points: parabola sag between two endpoints. */
function strandPoints(p0: Vec3, p1: Vec3, sag: number, segments: number): Vec3[] {
  const pts: Vec3[] = [];
  for (let i = 0; i <= segments; i++) {
    const t = i / segments;
    const x = p0[0] + (p1[0] - p0[0]) * t;
    const z = p0[2] + (p1[2] - p0[2]) * t;
    const y = p0[1] + (p1[1] - p0[1]) * t - sag * (1 - Math.pow(2 * t - 1, 2));
    pts.push([x, y, z]);
  }
  return pts;
}

/** Oriented cylinder segment between two points (wire / cable). */
const Segment: React.FC<{ from: Vec3; to: Vec3; radius: number; color: string }> = ({ from, to, radius, color }) => {
  const { mid, quat, len } = useMemo(() => {
    const a = new THREE.Vector3(...from);
    const b = new THREE.Vector3(...to);
    const dir = b.clone().sub(a);
    const len = dir.length();
    const quat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
    const mid: Vec3 = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2, (from[2] + to[2]) / 2];
    return { mid, quat, len };
  }, [from, to]);
  const euler = useMemo(() => new THREE.Euler().setFromQuaternion(quat), [quat]);
  return (
    <mesh position={mid} rotation={euler}>
      <cylinderGeometry args={[radius, radius, len, 5]} />
      <meshBasicMaterial color={color} toneMapped={false} />
    </mesh>
  );
};

/** One string-light strand: wire segments + glowing bulbs. */
const LightStrand: React.FC<{ p0: Vec3; p1: Vec3; sag: number; bulbs: number }> = ({ p0, p1, sag, bulbs }) => {
  const pts = useMemo(() => strandPoints(p0, p1, sag, bulbs * 2), [p0, p1, sag, bulbs]);
  return (
    <group>
      {pts.slice(0, -1).map((p, i) => (
        <Segment key={`w${i}`} from={p} to={pts[i + 1]} radius={0.014} color="#1A1626" />
      ))}
      {pts
        .filter((_, i) => i % 2 === 1)
        .map((p, i) => (
          <InkSphere
            key={`b${i}`}
            args={[0.055, 8, 6]}
            color={BULB}
            position={p}
            emissive={BULB}
            emissiveIntensity={1.8}
            outline={false}
            castShadow={false}
            receiveShadow={false}
          />
        ))}
    </group>
  );
};

/** Bandra-Worli Sea Link silhouette: deck, two A-pylons, cable fans. */
const SeaLinkBridge: React.FC = () => {
  const Z = -40;
  const cables = useMemo(() => {
    const list: Array<{ from: Vec3; to: Vec3 }> = [];
    for (const px of [-8, 8]) {
      for (const d of [2.2, 3.8, 5.4, 7.0, 8.6]) {
        list.push({ from: [px, 7.1, Z], to: [px - d, 1.15, Z] });
        list.push({ from: [px, 7.1, Z], to: [px + d, 1.15, Z] });
      }
    }
    return list;
  }, []);
  return (
    <group>
      {/* Deck */}
      <InkBox args={[38, 0.35, 1.7]} color={INK_DARK} position={[0, 0.95, Z]} outline={false} castShadow={false} receiveShadow={false} />
      {/* Pylons + cross beams */}
      {[-8, 8].map((px) => (
        <group key={px}>
          <InkBox args={[0.62, 8.6, 0.95]} color={INK_DARK} position={[px, 3.3, Z]} outline={false} castShadow={false} receiveShadow={false} />
          <InkBox args={[0.5, 0.3, 0.75]} color={INK_DARK} position={[px, 5.6, Z]} outline={false} castShadow={false} receiveShadow={false} />
        </group>
      ))}
      {/* Cable fans */}
      {cables.map((c, i) => (
        <Segment key={i} from={c.from} to={c.to} radius={0.035} color={INK_DARK} />
      ))}
      {/* Far city strip on the horizon */}
      {Array.from({ length: 11 }).map((_, i) => {
        const x = -24 + i * 4.6;
        const h = 1.6 + ((i * 41) % 9) * 0.32;
        return (
          <InkBox
            key={`city${i}`}
            args={[2.6, h, 1.4]}
            color="#232B4A"
            position={[x, h / 2 - 0.4, -62]}
            emissive="#39406B"
            emissiveIntensity={0.18}
            outline={false}
            castShadow={false}
            receiveShadow={false}
          />
        );
      })}
    </group>
  );
};

/** Chai table with two cups + deterministic steam wisps. */
const ChaiTable: React.FC<{ frame: number }> = ({ frame }) => {
  const steam = (offset: number, x: number, z: number) => {
    const cycle = ((frame * 0.011 + offset) % 1 + 1) % 1;
    const y = 0.92 + cycle * 0.5;
    const opacity = 0.32 * (1 - cycle);
    return (
      <mesh key={`${x}-${z}-${offset}`} position={[x + Math.sin(cycle * 6.28 + offset * 9) * 0.03, y, z]}>
        <sphereGeometry args={[0.035 + cycle * 0.03, 8, 6]} />
        <meshBasicMaterial color="#F4E4C1" transparent opacity={opacity} depthWrite={false} toneMapped={false} />
      </mesh>
    );
  };
  return (
    <group position={[-2.4, 0, -1.1]}>
      <ContactBlob position={[0, 0.015, 0]} size={1.5} />
      <InkCylinder args={[0.55, 0.55, 0.07, 16]} color={WOOD} position={[0, 0.78, 0]} />
      <InkCylinder args={[0.06, 0.06, 0.72, 8]} color="#3A2A20" position={[0, 0.4, 0]} outline={false} />
      <InkCylinder args={[0.3, 0.34, 0.06, 12]} color="#3A2A20" position={[0, 0.04, 0]} outline={false} />
      {/* Two chai cups */}
      {[-0.22, 0.24].map((x, i) => (
        <group key={i} position={[x, 0.86, i === 0 ? 0.12 : -0.14]}>
          <InkCylinder args={[0.075, 0.06, 0.1, 10]} color="#F4E4C1" outlineScale={1.07} />
          <InkCylinder args={[0.062, 0.062, 0.015, 10]} color="#8B5A2B" position={[0, 0.045, 0]} outline={false} />
          <InkTorus args={[0.045, 0.012, 6, 12]} color="#F4E4C1" position={[0.085, 0, 0]} rotation={[0, Math.PI / 2, 0]} outline={false} />
          {steam(i * 0.37, 0, 0)}
        </group>
      ))}
      {/* Two stools */}
      <InkCylinder args={[0.24, 0.2, 0.46, 12]} color={WOOD} position={[-0.85, 0.23, 0.5]} />
      <InkCylinder args={[0.24, 0.2, 0.46, 12]} color={WOOD} position={[0.75, 0.23, -0.65]} />
    </group>
  );
};

/** Glass railing along the sea edge. */
const GlassRailing: React.FC = () => (
  <group position={[0, 0, -3.3]}>
    <mesh position={[0, 0.72, 0]}>
      <planeGeometry args={[12.4, 1.15]} />
      <meshBasicMaterial color={GLASS_TINT} transparent opacity={0.18} toneMapped={false} side={THREE.DoubleSide} />
    </mesh>
    {[-6, -4, -2, 0, 2, 4, 6].map((x) => (
      <InkBox key={x} args={[0.09, 1.3, 0.09]} color="#2A2438" position={[x, 0.65, 0]} outline={false} />
    ))}
    <InkCylinder args={[0.05, 0.05, 12.5, 8]} color="#2A2438" position={[0, 1.32, 0]} rotation={[0, 0, Math.PI / 2]} outline={false} />
  </group>
);

/** Corner planters framing the terrace. */
const Planter: React.FC<{ position: Vec3 }> = ({ position }) => (
  <group position={position}>
    <ContactBlob position={[0, 0.015, 0]} size={1.1} />
    <InkBox args={[0.7, 0.5, 0.7]} color="#8A5A3C" position={[0, 0.25, 0]} />
    <InkSphere args={[0.34, 10, 8]} color="#2F5D42" position={[0, 0.72, 0]} />
    <InkSphere args={[0.24, 10, 8]} color="#3F7D5A" position={[0.18, 0.95, 0.08]} />
  </group>
);

export const WorliRooftop: React.FC<{ frame: number }> = ({ frame }) => {
  return (
    <group>
      {/* Lighting: golden hour balcony (key #F2B33D, ambient warm, rim gold) */}
      <ambientLight color="#E8B37A" intensity={1.0} />
      <directionalLight
        color="#F2B33D"
        intensity={1.3}
        position={[-4, 6, 7]}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-8}
        shadow-camera-right={8}
        shadow-camera-top={8}
        shadow-camera-bottom={-4}
        shadow-camera-near={0.5}
        shadow-camera-far={35}
        shadow-bias={-0.0004}
      />
      <directionalLight color="#FFD166" intensity={0.45} position={[3, 3, -8]} />
      <pointLight color="#FFD166" intensity={10} distance={9} decay={2} position={[0, 3.0, -1.3]} />

      {/* Terrace floor + sea */}
      <InkPlane args={[13, 9.5]} color={TILE} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0.75]} receiveShadow outline={false} />
      <InkPlane args={[160, 90]} color={SEA} rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.55, -45]} outline={false} emissive="#3A5A82" emissiveIntensity={0.22} receiveShadow={false} />

      {/* Golden sun low over the harbour */}
      <InkSphere args={[2.4, 18, 12]} color="#FFB35C" position={[-8, 3.2, -58]} emissive="#FF9E4A" emissiveIntensity={1.15} outline={false} castShadow={false} receiveShadow={false} />

      <SeaLinkBridge />
      <GlassRailing />
      <ChaiTable frame={frame} />
      <Planter position={[-4.9, 0, -2.3]} />
      <Planter position={[4.9, 0, -2.3]} />

      {/* String-light poles + two sagging strands */}
      <InkCylinder args={[0.07, 0.09, 3.9, 8]} color={WOOD} position={[-5.6, 1.95, -1.3]} />
      <InkCylinder args={[0.07, 0.09, 3.9, 8]} color={WOOD} position={[5.6, 1.95, -1.3]} />
      <LightStrand p0={[-5.6, 3.85, -1.3]} p1={[5.6, 3.85, -1.3]} sag={0.6} bulbs={13} />
      <LightStrand p0={[-5.6, 3.7, -0.4]} p1={[5.6, 3.8, -2.2]} sag={0.45} bulbs={11} />
    </group>
  );
};