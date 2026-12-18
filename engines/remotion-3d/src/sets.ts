import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { twoTone, untone } from "./shade";
import { NOINK } from "./ink";
import { LIGHTS, LOOK } from "./lights";
import { grassHD, cobbleHD, stoneHD, planksHD, roofHD, facadeHD, cloudHD, CLOUD_DAY, CLOUD_GOLD, rep } from "./paint";
import { DEFAULT_OFFICE_MOOD, normalizeOfficeMood, type OfficeMood } from "./types";
import { buildWorliRooftopTerrace } from "./worliTerrace";

export type Vec3 = [number, number, number];

export const SET_ANCHORS: Record<string, Record<string, Vec3>> = {
  office_interior: {
    bunty_desk: [-3.2, 0, 2.55],
    boss_cabin: [4.5, 0, -2.5],
    conference_table: [0, 0, 0.35],
    cubicle_aisle: [0.2, 0, 3.4],
    watercooler: [-6.2, 0, -2.6],
    whiteboard_front: [-4.2, 0, -4.6],
  },
  indian_street_view: {
    sidewalk_left: [-5.2, 0.22, 1.5],
    crosswalk_center: [0, 0.02, 0],
    chai_stall: [-5.0, 0.22, -4.2],
    bus_stop: [6.0, 0.22, 2.2],
    shopfront_right: [5.8, 0.22, -3.5],
    alley_entrance: [-2.5, 0.02, -7.0],
  },
  town_river: {
    bridge_west: [-6, 1.8, 0],
    bridge_center: [0, 1.8, 0],
    bridge_east: [6, 1.8, 0],
    riverbank: [-11, 0.0, 5],
    town_square: [-15, 0.0, -3],
    balcony_lookout: [13, 3.2, -4],
  },
  city_street: {
    street_start: [-8, 0, 2],
    crosswalk: [0, 0, 0],
    shopfront: [5, 0, -2.5],
    alley_corner: [-4, 0, -3],
    rooftop_view: [0, 6.5, -6],
  },
  park_hill: {
    swing_set: [0, 0, 0],
    hill_crest: [-6, 1.2, -5],
    park_bench: [4.5, 0, 1.5],
    path_bend: [-4, 0, 4],
  },
  lab_interior: {
    workbench: [0, 0, 0],
    chalkboard: [-3.5, 0, -3],
    window_side: [4, 0, -2],
    doorway: [0, 0, 5],
  },
  stage_plaza: {
    plaza_center: [0, 0, 0],
    steps_top: [0, 1.2, -5],
    crowd_front: [0, 0, 4],
    flagpole: [5, 0, -3],
  },
  // Rooftop café terrace (metaphor_void / Kabir terrace): first key is the safe fallback for
  // legacy street/office anchors so Kabir always lands grounded in front of the Sea Link.
  metaphor_void: {
    terrace_center: [0, 0, 0],
    terrace_left: [-0.95, 0, -0.25],
    terrace_right: [0.95, 0, -0.25],
    terrace_rail: [0, 0, -1.45],
  },
};

export type InteriorBounds = { min: Vec3; max: Vec3 };

/** Clamp the Remotion camera strictly inside each room's interior so it can never sit behind a
 * wall, window, or prop mesh. Bounds are inset from wall/window/ceiling/floor geometry so the
 * camera keeps clear line-of-sight to the actors. */
export const SET_INTERIOR_BOUNDS: Record<string, InteriorBounds> = {
  office_interior: {
    min: [-10.0, 0.7, -5.6],
    max: [11.5, 5.9, 15.0],
  },
  indian_street_view: {
    min: [-14.5, 0.4, -16.0],
    max: [14.5, 6.2, 16.0],
  },
  lab_interior: {
    min: [-9.0, 0.7, -5.6],
    max: [9.0, 8.6, 5.0],
  },
  town_river: {
    min: [-40.0, -1.0, -40.0],
    max: [40.0, 10.0, 40.0],
  },
  city_street: {
    min: [-14.0, 0.4, -14.0],
    max: [14.0, 10.0, 14.0],
  },
  park_hill: {
    min: [-20.0, 0.4, -32.0],
    max: [20.0, 10.0, 32.0],
  },
  stage_plaza: {
    min: [-20.0, 0.4, -14.0],
    max: [20.0, 10.0, 6.0],
  },
  // Sprint 3: modular stage archetype bounds so computeCameraRig never places
  // the camera behind walls or floor.
  reskinnable_room: {
    min: [-12.0, 0.9, -12.0],
    max: [12.0, 6.0, 12.0],
  },
  transit_strip: {
    min: [-10.0, 0.1, -40.0],
    max: [10.0, 8.0, 40.0],
  },
  iso_minimap: {
    min: [-16.0, 0.6, -16.0],
    max: [16.0, 6.0, 16.0],
  },
  metaphor_void: {
    min: [-18.0, 0.2, -18.0],
    max: [18.0, 10.0, 18.0],
  },
};

export function clampVec3(v: Vec3, bounds: InteriorBounds): Vec3 {
  return [
    Math.max(bounds.min[0], Math.min(bounds.max[0], v[0])),
    Math.max(bounds.min[1], Math.min(bounds.max[1], v[1])),
    Math.max(bounds.min[2], Math.min(bounds.max[2], v[2])),
  ];
}

function lam(map: THREE.Texture | null, color = "#ffffff", liftK = 1): THREE.MeshLambertMaterial {
  const m = new THREE.MeshLambertMaterial({ color, map });
  return twoTone(m, liftK);
}

function addHouse(root: THREE.Group, x: number, z: number, w: number, h: number, d: number, rotY: number, wall: string, roofCol: string, brick = false, idx = 0) {
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  g.rotation.y = rotY;
  const fac = facadeHD(`h_${idx}_${w}_${h}`, w, h, { wall, shutter: "#3b5b7a", door: true, timber: !brick, brick });
  const body = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), lam(fac));
  body.position.y = h / 2;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);

  const roofGeo = new THREE.ConeGeometry(Math.max(w, d) * 0.78, 2.6, 4);
  const roofMesh = new THREE.Mesh(roofGeo, lam(rep(roofHD(roofCol), 2, 2)));
  roofMesh.rotation.y = Math.PI / 4;
  roofMesh.position.y = h + 1.3;
  roofMesh.castShadow = true;
  g.add(roofMesh);
  root.add(g);
}

function addOfficeDesk(root: THREE.Group, x: number, z: number, rotY: number, woodMat: THREE.Material) {
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  g.rotation.y = rotY;

  const top = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.1, 1.05), woodMat);
  top.position.set(0, 0.78, 0);
  top.castShadow = true;
  top.receiveShadow = true;
  g.add(top);

  const legMat = lam(null, "#2e3545");
  for (const lx of [-0.95, 0.95]) {
    for (const lz of [-0.42, 0.42]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.76, 0.08), legMat);
      leg.position.set(lx, 0.38, lz);
      leg.castShadow = true;
      g.add(leg);
    }
  }

  // Monitor + glowing screen
  const stand = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.24, 0.12), legMat);
  stand.position.set(0, 0.94, -0.22);
  g.add(stand);

  const bezel = new THREE.Mesh(new THREE.BoxGeometry(0.86, 0.52, 0.06), legMat);
  bezel.position.set(0, 1.24, -0.24);
  bezel.castShadow = true;
  g.add(bezel);

  const screen = new THREE.Mesh(
    new THREE.PlaneGeometry(0.78, 0.44),
    new THREE.MeshBasicMaterial({ color: "#7cc8ff" }),
  );
  screen.position.set(0, 1.24, -0.205);
  g.add(screen);

  // Cubicle divider panel
  const divider = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.45, 0.09), lam(null, "#60708a"));
  divider.position.set(0, 0.725, -0.56);
  divider.castShadow = true;
  divider.receiveShadow = true;
  g.add(divider);

  // Office swivel chair
  const seat = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.1, 0.58), lam(null, "#293244"));
  seat.position.set(0, 0.48, 0.75);
  g.add(seat);
  const back = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.65, 0.09), lam(null, "#293244"));
  back.position.set(0, 0.82, 1.02);
  g.add(back);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.46, 8), legMat);
  stem.position.set(0, 0.23, 0.75);
  g.add(stem);

  root.add(g);
}

function addPottedPlant(root: THREE.Group, x: number, z: number, scale = 1.0) {
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  g.scale.setScalar(scale);
  const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.24, 0.55, 10), lam(null, "#b86342"));
  pot.position.y = 0.275;
  pot.castShadow = true;
  g.add(pot);
  const leafMat = lam(null, "#2f7d4a");
  for (let i = 0; i < 4; i++) {
    const bush = new THREE.Mesh(new THREE.DodecahedronGeometry(0.36 - i * 0.04, 0), leafMat);
    bush.position.set(Math.cos(i * 1.6) * 0.14, 0.72 + i * 0.18, Math.sin(i * 1.6) * 0.14);
    bush.castShadow = true;
    g.add(bush);
  }
  root.add(g);
}

function addStreetLamp(root: THREE.Group, x: number, z: number, light: "day" | "golden" | "night") {
  const g = new THREE.Group();
  g.position.set(x, 0.2, z);
  const poleMat = lam(null, "#2c3340");
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 5.2, 8), poleMat);
  pole.position.y = 2.6;
  pole.castShadow = true;
  g.add(pole);

  const arm = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.1, 0.1), poleMat);
  arm.position.set(x < 0 ? 0.5 : -0.5, 5.15, 0);
  g.add(arm);

  const bulbCol = light === "golden" ? "#ffd27a" : "#fff8e8";
  const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.22, 10, 8), new THREE.MeshBasicMaterial({ color: bulbCol }));
  lamp.position.set(x < 0 ? 0.95 : -0.95, 4.98, 0);
  lamp.layers.set(NOINK);
  g.add(lamp);
  root.add(g);
}

function addShopBuilding(
  root: THREE.Group,
  x: number,
  z: number,
  w: number,
  h: number,
  d: number,
  rotY: number,
  wall: string,
  awningCol: string,
  signCol: string,
  idx: number,
) {
  const g = new THREE.Group();
  g.position.set(x, 0.2, z);
  g.rotation.y = rotY;

  const fac = facadeHD(`shop_${idx}_${w}_${h}`, w, h, { wall, shutter: "#374f6b", door: true, timber: false, brick: idx % 2 === 0 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), lam(fac));
  body.position.y = h / 2;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);

  // Parapet roofline
  const parapet = new THREE.Mesh(new THREE.BoxGeometry(w + 0.3, 0.55, d + 0.3), lam(null, "#d9cbb5"));
  parapet.position.y = h + 0.25;
  g.add(parapet);

  // Slanted striped shop awning
  const awning = new THREE.Mesh(new THREE.BoxGeometry(w * 0.88, 0.16, 1.5), lam(null, awningCol));
  awning.position.set(0, 3.05, d / 2 + 0.65);
  awning.rotation.x = 0.26;
  awning.castShadow = true;
  g.add(awning);

  // Glowing shop signboard
  const sign = new THREE.Mesh(new THREE.BoxGeometry(w * 0.72, 0.72, 0.18), new THREE.MeshBasicMaterial({ color: signCol }));
  sign.position.set(0, 3.72, d / 2 + 0.12);
  g.add(sign);

  root.add(g);
}

/** Build a stylized 5-stop sky dome on the NOINK layer using untone() so Neutral tone-mapping hits exact target colours. */
export function buildSkyDome(light: "day" | "golden" | "night"): THREE.Mesh {
  const look = LOOK[light];
  const cols = look.sky.c.map((hex) => untone(hex));
  const elev = look.sky.e;
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {
      c0: { value: cols[0] }, c1: { value: cols[1] }, c2: { value: cols[2] }, c3: { value: cols[3] }, c4: { value: cols[4] },
      e0: { value: elev[0] }, e1: { value: elev[1] }, e2: { value: elev[2] }, e3: { value: elev[3] }, e4: { value: elev[4] },
    },
    vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform vec3 c0, c1, c2, c3, c4;
      uniform float e0, e1, e2, e3, e4;
      varying vec3 vDir;
      void main(){
        float deg = degrees(asin(clamp(vDir.y, 0.0, 1.0)));
        vec3 col = mix(c0, c1, smoothstep(e0, e1, deg));
        col = mix(col, c2, smoothstep(e1, e2, deg));
        col = mix(col, c3, smoothstep(e2, e3, deg));
        col = mix(col, c4, smoothstep(e3, e4, deg));
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(650, 24, 16), mat);
  dome.layers.set(NOINK);
  return dome;
}

function addClouds(root: THREE.Group, light: "day" | "golden" | "night") {
  const pal = light === "golden" ? CLOUD_GOLD : CLOUD_DAY;
  const positions: [number, number, number, number][] = [
    [-60, 48, -140, 42], [45, 58, -165, 50], [110, 42, -130, 38], [-115, 52, -120, 44],
  ];
  positions.forEach(([x, y, z, s], i) => {
    const tex = cloudHD(i + 1, pal);
    const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, fog: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(s * 2, s), mat);
    mesh.position.set(x, y, z);
    mesh.layers.set(NOINK);
    root.add(mesh);
  });
}

/* -------------------------------------------------------------------------- */
/* MP3: dressed office (Day / Evening)                                        */
/* -------------------------------------------------------------------------- */
/*
 * Every mesh below is built ONCE per (set, light, mood) and cloned by buildSet; nothing is
 * allocated per frame. Geometries and materials are freed by the player's disposePropGroup,
 * and — deliberately — no CanvasTexture is created here: the skyline, blinds and glow dots are
 * geometry, so there is no texture ownership to track outside the shared paint.ts cache.
 *
 * Desk / anchor Z-X audit (standing spots from SET_ANCHORS.office_interior, actor half-width ~0.4):
 *   bunty_desk       (-3.2,  2.55) -> cubicle desk z=1.15 spans [0.625, 1.675]   => 0.88 m clear, desk BEHIND
 *   conference_table ( 0.0,  0.35) -> conference top z=-1.45 spans [-2.20, -0.70] => 1.05 m clear, desk BEHIND
 *   boss_cabin       ( 4.5, -2.50) -> boss desk z=-3.9  spans [-4.50, -3.30]      => 0.80 m clear, desk BEHIND
 *   cubicle_aisle    ( 0.2,  3.40) -> nearest desk x=-3.2 spans [-4.25, -2.15]    => clear in X, no desk ahead
 *   watercooler      (-6.2, -2.60) -> cooler at x=-7.2, z=-3.2                    => 1.0 m clear diagonally
 *   whiteboard_front (-4.2, -4.60) -> open floor, only wall-mounted props behind
 * Every chair added here sits on the FAR side of its desk from the standing spot, so no actor
 * can ever clip horizontally through a desk top or a chair back at waist height.
 */

function officeBox(
  root: THREE.Object3D,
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
  root.add(mesh);
  return mesh;
}

/** One InstancedMesh of lit office windows: a single draw call for the whole night skyline. */
function officeGlowDots(root: THREE.Object3D, positions: Array<[number, number, number]>, color: string): void {
  if (positions.length === 0) return;
  const geo = new THREE.PlaneGeometry(0.07, 0.09);
  const mat = new THREE.MeshBasicMaterial({ color: untone(color), toneMapped: false });
  const inst = new THREE.InstancedMesh(geo, mat, positions.length);
  const m = new THREE.Matrix4();
  positions.forEach((p, i) => {
    m.makeTranslation(p[0], p[1], p[2]);
    inst.setMatrixAt(i, m);
  });
  inst.instanceMatrix.needsUpdate = true;
  inst.frustumCulled = false;
  inst.layers.set(NOINK);
  root.add(inst);
}

/** Desk chair: seat + back + post + foot, placed behind a desk (never at a standing anchor). */
function addOfficeChair(root: THREE.Group, x: number, z: number, rotY: number, seatMat: THREE.Material, frameMat: THREE.Material): void {
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  g.rotation.y = rotY;
  const seat = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.09, 0.54), seatMat);
  seat.position.set(0, 0.47, 0);
  seat.castShadow = true;
  seat.receiveShadow = true;
  g.add(seat);
  const back = new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.62, 0.08), seatMat);
  back.position.set(0, 0.82, -0.25);
  back.castShadow = true;
  g.add(back);
  const post = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.42, 8), frameMat);
  post.position.set(0, 0.22, 0);
  g.add(post);
  const foot = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.05, 0.48), frameMat);
  foot.position.set(0, 0.03, 0);
  g.add(foot);
  root.add(g);
}

/**
 * Dressed office layer shared by the Day and Evening moods: baseboards, framed multi-pane
 * window with Venetian blinds + skyline, bookshelf, filing cabinet, wall clock, minimalist
 * wall art and desk chairs. `evening` swaps in the slate/charcoal palette, the night skyline
 * with glowing window dots, and the warm desk-lamp pool + rim light.
 */
function dressOfficeInterior(root: THREE.Group, evening: boolean): void {
  const trimMat = lam(null, evening ? "#141a24" : "#8f7b5c");
  const woodMat = lam(null, evening ? "#4b3a2e" : "#a8763f");
  const darkMat = lam(null, evening ? "#151a22" : "#2e3545");
  const frameMat = lam(null, evening ? "#131922" : "#e6dfd1");
  const seatMat = lam(null, evening ? "#1d2531" : "#3b4453");

  // --- Baseboards hugging the wall line (outside every actor standing cylinder). ---
  officeBox(root, trimMat, 32, 0.22, 0.08, 0, 0.11, -6.16);
  officeBox(root, trimMat, 0.08, 0.22, 32, -10.16, 0.11, 1.5);
  officeBox(root, trimMat, 0.08, 0.22, 32, 12.16, 0.11, 1.5);

  // --- Window: sky + skyline silhouettes sit in front of the old glass plane, then the
  // --- multi-pane frame, mullions and Venetian blinds in front of those. ---
  const winX = 5.2;
  const winY = 3.6;
  const sky = new THREE.Mesh(
    new THREE.PlaneGeometry(5.2, 3.0),
    new THREE.MeshBasicMaterial({ color: untone(evening ? "#0a1020" : "#cfe8ff") }),
  );
  sky.position.set(winX, winY, -6.055);
  sky.layers.set(NOINK);
  root.add(sky);
  const towerMat = new THREE.MeshBasicMaterial({ color: untone(evening ? "#05080f" : "#8fa8c4") });
  const towers: Array<[number, number, number]> = [
    [-2.15, 0.62, 1.15],
    [-1.25, 0.72, 1.75],
    [-0.3, 0.66, 1.3],
    [0.62, 0.78, 2.05],
    [1.62, 0.6, 1.45],
    [2.32, 0.5, 0.95],
  ];
  const towerBase = winY - 1.5 + 0.06;
  const dots: Array<[number, number, number]> = [];
  for (const [ox, tw, th] of towers) {
    const tower = new THREE.Mesh(new THREE.BoxGeometry(tw, th, 0.02), towerMat);
    tower.position.set(winX + ox, towerBase + th / 2, -6.04);
    tower.layers.set(NOINK);
    root.add(tower);
    if (evening) {
      for (let wy = 0; wy < 3; wy++) {
        for (let wx = 0; wx < 2; wx++) {
          dots.push([winX + ox - tw * 0.22 + wx * tw * 0.44, towerBase + 0.26 + wy * 0.4, -6.02]);
        }
      }
    }
  }
  if (evening) officeGlowDots(root, dots, "#ffc46b");
  // Frame rails + stiles, mullions, blinds, sill.
  officeBox(root, frameMat, 5.6, 0.14, 0.12, winX, winY + 1.66, -6.0);
  officeBox(root, frameMat, 5.6, 0.14, 0.12, winX, winY - 1.66, -6.0);
  officeBox(root, frameMat, 0.14, 3.44, 0.12, winX - 2.74, winY, -6.0);
  officeBox(root, frameMat, 0.14, 3.44, 0.12, winX + 2.74, winY, -6.0);
  officeBox(root, frameMat, 0.06, 3.0, 0.08, winX - 0.87, winY, -5.99);
  officeBox(root, frameMat, 0.06, 3.0, 0.08, winX + 0.87, winY, -5.99);
  officeBox(root, frameMat, 5.2, 0.06, 0.08, winX, winY + 0.42, -5.99);
  const slatMat = lam(null, evening ? "#252c39" : "#f2ead9");
  for (let i = 0; i < 6; i++) {
    officeBox(root, slatMat, 5.18, 0.09, 0.05, winX, winY + 0.66 + i * 0.17, -5.96);
  }
  officeBox(root, frameMat, 5.8, 0.1, 0.3, winX, winY - 1.78, -5.98);

  // --- Bookshelf (back-left, clear of the whiteboard and its standing anchor). ---
  const shelfX = -9.35;
  officeBox(root, woodMat, 1.6, 2.4, 0.06, shelfX, 1.2, -6.1, false, true);
  officeBox(root, woodMat, 0.07, 2.4, 0.4, shelfX - 0.78, 1.2, -5.9, true, true);
  officeBox(root, woodMat, 0.07, 2.4, 0.4, shelfX + 0.78, 1.2, -5.9, true, true);
  officeBox(root, woodMat, 1.64, 0.08, 0.42, shelfX, 2.42, -5.9, true);
  for (let s = 0; s < 4; s++) {
    officeBox(root, woodMat, 1.5, 0.06, 0.38, shelfX, 0.36 + s * 0.58, -5.9);
  }
  const bookCols = evening
    ? ["#8c4a3a", "#3f5d7a", "#7a6a3f", "#4a6a52", "#6a4a6a"]
    : ["#c85a3a", "#3b6fa8", "#c9a227", "#3f8f5f", "#8a5aa8"];
  for (let s = 0; s < 3; s++) {
    for (let b = 0; b < 5; b++) {
      const bh = 0.28 + ((b + s) % 3) * 0.06;
      officeBox(
        root,
        lam(null, bookCols[(b + s) % bookCols.length]),
        0.11,
        bh,
        0.24,
        shelfX - 0.6 + b * 0.2,
        0.39 + s * 0.58 + bh / 2,
        -5.88,
      );
    }
  }

  // --- Filing cabinet (back-right, clear of the boss-cabin standing spot). ---
  officeBox(root, lam(null, evening ? "#2a3140" : "#b8c2cf"), 0.92, 1.3, 0.55, 9.6, 0.65, -5.9, true, true);
  for (let d = 0; d < 3; d++) {
    officeBox(root, darkMat, 0.72, 0.04, 0.04, 9.6, 0.32 + d * 0.34, -5.61);
    officeBox(root, lam(null, evening ? "#f5a04a" : "#64748b"), 0.16, 0.05, 0.03, 9.6, 0.26 + d * 0.34, -5.6);
  }

  // --- Wall clock: cream SELF-LIT face behind a distinct dark bezel, with ticks/hands offset in
  //     +z. The old dark cylinder cap sat almost flush with the dial and read as a flat black
  //     disc in day light; the new stack reads crisply in day, golden and night dressing. ---
  const clockX = -0.6;
  const clockY = 4.6;
  const clockZ = -6.06;
  const bezelMat = lam(null, "#1e2632");
  const clockInkMat = lam(null, "#161c25");
  const clockBody = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.1, 32), bezelMat);
  clockBody.rotation.x = Math.PI / 2;
  clockBody.position.set(clockX, clockY, clockZ - 0.11);
  root.add(clockBody);
  const clockRim = new THREE.Mesh(new THREE.TorusGeometry(0.395, 0.03, 8, 32), bezelMat);
  // Keep the whole torus (incl. its tube's front half) BEHIND the face plane: no bezel can cover
  // the cream dial from any camera angle.
  clockRim.position.set(clockX, clockY, clockZ - 0.08);
  root.add(clockRim);
  const clockFace = new THREE.Mesh(
    new THREE.CircleGeometry(0.36, 32),
    new THREE.MeshBasicMaterial({
      color: "#F4F1EA",
      side: THREE.DoubleSide,
      toneMapped: false,
    }),
  );
  clockFace.position.set(clockX, clockY, clockZ);
  clockFace.layers.set(NOINK);
  root.add(clockFace);
  // 12 tick marks + two hands sit strictly in front of the cream face (+z) — no z-fighting.
  for (let t = 0; t < 12; t++) {
    const ang = (t / 12) * Math.PI * 2;
    const tick = officeBox(
      root, clockInkMat, 0.018, 0.07, 0.012,
      clockX + Math.sin(ang) * 0.29, clockY + Math.cos(ang) * 0.29, clockZ + 0.016,
    );
    tick.rotation.z = -ang;
  }
  const hourHand = officeBox(root, clockInkMat, 0.028, 0.17, 0.014, clockX + 0.04, clockY + 0.055, clockZ + 0.026);
  hourHand.rotation.z = -0.55;
  const minuteHand = officeBox(root, clockInkMat, 0.02, 0.25, 0.014, clockX - 0.07, clockY + 0.07, clockZ + 0.03);
  minuteHand.rotation.z = 0.85;

  // --- Framed minimalist wall art (back wall + right side wall). ---
  const artSpecs: Array<[number, number, number, number, string]> = [
    [-6.9, 4.3, 0.82, 1.04, evening ? "#c9a227" : "#3b82f6"],
    [-8.3, 4.2, 0.6, 0.78, evening ? "#e0a04a" : "#22c55e"],
  ];
  for (const [ax, ay, aw, ah, col] of artSpecs) {
    officeBox(root, frameMat, aw, ah, 0.07, ax, ay, -6.15);
    const artFace = new THREE.Mesh(
      new THREE.PlaneGeometry(aw - 0.18, ah - 0.18),
      new THREE.MeshBasicMaterial({ color: untone(col) }),
    );
    artFace.position.set(ax, ay, -6.1);
    artFace.layers.set(NOINK);
    root.add(artFace);
  }
  const sideArt = officeBox(root, frameMat, 0.07, 1.1, 0.9, 12.16, 3.9, 1.6);
  sideArt.receiveShadow = false;
  const sideArtFace = new THREE.Mesh(
    new THREE.PlaneGeometry(0.72, 0.92),
    new THREE.MeshBasicMaterial({ color: untone(evening ? "#3f6f8a" : "#f97316") }),
  );
  sideArtFace.rotation.y = -Math.PI / 2;
  sideArtFace.position.set(12.11, 3.9, 1.6);
  sideArtFace.layers.set(NOINK);
  root.add(sideArtFace);

  // --- Desk chairs on the FAR side of each desk from its standing anchor. ---
  addOfficeChair(root, -3.2, 0.22, 0, seatMat, darkMat); // bunty_desk actor stands at z=2.55
  addOfficeChair(root, -6.2, 0.22, 0, seatMat, darkMat);
  addOfficeChair(root, 7.8, 3.75, Math.PI, seatMat, darkMat); // desk is rotated PI
  addOfficeChair(root, 4.5, -4.75, 0, seatMat, darkMat); // boss_cabin actor stands at z=-2.5
  addOfficeChair(root, -1.05, -2.85, 0, seatMat, darkMat); // conference_table actor stands at z=0.35
  addOfficeChair(root, 1.05, -2.85, 0, seatMat, darkMat);

  if (evening) {
    // --- Warm desk lamp on the conference table: emissive shade + amber pool + warm rim. ---
    const lampX = 1.15;
    const lampZ = -1.55;
    officeBox(root, darkMat, 0.2, 0.04, 0.2, lampX, 0.91, lampZ);
    officeBox(root, darkMat, 0.045, 0.4, 0.045, lampX, 1.12, lampZ);
    const shade = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.22, 0.2, 14),
      new THREE.MeshBasicMaterial({ color: untone("#ffcf8a"), toneMapped: false }),
    );
    shade.position.set(lampX, 1.4, lampZ);
    shade.layers.set(NOINK);
    root.add(shade);
    const pool = new THREE.Mesh(
      new THREE.CircleGeometry(0.72, 24),
      new THREE.MeshBasicMaterial({
        color: untone("#ffb066"),
        transparent: true,
        opacity: 0.32,
        depthWrite: false,
        toneMapped: false,
      }),
    );
    pool.rotation.x = -Math.PI / 2;
    pool.position.set(lampX, 0.895, lampZ);
    pool.layers.set(NOINK);
    root.add(pool);
    const lampLight = new THREE.PointLight(0xffb066, 7.0, 13, 2);
    lampLight.position.set(lampX, 1.62, lampZ + 0.15);
    root.add(lampLight);
    // Warm rim from behind the blocking so characters separate from the slate walls.
    const rim = new THREE.PointLight(0xff9d4d, 2.4, 16, 2);
    rim.position.set(-1.6, 3.0, 3.6);
    root.add(rim);
  } else {
    // --- Crisp daylight key comes from the shot light rig; this is the soft interior fill. ---
    const fill = new THREE.HemisphereLight(0xeaf4ff, 0xcbb79a, 0.4);
    fill.position.set(0, 5.6, 0);
    root.add(fill);
  }
}

/** Build one of the 7 modular Cartoon 3D sets with painted textures and two-tone shading. */
function buildSetUncached(
  setId: string,
  light: "day" | "golden" | "night",
  officeMood: OfficeMood = DEFAULT_OFFICE_MOOD,
): THREE.Group {
  // MP4.6: the `metaphor_void` set is now the same bright procedural Mumbai rooftop café terrace
  // as the stage archetype (shared builder), so the legacy set path never falls through to the
  // generic stage_plaza and never stacks the old dark sky dome/clouds behind the terrace.
  if (setId === "metaphor_void" || setId === "kabir_void") {
    return buildWorliRooftopTerrace().group;
  }

  const root = new THREE.Group();
  root.add(buildSkyDome(light));
  addClouds(root, light);

  const grassMat = lam(rep(grassHD(), 16, 16));
  const cobbleMat = lam(rep(cobbleHD(), 6, 6));
  const stoneMat = lam(rep(stoneHD("stoneHD"), 3, 2));
  const plankMat = lam(rep(planksHD(), 6, 2));

  if (setId === "office_interior") {
    // Corporate / Startup Office Interior (ChupChaap & Bunty episodes).
    // MP3: `officeMood` picks the dressing — "day" is the bright sunlit office, "evening"
    // (ChupChaap default) is the slate/charcoal lamp-lit room.
    const evening = normalizeOfficeMood(officeMood) === "evening";
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(36, 32),
      lam(rep(planksHD(), 10, 8), evening ? "#6b4f3a" : "#d6c3a5"),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    root.add(floor);

    // Back wall + left/right walls (oversized so wide/low-hero angles never leak sky corners)
    const wallMat = lam(null, evening ? "#232a36" : "#e8e3d8");
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(32, 8.0, 0.6), wallMat);
    backWall.position.set(0, 4.0, -6.5);
    backWall.receiveShadow = true;
    root.add(backWall);

    const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.6, 8.0, 32), wallMat);
    leftWall.position.set(-10.5, 4.0, 1.5);
    leftWall.receiveShadow = true;
    root.add(leftWall);

    const rightWall = new THREE.Mesh(new THREE.BoxGeometry(0.6, 8.0, 32), wallMat);
    rightWall.position.set(12.5, 4.0, 1.5);
    rightWall.receiveShadow = true;
    root.add(rightWall);

    // Indoor ceiling slab: interior shots must never leak blue sky above the walls.
    // Self-lit (MeshBasic) because a downward-facing Lambert face would render as a dark slab.
    const ceiling = new THREE.Mesh(
      new THREE.BoxGeometry(36, 0.4, 32),
      new THREE.MeshBasicMaterial({ color: untone(evening ? "#171c25" : "#d9d3c7") }),
    );
    ceiling.position.set(0, 6.2, 1.5);
    ceiling.layers.set(NOINK);
    root.add(ceiling);

    // Three recessed ceiling panels (warm white by day, dim amber strips after dark)
    const ledMat = new THREE.MeshBasicMaterial({ color: untone(evening ? "#4a3a28" : "#fff1cc") });
    for (const lx of [-5.4, 0, 5.4]) {
      const panel = new THREE.Mesh(new THREE.BoxGeometry(3.4, 0.08, 1.15), ledMat);
      panel.position.set(lx, 6.03, 1.2);
      panel.layers.set(NOINK);
      root.add(panel);
    }

    // Panoramic window opening on the boss-cabin wall. The frame slab is the reveal; the sky,
    // skyline silhouettes, mullions, Venetian blinds and sill are layered in front of it by
    // dressOfficeInterior() so the day/evening dressing stays in one place.
    const winFrame = new THREE.Mesh(
      new THREE.BoxGeometry(5.6, 3.4, 0.25),
      lam(null, evening ? "#131922" : "#2e3646"),
    );
    winFrame.position.set(5.2, 3.6, -6.2);
    root.add(winFrame);

    // Glass-walled Boss Cabin on back-right
    const glassMat = new THREE.MeshLambertMaterial({
      color: evening ? "#43607a" : "#b6dce8",
      transparent: true,
      opacity: evening ? 0.24 : 0.32,
    });
    const cabinFront = new THREE.Mesh(new THREE.BoxGeometry(6.2, 4.4, 0.12), glassMat);
    cabinFront.position.set(4.5, 2.2, -1.6);
    root.add(cabinFront);
    const cabinFrameTop = new THREE.Mesh(new THREE.BoxGeometry(6.4, 0.18, 0.22), lam(null, "#2c3442"));
    cabinFrameTop.position.set(4.5, 4.4, -1.6);
    root.add(cabinFrameTop);
    const bossDesk = new THREE.Mesh(new THREE.BoxGeometry(2.8, 0.85, 1.2), lam(null, evening ? "#3a2a20" : "#5e3d2a"));
    bossDesk.position.set(4.5, 0.425, -3.9);
    bossDesk.castShadow = true;
    bossDesk.receiveShadow = true;
    root.add(bossDesk);

    // Conference table center — pulled back to z=-1.45 so the 0.35 standing anchor has >1 m
    // of clear floor between the actor's waist and the table edge (no desk clipping).
    const confTop = new THREE.Mesh(new THREE.BoxGeometry(3.4, 0.14, 1.5), lam(null, evening ? "#4b3527" : "#7c5439"));
    confTop.position.set(0, 0.82, -1.45);
    confTop.castShadow = true;
    confTop.receiveShadow = true;
    root.add(confTop);
    const confBase = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.76, 0.55), lam(null, evening ? "#1b212c" : "#2f3645"));
    confBase.position.set(0, 0.38, -1.45);
    root.add(confBase);

    // Cubicle desks (Bunty + coworkers) — z=1.15 keeps >=0.75 m of clear floor in front of the
    // bunty_desk / cubicle_aisle standing spots.
    addOfficeDesk(root, -3.2, 1.15, 0, plankMat);
    addOfficeDesk(root, -6.2, 1.15, 0, plankMat);
    addOfficeDesk(root, 7.8, 2.8, Math.PI, plankMat);

    // Whiteboard moved to the back-left wall (no overlap with the boss-cabin window)
    const wbFrame = new THREE.Mesh(new THREE.BoxGeometry(3.4, 1.9, 0.12), lam(null, "#334155"));
    wbFrame.position.set(-4.2, 2.6, -6.15);
    root.add(wbFrame);
    const wbFace = new THREE.Mesh(new THREE.PlaneGeometry(3.15, 1.68), new THREE.MeshBasicMaterial({ color: "#f8fafc" }));
    wbFace.position.set(-4.2, 2.6, -6.08);
    root.add(wbFace);

    // Simple KPI bar chart drawn on the whiteboard surface
    const chartAxis = new THREE.Mesh(
      new THREE.BoxGeometry(1.22, 0.03, 0.01),
      new THREE.MeshBasicMaterial({ color: "#475569" }),
    );
    chartAxis.position.set(-4.95, 2.03, -6.06);
    root.add(chartAxis);
    const barCols = ["#38bdf8", "#22c55e", "#f97316", "#6366f1"];
    barCols.forEach((col, i) => {
      const h = [0.3, 0.52, 0.4, 0.68][i];
      const bar = new THREE.Mesh(
        new THREE.BoxGeometry(0.18, h, 0.01),
        new THREE.MeshBasicMaterial({ color: col }),
      );
      bar.position.set(-5.42 + i * 0.3, 2.045 + h / 2, -6.06);
      root.add(bar);
    });
    // Trend line across the top of the bars
    const trend = new THREE.Mesh(
      new THREE.BoxGeometry(1.05, 0.025, 0.01),
      new THREE.MeshBasicMaterial({ color: "#0f172a" }),
    );
    trend.position.set(-4.95, 2.95, -6.06);
    trend.rotation.z = 0.1;
    root.add(trend);

    // Watercooler + indoor potted plants
    const coolerBase = new THREE.Mesh(new THREE.BoxGeometry(0.62, 1.15, 0.62), lam(null, "#e2e8f0"));
    coolerBase.position.set(-7.2, 0.575, -3.2);
    coolerBase.castShadow = true;
    root.add(coolerBase);
    const jug = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.55, 10), new THREE.MeshBasicMaterial({ color: "#7dd3fc" }));
    jug.position.set(-7.2, 1.42, -3.2);
    root.add(jug);

    addPottedPlant(root, -8.5, -5.0, 1.1);
    addPottedPlant(root, 8.2, -5.0, 1.15);
    addPottedPlant(root, 1.2, -5.5, 0.9);

    // MP3: the dressing layer (baseboards, framed window + skyline, bookshelf, filing cabinet,
    // wall clock, wall art, desk chairs, and the evening lamp / daylight fill).
    dressOfficeInterior(root, evening);
  } else if (setId === "indian_street_view") {
    // Rich Multi-Layered Street View (foreground/midground asphalt road + cross-lane, lane dashes, crosswalk, aligned raised sidewalks, shops, chai stall)
    const asphalt = new THREE.Mesh(new THREE.PlaneGeometry(9.6, 140), lam(null, "#333844"));
    asphalt.rotation.x = -Math.PI / 2;
    asphalt.receiveShadow = true;
    root.add(asphalt);

    // Midground perpendicular cross-street strip behind main sidewalk sightlines
    const crossRoad = new THREE.Mesh(new THREE.PlaneGeometry(42, 7.6), lam(null, "#333844"));
    crossRoad.rotation.x = -Math.PI / 2;
    crossRoad.position.set(0, 0.008, -9.5);
    crossRoad.receiveShadow = true;
    root.add(crossRoad);

    // White dashed center lane markings + yellow curb lines + zebra crosswalk stripes
    const paintMat = new THREE.MeshBasicMaterial({ color: "#f1f5f9" });
    const yellowPaintMat = new THREE.MeshBasicMaterial({ color: "#facc15" });
    for (let z = -36; z <= 36; z += 5.5) {
      if (Math.abs(z) < 4 || (z > -13.5 && z < -5.5)) continue;
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 2.3), paintMat);
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(0, 0.016, z);
      root.add(dash);
    }
    for (let x = -20; x <= 20; x += 5.0) {
      if (Math.abs(x) < 4.5) continue;
      const crossDash = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 0.22), paintMat);
      crossDash.rotation.x = -Math.PI / 2;
      crossDash.position.set(x, 0.016, -9.5);
      root.add(crossDash);
    }
    for (const sx of [-4.45, 4.45]) {
      const shoulder = new THREE.Mesh(new THREE.PlaneGeometry(0.14, 140), yellowPaintMat);
      shoulder.rotation.x = -Math.PI / 2;
      shoulder.position.set(sx, 0.016, 0);
      root.add(shoulder);
    }
    for (let cx = -3.6; cx <= 3.6; cx += 1.2) {
      const stripe = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 3.0), paintMat);
      stripe.rotation.x = -Math.PI / 2;
      stripe.position.set(cx, 0.018, 0);
      root.add(stripe);
    }

    // Raised tiled sidewalks aligned cleanly at |x| in [4.65 .. 16.0] so sidewalk anchors stand flush on pavement
    for (const side of [-1, 1]) {
      const walk = new THREE.Mesh(new THREE.BoxGeometry(11.4, 0.22, 140), cobbleMat);
      walk.position.set(side * 10.35, 0.11, 0);
      walk.receiveShadow = true;
      root.add(walk);
      const curb = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.24, 140), stoneMat);
      curb.position.set(side * 4.7, 0.12, 0);
      root.add(curb);
    }

    // Left-side shops + Chai Stall awning
    addShopBuilding(root, -11.8, -5.5, 7.6, 8.2, 6.2, Math.PI / 2, "#e5c89e", "#d94e34", "#fbbf24", 41);
    addShopBuilding(root, -11.8, 5.2, 7.2, 9.4, 6.2, Math.PI / 2, "#d49a79", "#2a7b6f", "#38bdf8", 42);
    addShopBuilding(root, -11.8, -16.0, 8.0, 8.8, 6.2, Math.PI / 2, "#dfd2ba", "#b8563c", "#f97316", 43);

    // Right-side shops + Bus Stop shelter
    addShopBuilding(root, 11.8, -4.5, 7.8, 8.6, 6.2, -Math.PI / 2, "#e0ccb0", "#2f6b9a", "#facc15", 44);
    addShopBuilding(root, 11.8, 6.5, 7.4, 9.8, 6.2, -Math.PI / 2, "#c87454", "#9a3412", "#4ade80", 45);
    addShopBuilding(root, 11.8, -15.5, 7.8, 7.8, 6.2, -Math.PI / 2, "#e8dcc4", "#4f46e5", "#fb7185", 46);

    // Chai Stall counter on left sidewalk
    const stallCounter = new THREE.Mesh(new THREE.BoxGeometry(1.1, 1.05, 2.4), plankMat);
    stallCounter.position.set(-7.1, 0.72, -4.2);
    stallCounter.castShadow = true;
    root.add(stallCounter);

    // Bus stop bench + roof on right sidewalk
    const bench = new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.45, 2.4), plankMat);
    bench.position.set(7.2, 0.44, 2.2);
    bench.castShadow = true;
    root.add(bench);
    const shelterRoof = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.14, 3.2), lam(null, "#2f5d8c"));
    shelterRoof.position.set(7.3, 2.75, 2.2);
    shelterRoof.castShadow = true;
    root.add(shelterRoof);

    // Streetlamps & roadside potted trees (placed well outside camera sightlines)
    addStreetLamp(root, -8.4, -13, light);
    addStreetLamp(root, -8.4, 11, light);
    addStreetLamp(root, 8.4, -13, light);
    addStreetLamp(root, 8.4, 11, light);
    addPottedPlant(root, -7.2, 1.2, 1.2);
    addPottedPlant(root, 7.2, -1.6, 1.2);
  } else if (setId === "town_river") {
    const river = new THREE.Mesh(
      new THREE.PlaneGeometry(24, 240),
      new THREE.MeshBasicMaterial({ color: untone(LOOK[light].water.mid) }),
    );
    river.rotation.x = -Math.PI / 2;
    river.position.y = -0.6;
    river.layers.set(NOINK);
    root.add(river);

    for (const side of [-1, 1]) {
      const bank = new THREE.Mesh(new THREE.BoxGeometry(60, 2.2, 160), grassMat);
      bank.position.set(side * 40, -1.1, 0);
      bank.receiveShadow = true;
      root.add(bank);
      const quay = new THREE.Mesh(new THREE.BoxGeometry(2.5, 2.4, 90), stoneMat);
      quay.position.set(side * 10.5, -1.0, 0);
      quay.receiveShadow = true;
      root.add(quay);
    }
    const deck = new THREE.Mesh(new THREE.BoxGeometry(20, 0.45, 5.2), plankMat);
    deck.position.set(0, 1.58, 0);
    deck.castShadow = true;
    deck.receiveShadow = true;
    root.add(deck);
    for (const x of [-8.8, 8.8]) {
      const tower = new THREE.Mesh(new THREE.BoxGeometry(1.8, 6.2, 5.6), stoneMat);
      tower.position.set(x, 3.1, 0);
      tower.castShadow = true;
      tower.receiveShadow = true;
      root.add(tower);
    }
    addHouse(root, -18, -14, 7, 8.4, 6, 0.15, "#e6d8c0", "#b8563c", false, 1);
    addHouse(root, -22, 10, 8, 9.8, 6, -0.2, "#c8643f", "#5b6472", true, 2);
    addHouse(root, 18, -12, 7.5, 8.4, 6, -0.15, "#dec89e", "#a84a36", false, 3);
    addHouse(root, 20, 11, 7, 7.0, 6, 0.25, "#c0583a", "#4e5664", true, 4);
  } else if (setId === "city_street") {
    const road = new THREE.Mesh(new THREE.PlaneGeometry(120, 120), cobbleMat);
    road.rotation.x = -Math.PI / 2;
    road.receiveShadow = true;
    root.add(road);
    addHouse(root, -10, -10, 8, 9.2, 6, 0, "#d8b482", "#a84c38", false, 10);
    addHouse(root, 0, -11, 8, 8.4, 6, 0, "#c0583a", "#525b68", true, 11);
    addHouse(root, 10, -10, 8, 9.8, 6, 0, "#e2d4bc", "#b8563c", false, 12);
    addHouse(root, -12, 12, 8, 8.4, 6, Math.PI, "#c8643f", "#4e5664", true, 13);
    addHouse(root, 12, 12, 8, 9.0, 6, Math.PI, "#dfd0b6", "#a84a36", false, 14);
  } else if (setId === "park_hill") {
    const lawn = new THREE.Mesh(new THREE.PlaneGeometry(160, 160), grassMat);
    lawn.rotation.x = -Math.PI / 2;
    lawn.receiveShadow = true;
    root.add(lawn);
    const pathMesh = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 60), cobbleMat);
    pathMesh.rotation.x = -Math.PI / 2;
    pathMesh.position.set(0, 0.02, 0);
    pathMesh.receiveShadow = true;
    root.add(pathMesh);
    const beamMat = lam(rep(planksHD(), 2, 1));
    const bar = new THREE.Mesh(new THREE.BoxGeometry(5.0, 0.24, 0.24), beamMat);
    bar.position.set(0, 4.2, 0);
    bar.castShadow = true;
    root.add(bar);
    for (const sx of [-2.3, 2.3]) {
      for (const sz of [-0.9, 0.9]) {
        const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.12, 4.5, 8), beamMat);
        leg.position.set(sx, 2.1, sz);
        leg.rotation.x = sz > 0 ? 0.22 : -0.22;
        leg.castShadow = true;
        root.add(leg);
      }
    }
    addHouse(root, -18, -28, 8, 8.4, 6, 0.2, "#e4d4ba", "#b8563c", false, 20);
    addHouse(root, 16, -30, 8, 9.6, 6, -0.2, "#c8643f", "#525b68", true, 21);
  } else if (setId === "lab_interior") {
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), plankMat);
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    root.add(floor);
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(20, 9, 0.6), lam(null, "#dfd2bc"));
    backWall.position.set(0, 4.5, -6);
    backWall.receiveShadow = true;
    root.add(backWall);
    const bench = new THREE.Mesh(new THREE.BoxGeometry(5.5, 1.1, 1.6), plankMat);
    bench.position.set(0, 0.55, -1.2);
    bench.castShadow = true;
    bench.receiveShadow = true;
    root.add(bench);
    const board = new THREE.Mesh(
      new THREE.BoxGeometry(3.6, 2.0, 0.12),
      new THREE.MeshBasicMaterial({ color: "#273b32" }),
    );
    board.position.set(-3.5, 2.8, -5.6);
    root.add(board);
  } else {
    const plaza = new THREE.Mesh(new THREE.PlaneGeometry(140, 140), cobbleMat);
    plaza.rotation.x = -Math.PI / 2;
    plaza.receiveShadow = true;
    root.add(plaza);
    const steps = new THREE.Mesh(new THREE.BoxGeometry(10, 1.2, 4), stoneMat);
    steps.position.set(0, 0.6, -5);
    steps.castShadow = true;
    steps.receiveShadow = true;
    root.add(steps);
    addHouse(root, -15, -14, 8, 9.4, 6, 0.2, "#e5d5bc", "#b8563c", false, 30);
    addHouse(root, 15, -14, 8, 8.6, 6, -0.2, "#c8643f", "#4e5664", true, 31);
  }

  return root;
}

const setGroupCache = new Map<string, THREE.Group>();

/**
 * Build (and cache) one set group.
 *
 * MP3: `officeMood` only affects `office_interior`; the mood is folded into the cache key so a
 * Day -> Evening flip rebuilds the room instead of returning the stale daylight clone.
 */
export function buildSet(
  setId: string,
  light: "day" | "golden" | "night",
  officeMood: OfficeMood = DEFAULT_OFFICE_MOOD,
): THREE.Group {
  const mood = setId === "office_interior" ? normalizeOfficeMood(officeMood) : "na";
  const key = `${setId}|${light}|${mood}`;
  let base = setGroupCache.get(key);
  if (!base) {
    base = buildSetUncached(setId, light, officeMood);
    setGroupCache.set(key, base);
  }
  return base.clone(true);
}

export function applyLightPreset(scene: THREE.Scene, light: "day" | "golden" | "night" ) {
  const L = LIGHTS[light];
  scene.fog = new THREE.Fog(untone(L.fog), L.fogNear, L.fogFar);
}

export const PROP_KEYS = [
  "road",
  "car",
  "scooter",
  "auto_rickshaw",
  "laptop",
  "smartphone",
  "chai_cup",
  "coffee_mug",
  "briefcase",
  "stack_of_files",
] as const;

export type PropKey = (typeof PROP_KEYS)[number] | string;

export const VEHICLE_PROPS = new Set(["car", "scooter", "auto_rickshaw"]);
export const TABLETOP_PROPS = new Set(["laptop", "smartphone", "chai_cup", "coffee_mug", "stack_of_files"]);

/** Sprite-cutout keys carry their extension so the resolver can pick the 2D plane path. */
export const SPRITE_PROP_RE = /\.(png|svg)$/i;

export function isSpritePropKey(key: string): boolean {
  return SPRITE_PROP_RE.test(String(key || "").trim());
}

export function spritePropSrc(key: string): string {
  return `props/sprites/${String(key || "").trim()}`;
}

function addCrateStand(g: THREE.Group, h = 0.72) {
  const top = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.08, 0.75), lam(null, "#8d6241"));
  top.position.y = h - 0.04;
  top.castShadow = true;
  top.receiveShadow = true;
  g.add(top);
  const legMat = lam(null, "#334155");
  for (const sx of [-0.36, 0.36]) {
    for (const sz of [-0.26, 0.26]) {
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, h - 0.06, 8), legMat);
      leg.position.set(sx, (h - 0.06) / 2, sz);
      leg.castShadow = true;
      g.add(leg);
    }
  }
}

function addWheel(g: THREE.Group, x: number, y: number, z: number, r = 0.32, width = 0.2) {
  const tire = new THREE.Mesh(new THREE.CylinderGeometry(r, r, width, 14), lam(null, "#18181b"));
  tire.rotation.z = Math.PI / 2;
  tire.position.set(x, y, z);
  tire.castShadow = true;
  g.add(tire);
  const rim = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.56, r * 0.56, width + 0.02, 10), lam(null, "#cbd5e1"));
  rim.rotation.z = Math.PI / 2;
  rim.position.set(x, y, z);
  g.add(rim);
}

export function buildProceduralProp(propKey: string, withStand = false): THREE.Group {
  const key = (propKey || "").trim().toLowerCase();
  const root = new THREE.Group();
  const yOff = withStand && TABLETOP_PROPS.has(key) ? 0.72 : 0;
  if (yOff > 0) {
    addCrateStand(root, yOff);
  }
  const g = new THREE.Group();
  g.position.y = yOff;
  root.add(g);

  if (key === "road") {
    // Full asphalt road strip with raised curbs, yellow edge lines & dashed white center lane markings
    const deck = new THREE.Mesh(new THREE.BoxGeometry(14.0, 0.04, 7.6), lam(null, "#2e333f"));
    deck.position.set(0, 0.02, 0);
    deck.receiveShadow = true;
    g.add(deck);
    const curbMat = lam(null, "#94a3b8");
    for (const sz of [-3.9, 3.9]) {
      const curb = new THREE.Mesh(new THREE.BoxGeometry(14.0, 0.18, 0.34), curbMat);
      curb.position.set(0, 0.09, sz);
      curb.castShadow = true;
      curb.receiveShadow = true;
      g.add(curb);
    }
    const edgeMat = new THREE.MeshBasicMaterial({ color: "#facc15" });
    for (const sz of [-3.4, 3.4]) {
      const edge = new THREE.Mesh(new THREE.PlaneGeometry(13.6, 0.12), edgeMat);
      edge.rotation.x = -Math.PI / 2;
      edge.position.set(0, 0.046, sz);
      g.add(edge);
    }
    const laneMat = new THREE.MeshBasicMaterial({ color: "#f8fafc" });
    for (let dx = -5.2; dx <= 5.2; dx += 2.6) {
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 0.22), laneMat);
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(dx, 0.048, 0);
      g.add(dash);
    }
  } else if (key === "car") {
    const body = new THREE.Mesh(new THREE.BoxGeometry(1.75, 0.62, 3.2), lam(null, "#3b82f6"));
    body.position.y = 0.56;
    body.castShadow = true;
    body.receiveShadow = true;
    g.add(body);
    const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.48, 0.52, 1.65), lam(null, "#60a5fa"));
    cabin.position.set(0, 1.08, -0.1);
    cabin.castShadow = true;
    g.add(cabin);
    const glass = new THREE.Mesh(
      new THREE.BoxGeometry(1.38, 0.4, 1.72),
      new THREE.MeshBasicMaterial({ color: "#bae6fd" }),
    );
    glass.position.set(0, 1.07, -0.1);
    glass.layers.set(NOINK);
    g.add(glass);
    for (const sx of [-0.62, 0.62]) {
      const lamp = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.16, 0.08), new THREE.MeshBasicMaterial({ color: "#fef08a" }));
      lamp.position.set(sx, 0.6, 1.61);
      lamp.layers.set(NOINK);
      g.add(lamp);
    }
    addWheel(g, -0.84, 0.32, 1.0, 0.32, 0.22);
    addWheel(g, 0.84, 0.32, 1.0, 0.32, 0.22);
    addWheel(g, -0.84, 0.32, -1.0, 0.32, 0.22);
    addWheel(g, 0.84, 0.32, -1.0, 0.32, 0.22);
  } else if (key === "scooter") {
    const deck = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.16, 1.35), lam(null, "#f97316"));
    deck.position.set(0, 0.34, 0);
    deck.castShadow = true;
    g.add(deck);
    const apron = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.86, 0.24), lam(null, "#fb923c"));
    apron.position.set(0, 0.72, 0.55);
    apron.rotation.x = -0.18;
    apron.castShadow = true;
    g.add(apron);
    const handle = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.08, 0.12), lam(null, "#1e293b"));
    handle.position.set(0, 1.16, 0.45);
    g.add(handle);
    const headlight = new THREE.Mesh(new THREE.SphereGeometry(0.11, 10, 8), new THREE.MeshBasicMaterial({ color: "#fef08a" }));
    headlight.position.set(0, 1.08, 0.56);
    headlight.layers.set(NOINK);
    g.add(headlight);
    const seat = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.18, 0.72), lam(null, "#1f2937"));
    seat.position.set(0, 0.74, -0.22);
    seat.castShadow = true;
    g.add(seat);
    const rear = new THREE.Mesh(new THREE.BoxGeometry(0.52, 0.38, 0.75), lam(null, "#f97316"));
    rear.position.set(0, 0.5, -0.24);
    rear.castShadow = true;
    g.add(rear);
    addWheel(g, 0, 0.24, 0.62, 0.24, 0.14);
    addWheel(g, 0, 0.24, -0.58, 0.24, 0.14);
  } else if (key === "auto_rickshaw") {
    const lower = new THREE.Mesh(new THREE.BoxGeometry(1.38, 0.64, 2.05), lam(null, "#15803d"));
    lower.position.set(0, 0.56, -0.08);
    lower.castShadow = true;
    lower.receiveShadow = true;
    g.add(lower);
    const canopy = new THREE.Mesh(new THREE.BoxGeometry(1.34, 0.88, 1.85), lam(null, "#facc15"));
    canopy.position.set(0, 1.3, -0.14);
    canopy.castShadow = true;
    g.add(canopy);
    const windshield = new THREE.Mesh(
      new THREE.PlaneGeometry(1.12, 0.62),
      new THREE.MeshBasicMaterial({ color: "#e0f2fe", side: THREE.DoubleSide }),
    );
    windshield.position.set(0, 1.24, 0.79);
    windshield.layers.set(NOINK);
    g.add(windshield);
    const headlight = new THREE.Mesh(new THREE.SphereGeometry(0.12, 10, 8), new THREE.MeshBasicMaterial({ color: "#fef08a" }));
    headlight.position.set(0, 0.62, 0.98);
    headlight.layers.set(NOINK);
    g.add(headlight);
    addWheel(g, 0, 0.25, 0.85, 0.25, 0.16);
    addWheel(g, -0.68, 0.25, -0.78, 0.25, 0.18);
    addWheel(g, 0.68, 0.25, -0.78, 0.25, 0.18);
  } else if (key === "laptop") {
    const base = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.05, 0.44), lam(null, "#cbd5e1"));
    base.position.set(0, 0.025, 0);
    base.castShadow = true;
    g.add(base);
    const lid = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.42, 0.04), lam(null, "#94a3b8"));
    lid.position.set(0, 0.23, -0.2);
    lid.rotation.x = -0.22;
    lid.castShadow = true;
    g.add(lid);
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.54, 0.34), new THREE.MeshBasicMaterial({ color: "#38bdf8" }));
    screen.position.set(0, 0.23, -0.175);
    screen.rotation.x = -0.22;
    screen.layers.set(NOINK);
    g.add(screen);
  } else if (key === "smartphone") {
    const phone = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.44, 0.045), lam(null, "#0f172a"));
    phone.position.set(0, 0.24, 0);
    phone.rotation.x = -0.18;
    phone.castShadow = true;
    g.add(phone);
    // MP4.5: the old bright #60a5fa glow plane read as a "tiny blank blue rectangle" in
    // close-ups (Day 8, 0:31). Dark glass screen + a slim muted header strip: it reads as a
    // locked phone, never a blue slab. (EpisodePlayer routes scene-prop phones through the
    // upgraded camera-facing heroProps build — this is the fallback for any other path.)
    const screen = new THREE.Mesh(
      new THREE.PlaneGeometry(0.2, 0.37),
      new THREE.MeshBasicMaterial({ color: "#0b1120" }),
    );
    screen.position.set(0, 0.24, 0.026);
    screen.rotation.x = -0.18;
    screen.layers.set(NOINK);
    g.add(screen);
    const headerStrip = new THREE.Mesh(
      new THREE.PlaneGeometry(0.15, 0.04),
      new THREE.MeshBasicMaterial({ color: "#3b5b8c" }),
    );
    headerStrip.position.set(0, 0.37, 0.031);
    headerStrip.rotation.x = -0.18;
    headerStrip.layers.set(NOINK);
    g.add(headerStrip);
  } else if (key === "chai_cup") {
    const saucer = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.14, 0.03, 12), lam(null, "#e2e8f0"));
    saucer.position.y = 0.015;
    g.add(saucer);
    const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.09, 0.22, 12), lam(null, "#c2784a"));
    cup.position.y = 0.13;
    cup.castShadow = true;
    g.add(cup);
    const tea = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.115, 0.02, 12), new THREE.MeshBasicMaterial({ color: "#b45309" }));
    tea.position.y = 0.235;
    tea.layers.set(NOINK);
    g.add(tea);
  } else if (key === "coffee_mug") {
    const mug = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.13, 0.26, 12), lam(null, "#f8fafc"));
    mug.position.y = 0.13;
    mug.castShadow = true;
    g.add(mug);
    const handle = new THREE.Mesh(new THREE.TorusGeometry(0.08, 0.022, 8, 12), lam(null, "#e2e8f0"));
    handle.position.set(0.14, 0.14, 0);
    g.add(handle);
    const brew = new THREE.Mesh(new THREE.CylinderGeometry(0.125, 0.125, 0.02, 12), new THREE.MeshBasicMaterial({ color: "#451a03" }));
    brew.position.y = 0.255;
    brew.layers.set(NOINK);
    g.add(brew);
  } else if (key === "briefcase") {
    const caseMesh = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.46, 0.2), lam(null, "#5c3a21"));
    caseMesh.position.y = 0.23;
    caseMesh.castShadow = true;
    g.add(caseMesh);
    const clasp = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.07, 0.22), lam(null, "#fbbf24"));
    clasp.position.y = 0.36;
    g.add(clasp);
    const handle = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.025, 8, 10, Math.PI), lam(null, "#292524"));
    handle.position.y = 0.46;
    g.add(handle);
  } else if (key === "stack_of_files") {
    const colors = ["#ef4444", "#3b82f6", "#f59e0b", "#10b981"];
    colors.forEach((col, i) => {
      const folder = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.07, 0.34), lam(null, col));
      folder.position.set((i % 2 === 0 ? 1 : -1) * 0.02, 0.04 + i * 0.075, 0);
      folder.rotation.y = (i - 1.5) * 0.14;
      folder.castShadow = true;
      g.add(folder);
    });
  } else {
    // Unknown custom prop without a .glb asset: clean labeled box placeholder
    const crate = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.5, 0.5), lam(null, "#a855f7"));
    crate.position.y = 0.25;
    crate.castShadow = true;
    g.add(crate);
  }

  return root;
}

const _glbCache = new Map<string, THREE.Group | null>();

const proceduralPropCache = new Map<string, THREE.Group>();
export function buildPropWithOptionalGlb(propKey: string, withStand: boolean, glbUrl?: string): THREE.Group {
  const cacheKey = `${propKey}|${withStand ? 1 : 0}`;
  let base = proceduralPropCache.get(cacheKey);
  if (!base) {
    base = buildProceduralProp(propKey, withStand);
    proceduralPropCache.set(cacheKey, base);
  }
  const container = base.clone(true);
  if (!glbUrl || typeof window === "undefined") {
    return container;
  }
  const cached = _glbCache.get(glbUrl);
  if (cached) {
    const clone = cached.clone();
    container.clear();
    container.add(clone);
    return container;
  }
  if (cached === null) {
    return container;
  }
  try {
    const loader = new GLTFLoader();
    loader.load(
      glbUrl,
      (gltf) => {
        const scene = gltf.scene;
        scene.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            obj.castShadow = true;
            obj.receiveShadow = true;
          }
        });
        _glbCache.set(glbUrl, scene);
        container.clear();
        container.add(scene.clone());
      },
      undefined,
      () => {
        _glbCache.set(glbUrl, null);
      },
    );
  } catch {
    _glbCache.set(glbUrl, null);
  }
  return container;
}
