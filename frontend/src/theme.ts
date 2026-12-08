/** The five Studio palettes; `id` maps to `data-theme` on <html> (see theme.css). */
export type ThemeId = "peakcut" | "obsidian" | "linear" | "matcha" | "crimson";

export interface ThemeSpec {
  id: ThemeId;
  name: string;
  /** Swatch colour shown in the sidebar theme bar. */
  swatch: string;
  scheme: "light" | "dark";
}

export const THEMES: ThemeSpec[] = [
  { id: "peakcut", name: "PeakCut Warm", swatch: "#FF8B33", scheme: "light" },
  { id: "obsidian", name: "Obsidian Cinema", swatch: "#F59E0B", scheme: "dark" },
  { id: "linear", name: "Midnight Linear", swatch: "#818CF8", scheme: "dark" },
  { id: "matcha", name: "Matcha Paper", swatch: "#10B981", scheme: "light" },
  { id: "crimson", name: "Crimson Noir", swatch: "#FF3B5C", scheme: "dark" },
];

export const DEFAULT_THEME: ThemeId = "peakcut";
export const THEME_STORAGE_KEY = "leviathon_theme";

export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === "string" && THEMES.some((t) => t.id === value);
}

/** Saved palette id, safely falling back to PeakCut Warm when storage is empty/corrupt. */
export function readStoredTheme(): ThemeId {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    return isThemeId(saved) ? saved : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

/** Writes `data-theme` on <html>, which every palette block in theme.css keys off. */
export function applyTheme(theme: ThemeId): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = THEMES.find((t) => t.id === theme)?.scheme ?? "light";
}
