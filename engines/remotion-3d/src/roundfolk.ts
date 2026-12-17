import React, { useEffect, useMemo } from "react";
import * as THREE from "three";
import { NOINK } from "./ink";
import type { CastMember, HairStyle, OutfitStyle, ShotActor } from "./types";
import type { Vec3 } from "./sets";

const INK_HEX = "#1e2030";

/**
 * Canonicalise the director's expressive vocabulary onto the painted-face presets. This is the
 * single seam between script synonyms and the 3D face rig, so a "confident" Boss and a "smirk"
 * Bunty get the same readable half-lidded / asymmetric-smirk face without touching every caller.
 */
function faceExpr(raw: string): string {
  const e = String(raw || "neutral").trim().toLowerCase();
  if (e === "confident" || e === "smirk" || e === "cocky") return "smug";
  if (e === "skeptical" || e === "suspicious" || e === "doubtful") return "skeptical";
  if (e === "humble" || e === "calm" || e === "composed" || e === "deadpan") return "calm";
  if (e === "relieved") return "happy";
  return e;
}

export type { HairStyle, OutfitStyle };

const VALID_HAIR_STYLES = new Set<string>(["none", "short", "messy", "slick", "bun", "long", "curly", "bald"]);
const VALID_OUTFIT_STYLES = new Set<string>(["tshirt", "shirt", "coat", "hoodie"]);

const ROLE_COLORS: Record<string, string> = {
  bunty: "#E05A36",
  boss: "#2B4C7E",
  coworker: "#2E8B57",
  female: "#2E8B57",
  narrator: "#23262F",
  kabir: "#23262F",
};

// MP4.5: Kabir (the narrator slot) owns a signature dark wardrobe — a charcoal hoodie with
// white drawstrings — so viewers instantly tell him apart from Bunty's orange sweater. The
// signature wins over ANY cast-table outfit color: Day 8 shipped Kabir in amber #D97706,
// one hue away from Bunty's #E05A36.
const SIGNATURE_OUTFIT_IDS = new Set(["kabir", "narrator"]);
const SIGNATURE_OUTFIT_COLOR = "#23262F";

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

const geometryCache = new Map<string, THREE.BufferGeometry>();
function cachedGeometry<T extends THREE.BufferGeometry>(key: string, make: () => T): T {
  const hit = geometryCache.get(key) as T | undefined;
  if (hit) return hit;
  const geo = make();
  geometryCache.set(key, geo);
  return geo;
}
const materialCache = new Map<string, THREE.Material>();
function cachedMaterial<T extends THREE.Material>(key: string, make: () => T): T {
  const hit = materialCache.get(key) as T | undefined;
  if (hit) return hit;
  const mat = make();
  materialCache.set(key, mat);
  return mat;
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

function resolveHairStyle(castId: string, member: CastMember | undefined, seed: number): HairStyle {
  const explicit = String(member?.hair_style || "").toLowerCase();
  if (VALID_HAIR_STYLES.has(explicit)) return explicit as HairStyle;
  const h = String(member?.hat || "").toLowerCase();
  if (VALID_HAIR_STYLES.has(h)) return h as HairStyle;
  const id = castId.toLowerCase();
  if (ROLE_HAIR[id]) return ROLE_HAIR[id];
  const styles: HairStyle[] = ["short", "curly"];
  return styles[seed % styles.length];
}

function resolveHairColor(castId: string, member: CastMember | undefined): string {
  if (member?.hair_color && member.hair_color.trim()) return member.hair_color.trim();
  const id = castId.toLowerCase();
  return ROLE_HAIR_COLORS[id] || "#2b2229";
}

function resolveOutfitColor(castId: string, memberColor: string | undefined): string {
  const id = castId.toLowerCase();
  // MP4.5: the signature wardrobe is enforced BEFORE the cast-table color — Kabir is never
  // amber/orange again, whatever the script pipeline ships in `outfit_color`.
  if (SIGNATURE_OUTFIT_IDS.has(id)) return SIGNATURE_OUTFIT_COLOR;
  if (memberColor && memberColor.trim()) return memberColor.trim();
  return ROLE_COLORS[id] || "#E05A36";
}

function resolveOutfitStyle(castId: string, member: CastMember | undefined): OutfitStyle {
  const id = castId.toLowerCase();
  // MP4.5: Kabir's silhouette is the hooded one — checked before the explicit cast style so
  // the signature reads from behind/side even when a blueprint carries a legacy outfit_style.
  if (SIGNATURE_OUTFIT_IDS.has(id)) return "hoodie";
  const explicit = String(member?.outfit_style || "").toLowerCase();
  if (VALID_OUTFIT_STYLES.has(explicit)) return explicit as OutfitStyle;
  if (id === "boss") return "coat";
  if (id === "coworker" || id === "female") return "shirt";
  return "tshirt";
}

function resolveAccentColor(castId: string, member: CastMember | undefined): string {
  if (member?.accent_color && member.accent_color.trim()) return member.accent_color.trim();
  return castId.toLowerCase() === "boss" ? "#c83e3b" : "#f8fafc";
}

function resolveAccessories(castId: string, member: CastMember | undefined): Set<string> {
  if (Array.isArray(member?.accessories)) {
    return new Set(member.accessories.map((a) => String(a || "").toLowerCase().trim()).filter(Boolean));
  }
  const set = new Set<string>();
  const id = castId.toLowerCase();
  if (id === "boss") set.add("tie");
  const hat = String(member?.hat || "").toLowerCase().trim();
  if (hat && !VALID_HAIR_STYLES.has(hat) && hat !== "none") set.add(hat);
  return set;
}

interface FaceCacheEntry {
  canvas: HTMLCanvasElement;
  ctx: CanvasRenderingContext2D;
  tex: THREE.CanvasTexture;
  paintKey: string;
}

const faceCache = new Map<string, FaceCacheEntry>();

/** Everything that changes the painted face. Idle actors only repaint on blink / eye-dart beats. */
function facePaintKey(
  exprRaw: string,
  facing: string,
  frame: number,
  seed: number,
  isSpeaking: boolean,
  action: string,
): string {
  const expr = faceExpr(exprRaw);
  return `${expr}|${facing}|${blinkFactor(frame, seed)}|${Math.floor((frame + seed * 7) / 45) % 4}|${action}|${
    isSpeaking ? frame : "idle"
  }`;
}

/** Paint a 512x512 Roundfolk sticker face texture: solid dot eyes, thick brows, and lip-flapped mouth. */
function paintRoundfolkFace(
  g: CanvasRenderingContext2D,
  exprRaw: string,
  facing: string,
  frame: number,
  seed: number,
  isSpeaking: boolean,
  action: string,
): void {
  g.clearRect(0, 0, 512, 512);

  const expr = faceExpr(exprRaw);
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
      // Wide white sclera + a TINY pupil is the readable "omg" look; a solid black blob was
      // indistinguishable from the neutral dot at 9:16 thumbnail size.
      g.fillStyle = "#f8fafc";
      g.beginPath();
      g.ellipse(ex, eyeY, 23, 28, 0, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = INK_HEX;
      g.beginPath();
      g.ellipse(ex, eyeY + 2, 6, 9, 0, 0, Math.PI * 2);
      g.fill();
      g.strokeStyle = INK_HEX;
      g.lineWidth = 8;
      g.beginPath();
      g.ellipse(ex, eyeY, 23, 28, 0, 0, Math.PI * 2);
      g.stroke();
    } else if (expr === "smug" || expr === "skeptical" || expr === "calm") {
      // Half-lidded eyes: a shallow ellipse under a heavy lid line reads as "i know better" /
      // "really?" instead of the same wide neutral dot.
      const ry = expr === "skeptical" ? 15 : expr === "calm" ? 17 : 12;
      g.fillStyle = INK_HEX;
      g.beginPath();
      g.ellipse(ex, eyeY + 3, 18, ry, 0, 0, Math.PI * 2);
      g.fill();
      g.strokeStyle = INK_HEX;
      g.lineWidth = 13;
      g.lineCap = "round";
      g.beginPath();
      g.moveTo(ex - 19, eyeY - (expr === "calm" ? 2 : 7));
      g.lineTo(ex + 19, eyeY - (expr === "skeptical" ? 1 : 6));
      g.stroke();
    } else {
      // Anger narrows the eye; everyone else keeps the classic roundfolk dot.
      const ry = expr === "angry" || expr === "stern" ? 13 : blink > 0 ? 11 : 21;
      g.fillStyle = INK_HEX;
      g.beginPath();
      g.ellipse(ex, eyeY, 18, ry, 0, 0, Math.PI * 2);
      g.fill();
    }

    // --- Short thick expressive brows
    const browBaseY = eyeY - (expr === "shocked" || expr === "panicked" ? 56 : 38);
    let dyInner = 0;
    let dyOuter = 0;
    if (expr === "angry" || expr === "stern") {
      dyInner = 13; // steep V-brows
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
      dyInner = -14; // high arched brows
      dyOuter = -18;
    } else if (expr === "smug") {
      // One cocked brow: the asymmetric read of a smirking Boss / Bunty.
      dyInner = side === 1 ? -11 : 3;
      dyOuter = side === 1 ? -3 : 1;
    } else if (expr === "skeptical") {
      dyInner = side === 1 ? -8 : 5;
      dyOuter = side === 1 ? -12 : 3;
    } else if (expr === "calm" || expr === "humble") {
      dyInner = 2; // subtle, composed tilt
      dyOuter = -3;
    } else if (expr === "determined") {
      dyInner = 3;
      dyOuter = 0;
    } else if (expr === "proud") {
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

  // Micro-accent: a tiny blue sweat drop by the temple sells panic at thumbnail size even when
  // the mouth is mid lip-flap. Purely painted into the cached face texture (zero per-frame cost).
  if (expr === "shocked" || expr === "panicked") {
    g.fillStyle = "#7dd3fc";
    g.beginPath();
    g.ellipse(256 + 96, eyeY - 18, 7, 11, 0.45, 0, Math.PI * 2);
    g.fill();
    g.strokeStyle = INK_HEX;
    g.lineWidth = 3;
    g.beginPath();
    g.ellipse(256 + 96, eyeY - 18, 7, 11, 0.45, 0, Math.PI * 2);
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
    // Asymmetric smirk: one corner lifted higher than the other.
    g.lineWidth = 14;
    g.beginPath();
    g.moveTo(mx - 24, my + 8);
    g.quadraticCurveTo(mx + 4, my - 6, mx + 28, my - 14);
    g.stroke();
  } else if (expr === "skeptical") {
    // Tight, off-centre pursed line: "i'm not buying it".
    g.lineWidth = 12;
    g.beginPath();
    g.moveTo(mx - 20, my + 3);
    g.quadraticCurveTo(mx + 2, my + 11, mx + 22, my - 2);
    g.stroke();
  } else if (expr === "calm" || expr === "humble") {
    // Small composed closed mouth — a gentle, non-neutral read.
    g.lineWidth = 10;
    g.beginPath();
    g.moveTo(mx - 13, my + 2);
    g.quadraticCurveTo(mx, my + 7, mx + 13, my + 2);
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
}

/**
 * One cached canvas + texture per actor. `buildRoundfolkRig` runs on every frame (its inputs are
 * animated), so allocating a 512² canvas and a fresh GPU texture per tick was pure churn; this
 * repaints the existing surface and only flags a texture upload when the painted state changed.
 */
function faceTextureFor(
  actorKey: string,
  exprRaw: string,
  facing: string,
  frame: number,
  seed: number,
  isSpeaking: boolean,
  action: string,
): THREE.CanvasTexture {
  let entry = faceCache.get(actorKey);
  if (!entry) {
    const canvas = document.createElement("canvas");
    canvas.width = 512;
    canvas.height = 512;
    const ctx = canvas.getContext("2d")!;
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    entry = { canvas, ctx, tex, paintKey: "" };
    faceCache.set(actorKey, entry);
  }
  const nextKey = facePaintKey(exprRaw, facing, frame, seed, isSpeaking, action);
  if (nextKey !== entry.paintKey) {
    paintRoundfolkFace(entry.ctx, exprRaw, facing, frame, seed, isSpeaking, action);
    entry.paintKey = nextKey;
    entry.tex.needsUpdate = true;
  }
  return entry.tex;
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
  const e = faceExpr(expr);
  if (e === "worried" || e === "nervous" || e === "scared" || e === "awkward" || e === "panicked") return "sweat";
  if (e === "angry" || e === "stern") return "anger";
  if (e === "shocked") return "exclaim";
  if (e === "confused" || e === "skeptical") return "question";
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

// Static, state-independent textures. They are shared across frames, so they must never be
// pushed into the per-rig `disposables` list.
let contactShadowTextureCache: THREE.CanvasTexture | null = null;
function contactShadowTexture(): THREE.CanvasTexture {
  if (!contactShadowTextureCache) contactShadowTextureCache = drawContactShadowTexture();
  return contactShadowTextureCache;
}

const emotionPopTextureCache = new Map<PopKind, THREE.CanvasTexture>();
function emotionPopTexture(kind: PopKind): THREE.CanvasTexture {
  let tex = emotionPopTextureCache.get(kind);
  if (!tex) {
    tex = drawEmotionPopTexture(kind);
    emotionPopTextureCache.set(kind, tex);
  }
  return tex;
}

export interface RoundfolkActorProps {
  actor: ShotActor;
  member: CastMember | undefined;
  position: Vec3;
  actorCount?: number;
  actorIndex?: number;
  /** Explicit conversational body yaw (rad); positive turns toward +X/screen-right. */
  facingYaw?: number;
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
function buildRoundfolkRig(props: RoundfolkActorProps): {
  group: THREE.Group;
  dispose: () => void;
  update: (next: { frame: number; localFrame: number; fps: number; isSpeaking: boolean; impactKick: boolean }) => void;
} {
  const { actor, member, position, frame, localFrame, fps, t, isSpeaking, impactKick, isOpenWalkAnchor, cameraPos } = props;
  const actorCount = props.actorCount ?? 1;
  const actorIndex = props.actorIndex ?? 0;
  const isSolo = actorCount <= 1;
  const explicitFacingYaw =
    typeof props.facingYaw === "number" && Number.isFinite(props.facingYaw) ? props.facingYaw : null;
  const rawFacing = String(actor.facing || "camera").toLowerCase();
  const seed = hashSeed(actor.cast_id);
  const scale = member?.scale ?? 1.0;
  const outfitHex = resolveOutfitColor(actor.cast_id, member?.outfit_color);
  const outfitStyle = resolveOutfitStyle(actor.cast_id, member);
  const accentHex = resolveAccentColor(actor.cast_id, member);
  const hairStyle = resolveHairStyle(actor.cast_id, member, seed);
  const hairHex = resolveHairColor(actor.cast_id, member);
  const accessories = resolveAccessories(actor.cast_id, member);
  const toonGrad = getToonGradient();

  // Multi-action support: accept `actions: string[]` (new) with fallback to `action: string` (legacy).
  // Animation channels are layered so non-conflicting actions play together:
  // - Mouth/head channel: talking, shouting, nodding, head_shake
  // - Arm/hand channel: pointing, waving, typing, holding_phone, crossed_arms, shrug, fist_pump
  // - Body/leg channel: standing, sitting, walking, pacing, leaning
  const actions: string[] = Array.isArray((actor as any).actions) && (actor as any).actions.length > 0
    ? (actor as any).actions.map((a: string) => String(a).toLowerCase())
    : [String(actor.action || "idle").toLowerCase()];
  const primaryAction = actions[0];
  const expr = faceExpr(String(actor.expression || "neutral"));
  const facing = isSolo
    ? "camera"
    : explicitFacingYaw !== null
      ? Math.abs(explicitFacingYaw) < 0.05
        ? "camera"
        : explicitFacingYaw > 0
          ? "right"
          : "left"
      : actorCount === 2
        ? actorIndex === 0
          ? "right"
          : "left"
        : rawFacing;
  const walkOffsetX = (primaryAction === "walk" || primaryAction === "march" || primaryAction === "run") && isOpenWalkAnchor ? (t - 0.5) * 1.6 : 0;
  const worldX = position[0] + walkOffsetX;

  const noink = (obj: THREE.Object3D) => {
    obj.layers.set(NOINK);
    return obj;
  };

  const root = new THREE.Group();
  root.position.set(worldX, position[1], position[2]);
  root.scale.setScalar(scale);

  // Soft ground contact shadow blob at y = 0.015
  const shadowTex = contactShadowTexture();
  const shadowMat = cachedMaterial(`basicmap:${shadowTex.uuid}`, () =>
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, toneMapped: false }),
  );
  const shadowGeo = cachedGeometry("PlaneGeometry|1.15, 0.78", () => new THREE.PlaneGeometry(1.15, 0.78));
  const shadowMesh = noink(new THREE.Mesh(shadowGeo, shadowMat));
  shadowMesh.rotation.x = -Math.PI / 2;
  shadowMesh.position.set(0, 0.015, 0);
  root.add(shadowMesh);

  // Kinematics
  const timeSec = localFrame / Math.max(1, fps || 30);
  const breathe = Math.sin(timeSec * 2.4 + seed) * 0.014;
  const isWalking = primaryAction === "walk" || primaryAction === "march" || primaryAction === "run";
  const walkSwing = isWalking ? Math.sin(localFrame * 0.28) : 0;
  const walkBob = isWalking ? Math.abs(Math.sin(localFrame * 0.28)) * 0.055 : 0;

  const idleTurn = Math.sin(timeSec * 0.7 + seed) * 0.05;
  // Solo actors (and explicit camera overrides) stay square to 0 rad; multi-actor shots use the
  // conversational yaw computed by EpisodePlayer (falling back to legacy +/-0.28 directional yaw).
  const bodyYaw = isSolo
    ? 0
    : explicitFacingYaw !== null
      ? explicitFacingYaw
      : facing === "right"
        ? 0.28
        : facing === "left"
          ? -0.28
          : idleTurn;
  const headYaw = isSolo
    ? Math.sin(timeSec * 1.1 + seed) * 0.05
    : explicitFacingYaw !== null
      ? Math.abs(explicitFacingYaw) < 0.05
        ? Math.sin(timeSec * 1.1 + seed) * 0.05
        : Math.max(-0.06, Math.min(0.06, explicitFacingYaw * 0.12))
      : facing === "right"
        ? 0.06
        : facing === "left"
          ? -0.06
          : Math.sin(timeSec * 1.1 + seed) * 0.05;
  const headNod = (isSpeaking || actions.includes("talk") || actions.includes("shout"))
    ? Math.sin(frame * 0.45) * 0.065
    : expr === "shocked" || expr === "panicked"
      ? -0.12
      : (actions.includes("nod") ? Math.sin(frame * 0.35) * 0.15 : Math.sin(timeSec * 1.8 + seed) * 0.025);
  // Body language follows the face: skeptical/confused tilt, smug cock to one side, and a
  // small forward lean for stern/angry so the emotion reads in silhouette, not just the mouth.
  const headTilt =
    expr === "confused" || expr === "skeptical"
      ? 0.18
      : expr === "smug"
        ? -0.08
        : expr === "angry" || expr === "stern"
          ? -0.03
          : 0;

  // Arm/hand channel: single shared resolver used by both the initial mesh build and update()
  // so the two paths can never drift. Z-rotations point OUTWARD (left z < 0, right z > 0) so
  // the flush arms clear the torso and every chest detail in every pose.
  const armGestureSet = new Set(["point", "wave", "shrug", "crossed_arms", "typing", "holding_phone", "fist_pump"]);
  const resolveArmPose = (
    nFrame: number,
    walkSwingValue: number,
    speaking: boolean,
  ): { left: [number, number, number]; right: [number, number, number] } => {
    let left: [number, number, number] = [0, 0, -0.13];
    let right: [number, number, number] = [0, 0, 0.13];
    if (isWalking) {
      left = [walkSwingValue * 0.55, 0, -0.14];
      right = [-walkSwingValue * 0.55, 0, 0.14];
    }
    // Layer arm actions (right arm priority for pointing/waving)
    if (actions.includes("point")) {
      right = [-1.15, 0, 0.08];
      left = [0.05, 0, -0.16];
    }
    if (actions.includes("wave")) {
      // Raised outward wave sweep (positive z on the right arm keeps it clear of the torso).
      right = [-0.25, 0, 2.25 + Math.sin(nFrame * 0.35) * 0.34];
      left = [0.05, 0, -0.16];
    }
    if (actions.includes("shrug")) {
      left = [-0.75, 0, -0.45];
      right = [-0.75, 0, 0.45];
    }
    if (actions.includes("crossed_arms")) {
      // Folded forward in front of the sides (clear of the torso and chest details).
      left = [-1.0, 0, -0.18];
      right = [-1.0, 0, 0.18];
    }
    if (actions.includes("holding_phone")) {
      left = [-1.25, -0.15, -0.10];
      right = [-1.0, 0, 0.12];
    }
    if (actions.includes("typing")) {
      left = [-0.5, 0.3, -0.15];
      right = [-0.5, -0.3, 0.15];
    }
    if (actions.includes("fist_pump")) {
      const pump = Math.sin(nFrame * 0.5) * 0.8;
      right = [-1.2 + pump, 0, 0.12];
      left = [0.1, 0, -0.16];
    }
    const hasGesture = actions.some((a) => armGestureSet.has(a));
    if (primaryAction === "shock" || expr === "shocked" || expr === "panicked") {
      left = [-0.88, 0, -0.30];
      right = [-0.88, 0, 0.30];
    } else if (!hasGesture && (primaryAction === "talk" || speaking || actions.includes("talk"))) {
      const g1 = Math.sin(nFrame * 0.25 + seed) * 0.24;
      const g2 = Math.cos(nFrame * 0.22 + seed) * 0.22;
      left = [-0.42 + g1, 0, -0.20];
      right = [-0.52 + g2, 0, 0.20];
    }
    return { left, right };
  };
  const initialArmPose = resolveArmPose(frame, walkSwing, isSpeaking);
  const leftArmRot = initialArmPose.left;
  const rightArmRot = initialArmPose.right;

  const bodyGroup = new THREE.Group();
  bodyGroup.rotation.y = bodyYaw;
  bodyGroup.position.y = walkBob;
  root.add(bodyGroup);

  // Materials
  const outfitMat = cachedMaterial(`toon:${outfitHex}`, () => new THREE.MeshToonMaterial({ color: outfitHex, gradientMap: toonGrad }));
  // Torso body layer is the *inner* mesh. It is deliberately narrower/shallower than every
  // wardrobe detail (see torsoMesh.scale below) so no outer sweater/shirt/coat mesh can
  // intersect it. polygonOffset alone never fixed the flickering brown/orange triangles.
  const torsoMat = cachedMaterial(`toon:${outfitHex}|torso`, () =>
    new THREE.MeshToonMaterial({ color: outfitHex, gradientMap: toonGrad, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }),
  );
  const accentMat = cachedMaterial(`toon:${accentHex}`, () => new THREE.MeshToonMaterial({ color: accentHex, gradientMap: toonGrad }));
  const pantsMat = cachedMaterial("toon:#2a3142", () => new THREE.MeshToonMaterial({ color: "#2a3142", gradientMap: toonGrad }));
  const shoeMat = cachedMaterial(`toon:${INK_HEX}`, () => new THREE.MeshToonMaterial({ color: INK_HEX, gradientMap: toonGrad }));
  const collarMat = cachedMaterial("toon:#ffffff", () => new THREE.MeshToonMaterial({ color: "#ffffff", gradientMap: toonGrad }));
  const handMat = cachedMaterial("basic:#ffffff", () => new THREE.MeshBasicMaterial({ color: "#ffffff", toneMapped: false }));
  const whiteHeadMat = cachedMaterial("basic:#ffffff", () => new THREE.MeshBasicMaterial({ color: "#ffffff", toneMapped: false }));
  const outlineMat = cachedMaterial(`basicback:${INK_HEX}`, () =>
    new THREE.MeshBasicMaterial({ color: INK_HEX, side: THREE.BackSide, toneMapped: false }),
  );
  const hairMat = cachedMaterial(`toon:${hairHex}`, () => new THREE.MeshToonMaterial({ color: hairHex, gradientMap: toonGrad }));
  const inkSolidMat = cachedMaterial(`toon:${INK_HEX}`, () => new THREE.MeshToonMaterial({ color: INK_HEX, gradientMap: toonGrad }));

  // 3D Legs + Rounded Shoes touching y = 0
  const legGeo = cachedGeometry("CapsuleGeometry|0.09, 0.28, 6, 14", () => new THREE.CapsuleGeometry(0.09, 0.28, 6, 14));
  const shoeGeo = cachedGeometry("SphereGeometry|0.11, 16, 12", () => new THREE.SphereGeometry(0.11, 16, 12));
  const legGroups: Array<{ group: THREE.Group; side: number }> = [];
  for (const [side, swing] of [
    [-1, walkSwing],
    [1, -walkSwing],
  ] as const) {
    const legGroup = new THREE.Group();
    legGroup.position.set(side * 0.135, 0.56, 0);
    legGroup.rotation.x = swing * 0.52;
    legGroups.push({ group: legGroup, side });

    const leg = noink(new THREE.Mesh(legGeo, pantsMat));
    // Dark trouser/hip capsule sat flush at z=0 and poked through the rounded bottom-front of
    // the shirt on front-facing shots; inset 0.035 in -z so the shirt hem always reads clean.
    leg.position.set(0, -0.22, -0.035);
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

  // 3D Sculpted Torso (inner body layer). Every wardrobe detail below (collar, shirtFront,
  // lapels, pockets, buttons, tie, lanyard) and both arms are separated from this surface by
  // >= 0.04 units, so no two torso meshes share an intersecting or near-coplanar face and the
  // brown/orange Z-fight on Bunty's chest cannot happen. Front surface here is z = 0.1715;
  // details start at z >= 0.235 (back faces >= 0.21).
  const torsoGroup = new THREE.Group();
  torsoGroup.position.y = 0.92 + breathe;
  bodyGroup.add(torsoGroup);

  const torsoGeo = cachedGeometry("CapsuleGeometry|0.245, 0.38, 10, 24", () => new THREE.CapsuleGeometry(0.245, 0.38, 10, 24));
  const torsoMesh = noink(new THREE.Mesh(torsoGeo, torsoMat));
  // x 0.90 -> half width 0.2205 (arm anchors at +-0.254 seat the sleeves/shoulder caps
  // flush against this surface in every pose)
  // z 0.70 -> half depth 0.1715 (chest details clear it by >= 0.043)
  torsoMesh.scale.set(0.9, 1.0, 0.7);
  torsoMesh.castShadow = true;
  // MP4.5: the sweater torso must NOT sample the shadow map. In close-ups the head and
  // shoulder-cap shadows fell across it as dark-brown diagonal streaks (Day 8, 0:21-0:27 —
  // the toon gradient's darkest band turns lit orange into muddy brown). The torso keeps
  // its clean 4-band toon shading and still CASTS onto the floor/legs; polygonOffset stays
  // on torsoMat for the inner/outer mesh separation.
  torsoMesh.receiveShadow = false;
  torsoGroup.add(torsoMesh);

  // Wardrobe Torso Details (tshirt / shirt / coat / hoodie) + Tie / Lanyard
  // All z values below are >= 0.235 (back face >= 0.21) so every mesh sits >= 0.043 in front of
  // the torso surface at z = 0.1715 and can never fight with it.
  if (outfitStyle === "coat") {
    // Open suit lapels + inner crisp white shirt V-panel + subtle hem
    const shirtFrontGeo = cachedGeometry("BoxGeometry|0.16, 0.42, 0.04", () => new THREE.BoxGeometry(0.16, 0.42, 0.04));
    const shirtFront = noink(new THREE.Mesh(shirtFrontGeo, collarMat));
    shirtFront.position.set(0, 0.12, 0.236);
    torsoGroup.add(shirtFront);

    const lapelGeo = cachedGeometry("BoxGeometry|0.085, 0.38, 0.045", () => new THREE.BoxGeometry(0.085, 0.38, 0.045));
    for (const side of [-1, 1]) {
      const lapel = noink(new THREE.Mesh(lapelGeo, outfitMat));
      lapel.position.set(side * 0.11, 0.14, 0.242);
      lapel.rotation.z = side * 0.14;
      lapel.castShadow = true;
      torsoGroup.add(lapel);
    }
    // Collar is a flat chest oval (XY plane, no per-ring depth) instead of an XZ torus whose
    // tube grazed the torso shoulder cap.
    const collarGeo = cachedGeometry("TorusGeometry|0.10, 0.028, 10, 26", () => new THREE.TorusGeometry(0.10, 0.028, 10, 26));
    const collarMesh = noink(new THREE.Mesh(collarGeo, collarMat));
    collarMesh.position.set(0, 0.30, 0.244);
    collarMesh.scale.set(1.0, 0.62, 1.0);
    torsoGroup.add(collarMesh);
  } else if (outfitStyle === "hoodie") {
    // Sculpted hood bulge behind the shoulders + kangaroo pocket + drawstrings. The old
    // "rolled hood rim" torus was centred inside the torso volume (55% buried, 45% grazing the
    // chest) and was the second brown/orange flicker source, so it is omitted and the hood is
    // read from the back volume instead. MP4.5: Kabir is the primary hoodie wearer now — the
    // bulge is pulled 0.03 toward the torso (front face ~z -0.144) so it seats against the
    // back with zero daylight gap at the shoulders instead of floating 0.046 behind it.
    const hoodBackGeo = cachedGeometry("SphereGeometry|0.22, 16, 12", () => new THREE.SphereGeometry(0.22, 16, 12));
    const hoodBack = noink(new THREE.Mesh(hoodBackGeo, outfitMat));
    hoodBack.position.set(0, 0.24, -0.28);
    hoodBack.scale.set(1.05, 0.72, 0.62);
    hoodBack.castShadow = true;
    torsoGroup.add(hoodBack);

    const pocketGeo = cachedGeometry("BoxGeometry|0.32, 0.16, 0.055", () => new THREE.BoxGeometry(0.32, 0.16, 0.055));
    const pocket = noink(new THREE.Mesh(pocketGeo, outfitMat));
    pocket.position.set(0, -0.16, 0.242);
    torsoGroup.add(pocket);

    const drawGeo = cachedGeometry("CylinderGeometry|0.012, 0.012, 0.2, 8", () => new THREE.CylinderGeometry(0.012, 0.012, 0.2, 8));
    for (const side of [-1, 1]) {
      const draw = noink(new THREE.Mesh(drawGeo, accentMat));
      draw.position.set(side * 0.055, 0.15, 0.252);
      torsoGroup.add(draw);
    }
  } else if (outfitStyle === "shirt") {
    // Crisp button-up collar + vertical placket + buttons
    const collarGeo = cachedGeometry("TorusGeometry|0.10, 0.028, 10, 26", () => new THREE.TorusGeometry(0.10, 0.028, 10, 26));
    const collarMesh = noink(new THREE.Mesh(collarGeo, collarMat));
    collarMesh.position.set(0, 0.30, 0.244);
    collarMesh.scale.set(1.0, 0.62, 1.0);
    torsoGroup.add(collarMesh);

    const btnGeo = cachedGeometry("SphereGeometry|0.025, 10, 8", () => new THREE.SphereGeometry(0.025, 10, 8));
    for (const by of [0.18, 0.05, -0.08, -0.2]) {
      const btn = noink(new THREE.Mesh(btnGeo, accentMat));
      btn.position.set(0, by, 0.248);
      torsoGroup.add(btn);
    }
  } else {
    // Clean, subtle crew neckline tucked under the head at the neck base, using the sweater's
    // own material. This replaces the flat white chest oval (z ~ 0.244) that read like a
    // pasted sticker ring floating on the chest.
    const crewGeo = cachedGeometry("TorusGeometry|0.145, 0.03, 10, 24", () => new THREE.TorusGeometry(0.145, 0.03, 10, 24));
    const crewMesh = noink(new THREE.Mesh(crewGeo, outfitMat));
    crewMesh.position.set(0, 0.382, 0);
    crewMesh.rotation.x = Math.PI / 2;
    crewMesh.scale.set(1.0, 0.8, 1.0);
    torsoGroup.add(crewMesh);
  }

  if (accessories.has("tie")) {
    const knotGeo = cachedGeometry("SphereGeometry|0.046, 12, 10", () => new THREE.SphereGeometry(0.046, 12, 10));
    const knot = noink(new THREE.Mesh(knotGeo, accentMat));
    knot.position.set(0, 0.255, 0.264);
    torsoGroup.add(knot);

    const tieGeo = cachedGeometry("BoxGeometry|0.075, 0.28, 0.03", () => new THREE.BoxGeometry(0.075, 0.28, 0.03));
    const tieMesh = noink(new THREE.Mesh(tieGeo, accentMat));
    tieMesh.position.set(0, 0.1, 0.25);
    tieMesh.castShadow = true;
    torsoGroup.add(tieMesh);
  }

  if (accessories.has("lanyard")) {
    // Flat chest oval strap: the old tilted XZ torus threaded through the torso volume.
    const strapGeo = cachedGeometry("TorusGeometry|0.17, 0.016, 8, 24", () => new THREE.TorusGeometry(0.17, 0.016, 8, 24));
    const strap = noink(new THREE.Mesh(strapGeo, accentMat));
    strap.position.set(0, 0.18, 0.243);
    strap.scale.set(1.0, 0.78, 1.0);
    torsoGroup.add(strap);

    const cardGeo = cachedGeometry("BoxGeometry|0.11, 0.14, 0.02", () => new THREE.BoxGeometry(0.11, 0.14, 0.02));
    const card = noink(new THREE.Mesh(cardGeo, collarMat));
    card.position.set(0.04, -0.02, 0.258);
    torsoGroup.add(card);

    const stripGeo = cachedGeometry("BoxGeometry|0.09, 0.035, 0.024", () => new THREE.BoxGeometry(0.09, 0.035, 0.024));
    const strip = noink(new THREE.Mesh(stripGeo, accentMat));
    strip.position.set(0.04, 0.02, 0.261);
    torsoGroup.add(strip);
  }

  // 3D Tube Arms + Round Mitten Hands + Rounded Shoulder Caps.
  // Upper arms are pulled in flush against the torso sides (center +-0.254, sleeve radius 0.062;
  // MP4.5: anchors moved 0.018 inward from +-0.272 so the shoulder-cap spheres tuck ~0.02
  // deeper into the torso sides — tight close-ups show a seamless sleeve-to-torso join with
  // zero thin dark gap) and each shoulder gets a matching rounded cap sharing the
  // sleeve/torso `outfitMat`, closing the Rayman shoulder gap without adding any coplanar
  // surface near the chest details. Resting z-angles (+-0.13 rad, outward) and all gesture
  // poses stay clear of the torso and every chest detail.
  const armGeo = cachedGeometry("CapsuleGeometry|0.062, 0.28, 6, 12", () => new THREE.CapsuleGeometry(0.062, 0.28, 6, 12));
  const handGeo = cachedGeometry("SphereGeometry|0.095, 16, 12", () => new THREE.SphereGeometry(0.095, 16, 12));
  const shoulderCapGeo = cachedGeometry("SphereGeometry|0.086, 18, 14", () => new THREE.SphereGeometry(0.086, 18, 14));
  let leftArmGroup: THREE.Group | null = null;
  let rightArmGroup: THREE.Group | null = null;
  for (const [ax, rot] of [
    [-0.254, leftArmRot],
    [0.254, rightArmRot],
  ] as const) {
    const armGroup = new THREE.Group();
    armGroup.position.set(ax, 0.24, 0);
    armGroup.rotation.set(rot[0], rot[1], rot[2]);
    if (ax < 0) leftArmGroup = armGroup; else rightArmGroup = armGroup;

    // Sphere centered on the shoulder pivot: rotation never moves it, so it always bridges the
    // sleeve-to-torso joint from every arm pose.
    const shoulderCap = noink(new THREE.Mesh(shoulderCapGeo, outfitMat));
    shoulderCap.position.set(0, 0, 0);
    shoulderCap.castShadow = true;
    armGroup.add(shoulderCap);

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

  const headGeo = cachedGeometry("SphereGeometry|0.42, 32, 24", () => new THREE.SphereGeometry(0.42, 32, 24));
  const headMesh = noink(new THREE.Mesh(headGeo, whiteHeadMat));
  headMesh.scale.set(1.0, 0.98, 0.96);
  headMesh.castShadow = true;
  headGroup.add(headMesh);

  const outlineMesh = noink(new THREE.Mesh(headGeo, outlineMat));
  outlineMesh.scale.set(1.06, 1.04, 1.02);
  headGroup.add(outlineMesh);

  const faceTex = faceTextureFor(actor.cast_id, expr, facing, frame, seed, isSpeaking, primaryAction);
  const faceMat = cachedMaterial(`basicmap:${faceTex.uuid}`, () =>
    new THREE.MeshBasicMaterial({ map: faceTex, transparent: true, depthWrite: false, toneMapped: false }),
  );
  const faceGeo = cachedGeometry("SphereGeometry|0.426, 28, 20, Math.PI / 2 - 0.58, 1.16, Math.PI * 0.22, Math.PI * 0.56", () => new THREE.SphereGeometry(0.426, 28, 20, Math.PI / 2 - 0.58, 1.16, Math.PI * 0.22, Math.PI * 0.56));
  const faceMesh = noink(new THREE.Mesh(faceGeo, faceMat));
  faceMesh.scale.set(1.0, 0.98, 0.96);
  headGroup.add(faceMesh);

  // High-placed 3D Hair
  if (hairStyle === "short") {
    const hg = cachedGeometry("SphereGeometry|0.365, 24, 16", () => new THREE.SphereGeometry(0.365, 24, 16));
    const hm = noink(new THREE.Mesh(hg, hairMat));
    hm.position.set(0, 0.28, -0.02);
    hm.scale.set(1.06, 0.54, 1.04);
    hm.castShadow = true;
    headGroup.add(hm);
  } else if (hairStyle === "bun") {
    const hg = cachedGeometry("SphereGeometry|0.365, 24, 16", () => new THREE.SphereGeometry(0.365, 24, 16));
    const hm = noink(new THREE.Mesh(hg, hairMat));
    hm.position.set(0, 0.27, -0.02);
    hm.scale.set(1.06, 0.54, 1.04);
    hm.castShadow = true;
    headGroup.add(hm);

    const bunGeo = cachedGeometry("SphereGeometry|0.15, 18, 14", () => new THREE.SphereGeometry(0.15, 18, 14));
    const bunMesh = noink(new THREE.Mesh(bunGeo, hairMat));
    bunMesh.position.set(0, 0.45, -0.2);
    bunMesh.castShadow = true;
    headGroup.add(bunMesh);
  } else if (hairStyle === "slick") {
    const hg = cachedGeometry("SphereGeometry|0.37, 24, 16", () => new THREE.SphereGeometry(0.37, 24, 16));
    const hm = noink(new THREE.Mesh(hg, hairMat));
    hm.position.set(0, 0.29, -0.04);
    hm.scale.set(1.04, 0.58, 1.12);
    hm.castShadow = true;
    headGroup.add(hm);

    const waveGeo = cachedGeometry("CapsuleGeometry|0.12, 0.28, 6, 12", () => new THREE.CapsuleGeometry(0.12, 0.28, 6, 12));
    const wave = noink(new THREE.Mesh(waveGeo, hairMat));
    wave.position.set(0.05, 0.41, 0.1);
    wave.rotation.set(Math.PI / 2 - 0.25, 0, -0.2);
    wave.castShadow = true;
    headGroup.add(wave);
  } else if (hairStyle === "messy") {
    const capGeo = cachedGeometry("SphereGeometry|0.365, 20, 14", () => new THREE.SphereGeometry(0.365, 20, 14));
    const cap = noink(new THREE.Mesh(capGeo, hairMat));
    cap.position.set(0, 0.29, -0.02);
    cap.scale.set(1.08, 0.55, 1.08);
    cap.castShadow = true;
    headGroup.add(cap);

    const spikeGeo = cachedGeometry("ConeGeometry|0.11, 0.24, 10", () => new THREE.ConeGeometry(0.11, 0.24, 10));
    for (const [sx, sy, sz, rx, rz] of [
      [-0.14, 0.43, 0.14, 0.38, 0.25],
      [0.02, 0.46, 0.16, 0.42, -0.08],
      [0.18, 0.42, 0.1, 0.3, -0.35],
      [-0.22, 0.36, -0.06, -0.15, 0.45],
      [0.2, 0.36, -0.08, -0.18, -0.45],
    ]) {
      const spike = noink(new THREE.Mesh(spikeGeo, hairMat));
      spike.position.set(sx, sy, sz);
      spike.rotation.set(rx, 0, rz);
      spike.castShadow = true;
      headGroup.add(spike);
    }
  } else if (hairStyle === "long") {
    const capGeo = cachedGeometry("SphereGeometry|0.375, 24, 16", () => new THREE.SphereGeometry(0.375, 24, 16));
    const cap = noink(new THREE.Mesh(capGeo, hairMat));
    cap.position.set(0, 0.26, -0.04);
    cap.scale.set(1.09, 0.62, 1.09);
    cap.castShadow = true;
    headGroup.add(cap);

    const curtainGeo = cachedGeometry("CapsuleGeometry|0.14, 0.46, 8, 12", () => new THREE.CapsuleGeometry(0.14, 0.46, 8, 12));
    for (const [lx, lz, rz] of [
      [-0.31, -0.08, 0.14],
      [0.31, -0.08, -0.14],
      [-0.18, -0.27, 0.08],
      [0.18, -0.27, -0.08],
      [0, -0.32, 0],
    ]) {
      const lock = noink(new THREE.Mesh(curtainGeo, hairMat));
      lock.position.set(lx, -0.06, lz);
      lock.rotation.z = rz;
      lock.castShadow = true;
      headGroup.add(lock);
    }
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
      const cg = cachedGeometry(`SphereGeometry:${hr}, 16, 12`, () => new THREE.SphereGeometry(hr, 16, 12));
      const cm = noink(new THREE.Mesh(cg, hairMat));
      cm.position.set(hx, hy, hz);
      cm.castShadow = true;
      curlyGroup.add(cm);
    }
    headGroup.add(curlyGroup);
  } else if (hairStyle === "bald") {
    const tuftGeo = cachedGeometry("SphereGeometry|0.16, 12, 10", () => new THREE.SphereGeometry(0.16, 12, 10));
    const tuftMat = cachedMaterial(`toon:${hairHex || "#4a4e5c"}`, () => new THREE.MeshToonMaterial({ color: hairHex || "#4a4e5c", gradientMap: toonGrad }));
    for (const side of [-1, 1]) {
      const tm = noink(new THREE.Mesh(tuftGeo, tuftMat));
      tm.position.set(side * 0.38, 0.08, -0.05);
      tm.scale.set(0.32, 0.55, 0.7);
      headGroup.add(tm);
    }
  }

  // Head Accessories (glasses, sunglasses, headphones, cap, beard)
  if (accessories.has("glasses") || accessories.has("sunglasses")) {
    const isSunglasses = accessories.has("sunglasses");
    const frameGroup = new THREE.Group();
    frameGroup.position.set(0, 0.015, 0.408);
    const rimGeo = cachedGeometry("TorusGeometry|0.086, 0.017, 10, 22", () => new THREE.TorusGeometry(0.086, 0.017, 10, 22));
    for (const side of [-1, 1]) {
      const rim = noink(new THREE.Mesh(rimGeo, inkSolidMat));
      rim.position.set(side * 0.135, 0, 0);
      frameGroup.add(rim);
      if (isSunglasses) {
        const lensGeo = cachedGeometry("CircleGeometry|0.082, 20", () => new THREE.CircleGeometry(0.082, 20));
        const lensMat = cachedMaterial("basic:#14161f", () => new THREE.MeshBasicMaterial({ color: "#14161f", toneMapped: false }));
        const lens = noink(new THREE.Mesh(lensGeo, lensMat));
        lens.position.set(side * 0.135, 0, 0.006);
        frameGroup.add(lens);
      }
    }
    const bridgeGeo = cachedGeometry("BoxGeometry|0.1, 0.022, 0.02", () => new THREE.BoxGeometry(0.1, 0.022, 0.02));
    const bridge = noink(new THREE.Mesh(bridgeGeo, inkSolidMat));
    bridge.position.set(0, 0.01, 0);
    frameGroup.add(bridge);
    headGroup.add(frameGroup);
  }

  if (accessories.has("headphones")) {
    const bandGeo = cachedGeometry("TorusGeometry|0.45, 0.036, 10, 28, Math.PI", () => new THREE.TorusGeometry(0.45, 0.036, 10, 28, Math.PI));
    const band = noink(new THREE.Mesh(bandGeo, accentMat));
    band.position.set(0, 0.02, -0.01);
    headGroup.add(band);

    const cupGeo = cachedGeometry("CylinderGeometry|0.125, 0.125, 0.075, 18", () => new THREE.CylinderGeometry(0.125, 0.125, 0.075, 18));
    for (const side of [-1, 1]) {
      const cup = noink(new THREE.Mesh(cupGeo, inkSolidMat));
      cup.position.set(side * 0.43, 0.01, -0.01);
      cup.rotation.z = Math.PI / 2;
      cup.castShadow = true;
      headGroup.add(cup);

      const pad = noink(new THREE.Mesh(cachedGeometry("TorusGeometry|0.11, 0.022, 8, 18", () => new THREE.TorusGeometry(0.11, 0.022, 8, 18)), accentMat));
      pad.position.set(side * 0.445, 0.01, -0.01);
      pad.rotation.y = Math.PI / 2;
      headGroup.add(pad);
    }
  }

  if (accessories.has("cap")) {
    const domeGeo = cachedGeometry("SphereGeometry|0.43, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.48", () => new THREE.SphereGeometry(0.43, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.48));
    const dome = noink(new THREE.Mesh(domeGeo, accentMat));
    dome.position.set(0, 0.12, -0.01);
    dome.castShadow = true;
    headGroup.add(dome);

    const visorGeo = cachedGeometry("CylinderGeometry|0.34, 0.36, 0.035, 20, 1, false, -Math.PI * 0.35, Math.PI * 0.7", () => new THREE.CylinderGeometry(0.34, 0.36, 0.035, 20, 1, false, -Math.PI * 0.35, Math.PI * 0.7));
    const visor = noink(new THREE.Mesh(visorGeo, inkSolidMat));
    visor.position.set(0, 0.14, 0.24);
    visor.rotation.x = 0.08;
    visor.castShadow = true;
    headGroup.add(visor);
  }

  if (accessories.has("beard")) {
    const beardGeo = cachedGeometry("SphereGeometry|0.29, 20, 14", () => new THREE.SphereGeometry(0.29, 20, 14));
    const beard = noink(new THREE.Mesh(beardGeo, hairMat));
    beard.position.set(0, -0.22, 0.14);
    beard.scale.set(1.06, 0.68, 0.92);
    beard.castShadow = true;
    headGroup.add(beard);
  }

  // Crisp floating 2D emotion pop (!, ?, sweat drop, anger mark, spark)
  const popKind = popKindFor(expr, impactKick);
  const showPop = isSpeaking && popKind !== null && (impactKick || localFrame < Math.round(0.8 * (fps || 30)));
  let popMesh: THREE.Object3D | null = null;
  if (showPop && popKind) {
    const popTex = emotionPopTexture(popKind);
    const popMat = cachedMaterial(`basicmap:${popTex.uuid}`, () =>
      new THREE.MeshBasicMaterial({ map: popTex, transparent: true, depthWrite: false, toneMapped: false }),
    );
    const popGeo = cachedGeometry("PlaneGeometry|1, 1", () => new THREE.PlaneGeometry(1, 1));
    popMesh = noink(new THREE.Mesh(popGeo, popMat));
    const popProgress = Math.min(1, localFrame / 6);
    const popScale = popProgress < 1 ? 0.4 + 0.72 * Math.sin((popProgress * Math.PI) / 2) : 1.0;
    const popFloatY = 2.42 + Math.sin(localFrame * 0.2) * 0.04;
    popMesh.position.set(0.28, popFloatY, 0.16);
    popMesh.scale.set(0.42 * popScale, 0.42 * popScale, 1);
    // Billboard emotion pop cleanly toward camera
    popMesh.rotation.y = Math.atan2(cameraPos[0] - worldX, cameraPos[2] - position[2]);
    root.add(popMesh);
  }

  const update = (next: { frame: number; localFrame: number; fps: number; isSpeaking: boolean; impactKick: boolean } = {} as any) => {
    const nFrame = next.frame ?? frame;
    const nLocalFrame = next.localFrame ?? localFrame;
    const nFps = next.fps ?? fps;
    const nIsSpeaking = next.isSpeaking ?? isSpeaking;
    const nImpactKick = next.impactKick ?? impactKick;

    const timeSec = nLocalFrame / Math.max(1, nFps || 30);
    const breathe = Math.sin(timeSec * 2.4 + seed) * 0.014;
    const isWalking = primaryAction === "walk" || primaryAction === "march" || primaryAction === "run";
    const walkSwing = isWalking ? Math.sin(nLocalFrame * 0.28) : 0;
    const walkBob = isWalking ? Math.abs(Math.sin(nLocalFrame * 0.28)) * 0.055 : 0;
    const idleTurn = Math.sin(timeSec * 0.7 + seed) * 0.05;
    const bodyYaw = isSolo
      ? 0
      : explicitFacingYaw !== null
        ? explicitFacingYaw
        : facing === "right" ? 0.28 : facing === "left" ? -0.28 : idleTurn;
    const headYaw = isSolo
      ? Math.sin(timeSec * 1.1 + seed) * 0.05
      : explicitFacingYaw !== null
        ? Math.abs(explicitFacingYaw) < 0.05
          ? Math.sin(timeSec * 1.1 + seed) * 0.05
          : Math.max(-0.06, Math.min(0.06, explicitFacingYaw * 0.12))
        : facing === "right" ? 0.06 : facing === "left" ? -0.06 : Math.sin(timeSec * 1.1 + seed) * 0.05;
    const headNod = (nIsSpeaking || actions.includes("talk") || actions.includes("shout"))
      ? Math.sin(nFrame * 0.45) * 0.065
      : expr === "shocked" || expr === "panicked"
        ? -0.12
        : (actions.includes("nod") ? Math.sin(nFrame * 0.35) * 0.15 : Math.sin(timeSec * 1.8 + seed) * 0.025);
    // Body language follows the face: skeptical/confused tilt, smug cock to one side, and a
  // small forward lean for stern/angry so the emotion reads in silhouette, not just the mouth.
  const headTilt =
    expr === "confused" || expr === "skeptical"
      ? 0.18
      : expr === "smug"
        ? -0.08
        : expr === "angry" || expr === "stern"
          ? -0.03
          : 0;

    bodyGroup.rotation.y = bodyYaw;
    bodyGroup.position.y = walkBob;
    torsoGroup.position.y = 0.92 + breathe;
    neckGroup.rotation.set(headNod, headYaw, headTilt);

    legGroups.forEach(({ group, side }) => {
      group.rotation.x = walkSwing * (side < 0 ? 0.52 : -0.52);
    });

    // Shared arm-pose resolver keeps per-frame gesture animation in sync with the build-time
    // pose and guarantees outward clearance from the torso and chest details.
    const nextArmPose = resolveArmPose(nFrame, walkSwing, nIsSpeaking);
    if (leftArmGroup) leftArmGroup.rotation.set(nextArmPose.left[0], nextArmPose.left[1], nextArmPose.left[2]);
    if (rightArmGroup) rightArmGroup.rotation.set(nextArmPose.right[0], nextArmPose.right[1], nextArmPose.right[2]);

    // Face: repaint mouth/expression imperatively on the existing rig texture
    const faceTex = faceTextureFor(actor.cast_id, expr, facing, nFrame, seed, nIsSpeaking, primaryAction);
    if ((faceMat as THREE.MeshBasicMaterial).map !== faceTex) {
      (faceMat as THREE.MeshBasicMaterial).map = faceTex;
      faceTex.needsUpdate = true;
    }

    // Emotion pop: reposition/rescale each frame on the existing pop mesh
    const popImpact = popKindFor(expr, nImpactKick);
    const showPopNow = nIsSpeaking && popImpact !== null && (nImpactKick || nLocalFrame < Math.round(0.8 * (nFps || 30)));
    if (popMesh) {
      if (showPopNow && popImpact) {
        const popProgress = Math.min(1, nLocalFrame / 6);
        const popScale = popProgress < 1 ? 0.4 + 0.72 * Math.sin((popProgress * Math.PI) / 2) : 1.0;
        const popFloatY = 2.42 + Math.sin(nLocalFrame * 0.2) * 0.04;
        popMesh.position.set(0.28, popFloatY, 0.16);
        popMesh.scale.set(0.42 * popScale, 0.42 * popScale, 1);
        popMesh.rotation.y = Math.atan2(cameraPos[0] - worldX, cameraPos[2] - position[2]);
        if (!popMesh.parent) root.add(popMesh);
      } else if (popMesh.parent) {
        popMesh.parent.remove(popMesh);
      }
    }
  };

  const dispose = () => {
    const cachedGeos = new Set(geometryCache.values());
    const cachedMats = new Set(materialCache.values());
    const walk = (obj: THREE.Object3D) => {
      const mesh = obj as THREE.Mesh;
      if (mesh.isMesh) {
        if (mesh.geometry && !cachedGeos.has(mesh.geometry)) mesh.geometry.dispose();
        const mat = mesh.material;
        if (mat) {
          if (Array.isArray(mat)) { mat.forEach((m) => { if (!cachedMats.has(m)) m.dispose(); }); }
          else if (!cachedMats.has(mat)) mat.dispose();
        }
      }
      obj.children.forEach(walk);
    };
    walk(root);
  };

  return {
    group: root,
    dispose,
    update,
  };
}

export const RoundfolkActor: React.FC<RoundfolkActorProps> = (props) => {
  const { group, dispose, update } = useMemo(
    () => buildRoundfolkRig(props),
    [
      props.actor.cast_id,
      props.actor.anchor,
      props.actor.expression,
      props.actor.action,
      props.actor.facing,
      props.member?.outfit_style,
      props.member?.outfit_color,
      props.member?.accent_color,
      props.member?.hair_style,
      props.member?.hair_color,
      props.member?.hat,
      (props.member?.accessories || []).join(","),
      props.member?.scale,
      props.position[0],
      props.position[1],
      props.position[2],
      props.actorCount,
      props.actorIndex,
      props.facingYaw,
      props.fps,
      props.t,
      props.isSpeaking,
      props.impactKick,
      props.isOpenWalkAnchor,
      props.cameraPos[0],
      props.cameraPos[2],
    ],
  );

  // Apply per-frame animation imperatively on the existing rig (pose, nod, mouth, arms)
  // so ~40 meshes/canvas textures build ONCE per character/style instead of every frame.
  update(props);

  useEffect(() => () => dispose(), [dispose]);

  return React.createElement("primitive", { object: group });
};
