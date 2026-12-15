import React from "react";
import * as THREE from "three";
import { ToonBox } from "../materials/toon";

export const TrainCoach: React.FC = () => {
  const bays = [-5.2, -2.6, 0, 2.6, 5.2];

  return (
    <group name="set-train-coach">
      {/* Coach floor & aisle runner */}
      <ToonBox args={[4.6, 0.2, 16]} color="#475569" position={[0, -0.1, 0]} outlineScale={1.005} />
      <ToonBox args={[1.2, 0.03, 15.8]} color="#334155" position={[0, 0.02, 0]} outlineScale={1.005} />

      {/* Coach roof */}
      <ToonBox args={[4.6, 0.25, 16]} color="#CBD5E1" position={[0, 3.2, 0]} outlineScale={1.005} />

      {/* Left & right cabin walls */}
      <ToonBox args={[0.2, 3.2, 16]} color="#E2E8F0" position={[-2.25, 1.6, 0]} outlineScale={1.005} />
      <ToonBox args={[0.2, 3.2, 16]} color="#E2E8F0" position={[2.25, 1.6, 0]} outlineScale={1.005} />

      {/* Overhead grab rails (inline cylinders, no external dep) */}
      {[-0.75, 0.75].map((x, idx) => (
        <mesh key={idx} geometry={new THREE.CylinderGeometry(0.02, 0.02, 15, 12)} position={[x, 2.65, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <meshStandardMaterial color="#64748b" />
        </mesh>
      ))}

      {/* Facing seat bays along both sides */}
      {bays.map((z, idx) => (
        <React.Fragment key={idx}>
          <ToonBox args={[0.6, 0.35, 0.5]} color="#475569" position={[-1.35, 0.25, z]} outlineScale={1.005} />
          <ToonBox args={[0.6, 0.35, 0.5]} color="#475569" position={[1.35, 0.25, z]} outlineScale={1.005} />
        </React.Fragment>
      ))}
    </group>
  );
};
