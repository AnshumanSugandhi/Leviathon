/**
 * Code-built hand props for Law #8 — attached per-actor per-shot so only the
 * right character holds each prop. Labels ("5%", "+40%", "RESIGNATION") are
 * drawn on deterministic canvas textures at module render time; zero external
 * images.
 */
import React, { useMemo } from "react";
import * as THREE from "three";
import { InkBox, InkCylinder, InkSphere, InkTorus } from "../InkMesh";
import type { Law08HandProp } from "../types";

type Vec3 = [number, number, number];

/** Deterministic canvas texture factory (drawn once per prop instance). */
function makeLabelTexture(
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void,
  w = 256,
  h = 320,
): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (ctx) draw(ctx, w, h);
  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

const ruledLines = (ctx: CanvasRenderingContext2D, w: number, y0: number, count: number, color = "rgba(60, 45, 40, 0.35)") => {
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  for (let i = 0; i < count; i++) {
    const y = y0 + i * 34;
    ctx.beginPath();
    ctx.moveTo(28, y);
    ctx.lineTo(w - 28 - (i % 3) * 40, y);
    ctx.stroke();
  }
};

const AppraisalPaper: React.FC = () => {
  const tex = useMemo(
    () =>
      makeLabelTexture((ctx, w, h) => {
        ctx.fillStyle = "#F7EEDD";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "#8A7A66";
        ctx.font = "700 26px Arial, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("APPRAISAL", w / 2, 52);
        ctx.fillStyle = "#B9472F";
        ctx.font = "900 120px Arial, sans-serif";
        ctx.fillText("5%", w / 2, 170);
        ruledLines(ctx, w, 214, 3);
      }),
    [],
  );
  return (
    <group>
      <InkBox args={[0.34, 0.44, 0.018]} color="#F7EEDD" outlineScale={1.05} />
      <mesh position={[0, 0, 0.011]}>
        <planeGeometry args={[0.32, 0.42]} />
        <meshBasicMaterial map={tex} toneMapped={false} />
      </mesh>
    </group>
  );
};

const WhiteEnvelope: React.FC = () => (
  <group>
    <InkBox args={[0.42, 0.28, 0.022]} color="#FBF7EE" outlineScale={1.06} />
    {/* Flap: thin slab hinged on the top edge */}
    <InkBox args={[0.42, 0.16, 0.012]} color="#F1EADA" position={[0, 0.075, 0.014]} rotation={[0.5, 0, 0]} outline={false} />
    {/* Wax-seal dot */}
    <InkSphere args={[0.035, 8, 6]} color="#B9472F" position={[0, -0.02, 0.02]} outline={false} />
  </group>
);

const OfferLetter: React.FC = () => {
  const tex = useMemo(
    () =>
      makeLabelTexture((ctx, w, h) => {
        ctx.fillStyle = "#FDF8EC";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "#6E6252";
        ctx.font = "700 24px Arial, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("RIVAL CO. OFFER", w / 2, 50);
        ctx.fillStyle = "#2F7D4E";
        ctx.font = "900 108px Arial, sans-serif";
        ctx.fillText("+40%", w / 2, 168);
        ruledLines(ctx, w, 212, 3);
      }),
    [],
  );
  return (
    <group>
      <InkBox args={[0.36, 0.46, 0.018]} color="#FDF8EC" outlineScale={1.05} />
      <mesh position={[0, 0, 0.011]}>
        <planeGeometry args={[0.34, 0.44]} />
        <meshBasicMaterial map={tex} toneMapped={false} />
      </mesh>
    </group>
  );
};

const ResignationLetter: React.FC = () => {
  const tex = useMemo(
    () =>
      makeLabelTexture((ctx, w, h) => {
        ctx.fillStyle = "#FBF7EE";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "#B9472F";
        ctx.font = "900 34px Arial, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("RESIGNATION", w / 2, 60);
        ruledLines(ctx, w, 110, 5);
      }),
    [],
  );
  return (
    <group>
      <InkBox args={[0.34, 0.44, 0.018]} color="#FBF7EE" outlineScale={1.05} />
      <mesh position={[0, 0, 0.011]}>
        <planeGeometry args={[0.32, 0.42]} />
        <meshBasicMaterial map={tex} toneMapped={false} />
      </mesh>
    </group>
  );
};

export const ChaiCup: React.FC<{ scale?: number }> = ({ scale = 1 }) => (
  <group scale={scale}>
    <InkCylinder args={[0.075, 0.06, 0.1, 10]} color="#F4E4C1" outlineScale={1.07} />
    <InkCylinder args={[0.062, 0.062, 0.015, 10]} color="#8B5A2B" position={[0, 0.045, 0]} outline={false} />
    <InkTorus args={[0.045, 0.012, 6, 12]} color="#F4E4C1" position={[0.085, 0, 0]} rotation={[0, Math.PI / 2, 0]} outline={false} />
  </group>
);

const LawBook: React.FC = () => (
  <group rotation={[0.1, 0, 0.08]}>
    <InkBox args={[0.3, 0.4, 0.07]} color="#7A2E2A" outlineScale={1.05} />
    <InkBox args={[0.27, 0.37, 0.05]} color="#F4E4C1" position={[0.02, 0, 0.012]} outline={false} />
    <InkBox args={[0.3, 0.05, 0.075]} color="#C9A86A" position={[0, 0.1, 0]} outline={false} />
    <InkBox args={[0.3, 0.03, 0.075]} color="#C9A86A" position={[0, -0.12, 0]} outline={false} />
  </group>
);

/** Resolve a blueprint hand-prop id to its code-built mesh. */
export const HandProp: React.FC<{ prop: Law08HandProp }> = ({ prop }) => {
  switch (prop) {
    case "appraisal_paper":
      return <AppraisalPaper />;
    case "white_envelope":
      return <WhiteEnvelope />;
    case "offer_letter":
      return <OfferLetter />;
    case "resignation_letter":
      return <ResignationLetter />;
    case "chai_cup":
      return <ChaiCup />;
    case "law_book":
      return <LawBook />;
    default:
      return null;
  }
};