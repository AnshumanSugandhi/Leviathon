import React, { useState, useCallback } from "react";
import { Card, Field, Btn, Pill } from "./ui";
import type { CaptionConfig, FxConfig, TopCardConfig } from "../api/client";

// Default configurations from engines/remotion-3d/src/types.ts
const DEFAULT_CAPTION: CaptionConfig = {
  enabled: true,
  position: "bottom",
  bottomPct: 15,
  style: "pill",
  fontSize: 52,
  highlightColor: "#FACC15",
  fontFamily: "Poppins ExtraBold",
  wordsPerLine: 3,
  uppercase: true,
  outlineWidth: 4,
};

const DEFAULT_FX: FxConfig = {
  vignette: false,
  filmGrain: false,
  zoomPunch: false,
  flashOnCuts: false,
  impactShake: true,
  showHudBadges: true,
  showStyleOverlay: true,
  showVisualInserts: true,
};

const DEFAULT_TOP_CARD: TopCardConfig = {
  enabled: true,
  topPct: 9,
  widthPct: 88,
  opacity: 1,
};

// Type-safe defaults for TopCardConfig
const DEFAULT_TOP_CARD_VALUES = {
  enabled: true as boolean,
  topPct: 9 as number,
  widthPct: 88 as number,
  opacity: 1 as number,
};

const CAPTION_STYLES = [
  { id: "pill" as const, name: "Dark Pill", hint: "Translucent rounded box · white bold" },
  { id: "bold" as const, name: "MrBeast Bold", hint: "Thick stroke · no box · punchy caps" },
  { id: "karaoke" as const, name: "Karaoke Box", hint: "Accent fills only the spoken word" },
  { id: "minimal" as const, name: "Clean Minimal", hint: "Crisp shadow · subtle lower-third" },
] as const;

const CAPTION_POSITIONS = [
  { id: "bottom" as const, label: "Bottom" },
  { id: "middle" as const, label: "Center" },
  { id: "top" as const, label: "Top" },
] as const;

const FONT_FAMILIES = [
  "Poppins ExtraBold",
  "Inter",
  "Montserrat",
  "Roboto",
  "Bebas Neue",
  "Anton",
  "Oswald",
  "Rajdhani",
  "Space Grotesk",
  "Syne",
  "Plus Jakarta Sans",
] as const;

const CAPTION_COLORS = [
  { hex: "#FACC15", label: "Yellow" },
  { hex: "#FF8B33", label: "Brand Orange" },
  { hex: "#22C55E", label: "Green" },
  { hex: "#38BDF8", label: "Cyan" },
  { hex: "#FFFFFF", label: "White" },
  { hex: "#F472B6", label: "Pink" },
  { hex: "#A78BFA", label: "Purple" },
  { hex: "#60A5FA", label: "Blue" },
] as const;

interface OverlayLayerPanelProps {
  caption: CaptionConfig;
  onCaptionChange: (patch: Partial<CaptionConfig>) => void;
  fxConfig: FxConfig;
  onFxConfigChange: (patch: Partial<FxConfig>) => void;
  topCardConfig: TopCardConfig;
  onTopCardConfigChange: (patch: Partial<TopCardConfig>) => void;
}

export const OverlayLayerPanel: React.FC<OverlayLayerPanelProps> = ({
  caption,
  onCaptionChange,
  fxConfig,
  onFxConfigChange,
  topCardConfig,
  onTopCardConfigChange,
}) => {
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({
    topCard: true,
    captions: true,
    fxHud: true,
  });

  const toggleSection = useCallback((section: string) => {
    setExpandedSections((prev) => ({ ...prev, [section]: !prev[section] }));
  }, []);

  // TopCard Layer - clamp values
  const topPctVal: number = topCardConfig.topPct ?? DEFAULT_TOP_CARD_VALUES.topPct;
  const widthPctVal: number = topCardConfig.widthPct ?? DEFAULT_TOP_CARD_VALUES.widthPct;
  const opacityVal: number = topCardConfig.opacity ?? DEFAULT_TOP_CARD_VALUES.opacity;
  const enabledVal: boolean = topCardConfig.enabled ?? DEFAULT_TOP_CARD_VALUES.enabled;

  const clampedTopCard = {
    enabled: enabledVal,
    topPct: Math.max(4, Math.min(35, topPctVal)),
    widthPct: Math.max(60, Math.min(94, widthPctVal)),
    opacity: Math.max(0.5, Math.min(1, opacityVal)),
  };

  return (
    <Card title="Overlay Layer Panel" sub="Controls the external UI stack above the 3D canvas (TopCard, Captions, FX & HUD)">
      <div style={{ display: "grid", gap: 12 }}>

        {/* TOP CARD LAYER */}
        <div
          style={{
            border: "1px solid var(--line)",
            borderRadius: 10,
            background: "var(--card)",
            overflow: "hidden",
          }}
        >
          <button
            type="button"
            className="row-between"
            style={{
              width: "100%",
              padding: "12px 16px",
              background: "transparent",
              border: "none",
              color: "var(--fg)",
              fontSize: 14,
              fontWeight: 600,
              cursor: "pointer",
              textAlign: "left",
            }}
            onClick={() => toggleSection("topCard")}
          >
            <div className="row" style={{ gap: 8, alignItems: "center" }}>
              <span style={{ fontSize: 12 }}>{expandedSections.topCard ? "▼" : "▶"}</span>
              <strong>TopCard Layer</strong>
              <Pill tone={clampedTopCard.enabled ? "ok" : "warn"}>
                {clampedTopCard.enabled ? "ON" : "OFF"}
              </Pill>
            </div>
            <span className="tiny">Top-half proof/HUD card stack</span>
          </button>

          {expandedSections.topCard && (
            <div style={{ padding: "16px", display: "grid", gap: 12 }}>
              <label className="row" style={{ gap: 8, alignItems: "center", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={clampedTopCard.enabled}
                  onChange={(e) => onTopCardConfigChange({ enabled: e.target.checked })}
                  style={{ width: "auto" }}
                />
                <span style={{ fontWeight: 600 }}>Master Toggle</span>
              </label>

              <div style={{ display: "grid", gap: 8 }}>
                <label className="tiny">Vertical Position (topPct: 4–35%)</label>
                <div className="row" style={{ gap: 8, alignItems: "center" }}>
                  <input
                    type="range"
                    min={4}
                    max={35}
                    step={1}
                    value={clampedTopCard.topPct}
                    onChange={(e) => onTopCardConfigChange({ topPct: Number(e.target.value) })}
                    style={{ flex: 1 }}
                  />
                  <input
                    type="number"
                    min={4}
                    max={35}
                    step={1}
                    value={clampedTopCard.topPct}
                    onChange={(e) => onTopCardConfigChange({ topPct: Number(e.target.value) })}
                    style={{ width: 70, padding: "4px 8px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  />
                </div>
              </div>

              <div style={{ display: "grid", gap: 8 }}>
                <label className="tiny">Card Width (widthPct: 60–94%)</label>
                <div className="row" style={{ gap: 8, alignItems: "center" }}>
                  <input
                    type="range"
                    min={60}
                    max={94}
                    step={1}
                    value={clampedTopCard.widthPct}
                    onChange={(e) => onTopCardConfigChange({ widthPct: Number(e.target.value) })}
                    style={{ flex: 1 }}
                  />
                  <input
                    type="number"
                    min={60}
                    max={94}
                    step={1}
                    value={clampedTopCard.widthPct}
                    onChange={(e) => onTopCardConfigChange({ widthPct: Number(e.target.value) })}
                    style={{ width: 70, padding: "4px 8px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  />
                </div>
              </div>

              <div style={{ display: "grid", gap: 8 }}>
                <label className="tiny">Opacity (0.5–1.0)</label>
                <div className="row" style={{ gap: 8, alignItems: "center" }}>
                  <input
                    type="range"
                    min={0.5}
                    max={1}
                    step={0.05}
                    value={clampedTopCard.opacity}
                    onChange={(e) => onTopCardConfigChange({ opacity: Number(e.target.value) })}
                    style={{ flex: 1 }}
                  />
                  <input
                    type="number"
                    min={0.5}
                    max={1}
                    step={0.05}
                    value={clampedTopCard.opacity}
                    onChange={(e) => onTopCardConfigChange({ opacity: Number(e.target.value) })}
                    style={{ width: 70, padding: "4px 8px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  />
                </div>
              </div>

              <div className="tiny" style={{ color: "var(--dim)", fontSize: 11 }}>
                TopCard renders in the upper third of 9:16. Adjust topPct to avoid safe-zone clashes with platform UI.
              </div>
            </div>
          )}
        </div>

        {/* CAPTIONS LAYER */}
        <div
          style={{
            border: "1px solid var(--line)",
            borderRadius: 10,
            background: "var(--card)",
            overflow: "hidden",
          }}
        >
          <button
            type="button"
            className="row-between"
            style={{
              width: "100%",
              padding: "12px 16px",
              background: "transparent",
              border: "none",
              color: "var(--fg)",
              fontSize: 14,
              fontWeight: 600,
              cursor: "pointer",
              textAlign: "left",
            }}
            onClick={() => toggleSection("captions")}
          >
            <div className="row" style={{ gap: 8, alignItems: "center" }}>
              <span style={{ fontSize: 12 }}>{expandedSections.captions ? "▼" : "▶"}</span>
              <strong>Captions Layer</strong>
              <Pill tone={caption.enabled ? "ok" : "warn"}>
                {caption.enabled ? "ON" : "OFF"}
              </Pill>
            </div>
            <span className="tiny">PeakCut burned-in captions</span>
          </button>

          {expandedSections.captions && (
            <div style={{ padding: "16px", display: "grid", gap: 12 }}>
              <label className="row" style={{ gap: 8, alignItems: "center", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={caption.enabled}
                  onChange={(e) => onCaptionChange({ enabled: e.target.checked })}
                  style={{ width: "auto" }}
                />
                <span style={{ fontWeight: 600 }}>Master Toggle</span>
              </label>

              <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                  <label className="tiny">Position</label>
                  <select
                    value={caption.position}
                    onChange={(e) => onCaptionChange({ position: e.target.value as any })}
                    style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  >
                    {CAPTION_POSITIONS.map((p) => (
                      <option key={p.id} value={p.id}>{p.label}</option>
                    ))}
                  </select>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                  <label className="tiny">Style</label>
                  <select
                    value={caption.style}
                    onChange={(e) => onCaptionChange({ style: e.target.value as any })}
                    style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  >
                    {CAPTION_STYLES.map((s) => (
                      <option key={s.id} value={s.id} title={s.hint}>{s.name}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 120 }}>
                  <label className="tiny">Font Size</label>
                  <input
                    type="number"
                    min={20}
                    max={120}
                    step={2}
                    value={caption.fontSize}
                    onChange={(e) => onCaptionChange({ fontSize: Number(e.target.value) })}
                    style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 100 }}
                  />
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                  <label className="tiny">Words Per Line (1–4)</label>
                  <input
                    type="number"
                    min={1}
                    max={4}
                    step={1}
                    value={caption.wordsPerLine}
                    onChange={(e) => onCaptionChange({ wordsPerLine: Number(e.target.value) })}
                    style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 100 }}
                  />
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                  <label className="tiny">Outline Width (0–10px)</label>
                  <input
                    type="number"
                    min={0}
                    max={10}
                    step={1}
                    value={caption.outlineWidth}
                    onChange={(e) => onCaptionChange({ outlineWidth: Number(e.target.value) })}
                    style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 100 }}
                  />
                </div>
              </div>

              <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                  <label className="tiny">Font Family (PeakCut)</label>
                  <select
                    value={caption.fontFamily}
                    onChange={(e) => onCaptionChange({ fontFamily: e.target.value })}
                    style={{
                      padding: "6px 10px",
                      fontSize: 13,
                      borderRadius: 6,
                      border: "1px solid var(--line)",
                      background: "var(--bg)",
                      color: "var(--fg)",
                      fontFamily: caption.fontFamily,
                    }}
                  >
                    {FONT_FAMILIES.map((f) => (
                      <option key={f} value={f} style={{ fontFamily: f }}>{f}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="tiny">Highlight Color</label>
                <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center", marginTop: 4 }}>
                  {CAPTION_COLORS.map((col) => (
                    <button
                      key={col.hex}
                      type="button"
                      className={`caption-swatch${caption.highlightColor.toUpperCase() === col.hex ? " active" : ""}`}
                      style={{
                        background: col.hex,
                        width: 28,
                        height: 28,
                        borderRadius: 6,
                        border: caption.highlightColor.toUpperCase() === col.hex ? "2px solid var(--brand)" : "1px solid var(--line)",
                        cursor: "pointer",
                      }}
                      onClick={() => onCaptionChange({ highlightColor: col.hex })}
                      title={col.label}
                    />
                  ))}
                  <input
                    type="color"
                    value={caption.highlightColor}
                    onChange={(e) => onCaptionChange({ highlightColor: e.target.value })}
                    style={{ width: 40, height: 28, borderRadius: 6, border: "1px solid var(--line)", cursor: "pointer" }}
                    title="Custom color"
                  />
                </div>
              </div>

              <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={caption.uppercase}
                    onChange={(e) => onCaptionChange({ uppercase: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Uppercase</span>
                </label>
              </div>

              {/* Safe zone bottomPct slider */}
              <div style={{ display: "grid", gap: 8 }}>
                <label className="row" style={{ gap: 8, alignItems: "center" }}>
                  <span className="tiny">Safe-Zone Bottom Offset (bottomPct: 5–35%)</span>
                  <span className="tiny" style={{ color: "var(--dim)", fontSize: 11 }}>
                    YT Shorts safe: 15–25% · IG Reels safe: 18–28%
                  </span>
                </label>
                <div className="row" style={{ gap: 8, alignItems: "center" }}>
                  <input
                    type="range"
                    min={5}
                    max={35}
                    step={1}
                    value={caption.bottomPct ?? DEFAULT_CAPTION.bottomPct}
                    onChange={(e) => onCaptionChange({ bottomPct: Number(e.target.value) })}
                    style={{ flex: 1 }}
                  />
                  <input
                    type="number"
                    min={5}
                    max={35}
                    step={1}
                    value={caption.bottomPct ?? DEFAULT_CAPTION.bottomPct}
                    onChange={(e) => onCaptionChange({ bottomPct: Number(e.target.value) })}
                    style={{ width: 70, padding: "4px 8px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                  />
                </div>
                <div className="row" style={{ gap: 8 }}>
                  {[
                    { pct: 15, label: "YT Shorts" },
                    { pct: 18, label: "IG Reels" },
                    { pct: 25, label: "Safe Max" },
                  ].map(({ pct, label }) => (
                    <Btn
                      key={pct}
                      variant="ghost"
                      sm
                      onClick={() => onCaptionChange({ bottomPct: pct })}
                      style={{ fontSize: 11, padding: "4px 8px" }}
                    >
                      {label} ({pct}%)
                    </Btn>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* FX & HUD LAYER */}
        <div
          style={{
            border: "1px solid var(--line)",
            borderRadius: 10,
            background: "var(--card)",
            overflow: "hidden",
          }}
        >
          <button
            type="button"
            className="row-between"
            style={{
              width: "100%",
              padding: "12px 16px",
              background: "transparent",
              border: "none",
              color: "var(--fg)",
              fontSize: 14,
              fontWeight: 600,
              cursor: "pointer",
              textAlign: "left",
            }}
            onClick={() => toggleSection("fxHud")}
          >
            <div className="row" style={{ gap: 8, alignItems: "center" }}>
              <span style={{ fontSize: 12 }}>{expandedSections.fxHud ? "▼" : "▶"}</span>
              <strong>FX & HUD Layer</strong>
            </div>
            <span className="tiny">Post-effects & overlay toggles</span>
          </button>

          {expandedSections.fxHud && (
            <div style={{ padding: "16px", display: "grid", gap: 8 }}>
              <div className="tiny" style={{ fontWeight: 600, color: "var(--muted)", letterSpacing: 0.5, marginBottom: 4 }}>
                POST EFFECTS
              </div>
              <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.impactShake ?? DEFAULT_FX.impactShake}
                    onChange={(e) => onFxConfigChange({ impactShake: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Impact Shake</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.vignette ?? DEFAULT_FX.vignette}
                    onChange={(e) => onFxConfigChange({ vignette: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Vignette</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.filmGrain ?? DEFAULT_FX.filmGrain}
                    onChange={(e) => onFxConfigChange({ filmGrain: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Film Grain</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.zoomPunch ?? DEFAULT_FX.zoomPunch}
                    onChange={(e) => onFxConfigChange({ zoomPunch: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Zoom Punch</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.flashOnCuts ?? DEFAULT_FX.flashOnCuts}
                    onChange={(e) => onFxConfigChange({ flashOnCuts: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Flash on Cuts</span>
                </label>
              </div>

              <div className="tiny" style={{ fontWeight: 600, color: "var(--muted)", letterSpacing: 0.5, marginTop: 8, marginBottom: 4 }}>
                OVERLAY TOGGLES
              </div>
              <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.showHudBadges ?? DEFAULT_FX.showHudBadges}
                    onChange={(e) => onFxConfigChange({ showHudBadges: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">HUD Badges (upper-third motion card)</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.showStyleOverlay ?? DEFAULT_FX.showStyleOverlay}
                    onChange={(e) => onFxConfigChange({ showStyleOverlay: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Style Overlay (chat_story, versus_split, evidence_board, creator_motion)</span>
                </label>
                <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={fxConfig.showVisualInserts ?? DEFAULT_FX.showVisualInserts}
                    onChange={(e) => onFxConfigChange({ showVisualInserts: e.target.checked })}
                    style={{ width: "auto" }}
                  />
                  <span className="tiny">Visual Inserts (WhatsApp chat, notification, checklist, law card)</span>
                </label>
              </div>

              <div className="tiny" style={{ color: "var(--dim)", fontSize: 11, marginTop: 4 }}>
                All FX are frame-deterministic. Toggle off for clean renders or performance.
              </div>
            </div>
          )}
        </div>

      </div>
    </Card>
  );
};