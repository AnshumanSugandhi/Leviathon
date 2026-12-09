import type React from "react";
import { DesertedClassroom } from "./DesertedClassroom";
import { TrainCoach } from "./TrainCoach";

export type Cartoon3DSetId = "deserted-classroom" | "train-coach";

export const SET_REGISTRY: Record<Cartoon3DSetId, React.FC> = {
  "deserted-classroom": DesertedClassroom,
  "train-coach": TrainCoach,
};

export function getSetComponent(setId?: string): React.FC | null {
  if (!setId) return null;
  return SET_REGISTRY[setId as Cartoon3DSetId] ?? null;
}