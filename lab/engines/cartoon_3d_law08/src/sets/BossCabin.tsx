/**
 * Shot 1–6 set: Mumbai Boss Cabin — 100% code-built Three.js executive office.
 * Mahogany desk, swivel chair, glass window wall with Mumbai skyline
 * silhouettes, wall clock (deterministic hands), potted plant, water cooler,
 * warm lamp-lit evening mood. Ink outlines on every solid; no external plates.
 *
 * Stage: x ∈ [-6, 6], z ∈ [-5, 5], height 5. Camera looks from +z toward -z.
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { ContactBlob, InkBox, InkCone, InkCylinder, InkPlane, InkSphere, InkTorus } from "../InkMesh";

const WALL = "#43355A";
const WALL_DARK = "#37294B";
const FLOOR = "#5C4030";
const RUG = "#6E3A2E";
const MAHOGANY = "#6B3A26";
const MAHOGANY_DARK = "#542C1D";
const LEATHER = "#2E2A38";
const FRAME = "#241E30";
const SKYLINE_A = "#1D2440";
const SKYLINE_B = "#252D4E";
const SKYLINE_C = "#181E36";

/** Mumbai skyline silhouette: deterministic block field beyond the glass wall. */
const Skyline: React.FC = () => {
  const buildings = useMemo(() => {
    const list: Array<{ x: number; z: number; w: number; h: number; d: number; color: string }> = [];
    let x = -9.5;
    let i = 0;
    const colors = [SKYLINE_A, SKYLINE_B, SKYLINE_C];
    while (x < 9.5) {
      const w = 1.1 + ((i * 37) % 10) * 0.13;
      const h = 2.2 + ((i * 53) % 17) * 0.34;
      const z = -11 - ((i * 29) % 5) * 1.6;
      list.push({ x: x + w / 2, z, w, h, d: 1.2 + ((i * 13) % 4) * 0.3, color: colors[i % 3] });
      x += w + 0.35 + ((i * 17) % 5) * 0.12;
      i++;
    }
    return list;
  }, []);

  return (
    <group>
      {buildings.map((b, i) => (
        <InkBox
          key={i}
          args={[b.w, b.h, b.d]}
          color={b.color}
          position={[b.x, b.h / 2 - 0.4, b.z]}
          outline={i % 3 === 0}
          outlineScale={1.01}
          emissive="#2A3358"
          emissiveIntensity={0.22}
          castShadow={false}
          receiveShadow={false}
        />
      ))}
      {/* A few lit tower crowns */}
      <InkSphere args={[0.09, 8, 6]} color="#FFD166" position={[-4.2, 6.4, -14]} emissive="#FFD166" emissiveIntensity={1.4} outline={false} castShadow={false} receiveShadow={false} />
      <InkSphere args={[0.09, 8, 6]} color="#FFD166" position={[3.1, 7.2, -16]} emissive="#FFD166" emissiveIntensity={1.4} outline={false} castShadow={false} receiveShadow={false} />
      {/* Evening sun disc low over the harbour */}
      <InkSphere args={[1.5, 16, 12]} color="#FFB35C" position={[3.4, 2.4, -21]} emissive="#FF9E4A" emissiveIntensity={1.1} outline={false} castShadow={false} receiveShadow={false} />
    </group>
  );
};

/** Glass window wall with mullions + skyline behind (back wall centre). */
const WindowWall: React.FC = () => {
  const mullions = useMemo(() => [-3.5, -1.75, 0, 1.75, 3.5], []);
  return (
    <group position={[0, 0, -4.92]}>
      {/* Glass */}
      <mesh position={[0, 2.75, 0]}>
        <planeGeometry args={[7.4, 3.1]} />
        <meshBasicMaterial color="#9FC0E4" transparent opacity={0.13} toneMapped={false} side={THREE.DoubleSide} />
      </mesh>
      {/* Frame + mullions */}
      <InkBox args={[7.7, 0.16, 0.14]} color={FRAME} position={[0, 4.34, 0]} outline={false} />
      <InkBox args={[7.7, 0.16, 0.14]} color={FRAME} position={[0, 1.16, 0]} outline={false} />
      <InkBox args={[7.7, 0.12, 0.12]} color={FRAME} position={[0, 2.75, 0]} outline={false} />
      {mullions.map((x) => (
        <InkBox key={x} args={[0.14, 3.3, 0.14]} color={FRAME} position={[x, 2.75, 0]} outline={false} />
      ))}
    </group>
  );
};

/** Wall clock with deterministic hands (function of frame). */
const WallClock: React.FC<{ frame: number }> = ({ frame }) => {
  const minuteAngle = -frame * 0.0022;
  const hourAngle = -frame * 0.00018 - 0.9;
  return (
    <group position={[4.7, 3.35, -4.8]} rotation={[0, 0, 0]}>
      <InkCylinder args={[0.42, 0.42, 0.09, 24]} color="#F4E4C1" rotation={[Math.PI / 2, 0, 0]} outlineScale={1.06} />
      <InkTorus args={[0.42, 0.045, 8, 28]} color="#241E30" />
      {/* Hour + minute hands pivot at centre, pointing +z after rotation */}
      <group rotation={[0, 0, minuteAngle]}>
        <InkBox args={[0.035, 0.34, 0.03]} color="#241E30" position={[0, 0.15, 0.07]} outline={false} />
      </group>
      <group rotation={[0, 0, hourAngle]}>
        <InkBox args={[0.045, 0.22, 0.03]} color="#241E30" position={[0, 0.1, 0.08]} outline={false} />
      </group>
      <InkSphere args={[0.045, 8, 6]} color="#B9472F" position={[0, 0, 0.09]} outline={false} />
    </group>
  );
};

/** Mahogany executive desk with modesty panel + side pedestals. */
const Desk: React.FC = () => (
  <group position={[0, 0, -2.3]}>
    <ContactBlob position={[0, 0.015, 0]} size={4.4} />
    <InkBox args={[3.4, 0.14, 1.5]} color={MAHOGANY} position={[0, 1.02, 0]} />
    <InkBox args={[3.3, 0.66, 0.1]} color={MAHOGANY_DARK} position={[0, 0.62, 0.62]} outline={false} />
    <InkBox args={[0.62, 0.95, 1.3]} color={MAHOGANY_DARK} position={[-1.32, 0.48, 0]} />
    <InkBox args={[0.62, 0.95, 1.3]} color={MAHOGANY_DARK} position={[1.32, 0.48, 0]} />
    {/* Desk items: nameplate + pen pot (set dressing, shot 4 desk beat) */}
    <InkBox args={[0.5, 0.09, 0.12]} color="#C9A86A" position={[-0.7, 1.14, 0.35]} outline={false} />
    <InkCylinder args={[0.09, 0.07, 0.16, 10]} color="#2C7A7B" position={[0.85, 1.18, 0.3]} outline={false} />
  </group>
);

/** Swivel chair behind the desk. */
const SwivelChair: React.FC = () => (
  <group position={[0, 0, -3.5]}>
    <InkCylinder args={[0.06, 0.06, 0.5, 8]} color="#1C1826" position={[0, 0.3, 0]} outline={false} />
    <InkCylinder args={[0.34, 0.4, 0.06, 12]} color="#1C1826" position={[0, 0.05, 0]} outline={false} />
    <InkBox args={[0.72, 0.14, 0.66]} color={LEATHER} position={[0, 0.62, 0]} />
    <InkBox args={[0.72, 0.95, 0.14]} color={LEATHER} position={[0, 1.15, -0.3]} rotation={[-0.1, 0, 0]} />
    <InkBox args={[0.1, 0.4, 0.1]} color={LEATHER} position={[-0.4, 0.82, 0]} outline={false} />
    <InkBox args={[0.1, 0.4, 0.1]} color={LEATHER} position={[0.4, 0.82, 0]} outline={false} />
  </group>
);

/** Potted plant (corner dressing). */
const PottedPlant: React.FC = () => (
  <group position={[-4.9, 0, -3.9]}>
    <ContactBlob position={[0, 0.015, 0]} size={1.2} />
    <InkCylinder args={[0.3, 0.24, 0.5, 12]} color="#B9472F" position={[0, 0.25, 0]} />
    <InkSphere args={[0.42, 10, 8]} color="#2F5D42" position={[0, 0.95, 0]} />
    <InkSphere args={[0.3, 10, 8]} color="#3F7D5A" position={[-0.25, 1.25, 0.1]} />
    <InkSphere args={[0.26, 10, 8]} color="#3F7D5A" position={[0.24, 1.3, -0.08]} />
    <InkSphere args={[0.22, 10, 8]} color="#2F5D42" position={[0.02, 1.5, 0.05]} />
  </group>
);

/** Water cooler with bottle + cup stack. */
const WaterCooler: React.FC = () => (
  <group position={[4.9, 0, -2.4]}>
    <ContactBlob position={[0, 0.015, 0]} size={1.1} />
    <InkBox args={[0.52, 1.0, 0.52]} color="#D8D3E0" position={[0, 0.5, 0]} />
    <InkBox args={[0.4, 0.16, 0.1]} color="#8B8496" position={[0, 0.72, 0.24]} outline={false} />
    <InkCylinder args={[0.24, 0.26, 0.62, 12]} color="#7FB6D9" position={[0, 1.35, 0]} transparent opacity={0.75} outlineScale={1.04} />
    <InkCylinder args={[0.07, 0.06, 0.09, 8]} color="#F4E4C1" position={[0.16, 1.06, 0.18]} outline={false} />
    <InkCylinder args={[0.07, 0.06, 0.09, 8]} color="#F4E4C1" position={[0.16, 1.14, 0.18]} outline={false} />
  </group>
);

/** Hanging lamp above the desk: cord + shade + glowing bulb + warm point light. */
const CeilingLamp: React.FC = () => (
  <group position={[0, 0, -1.6]}>
    <InkCylinder args={[0.02, 0.02, 1.1, 6]} color="#1C1826" position={[0, 4.45, 0]} outline={false} />
    <InkCone args={[0.42, 0.4, 14, 1, true]} color="#B9472F" position={[0, 3.85, 0]} rotation={[Math.PI, 0, 0]} side={THREE.DoubleSide} />
    <InkSphere args={[0.11, 10, 8]} color="#FFE2A8" position={[0, 3.72, 0]} emissive="#FFD166" emissiveIntensity={2.2} outline={false} />
    <pointLight color="#FFC857" intensity={26} distance={13} decay={2} position={[0, 3.6, 0]} />
  </group>
);

export const BossCabin: React.FC<{ frame: number }> = ({ frame }) => {
  return (
    <group>
      {/* Lighting: lamp-lit office evening (key #F0A33C, ambient plum, rim gold) */}
      <ambientLight color="#6B5674" intensity={0.95} />
      <directionalLight
        color="#F0A33C"
        intensity={1.15}
        position={[4.5, 6.5, 6]}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-8}
        shadow-camera-right={8}
        shadow-camera-top={8}
        shadow-camera-bottom={-4}
        shadow-camera-near={0.5}
        shadow-camera-far={30}
        shadow-bias={-0.0004}
      />
      <directionalLight color="#FFD166" intensity={0.35} position={[-5, 4, -2]} />

      {/* Room shell */}
      <InkPlane args={[13, 11]} color={FLOOR} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow outline={false} />
      <InkPlane args={[6.4, 3.6]} color={RUG} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0.3]} receiveShadow outline={false} />
      {/* Back wall: side panels around the window wall */}
      <InkPlane args={[2.9, 5]} color={WALL} position={[-4.85, 2.5, -5]} receiveShadow outline={false} />
      <InkPlane args={[2.9, 5]} color={WALL} position={[4.85, 2.5, -5]} receiveShadow outline={false} />
      <InkPlane args={[7.4, 0.7]} color={WALL} position={[0, 4.65, -5]} receiveShadow outline={false} />
      <InkPlane args={[7.4, 1.2]} color={WALL_DARK} position={[0, 0.6, -5]} receiveShadow outline={false} />
      {/* Side + ceiling */}
      <InkPlane args={[11, 5]} color={WALL_DARK} rotation={[0, Math.PI / 2, 0]} position={[-6, 2.5, 0]} receiveShadow outline={false} />
      <InkPlane args={[11, 5]} color={WALL_DARK} rotation={[0, -Math.PI / 2, 0]} position={[6, 2.5, 0]} receiveShadow outline={false} />
      <InkPlane args={[13, 11]} color="#2C2340" rotation={[Math.PI / 2, 0, 0]} position={[0, 5, 0]} outline={false} />
      {/* Door on the left wall (depth cue) */}
      <InkPlane args={[1.3, 3.1]} color="#332847" rotation={[0, Math.PI / 2, 0]} position={[-5.94, 1.55, 1.8]} outline={false} />

      <WindowWall />
      <Skyline />
      <Desk />
      <SwivelChair />
      <WallClock frame={frame} />
      <PottedPlant />
      <WaterCooler />
      <CeilingLamp />
    </group>
  );
};