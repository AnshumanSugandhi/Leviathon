import * as THREE from "three";
import { NOINK } from "./ink";
import type { HeroProp, HeroPropSpec } from "./types";

/** Screen/face meshes live on the NOINK layer so the ink pass skips them (ink.ts: NOINK = 3). */
const NOINK_LAYER = NOINK;

const FPS_FALLBACK = 30;
const INK = "#0b0d14";
const PAPER = "#f8fafc";
const ACCENT_DEFAULT = "#facc15";
const GLASS = "#bae6fd";
const METAL = "#94a3b8";

function easeOutPop(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  return 1 - Math.pow(1 - x, 3);
}

/** Spring-ish pop: rises to ~1.15 overshoot then settles at 1. Zero allocations. */
function springPop(frame: number, fps: number, delayFrames: number): number {
  const fpsSafe = fps || FPS_FALLBACK;
  const s = Math.max(0, Math.min(1, (frame - delayFrames) / (fpsSafe * 0.3)));
  const base = easeOutPop(s);
  const overshoot = 1 + 0.18 * Math.sin(s * Math.PI) * Math.pow(1 - s, 3);
  return base * overshoot;
}

function floatY(frame: number, fps: number, speed: number, amp: number): number {
  const fpsSafe = fps || FPS_FALLBACK;
  return Math.sin((frame / fpsSafe) * speed * Math.PI * 2) * amp;
}

/**
 * MP3: every hero-prop face is drawn on its own >= 512x512 canvas with bold >= 48px type and a
 * high-contrast panel, so a phone screen / document / dial never collapses into a flat coloured
 * slab at 1080p. All textures are baked once per shot and disposed with the prop.
 */
const FONT_STACK = '"Inter", "Arial Black", "Helvetica Neue", system-ui, sans-serif';
/** MP3 minimum hero-prop face resolution (both axes) and bold type floor. */
export const HERO_PROP_TEX_MIN = 512;
export const HERO_PROP_FONT_MIN = 48;

function boldFont(px: number): string {
  return `bold ${Math.round(Math.max(HERO_PROP_FONT_MIN, px))}px ${FONT_STACK}`;
}

/** Rounded-rect path (hand-rolled: ctx.roundRect is not guaranteed in every render browser). */
function roundRectPath(
  g: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  const rad = Math.min(r, w / 2, h / 2);
  g.beginPath();
  g.moveTo(x + rad, y);
  g.lineTo(x + w - rad, y);
  g.quadraticCurveTo(x + w, y, x + w, y + rad);
  g.lineTo(x + w, y + h - rad);
  g.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
  g.lineTo(x + rad, y + h);
  g.quadraticCurveTo(x, y + h, x, y + h - rad);
  g.lineTo(x, y + rad);
  g.quadraticCurveTo(x, y, x + rad, y);
  g.closePath();
}

/** Shrink-to-fit so a long value still fills its line instead of overflowing the panel. */
function fitText(
  g: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  size: number,
  minSize = HERO_PROP_FONT_MIN,
): number {
  let px = Math.max(size, minSize);
  g.font = boldFont(px);
  while (px > minSize && g.measureText(text).width > maxWidth) {
    px -= 2;
    g.font = boldFont(px);
  }
  return px;
}

/**
 * The clock-pie hub is only ~0.4 of the 512px canvas wide, so its centre label needs type well
 * below the 48px hero-face floor. `boldFont()` clamps at HERO_PROP_FONT_MIN, which made the old
 * readout fit loop shrink the numeric size while the actual font stayed 48px — short labels
 * like "DEADLINE" overflowed the inner ring and clipped to "DEADLI". This variant honours small
 * sizes so the text is measured AND drawn at the fitted size, with zero edge clipping.
 */
function hubFont(px: number): string {
  return `bold ${Math.max(12, Math.round(px))}px ${FONT_STACK}`;
}

function fitHubText(
  g: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  size: number,
  minSize = 14,
): number {
  let px = Math.max(minSize, size);
  g.font = hubFont(px);
  while (px > minSize && g.measureText(text).width > maxWidth) {
    px -= 1;
    g.font = hubFont(px);
  }
  return px;
}

/** Crisp text on any resolution (hero props are read on a phone, so mipmaps blur them away). */
function canvasTexture(cv: HTMLCanvasElement): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 1;
  tex.generateMipmaps = false;
  tex.minFilter = THREE.LinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

function newCanvas(width: number, height: number): { cv: HTMLCanvasElement; g: CanvasRenderingContext2D } {
  const cv = document.createElement("canvas");
  cv.width = Math.max(HERO_PROP_TEX_MIN, width);
  cv.height = Math.max(HERO_PROP_TEX_MIN, height);
  const g = cv.getContext("2d")!;
  g.textBaseline = "middle";
  g.textAlign = "center";
  return { cv, g };
}

/** Draw multi-line text once onto a CanvasTexture. No per-frame rebuild. */
function textTexture(
  lines: Array<{ text: string; size: number; color: string; y: number }>,
  width: number,
  height: number,
): THREE.CanvasTexture {
  const { cv, g } = newCanvas(width, height);
  g.clearRect(0, 0, cv.width, cv.height);
  const cx = cv.width / 2;
  for (const line of lines) {
    fitText(g, line.text, cv.width * 0.92, line.size);
    g.fillStyle = line.color;
    g.fillText(line.text, cx, line.y);
  }
  return canvasTexture(cv);
}

/* -------------------------------------------------------------------------- */
/* Shared face furniture (borders, icons, status chrome)                       */
/* -------------------------------------------------------------------------- */

/** Thick clean border so a face reads as a designed card instead of floating text. */
function panelBorder(
  g: CanvasRenderingContext2D,
  w: number,
  h: number,
  inset: number,
  radius: number,
  color: string,
  lineWidth: number,
): void {
  g.strokeStyle = color;
  g.lineWidth = lineWidth;
  roundRectPath(g, inset, inset, w - inset * 2, h - inset * 2, radius);
  g.stroke();
}

/** Solid rounded panel fill (used as the high-contrast backdrop for every face). */
function panelFill(
  g: CanvasRenderingContext2D,
  w: number,
  h: number,
  inset: number,
  radius: number,
  color: string,
): void {
  g.fillStyle = color;
  roundRectPath(g, inset, inset, w - inset * 2, h - inset * 2, radius);
  g.fill();
}

/** Signal bars + battery glyph: two cheap vector icons that sell "screen", not slab. */
function statusBarIcons(g: CanvasRenderingContext2D, w: number, h: number, y: number, color: string): void {
  // Signal bars (bottom-aligned) at the left.
  const barW = w * 0.018;
  const barX = w * 0.09;
  for (let i = 0; i < 4; i++) {
    const bh = h * 0.014 * (1 + i * 0.85);
    g.fillStyle = color;
    g.fillRect(barX + i * (barW * 1.75), y - bh / 2, barW, bh);
  }
  // Battery outline + charge fill at the right.
  const bw = w * 0.1;
  const bh = h * 0.02;
  const bx = w * 0.91 - bw;
  g.strokeStyle = color;
  g.lineWidth = Math.max(3, w * 0.006);
  roundRectPath(g, bx, y - bh / 2, bw, bh, bh * 0.28);
  g.stroke();
  g.fillStyle = color;
  roundRectPath(g, bx + bw * 0.09, y - bh * 0.32, bw * 0.68, bh * 0.64, bh * 0.18);
  g.fill();
  g.fillRect(bx + bw, y - bh * 0.16, bw * 0.08, bh * 0.32);
}

/** Small filled circle glyph (chat bubble dot / bullet / tick). */
function dot(g: CanvasRenderingContext2D, x: number, y: number, r: number, color: string): void {
  g.fillStyle = color;
  g.beginPath();
  g.arc(x, y, r, 0, Math.PI * 2);
  g.fill();
}

/** Bold check glyph inside a circle: "approved / signed" read at a glance. */
function checkGlyph(g: CanvasRenderingContext2D, x: number, y: number, r: number, color: string): void {
  dot(g, x, y, r, color);
  g.strokeStyle = "#0b0d14";
  g.lineWidth = r * 0.28;
  g.lineCap = "round";
  g.lineJoin = "round";
  g.beginPath();
  g.moveTo(x - r * 0.42, y + r * 0.04);
  g.lineTo(x - r * 0.1, y + r * 0.36);
  g.lineTo(x + r * 0.46, y - r * 0.34);
  g.stroke();
}

function clampv(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function truncate(s: string | undefined, max: number): string {
  const t = String(s || "");
  return t.length > max ? t.slice(0, max - 1).trimEnd() + "\u2026" : t;
}

/** Dispose every geometry, material and CanvasTexture created for a hero prop group. */
function disposeGroup(group: THREE.Group, extraTextures: THREE.CanvasTexture[] = []): void {
  const textures = new Set<THREE.Texture>();
  group.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.geometry.dispose();
      const mat = mesh.material;
      if (Array.isArray(mat)) {
        mat.forEach((m) => disposeMaterial(m, textures));
      } else {
        disposeMaterial(mat, textures);
      }
    }
  });
  extraTextures.forEach((t) => textures.add(t));
  textures.forEach((t) => t.dispose());
  group.clear();
  group.removeFromParent();
}

function disposeMaterial(mat: THREE.Material, textures: Set<THREE.Texture>): void {
  const m = mat as THREE.Material & {
    map?: THREE.Texture;
    alphaMap?: THREE.Texture;
    emissiveMap?: THREE.Texture;
    bumpMap?: THREE.Texture;
    normalMap?: THREE.Texture;
    displacementMap?: THREE.Texture;
    specularMap?: THREE.Texture;
    envMap?: THREE.Texture;
  };
  if (m.map) textures.add(m.map);
  if (m.alphaMap) textures.add(m.alphaMap);
  if (m.emissiveMap) textures.add(m.emissiveMap);
  if (m.bumpMap) textures.add(m.bumpMap);
  if (m.normalMap) textures.add(m.normalMap);
  if (m.displacementMap) textures.add(m.displacementMap);
  if (m.specularMap) textures.add(m.specularMap);
  if (m.envMap) textures.add(m.envMap);
  mat.dispose();
}

/* -------------------------------------------------------------------------- */
/* smartphone: sleek bezel + rounded glass screen, dynamic CanvasTexture text */
/* -------------------------------------------------------------------------- */

/**
 * Phone face: opaque near-black panel, bright accent header, bold value, chat bubbles, status
 * chrome and a nav dock. Drawn once at 512x1024 with >= 48px type and rendered on a
 * toneMapped:false MeshBasicMaterial so the screen is self-lit and never reads as a blue slab.
 */
function phoneScreenTexture(title: string, value: string, subtitle: string, accent: string): THREE.CanvasTexture {
  const W = HERO_PROP_TEX_MIN;
  const H = HERO_PROP_TEX_MIN * 2; // 512 x 1024, 1:2 phone aspect
  const { cv, g } = newCanvas(W, H);
  const cx = W / 2;

  // Screen backdrop (opaque: the panel is the brightest thing on the phone).
  g.fillStyle = "#070a12";
  g.fillRect(0, 0, W, H);
  const grad = g.createLinearGradient(0, 0, 0, H);
  grad.addColorStop(0, "#131c2e");
  grad.addColorStop(0.55, "#0a1020");
  grad.addColorStop(1, "#05070d");
  g.fillStyle = grad;
  roundRectPath(g, W * 0.035, H * 0.018, W * 0.93, H * 0.964, W * 0.1);
  g.fill();

  // Status bar
  statusBarIcons(g, W, H, H * 0.052, "#e2e8f0");
  g.font = boldFont(HERO_PROP_FONT_MIN);
  g.fillStyle = "#e2e8f0";
  g.fillText("9:41", cx, H * 0.052);

  // Notch
  g.fillStyle = "#05070d";
  roundRectPath(g, cx - W * 0.1, H * 0.028, W * 0.2, H * 0.012, W * 0.03);
  g.fill();

  // Accent header pill with the title.
  const headerY = H * 0.128;
  g.fillStyle = accent;
  roundRectPath(g, W * 0.09, headerY - H * 0.026, W * 0.82, H * 0.052, H * 0.026);
  g.fill();
  fitText(g, title.toUpperCase(), W * 0.74, HERO_PROP_FONT_MIN);
  g.fillStyle = "#0b0d14";
  g.fillText(truncate(title.toUpperCase(), 18), cx, headerY);

  // Big value on a dark card.
  const cardY = H * 0.2;
  g.fillStyle = "#111a2c";
  roundRectPath(g, W * 0.07, cardY, W * 0.86, H * 0.16, W * 0.06);
  g.fill();
  panelBorder(g, W, H, W * 0.07, W * 0.06, "rgba(255,255,255,0.14)", 3);
  g.save();
  g.translate(0, 0);
  const valueY = cardY + H * 0.08;
  fitText(g, value, W * 0.78, HERO_PROP_FONT_MIN * 2.1, HERO_PROP_FONT_MIN * 1.4);
  g.fillStyle = "#ffffff";
  g.fillText(value, cx, valueY - H * 0.012);
  g.restore();

  // Two chat bubbles with sender dots: the "someone just messaged this" read.
  const bubbleTop = H * 0.4;
  const rows: Array<{ left: boolean; text: string }> = [
    { left: true, text: truncate(subtitle || "New message", 22) },
    { left: false, text: "Seen  ·  Just now" },
  ];
  rows.forEach((row, i) => {
    const by = bubbleTop + i * H * 0.085;
    const bw = W * 0.7;
    const bx = row.left ? W * 0.1 : W * 0.9 - bw;
    g.fillStyle = row.left ? "#1b2740" : accent;
    roundRectPath(g, bx, by, bw, H * 0.062, H * 0.026);
    g.fill();
    dot(g, row.left ? W * 0.06 : W * 0.94, by + H * 0.031, W * 0.022, row.left ? accent : "#1b2740");
    fitText(g, row.text, bw * 0.86, HERO_PROP_FONT_MIN);
    g.fillStyle = row.left ? "#e8eefb" : "#0b0d14";
    g.fillText(row.text, bx + bw / 2, by + H * 0.031);
  });

  // Divider + nav dock with four glyph icons.
  g.strokeStyle = "rgba(255,255,255,0.16)";
  g.lineWidth = 3;
  g.beginPath();
  g.moveTo(W * 0.08, H * 0.84);
  g.lineTo(W * 0.92, H * 0.84);
  g.stroke();
  const dockY = H * 0.9;
  const icons = [W * 0.19, W * 0.39, W * 0.61, W * 0.81];
  icons.forEach((ix, i) => {
    if (i === 1) {
      checkGlyph(g, ix, dockY, W * 0.045, accent);
    } else {
      g.strokeStyle = i === 0 ? "#ffffff" : "#94a3b8";
      g.lineWidth = W * 0.012;
      roundRectPath(g, ix - W * 0.042, dockY - W * 0.042, W * 0.084, W * 0.084, W * 0.016);
      g.stroke();
    }
  });

  return canvasTexture(cv);
}

export function buildSmartphone(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  // MP3: the player resolves a yaw that points the face at the shot camera (see EpisodePlayer).
  const yaw = typeof spec.yaw === "number" && Number.isFinite(spec.yaw) ? spec.yaw : 0;
  group.position.set(pos[0], pos[1], pos[2]);
  group.rotation.y = yaw;
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const title = truncate(spec.title, 18);
  const value = truncate(spec.value, 18);
  const subtitle = truncate(spec.subtitle, 22);

  // Metal edge first so the chassis sits inside a thin bright rim.
  const edgeGeo = new THREE.BoxGeometry(0.308, 0.608, 0.05);
  const edgeMat = new THREE.MeshLambertMaterial({ color: 0x4b5a70 });
  const edge = new THREE.Mesh(edgeGeo, edgeMat);
  edge.castShadow = true;
  edge.receiveShadow = true;
  group.add(edge);

  // Chassis / bezel
  const bezelGeo = new THREE.BoxGeometry(0.288, 0.588, 0.062);
  const bezelMat = new THREE.MeshLambertMaterial({ color: 0x0b1120 });
  const bezel = new THREE.Mesh(bezelGeo, bezelMat);
  bezel.castShadow = true;
  bezel.receiveShadow = true;
  group.add(bezel);

  // Screen: opaque, self-lit high-contrast canvas (never a blank blue rectangle).
  const screenTex = phoneScreenTexture(title, value, subtitle, accent);
  const screenMat = new THREE.MeshBasicMaterial({ map: screenTex, toneMapped: false });
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.252, 0.504), screenMat);
  screen.position.z = 0.034;
  screen.layers.set(NOINK_LAYER); // ink pass skips the glass
  group.add(screen);

  // Speaker slit above the screen.
  const slit = new THREE.Mesh(
    new THREE.BoxGeometry(0.07, 0.012, 0.01),
    new THREE.MeshBasicMaterial({ color: 0x1e293b }),
  );
  slit.position.set(0, 0.272, 0.035);
  group.add(slit);

  const tilt = new THREE.Euler();
  let popIn = 0;

  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      popIn = easeOutPop(Math.min(1, localFrame / (fpsSafe * 0.5)));
      const s = 0.85 + 0.15 * popIn;
      group.scale.set(scale * s, scale * s, scale * s);
      // Subtle pop-in tilt around the camera-facing yaw + ongoing gentle float.
      tilt.set(
        Math.sin((localFrame / fpsSafe) * 1.2) * 0.03 * popIn,
        yaw + Math.sin((localFrame / fpsSafe) * 0.9 + 1) * 0.025 * popIn,
        Math.sin((localFrame / fpsSafe) * 0.7) * 0.04 * popIn,
      );
      group.rotation.copy(tilt);
      screenTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [screenTex]);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* document_slab: thick paper/contract slab, header, stamp/value, signature   */
/* -------------------------------------------------------------------------- */

/**
 * Contract face: ruled letterhead, dark header band, huge value, approval stamp and a signature
 * rule. 1024x768 with >= 48px bold type and a heavy outer border, self-lit so the paper reads as
 * bright white against the slate office even in the evening dressing.
 */
function documentFaceTexture(title: string, value: string, subtitle: string, accent: string): THREE.CanvasTexture {
  const W = 1024;
  const H = 768;
  const { cv, g } = newCanvas(W, H);
  const cx = W / 2;

  // Paper + heavy border.
  g.fillStyle = "#f8fafc";
  g.fillRect(0, 0, W, H);
  panelBorder(g, W, H, 18, 26, "#0f172a", 14);
  panelBorder(g, W, H, 44, 18, "rgba(15,23,42,0.25)", 4);

  // Letterhead band.
  g.fillStyle = "#0f172a";
  g.fillRect(60, 60, W - 120, 118);
  fitText(g, truncate(title.toUpperCase(), 22), W - 200, HERO_PROP_FONT_MIN * 1.1);
  g.fillStyle = "#f8fafc";
  g.fillText(truncate(title.toUpperCase(), 22), cx, 119);

  // Accent rule under the header.
  g.fillStyle = accent;
  g.fillRect(60, 190, W - 120, 14);

  // The number that matters.
  const valueY = 330;
  fitText(g, value, W - 180, HERO_PROP_FONT_MIN * 2.6, HERO_PROP_FONT_MIN * 1.5);
  g.fillStyle = "#0f172a";
  g.fillText(value, cx, valueY);

  // Ruled body lines (the "fine print" read).
  g.strokeStyle = "rgba(15,23,42,0.28)";
  g.lineWidth = 5;
  for (let i = 0; i < 3; i++) {
    const ly = 420 + i * 46;
    g.beginPath();
    g.moveTo(120, ly);
    g.lineTo(i === 2 ? W * 0.62 : W - 120, ly);
    g.stroke();
  }

  // Approval stamp (check glyph + ring) bottom-right.
  checkGlyph(g, W - 190, 610, 62, accent);
  g.strokeStyle = accent;
  g.lineWidth = 8;
  g.beginPath();
  g.arc(W - 190, 610, 82, 0, Math.PI * 2);
  g.stroke();

  // Signature rule + caption bottom-left.
  g.strokeStyle = "#0f172a";
  g.lineWidth = 6;
  g.beginPath();
  g.moveTo(120, 648);
  g.lineTo(520, 648);
  g.stroke();
  g.font = boldFont(HERO_PROP_FONT_MIN);
  g.fillStyle = "#475569";
  g.fillText(truncate(subtitle || "SIGNED", 20).toUpperCase(), 320, 690);

  return canvasTexture(cv);
}

export function buildDocumentSlab(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  const yaw = typeof spec.yaw === "number" && Number.isFinite(spec.yaw) ? spec.yaw : 0;
  group.position.set(pos[0], pos[1], pos[2]);
  group.rotation.y = yaw;
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const title = truncate(spec.title, 22);
  const value = truncate(spec.value, 22);
  const subtitle = truncate(spec.subtitle, 20);

  const slabGeo = new THREE.BoxGeometry(1.15, 0.82, 0.11);
  const slabMat = new THREE.MeshLambertMaterial({ color: PAPER });
  const slab = new THREE.Mesh(slabGeo, slabMat);
  slab.position.y = 0.02;
  slab.castShadow = true;
  slab.receiveShadow = true;
  group.add(slab);

  // Backing card slightly larger behind the slab for depth
  const backGeo = new THREE.BoxGeometry(1.22, 0.89, 0.04);
  const backMat = new THREE.MeshLambertMaterial({ color: 0xe2e8f0 });
  const back = new THREE.Mesh(backGeo, backMat);
  back.position.z = -0.045;
  back.receiveShadow = true;
  group.add(back);

  // Contract face: opaque, self-lit high-contrast canvas on the front.
  const faceTex = documentFaceTexture(title, value, subtitle, accent);
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTex, toneMapped: false });
  const face = new THREE.Mesh(new THREE.PlaneGeometry(1.05, 0.72), faceMat);
  face.position.z = 0.058;
  face.layers.set(NOINK_LAYER);
  group.add(face);

  // Signature bar (thin dark strip at bottom)
  const sigGeo = new THREE.BoxGeometry(0.9, 0.05, 0.02);
  const sigMat = new THREE.MeshLambertMaterial({ color: 0x94a3b8 });
  const sig = new THREE.Mesh(sigGeo, sigMat);
  sig.position.set(0, -0.28, 0.06);
  group.add(sig);

  const tilt = new THREE.Euler();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      // Gentle float + slow tilt around the camera-facing yaw.
      group.position.y = pos[1] + floatY(localFrame, fpsSafe, 0.9, 0.025);
      tilt.set(
        Math.sin((localFrame / fpsSafe) * 0.6) * 0.02,
        yaw + Math.cos((localFrame / fpsSafe) * 0.45) * 0.015,
        Math.sin((localFrame / fpsSafe) * 0.7) * 0.01,
      );
      group.rotation.copy(tilt);
      faceTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [faceTex]);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* impact_blocks: count extruded bars stagger-stacking vertically             */
/* -------------------------------------------------------------------------- */

export function buildImpactBlocks(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  group.position.set(pos[0], pos[1], pos[2]);
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const count = clampv(spec.count ?? 4, 1, 8);
  const title = truncate(spec.title, 20);
  const value = truncate(spec.value, 20);

  const blockW = 0.16;
  const blockD = 0.14;
  const gap = 0.035;
  const blocks: { mesh: THREE.Mesh; baseH: number; delay: number }[] = [];

  for (let i = 0; i < count; i++) {
    const baseH = 0.35 + i * 0.18;
    const geo = new THREE.BoxGeometry(blockW, baseH, blockD);
    const mat = new THREE.MeshLambertMaterial({ color: i % 2 === 0 ? 0x0f172a : 0x1e293b });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(0, baseH / 2, 0);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
    blocks.push({ mesh, baseH, delay: i * 5 });
  }

  // Label texture on the front of the tallest block (bold >= 48px on a 512² canvas).
  const labelTex = textTexture(
    [
      { text: title, size: HERO_PROP_FONT_MIN, color: "#ffffff", y: -46 },
      { text: value, size: HERO_PROP_FONT_MIN * 1.4, color: accent, y: 34 },
    ],
    512,
    512,
  );
  const labelMat = new THREE.MeshBasicMaterial({ map: labelTex, transparent: true });
  const label = new THREE.Mesh(new THREE.PlaneGeometry(blockW * 0.9, blockD * 0.9), labelMat);
  // Faces +Z (toward the shot camera); the old PI flip pointed the label away from the lens.
  label.position.set(0, 0, blockD / 2 + 0.006);
  if (blocks.length) blocks[0].mesh.add(label);

  const rot = new THREE.Euler();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      let maxH = 0;
      for (const b of blocks) {
        const s = springPop(localFrame, fpsSafe, b.delay);
        const h = b.baseH * s;
        b.mesh.scale.y = s;
        b.mesh.position.y = h / 2;
        maxH = Math.max(maxH, h);
      }
      // Gentle collective sway.
      rot.set(
        Math.sin((localFrame / fpsSafe) * 0.5) * 0.02,
        Math.cos((localFrame / fpsSafe) * 0.35) * 0.02,
        0,
      );
      group.rotation.copy(rot);
      labelTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [labelTex]);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* clock_pie: 3D circular dial, animated wedge swept to progress              */
/* -------------------------------------------------------------------------- */

/**
 * Dial face: white plate, heavy black bezel ring, 12 bold tick marks and 4/8/12 numerals, with a
 * dark hub panel behind the readout so the number never floats on a bright wedge. 512x512,
 * self-lit (MeshBasic) so the dial stays readable in the evening dressing.
 */
function dialFaceTexture(value: string, title: string, accent: string): THREE.CanvasTexture {
  const S = HERO_PROP_TEX_MIN;
  const { cv, g } = newCanvas(S, S);
  const cx = S / 2;
  const cy = S / 2;

  // Plate + bezel.
  g.fillStyle = "#f8fafc";
  g.beginPath();
  g.arc(cx, cy, S * 0.5, 0, Math.PI * 2);
  g.fill();
  g.strokeStyle = "#0f172a";
  g.lineWidth = S * 0.045;
  g.beginPath();
  g.arc(cx, cy, S * 0.478, 0, Math.PI * 2);
  g.stroke();
  g.strokeStyle = "rgba(15,23,42,0.22)";
  g.lineWidth = S * 0.012;
  g.beginPath();
  g.arc(cx, cy, S * 0.44, 0, Math.PI * 2);
  g.stroke();

  // Tick marks (12 major) + numerals at 12 / 3 / 6 / 9.
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2 - Math.PI / 2;
    const major = i % 3 === 0;
    const r0 = S * (major ? 0.36 : 0.39);
    const r1 = S * 0.425;
    g.strokeStyle = major ? "#0f172a" : "#64748b";
    g.lineWidth = major ? S * 0.022 : S * 0.01;
    g.beginPath();
    g.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0);
    g.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
    g.stroke();
  }
  g.font = boldFont(HERO_PROP_FONT_MIN);
  g.fillStyle = "#0f172a";
  const labels: Array<[string, number, number]> = [
    ["12", 0, -1],
    ["3", 1, 0],
    ["6", 0, 1],
    ["9", -1, 0],
  ];
  for (const [text, dx, dy] of labels) {
    g.fillText(text, cx + dx * S * 0.31, cy + dy * S * 0.31);
  }

  // Dark hub behind the readout so the value has contrast over the accent wedge. Radius 0.215
  // keeps the hub inside the wedge's 0.30 inner ring while leaving room for a short label.
  g.fillStyle = "#0f172a";
  g.beginPath();
  g.arc(cx, cy, S * 0.215, 0, Math.PI * 2);
  g.fill();
  g.strokeStyle = accent;
  g.lineWidth = S * 0.016;
  g.beginPath();
  g.arc(cx, cy, S * 0.215, 0, Math.PI * 2);
  g.stroke();

  // Readout: value + caption auto-fit to a hard pixel width INSIDE the hub. The fit function
  // applies the same font it measures, so "DEADLINE" / "40% HIKE" scale down cleanly with no
  // "DEADLI" truncation and no text running over the bright wedge edge.
  // ~14% tighter than the old 0.35S so 8-character labels ("DEADLINE", "40% HIKE") keep a full
  // character of breathing room inside the hub instead of kissing/clipping the dark rim.
  const hubMaxWidth = S * 0.3;
  const valueText = truncate(value, 14);
  const titleText = truncate(title, 16).toUpperCase();
  fitHubText(g, valueText, hubMaxWidth, HERO_PROP_FONT_MIN * 0.95, 16);
  g.fillStyle = "#ffffff";
  g.fillText(valueText, cx, cy - S * 0.038);
  fitHubText(g, titleText, hubMaxWidth, HERO_PROP_FONT_MIN * 0.62, 14);
  g.fillStyle = accent;
  g.fillText(titleText, cx, cy + S * 0.072);

  return canvasTexture(cv);
}

export function buildClockPie(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  const yaw = typeof spec.yaw === "number" && Number.isFinite(spec.yaw) ? spec.yaw : 0;
  group.position.set(pos[0], pos[1], pos[2]);
  group.rotation.y = yaw;
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const progress = clampv(spec.progress ?? 0, 0, 1);
  // Hold the full short label ("DEADLINE", "40% HIKE") — dialFaceTexture auto-fits it to the hub.
  const title = truncate(spec.title, 16);
  const value = truncate(spec.value, 14);

  // Dial face: self-lit printed plate (bezel ring, ticks, numerals, hub, readout).
  const faceTex = dialFaceTexture(value, title, accent);
  const faceGeo = new THREE.CircleGeometry(0.62, 64);
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTex, toneMapped: false });
  const face = new THREE.Mesh(faceGeo, faceMat);
  face.position.z = 0.02;
  face.receiveShadow = true;
  face.layers.set(NOINK_LAYER);
  group.add(face);

  // Outer ring (physical bezel lip around the printed dial)
  const ringGeo = new THREE.RingGeometry(0.6, 0.66, 64);
  const ringMat = new THREE.MeshLambertMaterial({ color: 0x334155 });
  const ring = new THREE.Mesh(ringGeo, ringMat);
  ring.position.z = 0.021;
  group.add(ring);

  // Progress wedge swept from 12 o'clock clockwise. It is an ANNULUS (inner 0.30, outer 0.58) so
  // the printed ticks and the dark readout hub stay visible under it instead of being covered by a
  // solid pie slice.
  const rInner = 0.3;
  const rOuter = 0.58;
  const a0 = Math.PI / 2; // 12 o'clock
  const a1 = a0 - Math.max(0.001, progress) * Math.PI * 2; // clockwise sweep
  const wedgeShape = new THREE.Shape();
  wedgeShape.moveTo(Math.cos(a0) * rInner, Math.sin(a0) * rInner);
  wedgeShape.lineTo(Math.cos(a0) * rOuter, Math.sin(a0) * rOuter);
  wedgeShape.absarc(0, 0, rOuter, a0, a1, true);
  wedgeShape.lineTo(Math.cos(a1) * rInner, Math.sin(a1) * rInner);
  wedgeShape.absarc(0, 0, rInner, a1, a0, false);
  wedgeShape.closePath();
  const wedgeGeo = new THREE.ExtrudeGeometry(wedgeShape, { depth: 0.04, bevelEnabled: false });
  const wedgeMat = new THREE.MeshLambertMaterial({ color: accent });
  const wedge = new THREE.Mesh(wedgeGeo, wedgeMat);
  wedge.position.z = 0.03;
  wedge.castShadow = true;
  group.add(wedge);

  // Sweep the wedge to progress over the first second (pop-in), then hold.
  let swept = 0;
  const tilt = new THREE.Euler();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      // Pop the wedge in from the centre so it "sweeps up" to `progress`.
      swept = easeOutPop(Math.min(1, localFrame / (fpsSafe * 0.8)));
      wedge.rotation.z = 0; // the shape is already laid out from 12 o'clock
      wedge.scale.set(swept, swept, 1);
      // Slow tilt around the camera-facing yaw so the dial reads as a physical object.
      tilt.set(
        Math.sin((localFrame / fpsSafe) * 0.5) * 0.018,
        yaw + Math.cos((localFrame / fpsSafe) * 0.4) * 0.014,
        0,
      );
      group.rotation.copy(tilt);
      faceTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [faceTex]);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* cash_tube: translucent cylinder filling upward to progress, currency rings */
/* -------------------------------------------------------------------------- */

export function buildCashTube(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  group.position.set(pos[0], pos[1], pos[2]);
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const progress = clampv(spec.progress ?? 0, 0, 1);
  const value = truncate(spec.value, 16);

  // Outer translucent tube
  const tubeGeo = new THREE.CylinderGeometry(0.42, 0.42, 1.1, 32);
  const tubeMat = new THREE.MeshStandardMaterial({
    color: 0xe2e8f0,
    transparent: true,
    opacity: 0.28,
    metalness: 0.25,
    roughness: 0.35,
  });
  const tube = new THREE.Mesh(tubeGeo, tubeMat);
  tube.position.y = 0.05;
  tube.castShadow = true;
  group.add(tube);

  // Filled currency column (rings/discs stacked up to progress)
  const rings: THREE.Mesh[] = [];
  const ringCount = 12;
  const filledH = 0.95 * progress;
  for (let i = 0; i < ringCount; i++) {
    const y = (i / Math.max(1, ringCount - 1)) * 0.95;
    const active = y <= filledH;
    const geo = new THREE.CylinderGeometry(0.4, 0.4, 0.05, 32);
    const mat = new THREE.MeshLambertMaterial({
      color: active ? (accent === ACCENT_DEFAULT ? 0xfacc15 : new THREE.Color(accent).getHex()) : 0xcbd5e1,
      transparent: !active,
      opacity: active ? 0.95 : 0.35,
    });
    const ring = new THREE.Mesh(geo, mat);
    ring.position.y = y;
    ring.receiveShadow = true;
    group.add(ring);
    rings.push(ring);
  }

  // Value readout badge on the camera-facing side of the tube (bold >= 48px).
  const badgeTex = textTexture(
    [
      { text: value, size: HERO_PROP_FONT_MIN * 1.3, color: "#0f172a", y: 0 },
    ],
    512,
    512,
  );
  const badgeMat = new THREE.MeshBasicMaterial({ map: badgeTex, transparent: true });
  const badge = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.24), badgeMat);
  badge.position.set(0, 0.5, 0.43);
  badge.layers.set(NOINK_LAYER);
  group.add(badge);

  const bob = new THREE.Vector3();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      // Fill rises to progress with a spring pop.
      const fill = easeOutPop(Math.min(1, localFrame / (fpsSafe * 0.6))) * progress;
      const filledH = 0.95 * fill;
      rings.forEach((ring, i) => {
        const y = (i / Math.max(1, ringCount - 1)) * 0.95;
        const active = y <= filledH + 0.02;
        const rmat = ring.material as THREE.MeshLambertMaterial;
        rmat.opacity = active ? 0.95 : 0.35;
        rmat.color.setHex(
          active ? (accent === ACCENT_DEFAULT ? 0xfacc15 : new THREE.Color(accent).getHex()) : 0xcbd5e1,
        );
      });
      // Gentle bob.
      bob.set(0, floatY(localFrame, fpsSafe, 0.9, 0.018), 0);
      group.position.set(pos[0] + bob.x, pos[1] + bob.y, pos[2] + bob.z);
      badgeTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [badgeTex]);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* Dispatcher                                                                 */
/* -------------------------------------------------------------------------- */

export function buildHeroProp(spec: HeroPropSpec | null | undefined): HeroProp | null {
  if (!spec) return null;
  switch (spec.type) {
    case "smartphone":
      return buildSmartphone(spec);
    case "document_slab":
      return buildDocumentSlab(spec);
    case "impact_blocks":
      return buildImpactBlocks(spec);
    case "clock_pie":
      return buildClockPie(spec);
    case "cash_tube":
      return buildCashTube(spec);
    default:
      return null;
  }
}
