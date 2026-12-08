import type { CaptionConfig } from "./api/client";

/** PeakCut's 11 signature caption faces, bundled in frontend/public/fonts and engines/remotion-3d/public/fonts. */
export const FONT_FAMILIES = [
  "Poppins ExtraBold",
  "Poppins Black",
  "Anton",
  "Archivo Black",
  "Bebas Neue",
  "Bangers",
  "Luckiest Guy",
  "Lilita One",
  "Titan One",
  "Permanent Marker",
  "Righteous",
] as const;

export type FontFamily = (typeof FONT_FAMILIES)[number];

type PresetPatch = Pick<
  CaptionConfig,
  "fontFamily" | "style" | "wordsPerLine" | "fontSize" | "highlightColor"
>;

export interface CaptionPreset {
  id: string;
  label: string;
  hint: string;
  patch: PresetPatch;
}

/** Quick-start typography presets; every field stays individually editable afterwards. */
export const CAPTION_PRESETS: CaptionPreset[] = [
  {
    id: "bounce",
    label: "Bounce",
    hint: "Poppins ExtraBold · 3 words · yellow pop",
    patch: {
      fontFamily: "Poppins ExtraBold",
      style: "bold",
      wordsPerLine: 3,
      fontSize: 56,
      highlightColor: "#FACC15",
    },
  },
  {
    id: "hype",
    label: "Hype",
    hint: "Anton · 2 words · orange punch",
    patch: {
      fontFamily: "Anton",
      style: "bold",
      wordsPerLine: 2,
      fontSize: 64,
      highlightColor: "#FF8B33",
    },
  },
  {
    id: "box",
    label: "Box",
    hint: "Lilita One · karaoke word chips",
    patch: {
      fontFamily: "Lilita One",
      style: "karaoke",
      wordsPerLine: 3,
      fontSize: 52,
      highlightColor: "#22C55E",
    },
  },
  {
    id: "one-word",
    label: "One Word",
    hint: "Luckiest Guy · one giant word",
    patch: {
      fontFamily: "Luckiest Guy",
      style: "bold",
      wordsPerLine: 1,
      fontSize: 64,
      highlightColor: "#FACC15",
    },
  },
  {
    id: "clean",
    label: "Clean",
    hint: "Poppins Black · clean white lower-third",
    patch: {
      fontFamily: "Poppins Black",
      style: "minimal",
      wordsPerLine: 2,
      fontSize: 48,
      highlightColor: "#FFFFFF",
    },
  },
  {
    id: "minimal",
    label: "Minimal",
    hint: "Righteous · subtle 3-word caption",
    patch: {
      fontFamily: "Righteous",
      style: "minimal",
      wordsPerLine: 3,
      fontSize: 44,
      highlightColor: "#38BDF8",
    },
  },
];

export function applyCaptionPreset(current: CaptionConfig, presetId: string): CaptionConfig {
  const preset = CAPTION_PRESETS.find((p) => p.id === presetId);
  return preset ? { ...current, ...preset.patch } : current;
}

export function presetIsActive(current: CaptionConfig, preset: CaptionPreset): boolean {
  return (
    current.fontFamily === preset.patch.fontFamily &&
    current.style === preset.patch.style &&
    current.wordsPerLine === preset.patch.wordsPerLine &&
    current.fontSize === preset.patch.fontSize &&
    current.highlightColor === preset.patch.highlightColor
  );
}

/** CSS font stack for a PeakCut face (always falls back to Poppins ExtraBold). */
export function captionFontStack(fontFamily?: string): string {
  const family = fontFamily || "Poppins ExtraBold";
  return `"${family}", "Poppins ExtraBold", Inter, "Arial Black", system-ui, sans-serif`;
}
