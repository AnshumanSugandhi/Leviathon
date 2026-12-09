import React from "react";
import { ToonBox } from "../materials/toon";
import { OverheadPipe, TrainSeat } from "../props/procedural";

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

      {/* Overhead grab rails */}
      <OverheadPipe length={15} position={[-0.75, 2.65, 0]} />
      <OverheadPipe length={15} position={[0.75, 2.65, 0]} />

      {/* Facing seat bays along both sides */}
      {bays.map((z, idx) => (
        <React.Fragment key={idx}>
          <TrainSeat position={[-1.35, 0, z]} rotation={[0, Math.PI / 2, 0]} />
          <TrainSeat position={[1.35, 0, z]} rotation={[0, -Math.PI / 2, 0]} />
        </React.Fragment>
      ))}
    </group>
  );
};