import type React from "react";

export type Cartoon3DSetId = never;

export const SET_REGISTRY: Record<string, React.FC> = {};

export function getSetComponent(setId?: string): React.FC | null {
  if (!setId) return null;
  return null;
}
