/**
 * Gullak 2D tokens — TypeScript mirror of `lab/style_bibles/gullak_2d_spec.json`.
 * Pure data + pure helpers. No React or Remotion imports so it stays testable
 * and reusable by the camera rig, stage, character rig, and overlays.
 */
import type {
  GullakAspect,
  GullakBlueprint,
  GullakCameraPreset,
  GullakCaptionConfig,
  GullakExpression,
  GullakExpressionBeat,
  GullakFramingPreset,
  GullakFxConfig,
  GullakLightTokens,
  GullakPalette,
  Gullak2DProps,
  GullakShot,
  GullakTopCardConfig,
  GullakVariant,
} from "./types";

export const EXPRESSION_ORDER: readonly GullakExpression[] = [
  "calm",
  "smug",
  "stern",
  "composed",
  "shocked",
  "dread",
  "angry",
  "warm",
  "whisper",
] as const;

export const CAMERA_PRESET_ORDER: readonly GullakCameraPreset[] = [
  "slow_dread_push",
  "parallax_pan",
  "whip_cut",
  "handheld_tension",
  "establishing_hold",
] as const;

/**
 * 2D framing presets (distinct from motion presets above): a uniform
 * zoom/pan applied to the whole CameraRig so the background plate and the
 * cast move together and characters stay anchored to floor/desk.
 * `focalX/focalY` are the frame fractions that land at screen centre.
 */
export const FRAMING_PRESETS: Record<
  GullakFramingPreset,
  { scale: number; focalX: number; focalY: number }
> = {
  wide_2shot: { scale: 1.03, focalX: 0.5, focalY: 0.54 },
  closeup_left: { scale: 1.55, focalX: 0.3, focalY: 0.6 },
  closeup_right: { scale: 1.55, focalX: 0.7, focalY: 0.6 },
  closeup_center: { scale: 1.45, focalX: 0.5, focalY: 0.6 },
};

export const FRAMING_PRESET_ORDER: readonly GullakFramingPreset[] = [
  "wide_2shot",
  "closeup_left",
  "closeup_right",
  "closeup_center",
] as const;

export function isFramingPreset(value: unknown): value is GullakFramingPreset {
  return (
    value === "wide_2shot" ||
    value === "closeup_left" ||
    value === "closeup_right" ||
    value === "closeup_center"
  );
}

/**
 * Resolve a shot's framing preset: explicit `framing_preset`/`framing` →
 * framing name used as camera_preset → inferred from actor layout (>=2
 * wide_2shot, solo closeup_* by anchor side). Legacy blueprints without the
 * field therefore still frame correctly.
 */
export function resolveFramingPreset(shot: GullakShot): GullakFramingPreset {
  const explicit =
    shot.framing_preset ||
    shot.framing ||
    shot.camera?.framing_preset ||
    shot.camera_preset ||
    shot.camera?.preset;
  if (isFramingPreset(explicit)) return explicit;
  const actors = shot.actors?.length ? shot.actors : shot.cast || [];
  if (actors.length >= 2) return "wide_2shot";
  const ax = actors[0]?.anchor?.x ?? 0.5;
  if (ax < 0.42) return "closeup_left";
  if (ax > 0.58) return "closeup_right";
  return "closeup_center";
}

export const ASPECT_DIMENSIONS: Record<GullakAspect, { width: number; height: number }> = {
  "9:16": { width: 1080, height: 1920 },
  "16:9": { width: 1920, height: 1080 },
};

export const PARALLAX_DEPTHS: Record<string, number> = {
  sky: 0.06,
  far_backdrop: 0.16,
  mid_architecture: 0.34,
  set_floor: 0.52,
  characters: 0.66,
  foreground_frame: 0.88,
  atmosphere: 0.3,
  overlay: 0.0,
};

export const PALETTES: Record<GullakVariant, GullakPalette> = {
  deadlock_gullak_horror: {
    ink: "#15111C",
    night_indigo: "#1D2748",
    midnight_blue: "#2B3566",
    sodium_amber: "#F0A33C",
    lamp_gold: "#FFC857",
    sickly_teal: "#2E6F68",
    moss_teal: "#3F8F82",
    brick_rust: "#A9412F",
    dried_blood: "#7A1E1E",
    bone_cream: "#EFE3C8",
    shadow_plum: "#3A2B45",
    skin_ochre: "#D9954A",
    skin_deep: "#B8753A",
    highlight: "#FFC857",
    accent: "#E4572E",
    paper: "#EFE3C8",
  },
  chupchaap_2d_film: {
    ink: "#231B22",
    paper_cream: "#F4E4C1",
    chai_orange: "#F08A3C",
    turmeric_gold: "#F2B33D",
    brick_red: "#B9472F",
    mehndi_green: "#3F7D5A",
    peacock_teal: "#2C7A7B",
    indigo_shadow: "#26305C",
    sky_blue: "#3F7FC1",
    sunset_rose: "#E07A6B",
    skin_warm: "#E3A35D",
    skin_deep: "#B8753A",
    highlight: "#FFD166",
    accent: "#E4572E",
    paper: "#F4E4C1",
  },
};

export const LIGHT_PRESETS: Record<string, GullakLightTokens> = {
  sodium_lamp_night: { key: "#F0A33C", ambient: "#1B2440", rim: "#FFC857", shadow: "#0B0F20", fog: "#3A4166" },
  moonlit_teal: { key: "#6FA8A0", ambient: "#1A2A3A", rim: "#B6E3D8", shadow: "#080F1A", fog: "#24424A" },
  blackout_torch: { key: "#FFD37A", ambient: "#0A0A12", rim: "#F0A33C", shadow: "#05060C", fog: "#1A1626" },
  red_alarm: { key: "#D64535", ambient: "#1E1018", rim: "#FF8066", shadow: "#09060A", fog: "#3A1418" },
  cold_tube_flicker: { key: "#BFE3D0", ambient: "#16222A", rim: "#E9FFF4", shadow: "#070D10", fog: "#2A3B3D" },
  golden_hour_balcony: { key: "#F2B33D", ambient: "#E8B37A", rim: "#FFD166", shadow: "#4A3550", fog: "#F4C88E" },
  evening_tube_warm: { key: "#F4D69A", ambient: "#6D5C86", rim: "#FFE2A8", shadow: "#2B2647", fog: "#8B7AA0" },
  lamp_lit_interior: { key: "#F0A33C", ambient: "#4B3A5C", rim: "#FFC857", shadow: "#241D36", fog: "#6B5674" },
  morning_courtyard: { key: "#FFE9B0", ambient: "#A9D6E5", rim: "#FFF3C4", shadow: "#4B5878", fog: "#CFE7EF" },
};

export const DEFAULT_EXPRESSION_TOKENS: Record<
  GullakExpression,
  {
    browY: number;
    browTiltDeg: number;
    eyeOpen: number;
    eyeShape: "dot" | "wide" | "half_lid" | "narrow" | "arc_smile";
    mouth: "soft_smile" | "crooked_smirk" | "tight_smirk" | "o_gasp" | "flat_tight" | "snarl" | "open_smile" | "small_o";
    mouthOpen: number;
    headTiltDeg: number;
    leanPx: number;
    extras: string[];
  }
> = {
  calm: { browY: 0, browTiltDeg: 0, eyeOpen: 0.86, eyeShape: "dot", mouth: "soft_smile", mouthOpen: 0.08, headTiltDeg: 0, leanPx: 0, extras: [] },
  smug: { browY: -1, browTiltDeg: 8, eyeOpen: 0.55, eyeShape: "half_lid", mouth: "crooked_smirk", mouthOpen: 0.05, headTiltDeg: 5, leanPx: 2, extras: ["raised_brow_left"] },
  // Calm strategist: focused flat brows, confident half-lidded eyes, subtle closed
  // smirk. No vein mark / stress lines (extras stay empty) — quiet authority.
  stern: { browY: 2, browTiltDeg: 3, eyeOpen: 0.62, eyeShape: "half_lid", mouth: "tight_smirk", mouthOpen: 0.04, headTiltDeg: 1, leanPx: 0, extras: [] },
  composed: { browY: 0, browTiltDeg: 1, eyeOpen: 0.78, eyeShape: "dot", mouth: "tight_smirk", mouthOpen: 0.03, headTiltDeg: 0, leanPx: 0, extras: [] },
  shocked: { browY: -10, browTiltDeg: 0, eyeOpen: 1.25, eyeShape: "wide", mouth: "o_gasp", mouthOpen: 0.8, headTiltDeg: -4, leanPx: -4, extras: ["sweat_drop", "speed_lines"] },
  dread: { browY: -4, browTiltDeg: -6, eyeOpen: 0.92, eyeShape: "dot", mouth: "flat_tight", mouthOpen: 0.05, headTiltDeg: -3, leanPx: 1, extras: ["under_eye_shadow"] },
  angry: { browY: 3, browTiltDeg: -18, eyeOpen: 0.82, eyeShape: "narrow", mouth: "snarl", mouthOpen: 0.25, headTiltDeg: 0, leanPx: 5, extras: ["vein_mark", "speed_lines"] },
  warm: { browY: 2, browTiltDeg: 4, eyeOpen: 0.7, eyeShape: "arc_smile", mouth: "open_smile", mouthOpen: 0.35, headTiltDeg: 4, leanPx: 2, extras: ["cheek_blush"] },
  whisper: { browY: 1, browTiltDeg: -3, eyeOpen: 0.68, eyeShape: "half_lid", mouth: "small_o", mouthOpen: 0.18, headTiltDeg: 8, leanPx: 6, extras: ["finger_to_lips", "whisper_lines"] },
};

export const DEFAULT_TOP_CARD_CONFIG: GullakTopCardConfig = {
  enabled: true,
  position: "top",
  topPct: 8,
  variant: "horror",
  fontFamily: "Anton",
  fontSize: 56,
  accent: "#FFC857",
  backgroundColor: "rgba(11, 14, 26, 0.86)",
  textColor: "#F3E9D2",
  borderColor: "#E4572E",
  maxWords: 5,
  showIndex: true,
};

export const DEFAULT_CAPTION_CONFIG: GullakCaptionConfig = {
  enabled: true,
  position: "bottom",
  bottomPct: 18,
  style: "bold",
  fontSize: 54,
  highlightColor: "#FFC857",
  fontFamily: "Poppins ExtraBold",
  wordsPerLine: 3,
  uppercase: true,
  outlineWidth: 4,
};

export const DEFAULT_FX_CONFIG: GullakFxConfig = {
  vignette: true,
  filmGrain: true,
  zoomPunch: false,
  flashOnCuts: false,
  impactShake: false,
  dustMotes: true,
  rain: false,
  fog: false,
};

export const VARIANT_DEFAULTS: Record<
  GullakVariant,
  {
    topCardConfig: GullakTopCardConfig;
    captionConfig: GullakCaptionConfig;
    fxConfig: GullakFxConfig;
  }
> = {
  deadlock_gullak_horror: {
    topCardConfig: {
      ...DEFAULT_TOP_CARD_CONFIG,
      variant: "horror",
      fontFamily: "Anton",
      fontSize: 56,
      accent: "#FFC857",
      backgroundColor: "rgba(11, 14, 26, 0.86)",
      textColor: "#F3E9D2",
      borderColor: "#E4572E",
    },
    captionConfig: {
      ...DEFAULT_CAPTION_CONFIG,
      style: "bold",
      fontSize: 54,
      highlightColor: "#FFC857",
    },
    fxConfig: {
      ...DEFAULT_FX_CONFIG,
      zoomPunch: true,
      flashOnCuts: true,
      impactShake: true,
      fog: true,
    },
  },
  chupchaap_2d_film: {
    topCardConfig: {
      ...DEFAULT_TOP_CARD_CONFIG,
      variant: "law",
      fontFamily: "BebasNeue",
      fontSize: 52,
      accent: "#FFD166",
      backgroundColor: "rgba(27, 23, 37, 0.84)",
      textColor: "#F4E4C1",
      borderColor: "#F08A3C",
    },
    captionConfig: {
      ...DEFAULT_CAPTION_CONFIG,
      style: "karaoke",
      fontSize: 54,
      highlightColor: "#FFD166",
    },
    fxConfig: {
      ...DEFAULT_FX_CONFIG,
      zoomPunch: false,
      flashOnCuts: false,
      impactShake: false,
      fog: false,
    },
  },
};

export const DEFAULT_SET = "office_evening";

export function dimensionsForAspect(aspect: string | undefined): { width: number; height: number } {
  return aspect === "16:9" ? ASPECT_DIMENSIONS["16:9"] : ASPECT_DIMENSIONS["9:16"];
}

export function getPalette(variant: GullakVariant): GullakPalette {
  return PALETTES[variant] || PALETTES.deadlock_gullak_horror;
}

export function getLightTokens(variant: GullakVariant, lightName?: string): GullakLightTokens {
  if (lightName && LIGHT_PRESETS[lightName]) return LIGHT_PRESETS[lightName];
  return variant === "deadlock_gullak_horror" ? LIGHT_PRESETS.sodium_lamp_night : LIGHT_PRESETS.golden_hour_balcony;
}

export function getExpressionTokens(expression: GullakExpression) {
  return DEFAULT_EXPRESSION_TOKENS[expression] || DEFAULT_EXPRESSION_TOKENS.calm;
}

/**
 * Resolve the active expression for a shot at progress 0..1 using the shot's
 * expression_sequence (if any), falling back to the first actor's expression.
 */
export function resolveShotExpression(shot: GullakShot, progress: number): GullakExpression {
  const seq: GullakExpressionBeat[] = [...(shot.expression_sequence || [])].sort((a, b) => a.at_pct - b.at_pct);
  let current: GullakExpression | undefined;
  for (const beat of seq) {
    if (progress >= beat.at_pct) current = beat.expression;
  }
  if (current) return current;
  const actorExpr = shot.actors?.[0]?.expression as GullakExpression | undefined;
  return actorExpr || "calm";
}

/** Truncate TopCard text to the spoken-receipt word cap (hard max 5 words). */
export function clampTopCardWords(text: string, maxWords = 5): string {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean);
  return words.slice(0, Math.max(1, Math.min(5, maxWords))).join(" ");
}

/** True when `--props` carried a raw blueprint at the top level (not `{blueprint}`). */
export function isRawBlueprintProps(
  props: Gullak2DProps | Partial<GullakBlueprint> | null | undefined
): boolean {
  if (!props || typeof props !== "object") return false;
  const candidate = props as Partial<GullakBlueprint>;
  return (
    Array.isArray(candidate.shots) &&
    (typeof candidate.total_frames === "number" ||
      typeof candidate.variant === "string" ||
      typeof candidate.schema_version === "string")
  );
}

/**
 * Accept either the Remotion props wrapper `{ blueprint, ... }` or a raw
 * `gullak_2d/v1` blueprint JSON passed directly via `--props`.
 *
 * ROOT-CAUSE FIX (Law #8 QA): Remotion shallow-merges `--props` over
 * `defaultProps`, so a raw blueprint (no `blueprint` key) leaves the stale
 * deadlock-prototype `props.blueprint` (180 frames / horror / "Gullak 2D
 * prototype") in place while raw `shots/total_frames/variant` arrive at the
 * top level. Preferring `props.blueprint` first therefore rendered the 6s
 * horror prototype and ignored Boss/Bunty, per-shot TopCards and the warm
 * film palette. A raw top-level blueprint is authoritative and wins first;
 * the wrapped form is used only when no raw fields are present.
 */
export function resolveGullakBlueprint(props: Gullak2DProps | null | undefined): GullakBlueprint | undefined {
  if (!props) return undefined;
  if (isRawBlueprintProps(props)) {
    return props as unknown as GullakBlueprint;
  }
  if (props.blueprint && Array.isArray(props.blueprint.shots)) return props.blueprint;
  if (props.blueprint) return props.blueprint;
  return undefined;
}

/** Convert a hex color (#RGB or #RRGGBB) to rgba(); non-hex input is returned as-is. */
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

export function buildDefaultBlueprintProps(variant: GullakVariant = "deadlock_gullak_horror") {
  const dims = dimensionsForAspect("9:16");
  const v = VARIANT_DEFAULTS[variant];
  const palette = getPalette(variant);
  const fps = 30;
  const totalFrames = 180;
  return {
    blueprint: {
      schema_version: "gullak_2d/v1",
      engine: "gullak_2d",
      title: "Gullak 2D Preview",
      variant,
      channel: variant === "deadlock_gullak_horror" ? "deadlock" : "chupchaap",
      visual_style: variant,
      visual_render_mode: "2d_gullak",
      aspect: "9:16" as const,
      width: dims.width,
      height: dims.height,
      fps,
      total_frames: totalFrames,
      duration_sec: totalFrames / fps,
      cast: [
        {
          id: "narrator",
          name: "Kabir",
          role: "narrator",
          outfit_style: variant === "deadlock_gullak_horror" ? "hoodie" : "kurta",
          outfit_color: variant === "deadlock_gullak_horror" ? "#2B3566" : "#3D3430",
          accent_color: variant === "deadlock_gullak_horror" ? palette.highlight : "#C9A86A",
          hair_style: variant === "deadlock_gullak_horror" ? "short" : "messy",
          hair_color: palette.ink,
          accessories: variant === "chupchaap_2d_film" ? ["glasses", "stubble"] : [],
          skin_color: palette.skin_warm || "#D9954A",
          voice_id: "",
          scale: 1,
        },
      ],
      shots: [
        {
          id: "shot_01",
          index: 0,
          a: 0,
          b: totalFrames,
          start_sec: 0,
          end_sec: totalFrames / fps,
          trigger_word_index: 0,
          set_id: "office_evening",
          light: variant === "deadlock_gullak_horror" ? "sodium_lamp_night" : "lamp_lit_interior",
          camera_preset: "establishing_hold" as const,
          camera: { preset: "establishing_hold" as const, direction: 1, intensity: 1 },
          layers: [
            { id: "sky", plane: "sky", asset: "proc:sky:night", parallax_depth: 0.06, drift: 4, z: 0, base_scale: 1.04 },
            { id: "far_backdrop", plane: "far_backdrop", asset: "proc:far_backdrop:chawl", parallax_depth: 0.16, drift: 8, z: 10 },
            { id: "mid_architecture", plane: "mid_architecture", asset: "proc:mid_architecture:office", parallax_depth: 0.34, drift: 12, z: 20 },
            { id: "set_floor", plane: "set_floor", asset: "proc:set_floor:office", parallax_depth: 0.52, drift: 16, z: 30 },
            { id: "foreground_frame", plane: "foreground_frame", asset: "proc:foreground_frame:desk", parallax_depth: 0.88, drift: 22, z: 70 },
          ],
          actors: [
            {
              cast_id: "narrator",
              expression: "calm" as const,
              action: "talk",
              facing: "camera",
              anchor: { x: 0.5, y: 0.9 },
              layer_depth: 0.66,
              talk: true,
              scale: 1,
            },
          ],
          props: [],
          expression_sequence: [
            { at_pct: 0, expression: "calm" as const },
            { at_pct: 0.6, expression: "dread" as const },
          ],
          // No hardcoded prototype label: preview shows no TopCard until a
          // real blueprint supplies per-shot receipt text.
          top_card: null,
          fx: { flash_at_start: false, impact_kick: false, zoom_punch: false, rain: false, fog: variant === "deadlock_gullak_horror" },
        },
      ],
      topCardConfig: v.topCardConfig,
      captionConfig: v.captionConfig,
      fxConfig: v.fxConfig,
      words: [
        { w: "Gullak", s: 0.3, e: 1.1, speaker: "narrator", shot_index: 0 },
        { w: "do", s: 1.1, e: 1.6, speaker: "narrator", shot_index: 0 },
        { w: "zero", s: 1.6, e: 2.4, speaker: "narrator", shot_index: 0 },
      ],
      director_score: {
        light: "Sodium lamp vs indigo shadow",
        texture: "Paper grain + ink outline",
        depth: "Multi-plane parallax cutouts",
        motion: "Eased camera push + breathing rig",
        effects: "Vignette, grain, dust motes",
        sound: "Ambient room tone + light drone",
      },
    },
    words: [
      { w: "Gullak", s: 0.3, e: 1.1, speaker: "narrator", shot_index: 0 },
      { w: "do", s: 1.1, e: 1.6, speaker: "narrator", shot_index: 0 },
      { w: "zero", s: 1.6, e: 2.4, speaker: "narrator", shot_index: 0 },
    ],
    topCardConfig: v.topCardConfig,
    captionConfig: v.captionConfig,
    fxConfig: v.fxConfig,
    showDirectorStrip: false,
  };
}
