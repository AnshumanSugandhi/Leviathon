/**
 * ChupChaap 2D tokens — palette, cast defaults, expression tokens and the
 * fast-beat camera framing table. Pure data + pure helpers: no React or
 * Remotion imports so it stays testable and reusable.
 */
import type {
  ChupBeatBlueprint,
  ChupBoardroomScreen,
  ChupCamera,
  ChupCaptionStyle,
  ChupChaap2DProps,
  ChupExpression,
  ChupHandProp,
  ChupInfoCardLayout,
  ChupPose,
  ChupPropMacro,
  ChupSetId,
  ChupStampTheme,
  ChupTagTheme,
} from "./types";

/** Crisp thick cartoon ink (never pure #000 — warm near-black). */
export const INK = "#1A161A";

export const PALETTE = {
  ink: INK,
  paper: "#F4E4C1",
  cream: "#FFFDF7",
  chai_orange: "#F08A3C",
  turmeric: "#F2B33D",
  gold: "#FFD166",
  brick: "#B9472F",
  mehndi: "#3F7D5A",
  teal: "#2C7A7B",
  indigo: "#26305C",
  sky: "#3F7FC1",
  rose: "#E07A6B",
  skin_warm: "#E3A35D",
  skin_deep: "#B8753A",
  highlight: "#FFD166",
  accent: "#E4572E",
  // Card backdrops
  backdrop_teal: "#2C7A7B",
  backdrop_mustard: "#F2B33D",
  backdrop_crimson: "#B9472F",
  backdrop_slate: "#3D4550",
} as const;

export const EXPRESSION_ORDER: readonly ChupExpression[] = [
  "calm",
  "composed",
  "smug",
  "stern",
  "shocked",
  "warm",
] as const;

export const POSE_ORDER: readonly ChupPose[] = [
  "rest",
  "hands_on_hips",
  "present_prop",
  "arms_up_shock",
  "point_out",
] as const;

export const CAMERA_ORDER: readonly ChupCamera[] = [
  "hold",
  "push_in",
  "pull_out",
  "whip_left",
  "whip_right",
  "tight_left",
  "tight_right",
] as const;

export const PROP_MACRO_ORDER: readonly ChupPropMacro[] = [
  "appraisal_5pct",
  "white_envelope_drop",
  "offer_letter_40pct",
  "calendar_3days",
  "dustbin_teaser",
  // Generic reusable macros (text/labels via beat.prop_macro_spec).
  "document_sheet",
  "dustbin_file",
  "phone_alert",
  "email_screen",
  "calendar_grid",
  "dustbin_pull_page",
  "laptop_prototype",
] as const;

export const SET_ORDER: readonly ChupSetId[] = [
  "boss_cabin",
  "worli_rooftop",
  "boardroom",
  "late_night_desk",
] as const;

export const BOARDROOM_SCREEN_ORDER: readonly ChupBoardroomScreen[] = [
  "boss_slides_x",
  "bunty_live_demo",
] as const;

export const CAPTION_STYLE_ORDER: readonly ChupCaptionStyle[] = [
  "punch_pills",
  "karaoke_gold",
  "comic_minimal",
  "none",
] as const;

/** Normalise any incoming caption style string; unknown -> default punch_pills. */
export function resolveCaptionStyle(raw: unknown): ChupCaptionStyle {
  const v = String(raw || "").trim().toLowerCase().replace(/[\s-]+/g, "_");
  if (v === "karaoke_gold" || v === "karaokegold" || v === "karaoke") return "karaoke_gold";
  if (v === "comic_minimal" || v === "comicminimal" || v === "comic") return "comic_minimal";
  if (v === "none" || v === "off" || v === "hidden") return "none";
  return "punch_pills";
}

export const INFO_CARD_LAYOUT_ORDER: readonly ChupInfoCardLayout[] = [
  "split_compare",
  "ledger_math",
  "calendar_check",
  "stamp_verdict",
  "law_title",
] as const;

export const TAG_THEME_ORDER: readonly ChupTagTheme[] = ["yellow", "green", "red", "white"] as const;
export const STAMP_THEME_ORDER: readonly ChupStampTheme[] = ["red", "green", "ink"] as const;
export const HAND_PROP_ORDER: readonly ChupHandProp[] = [
  "appraisal_paper",
  "white_envelope",
  "offer_letter",
  "paper",
  "chai_cup",
  "thick_file",
  "single_page",
  "tablet_demo",
  "signed_contract",
] as const;

export const BACKDROP_ORDER = ["teal", "mustard", "crimson", "slate"] as const;

export const BACKDROP_COLORS: Record<string, { base: string; stripe: string }> = {
  teal: { base: PALETTE.backdrop_teal, stripe: "#256566" },
  mustard: { base: PALETTE.backdrop_mustard, stripe: "#DDA02F" },
  crimson: { base: PALETTE.backdrop_crimson, stripe: "#A33D28" },
  slate: { base: PALETTE.backdrop_slate, stripe: "#343B45" },
};

export const TAG_THEME_COLORS: Record<ChupTagTheme, { fill: string; text: string }> = {
  yellow: { fill: "#FFD166", text: INK },
  green: { fill: "#5CA876", text: "#0F2417" },
  red: { fill: "#D64535", text: "#FFF3E4" },
  white: { fill: "#FFFDF7", text: INK },
};

export const STAMP_THEME_COLORS: Record<ChupStampTheme, string> = {
  red: "#C0392B",
  green: "#2E7D4F",
  ink: INK,
};

/**
 * Fast-beat framing: tight_* zoom the stage toward one screen side so the
 * 180-degree-locked cast (Bunty left / Boss right) reads as clean close-ups.
 */
export const TIGHT_FRAMING: Record<"tight_left" | "tight_right", { scale: number; focalX: number }> = {
  tight_left: { scale: 1.5, focalX: 0.32 },
  tight_right: { scale: 1.5, focalX: 0.68 },
};

export interface ExpressionTokens {
  browY: number;
  browTiltDeg: number;
  eyeOpen: number;
  eyeShape: "dot" | "wide" | "half_lid" | "narrow" | "arc_smile";
  mouth:
    | "soft_smile"
    | "crooked_smirk"
    | "tight_smirk"
    | "o_gasp"
    | "flat_tight"
    | "open_smile"
    | "small_o";
  mouthOpen: number;
  headTiltDeg: number;
  leanPx: number;
  extras: string[];
}

/** Ported from gullak_2d — same acting values, ChupChaap subset. */
export const EXPRESSION_TOKENS: Record<ChupExpression, ExpressionTokens> = {
  calm: {
    browY: 0, browTiltDeg: 0, eyeOpen: 0.86, eyeShape: "dot",
    mouth: "soft_smile", mouthOpen: 0.08, headTiltDeg: 0, leanPx: 0, extras: [],
  },
  composed: {
    browY: 0, browTiltDeg: 1, eyeOpen: 0.78, eyeShape: "dot",
    mouth: "tight_smirk", mouthOpen: 0.03, headTiltDeg: 0, leanPx: 0, extras: [],
  },
  smug: {
    browY: -1, browTiltDeg: 8, eyeOpen: 0.55, eyeShape: "half_lid",
    mouth: "crooked_smirk", mouthOpen: 0.05, headTiltDeg: 5, leanPx: 2, extras: ["raised_brow_left"],
  },
  stern: {
    browY: 2, browTiltDeg: 3, eyeOpen: 0.62, eyeShape: "half_lid",
    mouth: "tight_smirk", mouthOpen: 0.04, headTiltDeg: 1, leanPx: 0, extras: [],
  },
  shocked: {
    browY: -10, browTiltDeg: 0, eyeOpen: 1.25, eyeShape: "wide",
    mouth: "o_gasp", mouthOpen: 0.8, headTiltDeg: -4, leanPx: -4, extras: ["sweat_drop", "speed_lines"],
  },
  warm: {
    browY: 2, browTiltDeg: 4, eyeOpen: 0.7, eyeShape: "arc_smile",
    mouth: "open_smile", mouthOpen: 0.35, headTiltDeg: 4, leanPx: 2, extras: ["cheek_blush"],
  },
};

export function getExpressionTokens(expression: ChupExpression | undefined): ExpressionTokens {
  return EXPRESSION_TOKENS[expression || "calm"] || EXPRESSION_TOKENS.calm;
}

/** Normalise any raw prop name to a distinct pinned hand prop (most-specific first). */
export function resolveHandProp(raw: string | undefined | null): ChupHandProp | undefined {
  const p = String(raw || "").trim().toLowerCase();
  if (!p) return undefined;
  if (p.includes("offer")) return "offer_letter";
  if (p.includes("appraisal")) return "appraisal_paper";
  if (p.includes("envelope") || p.includes("lifafa")) return "white_envelope";
  if (p.includes("chai") || p.includes("cup") || p.includes("tea")) return "chai_cup";
  // Law #9+ distinct props (checked before the generic paper fallback).
  if (p.includes("thick") || p.includes("manila") || p.includes("kraft") || p === "file" || p.includes("file")) return "thick_file";
  if (p.includes("tablet") || p.includes("demo")) return "tablet_demo";
  if (p.includes("contract") || p.includes("signed")) return "signed_contract";
  if (p.includes("single") || p.includes("page")) return "single_page";
  if (p.includes("paper") || p.includes("letter") || p.includes("resignation")) return "paper";
  return undefined;
}

/** Convert a hex color (#RGB / #RRGGBB) to rgba(); non-hex passes through. */
export function hexToRgba(hex: string, alpha: number): string {
  const clean = String(hex || "").trim();
  if (!clean.startsWith("#")) return clean;
  const raw = clean.slice(1);
  const full = raw.length === 3 ? raw.split("").map((c) => c + c).join("") : raw;
  if (full.length !== 6) return clean;
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  if ([r, g, b].some((n) => Number.isNaN(n))) return clean;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/** True when the blueprint was passed as a raw top-level JSON (--props). */
export function isRawBlueprintProps(
  props: ChupChaap2DProps | Partial<ChupBeatBlueprint> | null | undefined
): boolean {
  if (!props || typeof props !== "object") return false;
  const candidate = props as Partial<ChupBeatBlueprint>;
  return Array.isArray(candidate.beats) && typeof candidate.total_frames === "number";
}

/**
 * Accept either the wrapped `{ blueprint }` props form or a raw
 * `chupchaap_2d/v1` blueprint passed directly via `--props`. The raw form is
 * authoritative (Remotion shallow-merges --props over defaultProps).
 */
export function resolveBlueprint(
  props: ChupChaap2DProps | null | undefined
): ChupBeatBlueprint | undefined {
  if (!props) return undefined;
  if (isRawBlueprintProps(props)) return props as unknown as ChupBeatBlueprint;
  return props.blueprint;
}

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
