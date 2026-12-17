import * as THREE from "three";
import type { StageArchetype, StageConfig, StagePalette, StageArchetypeResult } from "./types";

const FPS_FALLBACK = 30;
const TWO_PI = Math.PI * 2;

function clampv(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function truncate(s: string | undefined, max: number): string {
  const t = String(s || "");
  return t.length > max ? t.slice(0, max - 1).trimEnd() + "\u2026" : t;
}

/** Dispose every geometry, material and CanvasTexture created for a stage group. */
function disposeGroup(group: THREE.Group, extraTextures: THREE.Texture[] = []): void {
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
/* Palette definitions                                                        */
/* -------------------------------------------------------------------------- */

type PaletteEntry = {
  wall: string;
  floor: string;
  trim: string;
  accent: string;
  ceiling: string;
};

const PALETTES: Record<StagePalette, PaletteEntry> = {
  // Bright daytime office: warm wood planks, cream walls, sunlit window.
  office: {
    wall: "#e8e3d8",
    floor: "#c79a63",
    trim: "#8f7b5c",
    accent: "#3b82f6",
    ceiling: "#f2ede2",
  },
  // Moody lamp-lit office: deeper slate/charcoal walls, dark wood, amber accents.
  office_evening: {
    wall: "#232a36",
    floor: "#43332a",
    trim: "#141a24",
    accent: "#f5a04a",
    ceiling: "#171c25",
  },
  courtroom: {
    wall: "#f2f0e8",
    floor: "#c9b18a",
    trim: "#5b4a3a",
    accent: "#1e293b",
    ceiling: "#f7f3ea",
  },
  cafe: {
    wall: "#d9cbb5",
    floor: "#a8743f",
    trim: "#4a2f1c",
    accent: "#f97316",
    ceiling: "#eadcc6",
  },
  home: {
    wall: "#eef2f7",
    floor: "#c6b8a6",
    trim: "#6e7a87",
    accent: "#22c55e",
    ceiling: "#f6f9fc",
  },
  dark_thriller: {
    wall: "#2a2633",
    floor: "#1b1823",
    trim: "#4a4552",
    accent: "#facc15",
    ceiling: "#1d1a24",
  },
  golden: {
    wall: "#e9d8b5",
    floor: "#c9a866",
    trim: "#7a5a33",
    accent: "#f59e0b",
    ceiling: "#f4e6c8",
  },
};

/**
 * Resolve the effective palette id for a stage config.
 *
 * The office palette carries a Day / Evening mood: `palette: "office"` + `mood: "evening"`
 * (or `palette: "office_evening"`) resolves to the lamp-lit dressing, so a single 1-click
 * toggle on the job can flip the whole look without rewriting every shot.
 */
function resolvePaletteId(cfg: StageConfig): StagePalette {
  const declared = String(cfg.palette || "").trim().toLowerCase();
  const mood = String(cfg.mood || "").trim().toLowerCase();
  if (declared === "office" || declared === "") {
    return mood === "evening" ? "office_evening" : "office";
  }
  if (declared === "office_evening") {
    return mood === "day" ? "office" : "office_evening";
  }
  return (declared in PALETTES ? declared : "office") as StagePalette;
}

function isEveningOffice(cfg: StageConfig): boolean {
  return resolvePaletteId(cfg) === "office_evening";
}

function paletteFor(cfg: StageConfig): PaletteEntry {
  const base = PALETTES[resolvePaletteId(cfg)] || PALETTES.office;
  return {
    wall: base.wall,
    floor: base.floor,
    trim: cfg.accent ? cfg.accent : base.trim,
    accent: cfg.accent || base.accent,
    ceiling: base.ceiling,
  };
}

/* -------------------------------------------------------------------------- */
/* Shared material helpers                                                    */
/* -------------------------------------------------------------------------- */

function lam(color: string): THREE.MeshLambertMaterial {
  return new THREE.MeshLambertMaterial({ color });
}

function basic(color: string, opts?: { transparent?: boolean; opacity?: number }): THREE.MeshBasicMaterial {
  return new THREE.MeshBasicMaterial({ color, ...(opts || {}) });
}

/** Draw a single-line sign onto a CanvasTexture once (baked at build time). */
function signTexture(text: string, width = 512, height = 256): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = width;
  cv.height = height;
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, width, height);
  const clean = truncate(text, 40);
  if (!clean) {
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  }
  g.fillStyle = "#111827";
  g.fillRect(0, 0, width, height);
  g.fillStyle = "#facc15";
  g.font = `bold ${Math.round(height * 0.5)}px "Inter", "Arial Black", "Helvetica Neue", sans-serif`;
  g.textBaseline = "middle";
  g.textAlign = "center";
  g.fillText(clean, width / 2, height / 2);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

/* -------------------------------------------------------------------------- */
/* reskinnable_room                                                           */
/* -------------------------------------------------------------------------- */

/** Axis-aligned box helper: every geometry it creates is owned by `parent` and freed by disposeGroup. */
function addBox(
  parent: THREE.Object3D,
  mat: THREE.Material,
  w: number,
  h: number,
  d: number,
  x: number,
  y: number,
  z: number,
  castShadow = false,
  receiveShadow = false,
): THREE.Mesh {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  mesh.position.set(x, y, z);
  mesh.castShadow = castShadow;
  mesh.receiveShadow = receiveShadow;
  parent.add(mesh);
  return mesh;
}

/**
 * One InstancedMesh of tiny emissive quads (lit office windows / ceiling pips).
 * A single draw call keeps the night skyline cheap on the SwiftShader renderer, and the
 * instance matrices are baked once at build time (zero per-frame allocation).
 */
function addGlowDots(
  parent: THREE.Object3D,
  positions: Array<[number, number, number]>,
  color: string,
  size = 0.07,
): void {
  if (positions.length === 0) return;
  const geo = new THREE.PlaneGeometry(size, size);
  const mat = new THREE.MeshBasicMaterial({ color, toneMapped: false });
  const inst = new THREE.InstancedMesh(geo, mat, positions.length);
  const m = new THREE.Matrix4();
  positions.forEach((p, i) => {
    m.makeTranslation(p[0], p[1], p[2]);
    inst.setMatrixAt(i, m);
  });
  inst.instanceMatrix.needsUpdate = true;
  inst.frustumCulled = false;
  inst.layers.set(1);
  parent.add(inst);
}

/**
 * Dressed office dressing shared by the reskinnable room (day + evening).
 *
 * Z/X audit against the office standing anchors (bunty_desk z=2.55, conference_table z=0.35,
 * boss_cabin z=-2.5, watercooler z=-2.6, whiteboard_front z=-4.6): every desk/table is placed
 * at least 1.1 m BEHIND the standing spot, and every chair sits on the far side of its desk, so
 * an actor can never clip horizontally through a desk top at the waist.
 */
function dressOfficeRoom(group: THREE.Group, pal: PaletteEntry, evening: boolean): void {
  const wallMat = lam(pal.wall);
  const trimMat = lam(pal.trim);
  const woodMat = lam(evening ? "#4b3a2e" : "#b98a55");
  const woodAltMat = lam(evening ? "#43332a" : "#c79a63");
  const darkMat = lam(evening ? "#151a22" : "#2e3545");
  const accentMat = basic(pal.accent);
  const frameMat = lam(evening ? "#131922" : "#e6dfd1");

  // --- Warm wood plank floor: alternating strips read as planks without a texture map. ---
  const plankCount = 12;
  const plankW = 18.6 / plankCount;
  for (let i = 0; i < plankCount; i++) {
    const strip = new THREE.Mesh(
      new THREE.PlaneGeometry(plankW - 0.02, 24.4),
      i % 2 === 0 ? woodMat : woodAltMat,
    );
    strip.rotation.x = -Math.PI / 2;
    strip.position.set(-9.2 + plankW * (i + 0.5), 0.004, 0);
    strip.receiveShadow = true;
    group.add(strip);
  }

  // --- Baseboards hugging the wall line (never in an actor's standing cylinder). ---
  addBox(group, trimMat, 26, 0.26, 0.1, 0, 0.13, -6.14);
  addBox(group, trimMat, 0.1, 0.26, 24, -9.34, 0.13, 0);
  addBox(group, trimMat, 0.1, 0.26, 24, 9.34, 0.13, 0);

  // --- Framed multi-pane window with Venetian blinds + skyline silhouettes. ---
  const winX = 3.6;
  const winY = 3.7;
  const winW = 5.6;
  const winH = 3.2;
  // Sky + distant towers sit behind the glass; blinds and mullions sit in front of it.
  addBox(group, basic(evening ? "#0a1020" : "#cfe8ff"), winW - 0.1, winH - 0.1, 0.02, winX, winY, -6.16);
  const towers: Array<[number, number, number, number]> = [
    [-2.35, 0.55, 1.15, 1.15],
    [-1.35, 0.78, 0.95, 1.9],
    [-0.35, 0.62, 1.25, 1.35],
    [0.75, 0.85, 1.0, 2.2],
    [1.85, 0.6, 1.35, 1.55],
    [2.7, 0.5, 0.9, 0.95],
  ];
  const towerBase = winY - winH / 2 + 0.12;
  const glowDots: Array<[number, number, number]> = [];
  for (const [ox, tw, td, th] of towers) {
    addBox(
      group,
      basic(evening ? "#070b14" : "#9db4cc"),
      tw,
      th,
      td,
      winX + ox,
      towerBase + th / 2,
      -6.12,
    );
    if (evening) {
      // Tiny glowing windows on the night towers.
      for (let wy = 0; wy < 3; wy++) {
        for (let wx = 0; wx < 2; wx++) {
          glowDots.push([
            winX + ox - tw * 0.22 + wx * tw * 0.44,
            towerBase + 0.28 + wy * 0.42,
            -6.1,
          ]);
        }
      }
    }
  }
  if (evening) addGlowDots(group, glowDots, "#ffc46b", 0.075);

  // Glass tint panes (kept translucent so the skyline reads through them).
  const glassMat = new THREE.MeshBasicMaterial({
    color: evening ? "#2b3f63" : "#a9d4f5",
    transparent: true,
    opacity: evening ? 0.22 : 0.16,
    depthWrite: false,
  });
  addBox(group, glassMat, winW - 0.12, winH - 0.12, 0.01, winX, winY, -6.09);
  // Frame + mullions.
  addBox(group, frameMat, winW, 0.14, 0.14, winX, winY + winH / 2, -6.02);
  addBox(group, frameMat, winW, 0.14, 0.14, winX, winY - winH / 2, -6.02);
  addBox(group, frameMat, 0.14, winH, 0.14, winX - winW / 2, winY, -6.02);
  addBox(group, frameMat, 0.14, winH, 0.14, winX + winW / 2, winY, -6.02);
  addBox(group, frameMat, 0.07, winH, 0.1, winX - winW / 6, winY, -6.03);
  addBox(group, frameMat, 0.07, winH, 0.1, winX + winW / 6, winY, -6.03);
  addBox(group, frameMat, winW, 0.07, 0.1, winX, winY + 0.35, -6.03);
  // Venetian blinds across the upper half of the window.
  const slatMat = lam(evening ? "#252c39" : "#f2ead9");
  for (let i = 0; i < 6; i++) {
    addBox(group, slatMat, winW - 0.16, 0.11, 0.05, winX, winY + 0.62 + i * 0.24, -6.0);
  }
  // Windowsill.
  addBox(group, frameMat, winW + 0.2, 0.09, 0.3, winX, winY - winH / 2 - 0.06, -6.02);

  // --- Bookshelf with books (back-left, clear of the whiteboard anchor). ---
  const shelfX = -8.3;
  addBox(group, woodMat, 1.8, 2.6, 0.06, shelfX, 1.3, -6.04, false, true); // back panel
  addBox(group, woodMat, 0.07, 2.6, 0.42, shelfX - 0.86, 1.3, -5.85, true, true); // left post
  addBox(group, woodMat, 0.07, 2.6, 0.42, shelfX + 0.86, 1.3, -5.85, true, true); // right post
  addBox(group, woodMat, 1.8, 0.09, 0.44, shelfX, 2.6, -5.85, true); // top
  for (let s = 0; s < 4; s++) {
    addBox(group, woodMat, 1.66, 0.06, 0.4, shelfX, 0.42 + s * 0.62, -5.85);
  }
  const bookCols = evening
    ? ["#8c4a3a", "#3f5d7a", "#7a6a3f", "#4a6a52", "#6a4a6a"]
    : ["#c85a3a", "#3b6fa8", "#c9a227", "#3f8f5f", "#8a5aa8"];
  for (let s = 0; s < 3; s++) {
    for (let b = 0; b < 5; b++) {
      const bh = 0.3 + ((b + s) % 3) * 0.06;
      addBox(
        group,
        lam(bookCols[(b + s) % bookCols.length]),
        0.11,
        bh,
        0.24,
        shelfX - 0.68 + b * 0.2,
        0.45 + s * 0.62 + bh / 2,
        -5.85,
      );
    }
  }

  // --- Filing cabinet (back-right, under the window edge). ---
  addBox(group, lam(evening ? "#2a3140" : "#b8c2cf"), 0.92, 1.32, 0.55, 7.9, 0.66, -5.9, true, true);
  for (let d = 0; d < 3; d++) {
    addBox(group, darkMat, 0.72, 0.04, 0.04, 7.9, 0.32 + d * 0.34, -5.61);
    addBox(group, accentMat, 0.16, 0.05, 0.03, 7.9, 0.26 + d * 0.34, -5.6);
  }

  // --- Wall clock: cream self-lit face strictly IN FRONT of the dark backing/bezel, with dark
  //     ticks/hands strictly in front of the face. The old face sat 0.005 in front of the dark
  //     cylinder cap (z-fighting) and used a single-sided MeshBasic with no DoubleSide, so it read
  //     as a solid black disc in office stage shots. DoubleSide + toneMapped:false keeps the dial
  //     crisp and unshaded in day, golden and evening dressings from any camera angle. ---
  const clockX = -0.5;
  const clockY = 4.8;
  const clockZ = -6.06;
  const clockInkMat = lam("#161c25");
  const clock = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.1, 32), darkMat);
  clock.rotation.x = Math.PI / 2;
  // Front cap of the 0.1-deep cylinder sits at clockZ - 0.06; the dial is 0.06 in front of it.
  clock.position.set(clockX, clockY, clockZ - 0.11);
  group.add(clock);
  const clockRim = new THREE.Mesh(new THREE.TorusGeometry(0.395, 0.03, 8, 32), darkMat);
  // Whole torus (incl. its tube's front half) stays behind the face plane — no bezel occlusion.
  clockRim.position.set(clockX, clockY, clockZ - 0.08);
  group.add(clockRim);
  const clockFace = new THREE.Mesh(
    new THREE.CircleGeometry(0.36, 32),
    new THREE.MeshBasicMaterial({
      color: "#F4F1EA",
      side: THREE.DoubleSide,
      toneMapped: false,
    }),
  );
  clockFace.position.set(clockX, clockY, clockZ);
  clockFace.layers.set(1);
  group.add(clockFace);
  // 12 tick marks + two hands sit strictly in front of the cream face (+z) — no z-fighting.
  for (let t = 0; t < 12; t++) {
    const ang = (t / 12) * Math.PI * 2;
    const tick = addBox(
      group, clockInkMat, 0.018, 0.07, 0.012,
      clockX + Math.sin(ang) * 0.29, clockY + Math.cos(ang) * 0.29, clockZ + 0.016,
    );
    tick.rotation.z = -ang;
  }
  const hourHand = addBox(group, clockInkMat, 0.028, 0.17, 0.014, clockX + 0.04, clockY + 0.055, clockZ + 0.026);
  hourHand.rotation.z = -0.55;
  const minuteHand = addBox(group, clockInkMat, 0.02, 0.25, 0.014, clockX - 0.07, clockY + 0.07, clockZ + 0.03);
  minuteHand.rotation.z = 0.85;

  // --- Framed minimalist wall art. ---
  const artSpecs: Array<[number, number, number, number, string]> = [
    [-7.3, 4.5, 0.82, 1.04, evening ? "#c9a227" : "#3b82f6"],
    [-8.7, 4.4, 0.6, 0.78, evening ? "#e0a04a" : "#22c55e"],
  ];
  for (const [ax, ay, aw, ah, col] of artSpecs) {
    addBox(group, frameMat, aw, ah, 0.07, ax, ay, -6.15);
    addBox(group, basic(col), aw - 0.18, ah - 0.18, 0.02, ax, ay, -6.11);
  }
  const sideArt = addBox(group, frameMat, 0.9, 1.1, 0.07, 9.33, 3.9, 1.9);
  sideArt.rotation.y = Math.PI / 2;
  const sideArtFace = new THREE.Mesh(
    new THREE.PlaneGeometry(0.72, 0.92),
    basic(evening ? "#3f6f8a" : "#f97316"),
  );
  sideArtFace.rotation.y = -Math.PI / 2;
  sideArtFace.position.set(9.29, 3.9, 1.9);
  group.add(sideArtFace);

  // --- Conference desk (1.67 m behind the conference_table standing anchor). ---
  addBox(group, woodMat, 2.6, 0.1, 1.15, 0, 0.83, -1.9, true, true);
  for (const dx of [-1.15, 1.15]) {
    for (const dz of [-0.42, 0.42]) {
      addBox(group, darkMat, 0.08, 0.78, 0.08, dx, 0.39, -1.9 + dz, true);
    }
  }
  // Desk chairs on the far side of the desk (never between an actor and the lens).
  for (const cx of [-0.95, 0.95]) {
    addBox(group, darkMat, 0.6, 0.1, 0.56, cx, 0.48, -2.95, true);
    addBox(group, darkMat, 0.56, 0.66, 0.09, cx, 0.82, -3.22, true);
    addBox(group, lam("#3b4453"), 0.07, 0.46, 0.07, cx, 0.23, -2.95);
    addBox(group, lam("#3b4453"), 0.5, 0.06, 0.5, cx, 0.05, -2.95);
  }
  // Desk clutter: laptop + paper stack (no textures, no links to legacy props).
  addBox(group, lam("#cbd5e1"), 0.6, 0.04, 0.42, -0.75, 0.9, -1.95);
  const laptopLid = addBox(group, lam("#94a3b8"), 0.6, 0.4, 0.04, -0.75, 1.1, -2.13);
  laptopLid.rotation.x = -0.22;
  const laptopScreen = new THREE.Mesh(
    new THREE.PlaneGeometry(0.52, 0.32),
    basic(evening ? "#8fb6e8" : "#38bdf8"),
  );
  laptopScreen.position.set(-0.75, 1.1, -2.1);
  laptopScreen.rotation.x = -0.22;
  laptopScreen.layers.set(1);
  group.add(laptopScreen);
  addBox(group, lam(evening ? "#5a4a3c" : "#e2e8f0"), 0.34, 0.05, 0.26, 0.9, 0.9, -1.8);
  addBox(group, lam(evening ? "#6a5647" : "#f1f5f9"), 0.32, 0.04, 0.24, 0.92, 0.945, -1.79);

  // --- Corner potted plant. ---
  const pot = new THREE.Mesh(
    new THREE.CylinderGeometry(0.34, 0.26, 0.6, 12),
    lam(evening ? "#5c3a2c" : "#b86342"),
  );
  pot.position.set(8.4, 0.3, -4.2);
  pot.castShadow = true;
  group.add(pot);
  const leafMat = lam(evening ? "#2a5c3a" : "#2f7d4a");
  for (let i = 0; i < 4; i++) {
    const bush = new THREE.Mesh(new THREE.DodecahedronGeometry(0.38 - i * 0.045, 0), leafMat);
    bush.position.set(8.4 + Math.cos(i * 1.6) * 0.16, 0.78 + i * 0.2, -4.2 + Math.sin(i * 1.6) * 0.16);
    bush.castShadow = true;
    group.add(bush);
  }

  // --- Self-lit ceiling panels (warm daylight / dim amber strips). ---
  const panelMat = basic(evening ? "#4a3a28" : "#fff1cc");
  for (const lx of [-5.2, 0, 5.2]) {
    const panel = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.08, 1.1), panelMat);
    panel.position.set(lx, 6.02, 1.2);
    panel.layers.set(1);
    group.add(panel);
  }

  if (evening) {
    // Warm desk lamp: emissive shade + amber pool on the desk + one shadow-free point light.
    addBox(group, darkMat, 0.2, 0.05, 0.2, 0.95, 0.9, -1.75);
    addBox(group, darkMat, 0.05, 0.42, 0.05, 0.95, 1.12, -1.75);
    const shade = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.22, 0.2, 14),
      basic("#ffcf8a"),
    );
    shade.position.set(0.95, 1.4, -1.75);
    shade.layers.set(1);
    group.add(shade);
    const pool = new THREE.Mesh(
      new THREE.CircleGeometry(0.8, 24),
      new THREE.MeshBasicMaterial({
        color: "#ffb066",
        transparent: true,
        opacity: 0.3,
        depthWrite: false,
      }),
    );
    pool.rotation.x = -Math.PI / 2;
    pool.position.set(0.95, 0.888, -1.75);
    pool.layers.set(1);
    group.add(pool);
    const lamp = new THREE.PointLight(0xffb066, 7.0, 13, 2);
    lamp.position.set(0.95, 1.62, -1.6);
    group.add(lamp);
    // Warm rim from behind the blocking so characters separate from the slate walls.
    const rim = new THREE.PointLight(0xff9d4d, 2.4, 16, 2);
    rim.position.set(-1.5, 3.1, 3.4);
    group.add(rim);
  } else {
    // Crisp daylight key comes from the shot light rig; this is the soft interior fill.
    const fill = new THREE.HemisphereLight(0xeaf4ff, 0xcbb79a, 0.42);
    fill.position.set(0, 5.6, 0);
    group.add(fill);
  }
}

export function buildReskinnableRoom(cfg: StageConfig): StageArchetypeResult {
  const pal = paletteFor(cfg);
  const evening = isEveningOffice(cfg);
  const group = new THREE.Group();

  // Floor
  const floorGeo = new THREE.PlaneGeometry(30, 26);
  const floorMat = lam(pal.floor);
  const floor = new THREE.Mesh(floorGeo, floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  group.add(floor);

  // Back wall
  const backWallGeo = new THREE.BoxGeometry(26, 9, 0.6);
  const wallMat = lam(pal.wall);
  const backWall = new THREE.Mesh(backWallGeo, wallMat);
  backWall.position.set(0, 4.5, -6.5);
  backWall.receiveShadow = true;
  group.add(backWall);

  // Left wall
  const leftWallGeo = new THREE.BoxGeometry(0.6, 9, 26);
  const leftWall = new THREE.Mesh(leftWallGeo, wallMat);
  leftWall.position.set(-9.7, 4.5, 0);
  leftWall.receiveShadow = true;
  group.add(leftWall);

  // Right wall
  const rightWallGeo = new THREE.BoxGeometry(0.6, 9, 26);
  const rightWall = new THREE.Mesh(rightWallGeo, wallMat);
  rightWall.position.set(9.7, 4.5, 0);
  rightWall.receiveShadow = true;
  group.add(rightWall);

  // Ceiling (self-lit so it never reads as a dark slab)
  const ceilingGeo = new THREE.BoxGeometry(30, 0.4, 26);
  const ceilingMat = basic(pal.ceiling);
  const ceiling = new THREE.Mesh(ceilingGeo, ceilingMat);
  ceiling.position.set(0, 6.2, 0);
  group.add(ceiling);

  // Trim along the top of the walls
  const trimGeo = new THREE.BoxGeometry(26, 0.2, 0.6);
  const trimMat = lam(pal.trim);
  const trim = new THREE.Mesh(trimGeo, trimMat);
  trim.position.set(0, 8.9, -6.5);
  group.add(trim);

  // MP3: full dressed office (day or evening dressing) replaces the bare desk + window.
  dressOfficeRoom(group, pal, evening);

  // Optional back-wall sign (CanvasTexture) from wall_text, kept below the ceiling slab.
  let signTex: THREE.CanvasTexture | null = null;
  const wallText = truncate(cfg.wall_text, 40);
  if (wallText) {
    signTex = signTexture(wallText);
    const signMat = new THREE.MeshBasicMaterial({ map: signTex, toneMapped: false });
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 0.86), signMat);
    sign.position.set(-3.6, 5.45, -6.15);
    sign.layers.set(1);
    group.add(sign);
  }

  return {
    group,
    update(_localFrame: number, _fps: number): void {
      // Static shell: nothing to animate per frame. Kept for interface uniformity.
    },
    dispose(): void {
      disposeGroup(group, signTex ? [signTex] : []);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* transit_strip                                                              */
/* -------------------------------------------------------------------------- */

export function buildTransitStrip(cfg: StageConfig): StageArchetypeResult {
  const pal = paletteFor(cfg);
  const speed = clampv(cfg.speed ?? 1.0, 0.0, 3.0);
  const group = new THREE.Group();

  // Road / platform deck
  const deckGeo = new THREE.PlaneGeometry(16, 120);
  const deckMat = lam("#2e333f");
  const deck = new THREE.Mesh(deckGeo, deckMat);
  deck.rotation.x = -Math.PI / 2;
  deck.receiveShadow = true;
  group.add(deck);

  // Curbs
  const curbMat = lam("#94a3b8");
  for (const sz of [-4.0, 4.0]) {
    const curb = new THREE.Mesh(new THREE.BoxGeometry(16, 0.18, 0.34), curbMat);
    curb.position.set(0, 0.09, sz);
    curb.castShadow = true;
    curb.receiveShadow = true;
    group.add(curb);
  }

  // Background pillars (looping along Z)
  const pillarCount = 14;
  const pillars: { mesh: THREE.Mesh; baseZ: number }[] = [];
  for (let i = 0; i < pillarCount; i++) {
    const baseZ = (i - pillarCount / 2) * 8.5;
    const side = i % 2 === 0 ? -1 : 1;
    const px = side * 7.2;
    const g = new THREE.BoxGeometry(1.4, 5.0, 1.4);
    const m = lam(pal.trim);
    const mesh = new THREE.Mesh(g, m);
    mesh.position.set(px, 2.5, baseZ);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
    pillars.push({ mesh, baseZ });
  }

  // Streetlights
  const lampCount = 10;
  const lamps: { mesh: THREE.Mesh; baseZ: number }[] = [];
  for (let i = 0; i < lampCount; i++) {
    const baseZ = (i - lampCount / 2) * 11.0;
    const side = i % 2 === 0 ? -1 : 1;
    const px = side * 8.6;
    const lg = new THREE.Group();
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 5.2, 8), lam("#2c3340"));
    pole.position.y = 2.6;
    pole.castShadow = true;
    lg.add(pole);
    const bulbCol = pal.accent;
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.22, 10, 8), basic(bulbCol));
    bulb.position.set(side * 0.95, 4.98, 0);
    lg.add(bulb);
    lg.position.set(px, 0.2, baseZ);
    group.add(lg);
    lamps.push({ mesh: lg as unknown as THREE.Mesh, baseZ });
  }

  // Parallax skyline silhouettes
  const skyCount = 9;
  const skyline: { mesh: THREE.Mesh; baseZ: number }[] = [];
  for (let i = 0; i < skyCount; i++) {
    const baseZ = (i - skyCount / 2) * 14.0 - 22;
    const h = 2.5 + Math.floor(i / 3) * 1.8;
    const w = 1.6 + (i % 3) * 0.8;
    const g = new THREE.BoxGeometry(w, h, 0.6);
    const m = basic("#111827");
    const mesh = new THREE.Mesh(g, m);
    mesh.position.set(0, h / 2 + 0.5, baseZ);
    group.add(mesh);
    skyline.push({ mesh, baseZ });
  }

  const _tick = new THREE.Vector3();
  const cycleZ = 200.0; // length of one full loop along Z

  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      const t = (localFrame / fpsSafe) * speed;
      const offset = (t * 6.0) % cycleZ; // metres travelled along Z
      const wrap = (z: number) => {
        let v = z;
        while (v > cycleZ / 2) v -= cycleZ;
        while (v < -cycleZ / 2) v += cycleZ;
        return v;
      };
      _tick.set(0, 0, 0);
      for (const p of pillars) {
        _tick.set(p.mesh.position.x, p.mesh.position.y, wrap(p.baseZ + offset));
        p.mesh.position.copy(_tick);
      }
      for (const l of lamps) {
        _tick.set(l.mesh.position.x, l.mesh.position.y, wrap(l.baseZ + offset));
        l.mesh.position.copy(_tick);
      }
      // Parallax: skyline moves slower
      const skyOffset = (offset * 0.35) % cycleZ;
      for (const s of skyline) {
        _tick.set(s.mesh.position.x, s.mesh.position.y, wrap(s.baseZ + skyOffset));
        s.mesh.position.copy(_tick);
      }
    },
    dispose(): void {
      disposeGroup(group);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* iso_minimap                                                                */
/* -------------------------------------------------------------------------- */

export function buildIsoMinimap(cfg: StageConfig): StageArchetypeResult {
  const pal = paletteFor(cfg);
  const group = new THREE.Group();

  // Elevated diorama board
  const boardGeo = new THREE.BoxGeometry(22, 0.5, 22);
  const boardMat = lam(pal.floor);
  const board = new THREE.Mesh(boardGeo, boardMat);
  board.position.set(0, 0.25, 0);
  board.receiveShadow = true;
  group.add(board);

  // Grid tiles (checkerboard painted via per-tile materials on small planes)
  const tileSize = 2.2;
  const tilesPerSide = 10;
  const half = (tilesPerSide * tileSize) / 2;
  for (let x = 0; x < tilesPerSide; x++) {
    for (let z = 0; z < tilesPerSide; z++) {
      const isLight = (x + z) % 2 === 0;
      const tileGeo = new THREE.PlaneGeometry(tileSize * 0.92, tileSize * 0.92);
      const tileMat = lam(isLight ? "#eef2f7" : "#c9b18a");
      const tile = new THREE.Mesh(tileGeo, tileMat);
      tile.rotation.x = -Math.PI / 2;
      tile.position.set(-half + x * tileSize + tileSize / 2, 0.51, -half + z * tileSize + tileSize / 2);
      group.add(tile);
    }
  }

  // Miniature buildings/blocks
  const blockCount = 12;
  for (let i = 0; i < blockCount; i++) {
    const w = 0.9 + (i % 3) * 0.5;
    const h = 1.2 + (i % 4) * 0.7;
    const d = 0.9 + (i % 2) * 0.5;
    const g = new THREE.BoxGeometry(w, h, d);
    const m = lam(i % 2 === 0 ? pal.wall : pal.trim);
    const mesh = new THREE.Mesh(g, m);
    mesh.position.set(
      -8 + (i % 5) * 4 + (i % 3) * 0.7,
      h / 2,
      -8 + Math.floor(i / 5) * 4 + (i % 2) * 0.7,
    );
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
  }

  // Glowing path markers (self-lit circles on the board)
  const markerCount = 8;
  const markers: { mesh: THREE.Mesh }[] = [];
  for (let i = 0; i < markerCount; i++) {
    const g = new THREE.CircleGeometry(0.28, 16);
    const m = basic(pal.accent);
    const mesh = new THREE.Mesh(g, m);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(-6 + (i % 4) * 4, 0.52, -6 + Math.floor(i / 4) * 4);
    mesh.layers.set(1); // subtle glow layer
    group.add(mesh);
    markers.push({ mesh });
  }

  const _tick = new THREE.Vector3();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      const cycle = (localFrame / fpsSafe) * 2.0; // slow pulse cycle
      // Glowing path markers gently bob up/down (imperative, reuse _tick).
      markers.forEach((mk, i) => {
        const bob = Math.abs(Math.sin(cycle + i * 0.9)) * 0.12;
        _tick.set(mk.mesh.position.x, 0.52 + bob, mk.mesh.position.z);
        mk.mesh.position.copy(_tick);
      });
    },
    dispose(): void {
      disposeGroup(group);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* metaphor_void                                                              */
/* -------------------------------------------------------------------------- */

export function buildMetaphorVoid(cfg: StageConfig): StageArchetypeResult {
  const pal = paletteFor(cfg);
  const group = new THREE.Group();

  // Cyclorama floor (dark, radial grid)
  const floorGeo = new THREE.PlaneGeometry(40, 40);
  const floorMat = lam("#0b0d14");
  const floor = new THREE.Mesh(floorGeo, floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  group.add(floor);

  // Radial floor grid lines (glowing, subtle)
  const gridCount = 12;
  const gridMat = basic(pal.accent, { transparent: true, opacity: 0.18 });
  for (let r = 4; r <= 40; r += 40 / gridCount) {
    const ring = new THREE.Mesh(new THREE.RingGeometry(r - 0.5, r + 0.5, 64), gridMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.01;
    group.add(ring);
  }
  // Radial spokes
  for (let a = 0; a < TWO_PI; a += TWO_PI / 8) {
    const spoke = new THREE.Mesh(new THREE.PlaneGeometry(0.12, 42), gridMat);
    spoke.rotation.x = -Math.PI / 2;
    spoke.rotation.z = a;
    spoke.position.y = 0.01;
    group.add(spoke);
  }

  // Floating ambient geometric accents.
  // MP3: the accents used to float at y=4..8, i.e. straight through the top-third band where the
  // title / UI cards live, so every metaphor_void frame fought the overlay for attention. They now
  // hug the lower-mid frame (baseY 1.5..2.9, bob 0.35 => never above y=3.25) and are pushed out to
  // the sides / back, so the title band stays clean while the void keeps its drifting geometry.
  const accents: { mesh: THREE.Mesh; baseY: number; speed: number; offset: number }[] = [];
  for (let i = 0; i < 7; i++) {
    const shape = i % 3 === 0 ? new THREE.OctahedronGeometry(0.5, 0) : i % 3 === 1 ? new THREE.IcosahedronGeometry(0.45, 0) : new THREE.TetrahedronGeometry(0.5, 0);
    const m = basic(pal.accent, { transparent: true, opacity: 0.85 });
    const mesh = new THREE.Mesh(shape, m);
    const x = -13 + (i % 4) * 8.7;
    const z = -9 - Math.floor(i / 4) * 4;
    mesh.position.set(x, 1.5 + (i % 3) * 0.7, z);
    group.add(mesh);
    accents.push({ mesh, baseY: mesh.position.y, speed: 0.6 + (i % 3) * 0.3, offset: i * 1.1 });
  }

  // Rim-lit focal pedestal
  const pedestalGeo = new THREE.CylinderGeometry(0.9, 0.9, 2.2, 24);
  const pedestalMat = lam(pal.wall);
  const pedestal = new THREE.Mesh(pedestalGeo, pedestalMat);
  pedestal.position.set(0, 1.1, 0);
  pedestal.castShadow = true;
  pedestal.receiveShadow = true;
  group.add(pedestal);
  const capGeo = new THREE.CylinderGeometry(1.15, 1.15, 0.18, 24);
  const capMat = basic(pal.accent);
  const cap = new THREE.Mesh(capGeo, capMat);
  cap.position.set(0, 2.2, 0);
  group.add(cap);

  const _tick = new THREE.Vector3();
  return {
    group,
    update(localFrame: number, fps: number): void {
      const fpsSafe = fps || FPS_FALLBACK;
      const t = localFrame / fpsSafe;
      for (const a of accents) {
        const y = a.baseY + Math.sin(t * a.speed + a.offset) * 0.35;
        const rot = Math.sin(t * 0.5 + a.offset) * 0.25;
        _tick.set(a.mesh.position.x, y, a.mesh.position.z);
        a.mesh.position.copy(_tick);
        a.mesh.rotation.set(rot, rot * 0.7, rot * 0.4);
      }
    },
    dispose(): void {
      disposeGroup(group);
    },
  };
}

/* -------------------------------------------------------------------------- */
/* Dispatcher                                                                 */
/* -------------------------------------------------------------------------- */

export function buildStageArchetype(cfg: StageConfig | null | undefined): StageArchetypeResult | null {
  if (!cfg) return null;
  switch (cfg.archetype) {
    case "reskinnable_room":
      return buildReskinnableRoom(cfg);
    case "transit_strip":
      return buildTransitStrip(cfg);
    case "iso_minimap":
      return buildIsoMinimap(cfg);
    case "metaphor_void":
      return buildMetaphorVoid(cfg);
    default:
      return null;
  }
}
