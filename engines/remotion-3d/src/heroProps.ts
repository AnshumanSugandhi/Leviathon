import * as THREE from "three";
import type { HeroProp, HeroPropSpec } from "./types";

const FPS_FALLBACK = 30;
const INK = "#0b0d14";
const PAPER = "#f8fafc";
const INK_DIM = "#475569";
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

/** Draw multi-line text once onto a CanvasTexture. No per-frame rebuild. */
function textTexture(
  lines: Array<{ text: string; size: number; color: string; y: number }>,
  width: number,
  height: number,
): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = width;
  cv.height = height;
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, width, height);
  g.textBaseline = "middle";
  g.textAlign = "center";
  const cx = width / 2;
  for (const line of lines) {
    g.font = `${line.size}px "Inter", "Arial Black", "Helvetica Neue", sans-serif`;
    g.fillStyle = line.color;
    g.fillText(line.text, cx, line.y);
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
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

export function buildSmartphone(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  group.position.set(pos[0], pos[1], pos[2]);
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const title = truncate(spec.title, 26);
  const value = truncate(spec.value, 24);
  const subtitle = truncate(spec.subtitle, 30);

  // Bezel
  const bezelGeo = new THREE.BoxGeometry(0.27, 0.54, 0.055);
  const bezelMat = new THREE.MeshLambertMaterial({ color: 0x0f172a });
  const bezel = new THREE.Mesh(bezelGeo, bezelMat);
  bezel.position.z = 0.03;
  bezel.castShadow = true;
  bezel.receiveShadow = true;
  group.add(bezel);

  // Glass screen (slightly inset behind the bezel face)
  const screenGeo = new THREE.PlaneGeometry(0.225, 0.455);
  const screenTex = textTexture(
    [
      { text: title, size: 20, color: "#ffffff", y: -90 },
      { text: value, size: 26, color: accent, y: -14 },
      { text: subtitle, size: 14, color: "#cbd5e1", y: 58 },
    ],
    512,
    1024,
  );
  const screenMat = new THREE.MeshBasicMaterial({ map: screenTex, transparent: true });
  const screen = new THREE.Mesh(screenGeo, screenMat);
  screen.position.z = 0.032;
  screen.layers.set(3); // NOINK layer so ink pass skips the glass
  group.add(screen);

  // Rim highlight ring around screen
  const rimGeo = new THREE.RingGeometry(0.122, 0.13, 32);
  const rimMat = new THREE.MeshBasicMaterial({ color: 0x334155, side: THREE.DoubleSide, transparent: true, opacity: 0.5 });
  const rim = new THREE.Mesh(rimGeo, rimMat);
  rim.rotation.x = Math.PI / 2;
  rim.position.z = 0.033;
  group.add(rim);

  const tilt = new THREE.Euler();
  let popIn = 0;

  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      popIn = easeOutPop(Math.min(1, localFrame / (fpsSafe * 0.5)));
      const s = 0.85 + 0.15 * popIn;
      group.scale.set(scale * s, scale * s, scale * s);
      // Subtle pop-in tilt + ongoing gentle float.
      tilt.set(
        Math.sin((localFrame / fpsSafe) * 1.2) * 0.03 * popIn,
        Math.sin((localFrame / fpsSafe) * 0.9 + 1) * 0.025 * popIn,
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

export function buildDocumentSlab(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  group.position.set(pos[0], pos[1], pos[2]);
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const title = truncate(spec.title, 32);
  const value = truncate(spec.value, 28);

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

  // Header + value CanvasTexture on the front face
  const faceTex = textTexture(
    [
      { text: title, size: 42, color: "#0f172a", y: 130 },
      { text: value, size: 56, color: accent, y: -10 },
    ],
    1024,
    768,
  );
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTex });
  const face = new THREE.Mesh(new THREE.PlaneGeometry(1.05, 0.72), faceMat);
  face.position.z = 0.058;
  face.layers.set(3);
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
      // Gentle float + slow tilt.
      group.position.y = pos[1] + floatY(localFrame, fpsSafe, 0.9, 0.025);
      tilt.set(
        Math.sin((localFrame / fpsSafe) * 0.6) * 0.02,
        Math.cos((localFrame / fpsSafe) * 0.45) * 0.015,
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

  // Label texture on the front of the tallest block
  const labelTex = textTexture(
    [
      { text: title, size: 22, color: "#ffffff", y: -22 },
      { text: value, size: 28, color: accent, y: 16 },
    ],
    512,
    512,
  );
  const labelMat = new THREE.MeshBasicMaterial({ map: labelTex, transparent: true });
  const label = new THREE.Mesh(new THREE.PlaneGeometry(blockW * 0.9, blockD * 0.9), labelMat);
  label.rotation.y = Math.PI;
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

export function buildClockPie(spec: HeroPropSpec): HeroProp {
  const group = new THREE.Group();
  const pos = spec.position || [0, 1.35, 1.2];
  const scale = clampv(spec.scale ?? 1, 0.4, 2.5);
  group.position.set(pos[0], pos[1], pos[2]);
  group.scale.set(scale, scale, scale);

  const accent = spec.accent || ACCENT_DEFAULT;
  const progress = clampv(spec.progress ?? 0, 0, 1);
  const title = truncate(spec.title, 18);
  const value = truncate(spec.value, 14);

  // Dial face
  const faceGeo = new THREE.CircleGeometry(0.62, 64);
  const faceMat = new THREE.MeshLambertMaterial({ color: PAPER });
  const face = new THREE.Mesh(faceGeo, faceMat);
  face.position.z = 0.02;
  face.castShadow = true;
  face.receiveShadow = true;
  group.add(face);

  // Outer ring
  const ringGeo = new THREE.RingGeometry(0.6, 0.66, 64);
  const ringMat = new THREE.MeshLambertMaterial({ color: 0x334155 });
  const ring = new THREE.Mesh(ringGeo, ringMat);
  ring.position.z = 0.021;
  group.add(ring);

  // Wedge slice swept from 0 -> progress (12 o'clock start, clockwise)
  const wedgeShape = new THREE.Shape();
  wedgeShape.moveTo(0, 0);
  wedgeShape.lineTo(0, -0.58);
  wedgeShape.absarc(0, 0, 0.58, -Math.PI / 2, -Math.PI / 2 + progress * Math.PI * 2, false);
  wedgeShape.lineTo(0, 0);
  const wedgeGeo = new THREE.ExtrudeGeometry(wedgeShape, { depth: 0.04, bevelEnabled: false });
  const wedgeMat = new THREE.MeshLambertMaterial({ color: accent });
  const wedge = new THREE.Mesh(wedgeGeo, wedgeMat);
  wedge.position.z = 0.03;
  wedge.castShadow = true;
  group.add(wedge);

  // Center readout
  const readoutTex = textTexture(
    [
      { text: value, size: 30, color: "#0f172a", y: 8 },
      { text: title, size: 16, color: INK_DIM, y: 42 },
    ],
    512,
    512,
  );
  const readoutMat = new THREE.MeshBasicMaterial({ map: readoutTex, transparent: true });
  const readout = new THREE.Mesh(new THREE.PlaneGeometry(0.34, 0.34), readoutMat);
  readout.position.z = 0.032;
  readout.layers.set(3);
  group.add(readout);

  // Sweep the wedge to progress over the first second (pop-in), then hold.
  let swept = 0;
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      // Pop the wedge in from the centre so it "sweeps up" to `progress`.
      swept = easeOutPop(Math.min(1, localFrame / (fpsSafe * 0.8)));
      wedge.rotation.z = -Math.PI / 2;
      wedge.scale.set(swept, swept, 1);
      readoutTex.needsUpdate = false;
    },
    dispose(): void {
      disposeGroup(group, [readoutTex]);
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

  // Value readout badge on front of tube
  const badgeTex = textTexture(
    [
      { text: value, size: 24, color: "#0f172a", y: 0 },
    ],
    512,
    256,
  );
  const badgeMat = new THREE.MeshBasicMaterial({ map: badgeTex, transparent: true });
  const badge = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.24), badgeMat);
  badge.position.set(0, 0.5, 0.43);
  badge.rotation.y = Math.PI;
  badge.layers.set(3);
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
