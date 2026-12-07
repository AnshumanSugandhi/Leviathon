import React, { useEffect, useMemo } from "react";
import * as THREE from "three";
import { NOINK } from "./ink";
import type { CastMember, ShotActor } from "./types";
import type { Vec3 } from "./sets";

const INK_HEX = "#1e2030";

export type HairStyle = "short" | "curly" | "bun" | "bald";

const ROLE_COLORS: Record<string, string> = {
  bunty: "#E05A36",
  boss: "#2B4C7E",
  coworker: "#2E8B57",
  female: "#2E8B57",
  narrator: "#E05A36",
};

const ROLE_HAIR: Record<string, HairStyle> = {
  bunty: "curly",
  boss: "short",
  coworker: "short",
  female: "short",
  narrator: "short",
};

const ROLE_HAIR_COLORS: Record<string, string> = {
  bunty: "#2b2229",
  boss: "#2c303a",
  coworker: "#4a3228",
  female: "#4a3228",
  narrator: "#2b2229",
};

let cachedGradientMap: THREE.DataTexture | null = null;

/** Shared 4-band toon gradient map for crisp Episode 4 cel-shaded 3D bodies. */
function getToonGradient(): THREE.DataTexture {
  if (cachedGradientMap) return cachedGradientMap;
  const bands = [96, 162, 220, 255];
  const data = new Uint8Array(bands.length * 4);
  bands.forEach((v, i) => {
    data[i * 4] = v;
    data[i * 4 + 1] = v;
    data[i * 4 + 2] = v;
    data[i * 4 + 3] = 255;
  });
  const tex = new THREE.DataTexture(data, bands.length, 1, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  cachedGradientMap = tex;
  return tex;
}

function hashSeed(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % 997;
}

function blinkFactor(frame: number, seed: number): number {
  const period = 48 + (seed % 24);
  const f = (frame + seed * 13) % period;
  if (f === 1 || f === 2) return 1;
  if (f === 0 || f === 3) return 0.5;
  return 0;
}

function resolveHairStyle(castId: string, hat: string | undefined, seed: number): HairStyle {
  const id = castId.toLowerCase();
  if (ROLE_HAIR[id]) return ROLE_HAIR[id];
  const h = String(hat || "").toLowerCase();
  if (h === "short" || h === "curly" || h === "bun" || h === "bald") return h;
  const styles: HairStyle[] = ["short", "curly"];
  return styles[seed % styles.length];
}

function resolveHairColor(castId: string): string {
  const id = castId.toLowerCase();
  return ROLE_HAIR_COLORS[id] || "#2b2229";
}

function resolveOutfitColor(castId: string, memberColor: string | undefined): string {
  const id = castId.toLowerCase();
  if (ROLE_COLORS[id]) return ROLE_COLORS[id];
  return memberColor || "#E05A36";
}

/** Paint a 512x512 Roundfolk sticker face texture: solid dot eyes, thick brows, and lip-flapped mouth. */
function drawRoundfolkFace(
  exprRaw: string,
  facing: string,
  frame: number,
  seed: number,
  isSpeaking: boolean,
  action: string,
): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = 512;
  cv.height = 512;
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, 512, 512);

  const expr = String(exprRaw || "neutral").toLowerCase();
  const blink = blinkFactor(frame, seed);

  const baseLook = facing === "right" ? 12 : facing === "left" ? -12 : 0;
  const dartCycle = Math.floor((frame + seed * 7) / 45) % 4;
  const microLook = dartCycle === 1 ? 4 : dartCycle === 3 ? -4 : 0;
  const lookX = baseLook + microLook;

  const eyeY = 232;
  const eyeOffsetX = 64;

  // --- Eyes (two solid dark dots, zero noses, zero catchlights)
  for (const side of [-1, 1]) {
    const ex = 256 + side * eyeOffsetX + lookX;
    if (blink >= 1) {
      g.strokeStyle = INK_HEX;
      g.lineWidth = 14;
      g.lineCap = "round";
      g.beginPath();
      g.moveTo(ex - 20, eyeY);
      g.lineTo(ex + 20, eyeY);
      g.stroke();
    } else if (expr === "happy" || expr === "proud" || expr === "relieved") {
      g.strokeStyle = INK_HEX;
      g.lineWidth = 14;
      g.lineCap = "round";
      g.beginPath();
      g.arc(ex, eyeY + 10, 20, Math.PI * 1.12, Math.PI * 1.88);
      g.stroke();
    } else if (expr === "shocked" || expr === "panicked") {
      g.fillStyle = INK_HEX;
      g.beginPath();
      g.ellipse(ex, eyeY, 22, 26, 0, 0, Math.PI * 2);
      g.fill();
    } else {
      const ry = blink > 0 ? 11 : 21;
      g.fillStyle = INK_HEX;
      g.beginPath();
      g.ellipse(ex, eyeY, 18, ry, 0, 0, Math.PI * 2);
      g.fill();
    }

    // --- Short thick expressive brows
    const browBaseY = eyeY - (expr === "shocked" || expr === "panicked" ? 48 : 38);
    let dyInner = 0;
    let dyOuter = 0;
    if (expr === "angry" || expr === "stern") {
      dyInner = 13;
      dyOuter = -8;
    } else if (
      expr === "worried" ||
      expr === "nervous" ||
      expr === "scared" ||
      expr === "awkward" ||
      expr === "confused"
    ) {
      dyInner = -12;
      dyOuter = 8;
    } else if (expr === "shocked" || expr === "panicked") {
      dyInner = -12;
      dyOuter = -6;
    } else if (expr === "determined") {
      dyInner = 3;
      dyOuter = 0;
    } else if (expr === "smug" || expr === "proud") {
      dyInner = side === 1 ? -7 : 2;
      dyOuter = side === 1 ? -2 : 0;
    }
    g.strokeStyle = INK_HEX;
    g.lineWidth = 15;
    g.lineCap = "round";
    g.beginPath();
    g.moveTo(ex - side * 22, browBaseY + dyInner);
    g.lineTo(ex + side * 22, browBaseY + dyOuter);
    g.stroke();
  }

  // --- Mouth (silent expression or active lip-flap synced to isSpeaking + frame)
  const mx = 256 + lookX * 0.55;
  const my = 324;
  g.strokeStyle = INK_HEX;
  g.lineCap = "round";
  g.lineJoin = "round";

  if (isSpeaking && action !== "fall") {
    const wave = Math.sin(frame * 0.9);
    if (wave > 0.15) {
      const rx = 28;
      const ry = 16 + 16 * wave;
      g.fillStyle = "#5a1e28";
      g.beginPath();
      g.ellipse(mx, my + 4, rx, ry, 0, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = "#e86e78";
      g.beginPath();
      g.ellipse(mx, my + 4 + ry * 0.45, rx * 0.48, ry * 0.28, 0, 0, Math.PI * 2);
      g.fill();
      g.lineWidth = 11;
      g.beginPath();
      g.ellipse(mx, my + 4, rx, ry, 0, 0, Math.PI * 2);
      g.stroke();
    } else if (wave > -0.35) {
      g.fillStyle = "#5a1e28";
      g.beginPath();
      g.ellipse(mx, my + 2, 22, 9, 0, 0, Math.PI * 2);
      g.fill();
      g.lineWidth = 10;
      g.beginPath();
      g.ellipse(mx, my + 2, 22, 9, 0, 0, Math.PI * 2);
      g.stroke();
    } else {
      g.lineWidth = 13;
      g.beginPath();
      g.moveTo(mx - 24, my);
      g.lineTo(mx + 24, my);
      g.stroke();
    }
  } else if (expr === "shocked" || expr === "panicked") {
    g.fillStyle = "#5a1e28";
    g.beginPath();
    g.ellipse(mx, my + 8, 26, 32, 0, 0, Math.PI * 2);
    g.fill();
    g.lineWidth = 12;
    g.beginPath();
    g.ellipse(mx, my + 8, 26, 32, 0, 0, Math.PI * 2);
    g.stroke();
  } else if (expr === "happy" || expr === "proud" || expr === "relieved") {
    g.fillStyle = "#5a1e28";
    g.beginPath();
    g.ellipse(mx, my, 36, 22, 0, 0, Math.PI);
    g.closePath();
    g.fill();
    g.fillStyle = "#ffffff";
    g.beginPath();
    g.rect(mx - 28, my, 56, 7);
    g.fill();
    g.lineWidth = 11;
    g.beginPath();
    g.ellipse(mx, my, 36, 22, 0, 0, Math.PI);
    g.closePath();
    g.stroke();
  } else if (expr === "smug") {
    g.lineWidth = 13;
    g.beginPath();
    g.arc(mx + 6, my - 10, 26, Math.PI * 0.12, Math.PI * 0.72);
    g.stroke();
  } else if (expr === "angry" || expr === "stern") {
    g.lineWidth = 13;
    g.beginPath();
    g.arc(mx, my + 22, 26, Math.PI * 1.18, Math.PI * 1.82);
    g.stroke();
  } else if (
    expr === "worried" ||
    expr === "nervous" ||
    expr === "scared" ||
    expr === "awkward" ||
    expr === "confused"
  ) {
    g.lineWidth = 12;
    g.beginPath();
    for (let i = 0; i <= 10; i++) {
      const px = mx - 26 + i * 5.2;
      const py = my + Math.sin(i * 1.4) * 5;
      if (i === 0) g.moveTo(px, py);
      else g.lineTo(px, py);
    }
    g.stroke();
  } else {
    g.lineWidth = 13;
    g.beginPath();
    g.moveTo(mx - 22, my);
    g.lineTo(mx + 22, my);
    g.stroke();
  }

  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function drawContactShadowTexture(): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = 128;
  cv.height = 128;
  const g = cv.getContext("2d")!;
  const grad = g.createRadialGradient(64, 64, 6, 64, 64, 60);
  grad.addColorStop(0, "rgba(22, 20, 32, 0.42)");
  grad.addColorStop(0.65, "rgba(22, 20, 32, 0.16)");
  grad.addColorStop(1, "rgba(22, 20, 32, 0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

type PopKind = "exclaim" | "question" | "sweat" | "anger" | "spark";

function popKindFor(expr: string, impactKick: boolean): PopKind | null {
  const e = String(expr || "").toLowerCase();
  if (e === "worried" || e === "nervous" || e === "scared" || e === "awkward") return "sweat";
  if (e === "angry" || e === "stern") return "anger";
  if (e === "shocked" || e === "panicked") return "exclaim";
  if (e === "confused") return "question";
  if (e === "smug" || e === "proud") return "spark";
  if (impactKick) return "exclaim";
  return null;
}

function drawEmotionPopTexture(kind: PopKind): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = 256;
  cv.height = 256;
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, 256, 256);

  g.fillStyle = "rgba(255, 255, 255, 0.94)";
  g.strokeStyle = INK_HEX;
  g.lineWidth = 10;
  g.beginPath();
  g.arc(128, 128, 86, 0, Math.PI * 2);
  g.fill();
  g.stroke();

  g.lineCap = "round";
  g.lineJoin = "round";

  if (kind === "exclaim") {
    g.fillStyle = "#E03E36";
    g.strokeStyle = INK_HEX;
    g.lineWidth = 8;
    g.beginPath();
    g.roundRect(114, 62, 28, 82, 12);
    g.fill();
    g.stroke();
    g.beginPath();
    g.arc(128, 174, 15, 0, Math.PI * 2);
    g.fill();
    g.stroke();
  } else if (kind === "question") {
    g.strokeStyle = "#2B4C7E";
    g.lineWidth = 22;
    g.beginPath();
    g.arc(128, 100, 30, Math.PI * 0.9, Math.PI * 0.2);
    g.quadraticCurveTo(128, 134, 128, 146);
    g.stroke();
    g.fillStyle = "#2B4C7E";
    g.beginPath();
    g.arc(128, 176, 13, 0, Math.PI * 2);
    g.fill();
  } else if (kind === "sweat") {
    g.fillStyle = "#5EC2F2";
    g.strokeStyle = INK_HEX;
    g.lineWidth = 8;
    g.beginPath();
    g.moveTo(128, 62);
    g.bezierCurveTo(166, 114, 172, 148, 156, 172);
    g.arc(128, 152, 34, 0.35, Math.PI - 0.35);
    g.bezierCurveTo(84, 148, 90, 114, 128, 62);
    g.closePath();
    g.fill();
    g.stroke();
  } else if (kind === "anger") {
    g.strokeStyle = "#E03E36";
    g.lineWidth = 14;
    for (const [sx, sy] of [
      [-1, -1],
      [1, -1],
      [-1, 1],
      [1, 1],
    ]) {
      g.beginPath();
      g.moveTo(128 + sx * 16, 128 + sy * 44);
      g.quadraticCurveTo(128 + sx * 18, 128 + sy * 18, 128 + sx * 44, 128 + sy * 16);
      g.stroke();
    }
  } else {
    g.fillStyle = "#FFB020";
    g.strokeStyle = INK_HEX;
    g.lineWidth = 8;
    g.beginPath();
    for (let i = 0; i < 8; i++) {
      const r = i % 2 === 0 ? 58 : 22;
      const a = (i * Math.PI) / 4 - Math.PI / 2;
      const px = 128 + Math.cos(a) * r;
      const py = 128 + Math.sin(a) * r;
      if (i === 0) g.moveTo(px, py);
      else g.lineTo(px, py);
    }
    g.closePath();
    g.fill();
    g.stroke();
  }

  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

export interface RoundfolkActorProps {
  actor: ShotActor;
  member: CastMember | undefined;
  position: Vec3;
  actorCount?: number;
  actorIndex?: number;
  frame: number;
  localFrame: number;
  fps: number;
  t: number;
  isSpeaking: boolean;
  impactKick: boolean;
  isOpenWalkAnchor: boolean;
  cameraPos: Vec3;
}

/** Build the complete 3D Roundfolk rig and return the root Group + cleanup function. */
function buildRoundfolkRig(props: RoundfolkActorProps): { group: THREE.Group; dispose: () => void } {
  const { actor, member, position, frame, localFrame, fps, t, isSpeaking, impactKick, isOpenWalkAnchor, cameraPos } = props;
  const actorCount = props.actorCount ?? 1;
  const actorIndex = props.actorIndex ?? 0;
  const isSolo = actorCount <= 1;
  const seed = hashSeed(actor.cast_id);
  const scale = member?.scale ?? 1.0;
  const outfitHex = resolveOutfitColor(actor.cast_id, member?.outfit_color);
  const hairStyle = resolveHairStyle(actor.cast_id, member?.hat, seed);
  const hairHex = resolveHairColor(actor.cast_id);
  const toonGrad = getToonGradient();

  const action = String(actor.action || "idle").toLowerCase();
  const expr = String(actor.expression || "neutral").toLowerCase();
  const facing = isSolo
    ? "camera"
    : actorCount === 2
      ? actorIndex === 0
        ? "right"
        : "left"
      : String(actor.facing || "camera").toLowerCase();
  const walkOffsetX = action === "walk" && isOpenWalkAnchor ? (t - 0.5) * 1.6 : 0;
  const worldX = position[0] + walkOffsetX;

  const disposables: Array<{ dispose: () => void }> = [];
  const track = <T extends { dispose: () => void }>(res: T): T => {
    disposables.push(res);
    return res;
  };
  const noink = (obj: THREE.Object3D) => {
    obj.layers.set(NOINK);
    return obj;
  };

  const root = new THREE.Group();
  root.position.set(worldX, position[1], position[2]);
  root.scale.setScalar(scale);

  // Soft ground contact shadow blob at y = 0.015
  const shadowTex = track(drawContactShadowTexture());
  const shadowMat = track(
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, toneMapped: false }),
  );
  const shadowGeo = track(new THREE.PlaneGeometry(1.15, 0.78));
  const shadowMesh = noink(new THREE.Mesh(shadowGeo, shadowMat));
  shadowMesh.rotation.x = -Math.PI / 2;
  shadowMesh.position.set(0, 0.015, 0);
  root.add(shadowMesh);

  // Kinematics
  const timeSec = localFrame / Math.max(1, fps || 30);
  const breathe = Math.sin(timeSec * 2.4 + seed) * 0.014;
  const isWalking = action === "walk" || action === "march" || action === "run";
  const walkSwing = isWalking ? Math.sin(localFrame * 0.28) : 0;
  const walkBob = isWalking ? Math.abs(Math.sin(localFrame * 0.28)) * 0.055 : 0;

  const idleTurn = Math.sin(timeSec * 0.7 + seed) * 0.05;
  const bodyYaw = isSolo
    ? Math.max(-0.14, Math.min(0.14, idleTurn))
    : facing === "right"
      ? 0.28
      : facing === "left"
        ? -0.28
        : idleTurn;
  const headYaw = isSolo
    ? Math.sin(timeSec * 1.1 + seed) * 0.05
    : facing === "right"
      ? 0.06
      : facing === "left"
        ? -0.06
        : Math.sin(timeSec * 1.1 + seed) * 0.05;
  const headNod = isSpeaking
    ? Math.sin(frame * 0.45) * 0.065
    : expr === "shocked" || expr === "panicked"
      ? -0.12
      : Math.sin(timeSec * 1.8 + seed) * 0.025;
  const headTilt = expr === "confused" ? 0.18 : expr === "smug" ? -0.08 : 0;

  let leftArmRot: [number, number, number] = [0, 0, 0.14];
  let rightArmRot: [number, number, number] = [0, 0, -0.14];
  if (isWalking) {
    leftArmRot = [walkSwing * 0.55, 0, 0.16];
    rightArmRot = [-walkSwing * 0.55, 0, -0.16];
  } else if (action === "point") {
    leftArmRot = [0.05, 0, 0.18];
    rightArmRot = [-1.15, 0, -0.22];
  } else if (action === "wave") {
    leftArmRot = [0.05, 0, 0.16];
    rightArmRot = [-0.25, 0, -2.25 + Math.sin(frame * 0.35) * 0.34];
  } else if (action === "shrug") {
    leftArmRot = [-0.62, 0, 0.82];
    rightArmRot = [-0.62, 0, -0.82];
  } else if (action === "shock" || expr === "shocked" || expr === "panicked") {
    leftArmRot = [-0.88, 0, 0.44];
    rightArmRot = [-0.88, 0, -0.44];
  } else if (action === "talk" || isSpeaking) {
    const g1 = Math.sin(frame * 0.25 + seed) * 0.24;
    const g2 = Math.cos(frame * 0.22 + seed) * 0.22;
    leftArmRot = [-0.42 + g1, 0, 0.24];
    rightArmRot = [-0.52 + g2, 0, -0.26];
  }

  const bodyGroup = new THREE.Group();
  bodyGroup.rotation.y = bodyYaw;
  bodyGroup.position.y = walkBob;
  root.add(bodyGroup);

  // Materials
  const outfitMat = track(new THREE.MeshToonMaterial({ color: outfitHex, gradientMap: toonGrad }));
  const pantsMat = track(new THREE.MeshToonMaterial({ color: "#2a3142", gradientMap: toonGrad }));
  const shoeMat = track(new THREE.MeshToonMaterial({ color: INK_HEX, gradientMap: toonGrad }));
  const collarMat = track(new THREE.MeshToonMaterial({ color: "#ffffff", gradientMap: toonGrad }));
  const handMat = track(new THREE.MeshBasicMaterial({ color: "#ffffff", toneMapped: false }));
  const whiteHeadMat = track(new THREE.MeshBasicMaterial({ color: "#ffffff", toneMapped: false }));
  const outlineMat = track(
    new THREE.MeshBasicMaterial({ color: INK_HEX, side: THREE.BackSide, toneMapped: false }),
  );
  const hairMat = track(new THREE.MeshToonMaterial({ color: hairHex, gradientMap: toonGrad }));

  // 3D Legs + Rounded Shoes touching y = 0
  const legGeo = track(new THREE.CapsuleGeometry(0.09, 0.28, 6, 14));
  const shoeGeo = track(new THREE.SphereGeometry(0.11, 16, 12));
  for (const [side, swing] of [
    [-1, walkSwing],
    [1, -walkSwing],
  ] as const) {
    const legGroup = new THREE.Group();
    legGroup.position.set(side * 0.135, 0.56, 0);
    legGroup.rotation.x = swing * 0.52;

    const leg = noink(new THREE.Mesh(legGeo, pantsMat));
    leg.position.y = -0.22;
    leg.castShadow = true;
    leg.receiveShadow = true;
    legGroup.add(leg);

    const shoe = noink(new THREE.Mesh(shoeGeo, shoeMat));
    shoe.position.set(0, -0.48, 0.045);
    shoe.scale.set(1.0, 0.62, 1.5);
    shoe.castShadow = true;
    shoe.receiveShadow = true;
    legGroup.add(shoe);

    bodyGroup.add(legGroup);
  }

  // 3D Sculpted Torso
  const torsoGroup = new THREE.Group();
  torsoGroup.position.y = 0.92 + breathe;
  bodyGroup.add(torsoGroup);

  const torsoGeo = track(new THREE.CapsuleGeometry(0.275, 0.38, 10, 24));
  const torsoMesh = noink(new THREE.Mesh(torsoGeo, outfitMat));
  torsoMesh.scale.set(1.06, 1.0, 0.86);
  torsoMesh.castShadow = true;
  torsoMesh.receiveShadow = true;
  torsoGroup.add(torsoMesh);

  // Shirt collar + Boss tie or buttons
  const collarGeo = track(new THREE.TorusGeometry(0.14, 0.036, 10, 24));
  const collarMesh = noink(new THREE.Mesh(collarGeo, collarMat));
  collarMesh.position.set(0, 0.31, 0.01);
  collarMesh.rotation.x = Math.PI / 2;
  torsoGroup.add(collarMesh);

  const isBoss = actor.cast_id.toLowerCase() === "boss";
  if (isBoss) {
    const tieGeo = track(new THREE.BoxGeometry(0.075, 0.3, 0.03));
    const tieMat = track(new THREE.MeshToonMaterial({ color: "#c83e3b", gradientMap: toonGrad }));
    const tieMesh = noink(new THREE.Mesh(tieGeo, tieMat));
    tieMesh.position.set(0, 0.09, 0.24);
    tieMesh.castShadow = true;
    torsoGroup.add(tieMesh);
  } else {
    const btnGeo = track(new THREE.SphereGeometry(0.025, 10, 8));
    for (const by of [0.16, 0.02, -0.12]) {
      const btn = noink(new THREE.Mesh(btnGeo, handMat));
      btn.position.set(0, by, 0.245);
      torsoGroup.add(btn);
    }
  }

  // 3D Tube Arms + Round Mitten Hands
  const armGeo = track(new THREE.CapsuleGeometry(0.068, 0.28, 6, 12));
  const handGeo = track(new THREE.SphereGeometry(0.095, 16, 12));
  for (const [ax, rot] of [
    [-0.31, leftArmRot],
    [0.31, rightArmRot],
  ] as const) {
    const armGroup = new THREE.Group();
    armGroup.position.set(ax, 0.24, 0);
    armGroup.rotation.set(rot[0], rot[1], rot[2]);

    const arm = noink(new THREE.Mesh(armGeo, outfitMat));
    arm.position.y = -0.19;
    arm.castShadow = true;
    armGroup.add(arm);

    const hand = noink(new THREE.Mesh(handGeo, handMat));
    hand.position.y = -0.39;
    hand.castShadow = true;
    armGroup.add(hand);

    torsoGroup.add(armGroup);
  }

  // Unlit White Sticker Head + Inverted-Hull #1e2030 Shell + 512x512 Face Decal + High 3D Hair
  const neckGroup = new THREE.Group();
  neckGroup.position.set(0, 0.42, 0);
  neckGroup.rotation.set(headNod, headYaw, headTilt);
  torsoGroup.add(neckGroup);

  const headGroup = new THREE.Group();
  headGroup.position.set(0, 0.36, 0);
  neckGroup.add(headGroup);

  const headGeo = track(new THREE.SphereGeometry(0.42, 32, 24));
  const headMesh = noink(new THREE.Mesh(headGeo, whiteHeadMat));
  headMesh.scale.set(1.0, 0.98, 0.96);
  headMesh.castShadow = true;
  headGroup.add(headMesh);

  const outlineMesh = noink(new THREE.Mesh(headGeo, outlineMat));
  outlineMesh.scale.set(1.06, 1.04, 1.02);
  headGroup.add(outlineMesh);

  const faceTex = track(drawRoundfolkFace(expr, facing, frame, seed, isSpeaking, action));
  const faceMat = track(
    new THREE.MeshBasicMaterial({ map: faceTex, transparent: true, depthWrite: false, toneMapped: false }),
  );
  const faceGeo = track(
    new THREE.SphereGeometry(0.426, 28, 20, Math.PI / 2 - 0.58, 1.16, Math.PI * 0.22, Math.PI * 0.56),
  );
  const faceMesh = noink(new THREE.Mesh(faceGeo, faceMat));
  faceMesh.scale.set(1.0, 0.98, 0.96);
  headGroup.add(faceMesh);

  // High-placed 3D Hair
  if (hairStyle === "short" || hairStyle === "bun") {
    const hg = track(new THREE.SphereGeometry(0.36, 24, 16));
    const hm = noink(new THREE.Mesh(hg, hairMat));
    hm.position.set(0, 0.28, -0.02);
    hm.scale.set(1.06, 0.54, 1.04);
    hm.castShadow = true;
    headGroup.add(hm);
  } else if (hairStyle === "curly") {
    const curlyGroup = new THREE.Group();
    curlyGroup.position.set(0, 0.36, -0.02);
    for (const [hx, hy, hz, hr] of [
      [0, 0.08, 0, 0.2],
      [-0.18, 0.03, 0.04, 0.16],
      [0.18, 0.03, 0.04, 0.16],
      [-0.11, 0.11, -0.08, 0.16],
      [0.11, 0.11, -0.08, 0.16],
    ]) {
      const cg = track(new THREE.SphereGeometry(hr, 16, 12));
      const cm = noink(new THREE.Mesh(cg, hairMat));
      cm.position.set(hx, hy, hz);
      cm.castShadow = true;
      curlyGroup.add(cm);
    }
    headGroup.add(curlyGroup);
  } else {
    const tuftGeo = track(new THREE.SphereGeometry(0.16, 12, 10));
    const tuftMat = track(new THREE.MeshToonMaterial({ color: "#4a4e5c", gradientMap: toonGrad }));
    for (const side of [-1, 1]) {
      const tm = noink(new THREE.Mesh(tuftGeo, tuftMat));
      tm.position.set(side * 0.38, 0.08, -0.05);
      tm.scale.set(0.32, 0.55, 0.7);
      headGroup.add(tm);
    }
  }

  // Crisp floating 2D emotion pop (!, ?, sweat drop, anger mark, spark)
  const popKind = popKindFor(expr, impactKick);
  const showPop = popKind !== null && (impactKick || localFrame < Math.round(0.8 * (fps || 30)));
  if (showPop && popKind) {
    const popTex = track(drawEmotionPopTexture(popKind));
    const popMat = track(
      new THREE.MeshBasicMaterial({ map: popTex, transparent: true, depthWrite: false, toneMapped: false }),
    );
    const popGeo = track(new THREE.PlaneGeometry(1, 1));
    const popMesh = noink(new THREE.Mesh(popGeo, popMat));
    const popProgress = Math.min(1, localFrame / 6);
    const popScale = popProgress < 1 ? 0.4 + 0.72 * Math.sin((popProgress * Math.PI) / 2) : 1.0;
    const popFloatY = 2.42 + Math.sin(localFrame * 0.2) * 0.04;
    popMesh.position.set(0.28, popFloatY, 0.16);
    popMesh.scale.set(0.42 * popScale, 0.42 * popScale, 1);
    // Billboard emotion pop cleanly toward camera
    popMesh.rotation.y = Math.atan2(cameraPos[0] - worldX, cameraPos[2] - position[2]);
    root.add(popMesh);
  }

  return {
    group: root,
    dispose: () => {
      for (const item of disposables) item.dispose();
    },
  };
}

export const RoundfolkActor: React.FC<RoundfolkActorProps> = (props) => {
  const { group, dispose } = useMemo(
    () => buildRoundfolkRig(props),
    [
      props.actor.cast_id,
      props.actor.anchor,
      props.actor.expression,
      props.actor.action,
      props.actor.facing,
      props.member?.outfit_color,
      props.member?.hat,
      props.member?.scale,
      props.position[0],
      props.position[1],
      props.position[2],
      props.actorCount,
      props.actorIndex,
      props.frame,
      props.localFrame,
      props.fps,
      props.t,
      props.isSpeaking,
      props.impactKick,
      props.isOpenWalkAnchor,
      props.cameraPos[0],
      props.cameraPos[2],
    ],
  );

  useEffect(() => () => dispose(), [dispose]);

  return React.createElement("primitive", { object: group });
};
