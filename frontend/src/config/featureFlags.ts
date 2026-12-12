// Feature Flags for Leviathon Studio
// Set to false to hide features while keeping code intact for future re-enablement

export const FEATURE_FLAGS = {
  // Viral Clipper - hidden by default as per upgrade requirements
  SHOW_CLIPPING: false,

  // Future feature flags can be added here
  // SHOW_CEL_ANIME: true,
  // SHOW_SERIES_PIPELINE: true,
} as const;

export type FeatureFlagKey = keyof typeof FEATURE_FLAGS;