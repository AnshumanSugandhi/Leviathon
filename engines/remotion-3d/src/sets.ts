import * as THREE from "three";
import { twoTone, untone } from "./shade";
import { NOINK } from "./ink";
import { LIGHTS, LOOK } from "./lights";
import { grassHD, cobbleHD, stoneHD, planksHD, roofHD, facadeHD, cloudHD, CLOUD_DAY, CLOUD_GOLD, rep } from "./paint";

export type Vec3 = [number, number, number];

export const SET_ANCHORS: Record<string, Record<string, Vec3>> = {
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
};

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

/** Build a stylized 5-stop sky dome on the NOINK layer using untone() so Neutral tone-mapping hits exact target colours. */
export function buildSkyDome(light: "day" | "golden"): THREE.Mesh {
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

function addClouds(root: THREE.Group, light: "day" | "golden") {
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

/** Build one of the 5 modular Cartoon 3D sets with painted textures and two-tone shading. */
export function buildSet(setId: string, light: "day" | "golden"): THREE.Group {
  const root = new THREE.Group();
  root.add(buildSkyDome(light));
  addClouds(root, light);

  const grassMat = lam(rep(grassHD(), 16, 16));
  const cobbleMat = lam(rep(cobbleHD(), 6, 6));
  const stoneMat = lam(rep(stoneHD("stoneHD"), 3, 2));
  const plankMat = lam(rep(planksHD(), 6, 2));

  if (setId === "town_river") {
    // River + embankments + wooden bridge + European brick/cream town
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
    // Swing A-frame (two legs at each end, wide crossbar)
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
    // Unlit chalkboard so side sunlight never washes it out
    const board = new THREE.Mesh(
      new THREE.BoxGeometry(3.6, 2.0, 0.12),
      new THREE.MeshBasicMaterial({ color: "#273b32" }),
    );
    board.position.set(-3.5, 2.8, -5.6);
    root.add(board);
  } else {
    // stage_plaza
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

export function applyLightPreset(scene: THREE.Scene, light: "day" | "golden") {
  const L = LIGHTS[light];
  scene.fog = new THREE.Fog(untone(L.fog), L.fogNear, L.fogFar);
}
