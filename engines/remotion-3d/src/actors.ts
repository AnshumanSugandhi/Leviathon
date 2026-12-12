import * as THREE from "three";
import { INK, Pen, SKIN, bodyFront, bodySide, fxContact, headBlob, type Expr, type Outfit } from "./toon";
import { cardShade, blobMaterial, CARD_K } from "./cardshade";
import { NOINK } from "./ink";
import { LIGHTS } from "./lights";

const EXPR_MAP: Record<string, Expr> = {
  neutral: "neutral",
  smug: "smile",
  proud: "grin",
  curious: "neutral",
  worried: "nervous",
  shocked: "shock",
  panicked: "shock",
  deadpan: "neutral",
  happy: "grin",
  angry: "stern",
  stern: "stern",
  nervous: "nervous",
  scared: "shock",
  confused: "dazed",
  determined: "stern",
  relieved: "relief",
  awkward: "nervous",
};

export function mapExpr(raw: string): Expr {
  return EXPR_MAP[String(raw || "neutral").toLowerCase()] || "neutral";
}

/** Deterministic blink state (blinks every ~1.7s for 4 frames, seeded per actor). */
export function blinkAt(frame: number, seed: number): number {
  const period = 42 + (seed % 26);
  const f = (frame + seed * 13) % period;
  if (f === 0 || f === 3) return 0.5;
  if (f === 1 || f === 2) return 1;
  return 0;
}

export const WARDROBE_OUTFIT_STYLES = ["tshirt", "shirt", "coat", "hoodie"] as const;
export const WARDROBE_HAIR_STYLES = ["none", "short", "messy", "slick", "bun", "long"] as const;
export const WARDROBE_ACCESSORIES = [
  "glasses",
  "sunglasses",
  "tie",
  "lanyard",
  "headphones",
  "cap",
  "beard",
] as const;

export function makeOutfit(
  outfitColor: string,
  hat: string,
  seed: number,
  hairColor = "#4a3020",
  accentColor = "#FACC15",
): Outfit {
  const hatNorm = String(hat || "none").toLowerCase();
  const validHat = ["shako", "shako_tall", "cap", "hair", "tophat", "bonnet"].includes(hatNorm) ? hatNorm : undefined;
  return {
    jacket: outfitColor || "#357650",
    pants: "#3b3f52",
    boots: "#241726",
    hat: validHat,
    cap: accentColor || outfitColor || "#e2453c",
    hair: hairColor || "#4a3020",
    build: seed % 5 === 0 ? "stout" : "adult",
  };
}

interface CardCanvasEntry {
  ctx: CanvasRenderingContext2D;
  tex: THREE.CanvasTexture;
}

// Actor cards are repainted every frame (body sway / blink / lip-flap), so keep one canvas and one
// texture per actor instead of allocating both on every tick.
const cardCanvasCache = new Map<string, CardCanvasEntry>();

/** Draw a 2D bean-head character card (600x1000 design space) and return a Three.js CanvasTexture. */
export function drawActorTexture(
  outfit: Outfit,
  expr: Expr,
  action: string,
  facing: string,
  frame: number,
  seed: number,
  isSpeaking = false,
  cacheKey?: string,
): THREE.CanvasTexture {
  let entry = cacheKey ? cardCanvasCache.get(cacheKey) : undefined;
  if (!entry) {
    const canvas = document.createElement("canvas");
    canvas.width = 600;
    canvas.height = 1000;
    const ctx = canvas.getContext("2d")!;
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    entry = { ctx, tex };
    if (cacheKey) cardCanvasCache.set(cacheKey, entry);
  }
  const g = entry.ctx;
  g.clearRect(0, 0, 600, 1000);
  const pen = new Pen(g);
  const phase = (frame / 30) * 1.1 + seed * 0.17;
  const blink = blinkAt(frame, seed);
  const isSide = facing === "side" || action === "march" || action === "walk" || action === "run";

  if (isSide) {
    const mode = action === "march" || action === "walk" || action === "run" ? "march" : "stand";
    bodySide(pen, outfit, { phase, expr, mode, blink, seed });
  } else {
    const mode = action === "fall" ? "fall" : action === "sit" ? "sit" : "stand";
    const wave = action === "wave" ? Math.sin(frame * 0.35) : undefined;
    bodyFront(pen, outfit, { phase, expr, mode, blink, wave, seed });
  }

  // Real mouth lip-flap animation overlay synced to speaking frames.
  if (isSpeaking && action !== "fall") {
    const build = outfit.build ?? "adult";
    const torsoK = build === "stout" ? 1.15 : build === "kid" ? 0.85 : 1.1;
    const legsK = build === "stout" ? 1.32 : build === "kid" ? 1.0 : 1.4;
    const headA = build === "kid" ? 112 : 118;
    const H = headBlob(seed, headA, isSide ? 1 : 0);
    const W = 2 * H.a;
    const HH = 2 * H.b;
    const u = W / 100;
    const torsoBot = action === "sit" ? 975 - 0.2 * HH : 975 - legsK * HH;
    const chin = torsoBot - torsoK * HH;
    const hc = chin - H.b;
    const mx = isSide ? 300 + 37 * u : 300;
    const my = hc + (isSide ? 21 : 20) * u;
    const skinCol = outfit.skin ?? SKIN;

    // Cover static mouth before drawing animated talking mouth.
    pen.ell(mx, my + u, 13 * u, 9 * u, skinCol, 0);

    const openWave = Math.sin(frame * 0.9);
    const k = isSide ? 0.65 : 1.0;
    if (openWave > 0) {
      const ry = (4.5 + 3.8 * openWave) * u;
      const rx = 8.8 * u * k;
      pen.ell(mx, my + 1.5 * u, rx, ry, "#5a1e28", 2.8 * u);
      // Subtle upper teeth band & tongue accent inside open mouth
      pen.ell(mx, my - ry * 0.32, rx * 0.65, Math.max(1.8 * u, ry * 0.25), "#ffffff", 0);
      pen.ell(mx + u * k, my + ry * 0.48, rx * 0.42, Math.max(1.6 * u, ry * 0.24), "#e86e78", 0);
      pen.ell(mx, my + 1.5 * u, rx, ry, null, 2.8 * u);
    } else {
      pen.stroke([[mx - 6.5 * u * k, my + u], [mx + 6.5 * u * k, my + 0.5 * u]], 3.6 * u, INK);
    }
  }

  const tex = entry.tex;
  tex.needsUpdate = true;
  return tex;
}

export function createActorMaterial(tex: THREE.CanvasTexture, renderHeight: number): THREE.MeshLambertMaterial {
  CARD_K.uPx.value = renderHeight / 1920;
  const mat = new THREE.MeshLambertMaterial({
    map: tex,
    transparent: true,
    alphaTest: 0.45,
    side: THREE.DoubleSide,
  });
  return cardShade(mat);
}

const contactBlobMatCache = new Map<string, THREE.MeshBasicMaterial>();

export function createContactBlobMaterial(light: "day" | "golden" | "night"): THREE.MeshBasicMaterial {
  const hit = contactBlobMatCache.get(light);
  if (hit) return hit;
  const [r, g, b] = LIGHTS[light].blob;
  const hex =
    "#" +
    [r, g, b]
      .map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, "0"))
      .join("");
  const cv = document.createElement("canvas");
  cv.width = 128;
  cv.height = 128;
  fxContact(new Pen(cv.getContext("2d")!), hex);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = blobMaterial(tex);
  contactBlobMatCache.set(light, mat);
  return mat;
}

export { NOINK };
