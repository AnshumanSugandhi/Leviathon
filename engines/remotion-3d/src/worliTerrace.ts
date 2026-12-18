import * as THREE from "three";
import { NOINK } from "./ink";
import type { StageArchetypeResult } from "./types";

/**
 * Shared procedural builder for the `metaphor_void` stage: a golden-hour Mumbai rooftop café
 * terrace overlooking the Arabian Sea and the Bandra-Worli Sea Link.
 *
 * Everything is 100% procedural (canvas textures + geometry, zero external image/HDRI assets).
 * Self-lit elements (sky, sea shimmer, bridge, skyline, windows, string bulbs) use
 * `MeshBasicMaterial` / `ShaderMaterial` with `toneMapped: false` and the `NOINK` layer so they
 * keep their exact target palette and never receive ink outlines or tone-map crush.
 *
 * World layout (actor stands at terrace_center = [0, 0, 0], camera at +Z looking toward -Z):
 *   z = -2.35   glass + steel + wood/brass railing
 *   z = -30     twin-pylon cable-stayed Sea Link with curved deck + amber streetlights
 *   z = -69..88 stepped Worli/Mumbai skyline silhouettes with lit window dots
 *   y = -6.5    Arabian Sea plane with golden/coral shimmer strips
 *   z = -420    multi-band twilight sky gradient + low-sun haze + cloud puffs
 */

const SKY_Z = -420;
const SEA_Y = -6.5;
const DECK_Y = -2.15;

function makeRng(seed: number): () => number {
  let state = (seed >>> 0) || 1;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function selfLit(color: string, opts?: { transparent?: boolean; opacity?: number }): THREE.MeshBasicMaterial {
  return new THREE.MeshBasicMaterial({
    color,
    toneMapped: false,
    fog: false,
    ...(opts || {}),
  });
}

function lambert(color: string): THREE.MeshLambertMaterial {
  return new THREE.MeshLambertMaterial({ color });
}

function markNoInk(obj: THREE.Object3D): void {
  obj.layers.set(NOINK);
}

/* -------------------------------------------------------------------------- */
/* Sky: multi-band twilight gradient + low-sun haze + warm cloud puffs        */
/* -------------------------------------------------------------------------- */

function makeTwilightSkyTexture(): THREE.CanvasTexture {
  const W = 1024;
  const H = 1024;
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  const g = cv.getContext("2d")!;

  // Vertical multi-band gradient. The plane spans y = [-140, 220] at z = -420, so the
  // visible horizon sits around v = 0.62 and the top of the 9:16 frame around v = 0.28.
  const grad = g.createLinearGradient(0, 0, 0, H);
  grad.addColorStop(0.0, "#1D2F6F");
  grad.addColorStop(0.18, "#1D2F6F");
  grad.addColorStop(0.30, "#2A357E");
  grad.addColorStop(0.40, "#5A3F9A");
  grad.addColorStop(0.47, "#9D50BB");
  grad.addColorStop(0.555, "#F9A86C");
  grad.addColorStop(0.615, "#FF7E5F");
  grad.addColorStop(0.69, "#FF9370");
  grad.addColorStop(1.0, "#FFB287");
  g.fillStyle = grad;
  g.fillRect(0, 0, W, H);

  // Low-sun horizon glow (right of centre, behind Kabir's shoulder) + warm horizon haze.
  const sx = W * 0.585;
  const sy = H * 0.605;
  const glow = g.createRadialGradient(sx, sy, 0, sx, sy, W * 0.34);
  glow.addColorStop(0.0, "rgba(255, 238, 196, 0.95)");
  glow.addColorStop(0.16, "rgba(255, 208, 140, 0.72)");
  glow.addColorStop(0.44, "rgba(255, 150, 104, 0.34)");
  glow.addColorStop(1.0, "rgba(255, 126, 95, 0)");
  g.fillStyle = glow;
  g.fillRect(0, 0, W, H);

  const haze = g.createLinearGradient(0, H * 0.50, 0, H * 0.70);
  haze.addColorStop(0.0, "rgba(255, 196, 140, 0)");
  haze.addColorStop(0.55, "rgba(255, 196, 140, 0.22)");
  haze.addColorStop(0.82, "rgba(255, 168, 126, 0.30)");
  haze.addColorStop(1.0, "rgba(255, 168, 126, 0)");
  g.fillStyle = haze;
  g.fillRect(0, H * 0.48, W, H * 0.24);

  // Warm tinted procedural cloud puffs (soft stacked ellipses, deterministic).
  const rng = makeRng(4021);
  const cloudPalette = [
    "rgba(255, 198, 160, 0.42)",
    "rgba(247, 160, 145, 0.38)",
    "rgba(217, 138, 176, 0.30)",
    "rgba(255, 214, 178, 0.34)",
  ];
  for (let c = 0; c < 11; c++) {
    const cx = W * (0.20 + rng() * 0.62);
    const cy = H * (0.30 + rng() * 0.22);
    const size = W * (0.055 + rng() * 0.065);
    const color = cloudPalette[Math.floor(rng() * cloudPalette.length)];
    const puffs = 3 + Math.floor(rng() * 3);
    for (let p = 0; p < puffs; p++) {
      const ox = (rng() - 0.5) * size * 2.2;
      const oy = (rng() - 0.5) * size * 0.55;
      const rx = size * (0.65 + rng() * 0.65);
      const ry = size * (0.22 + rng() * 0.2);
      const cg = g.createRadialGradient(cx + ox, cy + oy, 0, cx + ox, cy + oy, rx);
      cg.addColorStop(0.0, color);
      cg.addColorStop(0.55, color.replace(/0\.\d+\)/, "0.16)"));
      cg.addColorStop(1.0, "rgba(255, 200, 170, 0)");
      g.save();
      g.translate(cx + ox, cy + oy);
      g.scale(1, ry / Math.max(1, rx));
      g.translate(-(cx + ox), -(cy + oy));
      g.fillStyle = cg;
      g.beginPath();
      g.arc(cx + ox, cy + oy, rx, 0, Math.PI * 2);
      g.fill();
      g.restore();
    }
  }

  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function buildSky(root: THREE.Group): THREE.Texture {
  const tex = makeTwilightSkyTexture();
  const mat = new THREE.MeshBasicMaterial({
    map: tex,
    toneMapped: false,
    fog: false,
    depthWrite: false,
  });
  const sky = new THREE.Mesh(new THREE.PlaneGeometry(300, 360), mat);
  sky.position.set(0, 40, SKY_Z);
  sky.renderOrder = -100;
  sky.frustumCulled = false;
  markNoInk(sky);
  root.add(sky);
  return tex;
}

/* -------------------------------------------------------------------------- */
/* Sea: deep teal-indigo plane + golden/amber/coral shimmer strips            */
/* -------------------------------------------------------------------------- */

type ShimmerEntry = {
  mesh: THREE.Mesh;
  baseW: number;
  baseD: number;
  phase: number;
  speed: number;
};

function buildSea(root: THREE.Group): { strips: ShimmerEntry[]; textures: THREE.Texture[] } {
  const seaMat = selfLit("#12395f");
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(700, 620), seaMat);
  sea.rotation.x = -Math.PI / 2;
  sea.position.set(0, SEA_Y, -312);
  markNoInk(sea);
  root.add(sea);

  const stripGeo = new THREE.PlaneGeometry(1, 1);
  const stripMats = [
    selfLit("#ffd27a", { transparent: true, opacity: 0.82 }),
    selfLit("#ffb24d", { transparent: true, opacity: 0.8 }),
    selfLit("#ff8e6e", { transparent: true, opacity: 0.74 }),
    selfLit("#ffc48a", { transparent: true, opacity: 0.78 }),
  ];
  stripMats.forEach((m) => {
    m.depthWrite = false;
  });

  const rng = makeRng(1337);
  const strips: ShimmerEntry[] = [];
  const tanHalfH = Math.tan(THREE.MathUtils.degToRad(11.55));
  const total = 46;
  for (let i = 0; i < total; i++) {
    const t = i / total;
    const z = -25 - Math.pow(t, 1.22) * 236;
    const visibleHalf = Math.abs(z + 7) * tanHalfH;
    const inSunColumn = i < 22;
    let x: number;
    if (inSunColumn) {
      const colW = 1.4 + t * 3.4;
      x = 2.4 + (rng() - 0.5) * colW;
    } else {
      x = (rng() * 2 - 1) * Math.min(visibleHalf * 0.95, 20);
    }
    const w = 0.9 + rng() * (2.2 + t * 6.8);
    const d = 0.11 + rng() * 0.26 + t * 0.2;
    const mat = stripMats[Math.floor(rng() * stripMats.length)];
    const mesh = new THREE.Mesh(stripGeo, mat);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(x, SEA_Y + 0.03 + i * 0.0005, z);
    mesh.scale.set(w, d, 1);
    markNoInk(mesh);
    root.add(mesh);
    strips.push({
      mesh,
      baseW: w,
      baseD: d,
      phase: rng() * Math.PI * 2,
      speed: 0.7 + rng() * 1.1,
    });
  }

  return { strips, textures: [] };
}

/* -------------------------------------------------------------------------- */
/* Shared geometry helpers                                                    */
/* -------------------------------------------------------------------------- */

const UP = new THREE.Vector3(0, 1, 0);

function addStrut(
  parent: THREE.Object3D,
  unitBox: THREE.BufferGeometry,
  mat: THREE.Material,
  a: THREE.Vector3,
  b: THREE.Vector3,
  thickness: number,
  thicknessZ = thickness,
): THREE.Mesh {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = Math.max(0.001, dir.length());
  const mesh = new THREE.Mesh(unitBox, mat);
  mesh.position.copy(a).add(b).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(UP, dir.normalize());
  mesh.scale.set(thickness, len, thicknessZ);
  markNoInk(mesh);
  parent.add(mesh);
  return mesh;
}

function addDotCloud(
  parent: THREE.Object3D,
  positions: Array<[number, number, number]>,
  color: string,
  radius: number,
): void {
  if (positions.length === 0) return;
  const geo = new THREE.SphereGeometry(radius, 6, 4);
  const mat = selfLit(color);
  const inst = new THREE.InstancedMesh(geo, mat, positions.length);
  const m = new THREE.Matrix4();
  positions.forEach((p, i) => {
    m.makeTranslation(p[0], p[1], p[2]);
    inst.setMatrixAt(i, m);
  });
  inst.instanceMatrix.needsUpdate = true;
  inst.frustumCulled = false;
  markNoInk(inst);
  parent.add(inst);
}

/* -------------------------------------------------------------------------- */
/* Bandra-Worli Sea Link: twin A-frame pylons + fanned cables + curved deck   */
/* -------------------------------------------------------------------------- */

const deckCurveZ = (x: number): number => -30 - 0.032 * x * x;

function buildSeaLink(root: THREE.Group, unitBox: THREE.BufferGeometry): void {
  const bridge = new THREE.Group();
  bridge.name = "sea_link";

  const deckMat = selfLit("#3b4f73");
  const deckEdgeMat = selfLit("#8ea4c8");
  const pylonMat = selfLit("#c4afab");
  const pylonShadeMat = selfLit("#8e8198");
  const cableMat = selfLit("#ffe2b0", { transparent: true, opacity: 0.86 });

  // Curved deck running across the frame behind Kabir.
  const halfSpan = 16.5;
  const segCount = 15;
  const step = (halfSpan * 2) / segCount;
  for (let i = 0; i < segCount; i++) {
    const x0 = -halfSpan + i * step;
    const x1 = x0 + step;
    const xc = (x0 + x1) / 2;
    const z0 = deckCurveZ(x0);
    const z1 = deckCurveZ(x1);
    const zc = (z0 + z1) / 2;
    const yaw = Math.atan2(-(z1 - z0), x1 - x0);

    const deck = new THREE.Mesh(unitBox, deckMat);
    deck.position.set(xc, DECK_Y, zc);
    deck.rotation.y = yaw;
    deck.scale.set(step + 0.1, 0.52, 2.9);
    markNoInk(deck);
    bridge.add(deck);

    const rail = new THREE.Mesh(unitBox, deckEdgeMat);
    rail.position.set(xc, DECK_Y + 0.31, zc);
    rail.rotation.y = yaw;
    rail.scale.set(step + 0.06, 0.09, 3.02);
    markNoInk(rail);
    bridge.add(rail);
  }

  // Twin cable-stayed A-frame / diamond pylons.
  const pylonXs = [-3.6, 4.0];
  const cableOffsets = [1.5, 2.6, 3.8, 5.1, 6.5];
  for (const px of pylonXs) {
    const pz = deckCurveZ(px);
    const baseY = -6.4;
    const shoulderY = 2.3;
    const topY = 5.9;
    const baseHalf = 1.35;
    const neckHalf = 0.22;

    // Inclined legs (A-frame / diamond base) and upper converging mast.
    addStrut(bridge, unitBox, pylonMat, new THREE.Vector3(px - baseHalf, baseY, pz), new THREE.Vector3(px - neckHalf, shoulderY, pz), 0.42);
    addStrut(bridge, unitBox, pylonMat, new THREE.Vector3(px + baseHalf, baseY, pz), new THREE.Vector3(px + neckHalf, shoulderY, pz), 0.42);
    addStrut(bridge, unitBox, pylonMat, new THREE.Vector3(px - neckHalf, shoulderY, pz), new THREE.Vector3(px - 0.08, topY, pz), 0.34);
    addStrut(bridge, unitBox, pylonShadeMat, new THREE.Vector3(px + neckHalf, shoulderY, pz), new THREE.Vector3(px + 0.08, topY, pz), 0.34);

    // Diamond cross beams.
    addStrut(bridge, unitBox, pylonMat, new THREE.Vector3(px - 0.98, -0.9, pz), new THREE.Vector3(px + 0.98, -0.9, pz), 0.3);
    addStrut(bridge, unitBox, pylonMat, new THREE.Vector3(px - 0.45, 1.25, pz), new THREE.Vector3(px + 0.45, 1.25, pz), 0.28);
    addStrut(bridge, unitBox, pylonShadeMat, new THREE.Vector3(px, baseY, pz), new THREE.Vector3(px, DECK_Y - 0.2, pz), 0.9);

    // Fanned stay cables from the upper mast down to both deck spans.
    for (const side of [-1, 1]) {
      cableOffsets.forEach((off, j) => {
        const ax = px + side * off;
        const az = deckCurveZ(ax);
        const mastY = topY - 0.35 - j * 0.47;
        const mastX = px + side * (0.09 + j * 0.012);
        addStrut(
          bridge,
          unitBox,
          cableMat,
          new THREE.Vector3(mastX, mastY, pz),
          new THREE.Vector3(ax, DECK_Y + 0.35, az),
          0.042,
        );
      });
    }
  }

  // Amber streetlight dots along both deck edges + warm beacons on the pylon tips.
  const streetDots: Array<[number, number, number]> = [];
  for (let x = -15; x <= 15; x += 1.35) {
    const z = deckCurveZ(x);
    streetDots.push([x, DECK_Y + 0.64, z + 1.28]);
    streetDots.push([x, DECK_Y + 0.64, z - 1.28]);
  }
  addDotCloud(bridge, streetDots, "#ffb54d", 0.055);
  addDotCloud(
    bridge,
    pylonXs.map((px) => [px, 6.05, deckCurveZ(px)] as [number, number, number]),
    "#ff8a5c",
    0.085,
  );

  root.add(bridge);
}

/* -------------------------------------------------------------------------- */
/* Skyline: stepped Worli/Mumbai high-rises + warm/cyan window dots           */
/* -------------------------------------------------------------------------- */

type TowerSpec = {
  x: number;
  z: number;
  w: number;
  h: number;
  d: number;
  col: string;
};

const TOWERS: TowerSpec[] = [
  { x: -41, z: -88, w: 6.0, h: 10.0, d: 4.0, col: "#231e49" },
  { x: -34, z: -86, w: 6.0, h: 13.0, d: 4.0, col: "#241f4c" },
  { x: -27, z: -80, w: 5.5, h: 11.0, d: 4.0, col: "#2b2559" },
  { x: -21, z: -75, w: 6.0, h: 15.0, d: 4.5, col: "#2f2862" },
  { x: -15.5, z: -82, w: 5.5, h: 12.0, d: 4.0, col: "#262151" },
  { x: -10.5, z: -70, w: 6.0, h: 17.0, d: 5.0, col: "#332b68" },
  { x: -5.2, z: -78, w: 5.0, h: 11.5, d: 4.0, col: "#2a2456" },
  { x: 0.4, z: -72, w: 5.5, h: 14.0, d: 4.5, col: "#2e275d" },
  { x: 6.2, z: -69, w: 5.5, h: 16.5, d: 4.5, col: "#352c6b" },
  { x: 11.5, z: -78, w: 6.0, h: 12.5, d: 4.0, col: "#292354" },
  { x: 17.0, z: -74, w: 5.5, h: 15.0, d: 4.5, col: "#2c265b" },
  { x: 23.0, z: -82, w: 6.0, h: 10.0, d: 4.0, col: "#241f4c" },
  { x: 29.0, z: -77, w: 5.5, h: 13.5, d: 4.0, col: "#2e2760" },
  { x: 38.0, z: -86, w: 6.0, h: 11.0, d: 4.0, col: "#262150" },
];

function buildSkyline(root: THREE.Group, unitBox: THREE.BufferGeometry): void {
  const skyline = new THREE.Group();
  skyline.name = "worli_skyline";
  const goldWins: Array<[number, number, number]> = [];
  const amberWins: Array<[number, number, number]> = [];
  const cyanWins: Array<[number, number, number]> = [];
  const rng = makeRng(20261218);
  const baseY = SEA_Y;

  for (const t of TOWERS) {
    const bodyMat = selfLit(t.col);
    const topY = baseY + t.h;

    const body = new THREE.Mesh(unitBox, bodyMat);
    body.position.set(t.x, baseY + t.h / 2, t.z);
    body.scale.set(t.w, t.h, t.d);
    markNoInk(body);
    skyline.add(body);

    // Stepped setback crown.
    const crownH = Math.min(2.4, Math.max(1.0, t.h * 0.14));
    const crown = new THREE.Mesh(unitBox, bodyMat);
    crown.position.set(t.x, topY + crownH / 2 - 0.02, t.z);
    crown.scale.set(t.w * 0.62, crownH, t.d * 0.72);
    markNoInk(crown);
    skyline.add(crown);

    const cap = new THREE.Mesh(unitBox, bodyMat);
    cap.position.set(t.x, topY + crownH + 0.35, t.z);
    cap.scale.set(t.w * 0.3, 0.9, t.d * 0.36);
    markNoInk(cap);
    skyline.add(cap);

    // Lit window grid on the front (+Z) face.
    const faceZ = t.z + t.d / 2 + 0.07;
    const cols = Math.max(2, Math.floor((t.w - 0.8) / 0.62));
    const rows = Math.max(3, Math.floor((t.h - 1.8) / 0.78));
    const xStart = t.x - ((cols - 1) * 0.62) / 2;
    const yStart = baseY + 1.0;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (rng() < 0.44) continue;
        const pos: [number, number, number] = [
          xStart + c * 0.62 + (rng() - 0.5) * 0.03,
          yStart + r * 0.78,
          faceZ,
        ];
        const kind = rng();
        if (kind < 0.58) goldWins.push(pos);
        else if (kind < 0.82) amberWins.push(pos);
        else cyanWins.push(pos);
      }
    }
  }

  const addWindows = (positions: Array<[number, number, number]>, color: string) => {
    if (positions.length === 0) return;
    const geo = new THREE.PlaneGeometry(0.17, 0.25);
    const mat = selfLit(color);
    const inst = new THREE.InstancedMesh(geo, mat, positions.length);
    const m = new THREE.Matrix4();
    positions.forEach((p, i) => {
      m.makeTranslation(p[0], p[1], p[2]);
      inst.setMatrixAt(i, m);
    });
    inst.instanceMatrix.needsUpdate = true;
    inst.frustumCulled = false;
    markNoInk(inst);
    skyline.add(inst);
  };
  addWindows(goldWins, "#ffd37a");
  addWindows(amberWins, "#ffb24d");
  addWindows(cyanWins, "#9ee6ff");

  root.add(skyline);
}

/* -------------------------------------------------------------------------- */
/* Terrace: tiled floor, railing, table + chai + lamp, planter, string lights */
/* -------------------------------------------------------------------------- */

function makeTileTexture(): THREE.CanvasTexture {
  const S = 512;
  const cv = document.createElement("canvas");
  cv.width = S;
  cv.height = S;
  const g = cv.getContext("2d")!;
  g.fillStyle = "#2a2322";
  g.fillRect(0, 0, S, S);

  const cells = 4;
  const cell = S / cells;
  const palette = ["#b65c45", "#a6513c", "#4c5768", "#434d5e", "#a95843", "#4a5566"];
  const rng = makeRng(9001);
  for (let r = 0; r < cells; r++) {
    for (let c = 0; c < cells; c++) {
      const idx = (r * cells + c) % palette.length;
      const col = palette[idx];
      const x = c * cell + 4;
      const y = r * cell + 4;
      const w = cell - 8;
      const h = cell - 8;
      g.fillStyle = col;
      g.fillRect(x, y, w, h);
      // Subtle tile highlight / wear so the floor reads as hand-laid terracotta + slate.
      g.fillStyle = "rgba(255, 255, 255, 0.08)";
      g.fillRect(x, y, w, 4);
      g.fillStyle = "rgba(0, 0, 0, 0.10)";
      g.fillRect(x, y + h - 4, w, 4);
      for (let i = 0; i < 14; i++) {
        g.fillStyle = rng() > 0.5 ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.06)";
        g.fillRect(x + rng() * (w - 6), y + rng() * (h - 6), 4, 4);
      }
    }
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 4);
  tex.needsUpdate = true;
  return tex;
}

type BulbEntry = {
  mesh: THREE.Mesh;
  baseScale: number;
  phase: number;
};

function buildTerrace(root: THREE.Group, unitBox: THREE.BufferGeometry): {
  bulbs: BulbEntry[];
  textures: THREE.Texture[];
} {
  const terrace = new THREE.Group();
  terrace.name = "rooftop_terrace";
  const textures: THREE.Texture[] = [];

  // --- Terracotta / slate tiled floor with grout lines ---
  const tileTex = makeTileTexture();
  textures.push(tileTex);
  const floorMat = new THREE.MeshLambertMaterial({ map: tileTex, color: "#ffffff" });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(11.4, 11.4), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0, 0, 3.0); // covers z = -2.7 .. +8.7; back edge just behind railing
  floor.receiveShadow = true;
  terrace.add(floor);

  // Low slate curb under the railing.
  const slateMat = lambert("#3d4656");
  const curb = new THREE.Mesh(unitBox, slateMat);
  curb.position.set(0, 0.11, -2.42);
  curb.scale.set(11.4, 0.22, 0.36);
  curb.receiveShadow = true;
  terrace.add(curb);

  // --- Glass + dark steel railing with wood/brass handrail behind Kabir ---
  const steelMat = lambert("#1e2430");
  const woodMat = lambert("#8a5634");
  const glassMat = selfLit("#bfe6f2", { transparent: true, opacity: 0.16 });
  glassMat.depthWrite = false;
  glassMat.side = THREE.DoubleSide;

  const railZ = -2.35;
  const postXs = [-4.65, -3.1, -1.55, 0, 1.55, 3.1, 4.65];
  const postH = 1.04;
  for (const x of postXs) {
    const post = new THREE.Mesh(unitBox, steelMat);
    post.position.set(x, 0.06 + postH / 2, railZ);
    post.scale.set(0.07, postH, 0.07);
    post.castShadow = true;
    terrace.add(post);
  }
  // Glass panels between the posts.
  for (let i = 0; i < postXs.length - 1; i++) {
    const x0 = postXs[i];
    const x1 = postXs[i + 1];
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0 - 0.08, 0.88), glassMat);
    panel.position.set((x0 + x1) / 2, 0.58, railZ);
    markNoInk(panel);
    terrace.add(panel);
  }
  // Warm wood handrail + thin brass cap strip.
  const handrail = new THREE.Mesh(unitBox, woodMat);
  handrail.position.set(0, 1.12, railZ);
  handrail.scale.set(9.5, 0.1, 0.14);
  handrail.castShadow = true;
  terrace.add(handrail);
  const brassMat = selfLit("#e0b36a");
  const brassCap = new THREE.Mesh(unitBox, brassMat);
  brassCap.position.set(0, 1.185, railZ);
  brassCap.scale.set(9.52, 0.028, 0.08);
  markNoInk(brassCap);
  terrace.add(brassCap);

  // Short side returns for depth in wider shots.
  for (const side of [-1, 1]) {
    const sx = side * 4.65;
    const sideRail = new THREE.Mesh(unitBox, woodMat);
    sideRail.position.set(sx, 1.12, railZ + 1.35);
    sideRail.rotation.y = Math.PI / 2;
    sideRail.scale.set(2.7, 0.1, 0.14);
    terrace.add(sideRail);
    const sidePost = new THREE.Mesh(unitBox, steelMat);
    sidePost.position.set(sx, 0.06 + postH / 2, railZ + 2.7);
    sidePost.scale.set(0.07, postH, 0.07);
    terrace.add(sidePost);
    const sideGlass = new THREE.Mesh(new THREE.PlaneGeometry(2.62, 0.88), glassMat);
    sideGlass.position.set(sx, 0.58, railZ + 1.35);
    sideGlass.rotation.y = Math.PI / 2;
    markNoInk(sideGlass);
    terrace.add(sideGlass);
  }

  // --- Café table + chai cup + tiny warm lamp (screen right of Kabir) ---
  const table = new THREE.Group();
  table.position.set(0.95, 0, -1.0);
  const tableTop = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.055, 20), woodMat);
  tableTop.position.y = 0.74;
  tableTop.castShadow = true;
  tableTop.receiveShadow = true;
  table.add(tableTop);
  const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.075, 0.7, 12), steelMat);
  pedestal.position.y = 0.37;
  table.add(pedestal);
  const tableBase = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.32, 0.045, 16), steelMat);
  tableBase.position.y = 0.025;
  table.add(tableBase);

  // Chai / coffee cup on saucer.
  const cupMat = lambert("#f2e6d0");
  const saucer = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.11, 0.016, 16), cupMat);
  saucer.position.set(0.14, 0.776, 0.1);
  table.add(saucer);
  const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.052, 0.115, 16), cupMat);
  cup.position.set(0.14, 0.845, 0.1);
  cup.castShadow = true;
  table.add(cup);
  const chai = new THREE.Mesh(new THREE.CircleGeometry(0.052, 16), lambert("#7a3f1d"));
  chai.rotation.x = -Math.PI / 2;
  chai.position.set(0.14, 0.904, 0.1);
  table.add(chai);

  // Tiny warm table lamp.
  const lampBase = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.075, 0.035, 12), steelMat);
  lampBase.position.set(-0.18, 0.785, 0.05);
  table.add(lampBase);
  const lampStem = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.02, 0.16, 8), brassMat);
  lampStem.position.set(-0.18, 0.875, 0.05);
  table.add(lampStem);
  const lampShade = new THREE.Mesh(
    new THREE.CylinderGeometry(0.075, 0.13, 0.16, 14),
    selfLit("#ffd8a0"),
  );
  lampShade.position.set(-0.18, 1.0, 0.05);
  markNoInk(lampShade);
  table.add(lampShade);
  const lampLight = new THREE.PointLight(0xffc47a, 1.5, 4.5, 2);
  lampLight.position.set(-0.18, 1.05, 0.12);
  table.add(lampLight);
  terrace.add(table);

  // --- Potted planter opposite (screen left, near the railing) ---
  const planter = new THREE.Group();
  planter.position.set(-1.15, 0, -1.9);
  const potMat = lambert("#b85c42");
  const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.25, 0.5, 16), potMat);
  pot.position.y = 0.25;
  pot.castShadow = true;
  planter.add(pot);
  const rim = new THREE.Mesh(new THREE.CylinderGeometry(0.37, 0.36, 0.07, 16), lambert("#c96a4f"));
  rim.position.y = 0.5;
  planter.add(rim);
  const soil = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.02, 16), lambert("#3a2a22"));
  soil.position.y = 0.515;
  planter.add(soil);

  const leafMats = [lambert("#2f7d58"), lambert("#3c9a6b"), lambert("#25684a")];
  const leafRng = makeRng(771);
  for (let i = 0; i < 7; i++) {
    const r = 0.24 + leafRng() * 0.14;
    const blob = new THREE.Mesh(
      new THREE.IcosahedronGeometry(r, 0),
      leafMats[i % leafMats.length],
    );
    blob.position.set(
      (leafRng() - 0.5) * 0.42,
      0.78 + leafRng() * 0.58,
      (leafRng() - 0.5) * 0.34,
    );
    blob.rotation.set(leafRng() * 3, leafRng() * 3, leafRng() * 3);
    blob.castShadow = true;
    planter.add(blob);
  }
  terrace.add(planter);

  // --- Draped warm string-light bulbs near the upper corners (below TopCard safe zone) ---
  const poleMat = lambert("#262d3a");
  const poleXs = [-2.9, 2.9];
  for (const x of poleXs) {
    const pole = new THREE.Mesh(unitBox, poleMat);
    pole.position.set(x, 0.06 + 3.05 / 2, railZ + 0.08);
    pole.scale.set(0.07, 3.05, 0.07);
    terrace.add(pole);
  }

  const bulbGeo = new THREE.SphereGeometry(0.046, 6, 5);
  const bulbMats = [selfLit("#ffd58a"), selfLit("#ffb35c"), selfLit("#ffe0a8")];
  const bulbs: BulbEntry[] = [];
  const wireMat = new THREE.LineBasicMaterial({
    color: "#2a1d1a",
    toneMapped: false,
    fog: false,
    transparent: true,
    opacity: 0.85,
  });

  const addSwag = (
    a: THREE.Vector3,
    b: THREE.Vector3,
    sag: number,
    bulbEvery: number,
    phaseOffset: number,
  ) => {
    const points: THREE.Vector3[] = [];
    const segments = 28;
    for (let i = 0; i <= segments; i++) {
      const t = i / segments;
      const p = new THREE.Vector3().lerpVectors(a, b, t);
      p.y -= sag * 4 * t * (1 - t);
      points.push(p);
    }
    const wireGeo = new THREE.BufferGeometry().setFromPoints(points);
    const wire = new THREE.Line(wireGeo, wireMat);
    markNoInk(wire);
    terrace.add(wire);

    const len = a.distanceTo(b);
    const count = Math.max(2, Math.floor(len / bulbEvery));
    for (let i = 1; i < count; i++) {
      const t = i / count;
      const p = new THREE.Vector3().lerpVectors(a, b, t);
      p.y -= sag * 4 * t * (1 - t) + 0.055;
      const bulb = new THREE.Mesh(bulbGeo, bulbMats[i % bulbMats.length]);
      bulb.position.copy(p);
      bulb.scale.setScalar(1);
      markNoInk(bulb);
      terrace.add(bulb);
      bulbs.push({
        mesh: bulb,
        baseScale: 1,
        phase: phaseOffset + i * 0.7,
      });
    }
  };

  const topLeft = new THREE.Vector3(-2.9, 3.02, railZ + 0.08);
  const topRight = new THREE.Vector3(2.9, 3.02, railZ + 0.08);
  addSwag(topLeft, topRight, 0.55, 0.27, 0.0);
  addSwag(topLeft, new THREE.Vector3(-5.2, 1.85, railZ + 0.2), 0.28, 0.3, 1.3);
  addSwag(topRight, new THREE.Vector3(5.2, 1.85, railZ + 0.2), 0.28, 0.3, 2.1);

  // Soft warm fill from the string lights (keeps the terrace lively at golden hour).
  const swagLightL = new THREE.PointLight(0xffc27a, 2.1, 8, 2);
  swagLightL.position.set(-1.6, 2.55, -1.55);
  terrace.add(swagLightL);
  const swagLightR = new THREE.PointLight(0xffb86e, 1.8, 8, 2);
  swagLightR.position.set(1.6, 2.55, -1.55);
  terrace.add(swagLightR);

  root.add(terrace);
  return { bulbs, textures };
}

/* -------------------------------------------------------------------------- */
/* Dispose                                                                    */
/* -------------------------------------------------------------------------- */

function disposeTree(root: THREE.Group, extraTextures: THREE.Texture[]): void {
  const geos = new Set<THREE.BufferGeometry>();
  const mats = new Set<THREE.Material>();
  const texs = new Set<THREE.Texture>(extraTextures);
  const collectMat = (mat: THREE.Material) => {
    mats.add(mat);
    const m = mat as THREE.Material & {
      map?: THREE.Texture | null;
      alphaMap?: THREE.Texture | null;
      emissiveMap?: THREE.Texture | null;
      bumpMap?: THREE.Texture | null;
      normalMap?: THREE.Texture | null;
    };
    if (m.map) texs.add(m.map);
    if (m.alphaMap) texs.add(m.alphaMap);
    if (m.emissiveMap) texs.add(m.emissiveMap);
    if (m.bumpMap) texs.add(m.bumpMap);
    if (m.normalMap) texs.add(m.normalMap);
  };
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      if (mesh.geometry) geos.add(mesh.geometry);
      const mat = mesh.material;
      if (Array.isArray(mat)) mat.forEach(collectMat);
      else if (mat) collectMat(mat);
    }
    const line = obj as THREE.Line;
    if (line.isLine) {
      if (line.geometry) geos.add(line.geometry);
      if (line.material) {
        if (Array.isArray(line.material)) line.material.forEach(collectMat);
        else collectMat(line.material);
      }
    }
  });
  geos.forEach((g) => g.dispose());
  mats.forEach((m) => m.dispose());
  texs.forEach((t) => t.dispose());
  root.clear();
  root.removeFromParent();
}

/* -------------------------------------------------------------------------- */
/* Public builder                                                             */
/* -------------------------------------------------------------------------- */

export function buildWorliRooftopTerrace(): StageArchetypeResult {
  const group = new THREE.Group();
  group.name = "worli_rooftop_terrace";
  const unitBox = new THREE.BoxGeometry(1, 1, 1);

  const textures: THREE.Texture[] = [];
  textures.push(buildSky(group));
  const sea = buildSea(group);
  textures.push(...sea.textures);
  buildSeaLink(group, unitBox);
  buildSkyline(group, unitBox);
  const terrace = buildTerrace(group, unitBox);
  textures.push(...terrace.textures);

  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || 30;
      const t = localFrame / fpsSafe;

      // Sea shimmer strips breathe gently in width.
      for (const s of sea.strips) {
        const pulse = 0.82 + 0.18 * Math.sin(t * s.speed + s.phase);
        s.mesh.scale.x = s.baseW * pulse;
        s.mesh.scale.y = s.baseD * (0.9 + 0.1 * Math.cos(t * s.speed * 0.8 + s.phase));
      }

      // Warm string-light bulbs twinkle subtly.
      for (const b of terrace.bulbs) {
        const k = 0.86 + 0.18 * Math.sin(t * 2.3 + b.phase);
        b.mesh.scale.setScalar(b.baseScale * k);
      }
    },
    dispose(): void {
      disposeTree(group, textures);
    },
  };
}
