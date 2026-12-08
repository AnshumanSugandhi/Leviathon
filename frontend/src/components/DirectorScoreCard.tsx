import React from "react";
import type { DirectorScore } from "../api/client";
import { Btn, Card, Pill, Spinner } from "./ui";

export const DEFAULT_SCORE: DirectorScore = {
  light: "Warm key from left, cool blue shadows, grounded contact shadow",
  texture: "Matte cel paper grain, crisp ink outlines",
  depth: "Foreground desk blur, sharp subject, soft background haze",
  motion: "Ease-out anticipation, subtle squash-and-stretch, eased camera",
  effects: "Soft rim glow, subtle vignette, fine air dust",
  sound: "Office room tone + footsteps & pop SFX locked to cuts",
};

const CUE_META: Array<{ key: keyof DirectorScore; label: string; fixes: string }> = [
  { key: "light", label: "LIGHT", fixes: "Fixes even flat lighting" },
  { key: "texture", label: "TEXTURE", fixes: "Fixes sterile flat fills" },
  { key: "depth", label: "DEPTH", fixes: "Fixes everything on one plane" },
  { key: "motion", label: "MOTION", fixes: "Fixes linear constant speed" },
  { key: "effects", label: "EFFECTS", fixes: "Fixes empty dead air" },
  { key: "sound", label: "SOUND", fixes: "Locks room tone & SFX to frames" },
];

interface Props {
  score: DirectorScore;
  onChange: (next: DirectorScore) => void;
  onSave?: () => void;
  saving?: boolean;
  dirty?: boolean;
  compact?: boolean;
}

export const DirectorScoreCard: React.FC<Props> = ({
  score,
  onChange,
  onSave,
  saving = false,
  dirty = false,
  compact = false,
}) => {
  const resetDefaults = () => onChange({ ...DEFAULT_SCORE });

  return (
    <Card
      title="6-Cue Director's Score"
      sub="Animation Director score — tweak any cue in one line before generating stills or rendering."
      right={
        <div className="row" style={{ gap: 6 }}>
          {dirty && <Pill tone="warn">Edited</Pill>}
          <Btn variant="ghost" sm onClick={resetDefaults}>
            Reset
          </Btn>
          {onSave && (
            <Btn variant="primary" sm onClick={onSave} disabled={saving}>
              {saving ? <Spinner /> : "Save Score"}
            </Btn>
          )}
        </div>
      }
    >
      <div className={compact ? "grid-2" : "grid-3"} style={{ gap: 10 }}>
        {CUE_META.map((cue) => (
          <div
            key={cue.key}
            style={{
              padding: "9px 11px",
              borderRadius: 10,
              border: "1px solid var(--line)",
              background: "var(--bg)",
            }}
          >
            <div className="row-between" style={{ marginBottom: 4 }}>
              <Pill tone="accent">{cue.label}</Pill>
              <span className="tiny">{cue.fixes}</span>
            </div>
            <input
              value={score[cue.key] || ""}
              onChange={(e) => onChange({ ...score, [cue.key]: e.target.value })}
              placeholder={DEFAULT_SCORE[cue.key]}
              style={{ fontSize: 12 }}
            />
          </div>
        ))}
      </div>
    </Card>
  );
};
