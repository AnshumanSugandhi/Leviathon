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
};

const PALETTES: Record<StagePalette, PaletteEntry> = {
  office: {
    wall: "#e8e3d8",
    floor: "#d6c3a5",
    trim: "#8f7b5c",
    accent: "#3b82f6",
  },
  courtroom: {
    wall: "#f2f0e8",
    floor: "#c9b18a",
    trim: "#5b4a3a",
    accent: "#1e293b",
  },
  cafe: {
    wall: "#d9cbb5",
    floor: "#a8743f",
    trim: "#4a2f1c",
    accent: "#f97316",
  },
  home: {
    wall: "#eef2f7",
    floor: "#c6b8a6",
    trim: "#6e7a87",
    accent: "#22c55e",
  },
  dark_thriller: {
    wall: "#2a2633",
    floor: "#1b1823",
    trim: "#4a4552",
    accent: "#facc15",
  },
  golden: {
    wall: "#e9d8b5",
    floor: "#c9a866",
    trim: "#7a5a33",
    accent: "#f59e0b",
  },
};

function paletteFor(cfg: StageConfig): PaletteEntry {
  const base = PALETTES[cfg.palette || "office"];
  return {
    wall: base.wall,
    floor: base.floor,
    trim: cfg.accent ? cfg.accent : base.trim,
    accent: cfg.accent || base.accent,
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

export function buildReskinnableRoom(cfg: StageConfig): StageArchetypeResult {
  const pal = paletteFor(cfg);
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
  const ceilingMat = basic("#d9d3c7");
  const ceiling = new THREE.Mesh(ceilingGeo, ceilingMat);
  ceiling.position.set(0, 6.2, 0);
  group.add(ceiling);

  // Trim along the top of the walls
  const trimGeo = new THREE.BoxGeometry(26, 0.2, 0.6);
  const trimMat = lam(pal.trim);
  const trim = new THREE.Mesh(trimGeo, trimMat);
  trim.position.set(0, 8.9, -6.5);
  group.add(trim);

  // Desk
  const deskTopGeo = new THREE.BoxGeometry(2.4, 0.1, 1.2);
  const deskTopMat = lam(pal.trim);
  const deskTop = new THREE.Mesh(deskTopGeo, deskTopMat);
  deskTop.position.set(0, 0.78, -1.2);
  deskTop.castShadow = true;
  deskTop.receiveShadow = true;
  group.add(deskTop);
  for (const dx of [-1.05, 1.05]) {
    for (const dz of [-0.45, 0.45]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.76, 0.08), lam("#2e3545"));
      leg.position.set(dx, 0.38, dz);
      leg.castShadow = true;
      group.add(leg);
    }
  }

  // Window on the back wall
  const winFrameGeo = new THREE.BoxGeometry(5.6, 3.4, 0.25);
  const winFrame = new THREE.Mesh(winFrameGeo, lam("#2e3646"));
  winFrame.position.set(4.2, 3.6, -6.2);
  group.add(winFrame);
  const winGlassGeo = new THREE.PlaneGeometry(5.2, 3.0);
  const winGlass = new THREE.Mesh(
    winGlassGeo,
    basic(cfg.palette === "dark_thriller" ? "#0b1224" : "#9fd0f5"),
  );
  winGlass.position.set(4.2, 3.6, -6.06);
  group.add(winGlass);

  // Optional back-wall sign (CanvasTexture) from wall_text
  let signTex: THREE.CanvasTexture | null = null;
  const wallText = truncate(cfg.wall_text, 40);
  if (wallText) {
    signTex = signTexture(wallText);
    const signMat = new THREE.MeshBasicMaterial({ map: signTex });
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(6.4, 2.4), signMat);
    sign.position.set(0, 6.4, -6.19);
    group.add(sign);
  }

  const _tick = new THREE.Vector3();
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

  // Floating ambient geometric accents
  const accents: { mesh: THREE.Mesh; baseY: number; speed: number; offset: number }[] = [];
  for (let i = 0; i < 7; i++) {
    const shape = i % 3 === 0 ? new THREE.OctahedronGeometry(0.5, 0) : i % 3 === 1 ? new THREE.IcosahedronGeometry(0.45, 0) : new THREE.TetrahedronGeometry(0.5, 0);
    const m = basic(pal.accent);
    const mesh = new THREE.Mesh(shape, m);
    const x = -12 + (i % 4) * 8;
    const z = -12 + Math.floor(i / 4) * 8;
    mesh.position.set(x, 4 + (i % 3) * 2, z);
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
        const y = a.baseY + Math.sin(t * a.speed + a.offset) * 0.5;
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
