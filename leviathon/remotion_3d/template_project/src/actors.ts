import * as THREE from "three";
import { Pen, bodyFront, bodySide, fxContact, type Expr, type Outfit } from "./toon";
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

export function makeOutfit(outfitColor: string, hat: string, seed: number): Outfit {
  const hatNorm = String(hat || "none").toLowerCase();
  const validHat = ["shako", "shako_tall", "cap", "hair", "tophat", "bonnet"].includes(hatNorm) ? hatNorm : undefined;
  return {
    jacket: outfitColor || "#357650",
    pants: "#3b3f52",
    boots: "#241726",
    hat: validHat,
    cap: outfitColor || "#e2453c",
    hair: "#4a3020",
    build: seed % 5 === 0 ? "stout" : "adult",
  };
}

/** Draw a 2D bean-head character card (600x1000 design space) and return a Three.js CanvasTexture. */
export function drawActorTexture(
  outfit: Outfit,
  expr: Expr,
  action: string,
  facing: string,
  frame: number,
  seed: number,
): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = 600;
  cv.height = 1000;
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, 600, 1000);
  const pen = new Pen(g);
  const phase = (frame / 30) * 1.1 + seed * 0.17;
  const blink = blinkAt(frame, seed);

  if (facing === "side" || action === "march" || action === "walk" || action === "run") {
    const mode = action === "march" || action === "walk" || action === "run" ? "march" : "stand";
    bodySide(pen, outfit, { phase, expr, mode, blink, seed });
  } else {
    const mode = action === "fall" ? "fall" : action === "sit" ? "sit" : "stand";
    const wave = action === "wave" ? Math.sin(frame * 0.35) : undefined;
    bodyFront(pen, outfit, { phase, expr, mode, blink, wave, seed });
  }

  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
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

export function createContactBlobMaterial(light: "day" | "golden"): THREE.MeshBasicMaterial {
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
  return blobMaterial(tex);
}

export { NOINK };
