import React, { useMemo } from "react";
import { Card, Field, Btn, Pill, Empty } from "./ui";
import type { BlueprintShot, EpisodeBlueprint, AssetCatalog } from "../api/client";

// Verbatim allowlists from engines/remotion-3d/src/
const SET_IDS = [
  "office_interior",
  "indian_street_view",
  "town_river",
  "city_street",
  "park_hill",
  "lab_interior",
  "stage_plaza",
  "reskinnable_room",
  "transit_strip",
  "iso_minimap",
  "metaphor_void",
] as const;

const LIGHT_PRESETS = ["day", "golden", "night"] as const;
const MOOD_OPTIONS = ["day", "evening"] as const;

const CAMERA_PRESETS = [
  "establishing_wide",
  "medium_two_shot",
  "closeup_eyes",
  "low_hero",
  "tracking_side",
  "over_shoulder",
  "aerial_drop",
  "dramatic_push",
] as const;

const CAMERA_MOVES = [
  "static",
  "prop_pullback",
  "ots_sparring",
  "punch_in",
  "parallax_track",
  "iso_sweep",
] as const;

const HERO_PROP_TYPES = [
  "smartphone",
  "document_slab",
  "impact_blocks",
  "clock_pie",
  "cash_tube",
] as const;

// Facing options from ShotActor.facing (common values used in the codebase)
const FACING_OPTIONS = [
  "camera",
  "left",
  "right",
  "away",
  "profile_left",
  "profile_right",
] as const;

// Expression presets understood by both the director and the 3D face rig (roundfolk.ts).
const EXPRESSION_OPTIONS = [
  "neutral", "smug", "confident", "shocked", "panicked", "angry", "stern",
  "worried", "skeptical", "humble", "calm", "happy", "relieved", "proud",
  "curious", "determined",
] as const;

interface ShotDirectorStripProps {
  blueprint: EpisodeBlueprint | null;
  catalog: AssetCatalog;
  selectedShotIdx: number;
  onSelectShot: (idx: number) => void;
  onUpdateShot: (shotIdx: number, patch: Partial<BlueprintShot>) => void;
  onUpdateShotActor: (shotIdx: number, actorIdx: number, patch: Partial<BlueprintShot["actors"][0]>) => void;
  onUpdateShotHeroProp: (shotIdx: number, heroProp: { type: string; title?: string; value?: string; subtitle?: string; accent?: string; progress?: number; count?: number; position?: [number, number, number]; scale?: number } | null) => void;
  onUpdateShotTopCard: (shotIdx: number, topCard: { enabled: boolean; badge?: string; title?: string; subtitle?: string }) => void;
}

const CAMERA_LABELS: Record<string, string> = {
  establishing_wide: "Establishing Wide",
  medium_two_shot: "Medium Two-Shot",
  closeup_eyes: "Closeup Eyes",
  low_hero: "Low Hero",
  tracking_side: "Tracking Side",
  over_shoulder: "Over Shoulder",
  aerial_drop: "Aerial Drop",
  dramatic_push: "Dramatic Push",
};

const LIGHT_LABELS: Record<string, string> = {
  day: "☀ Day",
  golden: "☀ Golden Hour",
  night: "🌙 Night",
};

const MOOD_LABELS: Record<string, string> = {
  day: "☀ Day (Sunlit)",
  evening: "🌙 Evening (Lamp-lit)",
};

const HERO_PROP_LABELS: Record<string, string> = {
  smartphone: "📱 Smartphone",
  document_slab: "📄 Document Slab",
  impact_blocks: "📊 Impact Blocks",
  clock_pie: "⏰ Clock Pie",
  cash_tube: "💸 Cash Tube",
};

const FACING_LABELS: Record<string, string> = {
  camera: "🎥 Camera",
  left: "◀ Left",
  right: "▶ Right",
  away: "🚶 Away",
  profile_left: "◐ Profile Left",
  profile_right: "► Profile Right",
};

const SET_LABELS: Record<string, string> = {
  office_interior: "🏢 Office Interior",
  indian_street_view: "🛣️ Indian Street View",
  town_river: "🌉 Town River",
  city_street: "🏙️ City Street",
  park_hill: "🌳 Park Hill",
  lab_interior: "🔬 Lab Interior",
  stage_plaza: "🏛️ Stage Plaza",
  reskinnable_room: "🎨 Reskinnable Room",
  transit_strip: "🚇 Transit Strip",
  iso_minimap: "🗺️ Iso Minimap",
  metaphor_void: "🌌 Metaphor Void",
};

export const ShotDirectorStrip: React.FC<ShotDirectorStripProps> = ({
  blueprint,
  catalog,
  selectedShotIdx,
  onSelectShot,
  onUpdateShot,
  onUpdateShotActor,
  onUpdateShotHeroProp,
  onUpdateShotTopCard,
}) => {
  if (!blueprint || !blueprint.shots?.length) {
    return <Empty>Generate a 3D blueprint first to see the Shot Director Strip.</Empty>;
  }

  const shots = blueprint.shots;
  const fps = blueprint.fps || 30;

  // Episode-level set & mood (from blueprint.set_id and first shot's stage_config.mood)
  const episodeSetId = blueprint.set_id || shots[0]?.set_id || "office_interior";
  const episodeMood = (shots[0]?.stage_config as { mood?: "day" | "evening" } | undefined)?.mood || "evening";

  return (
    <Card
      title="Shot Director Strip"
      sub="Episode-level Set & Mood, then per-shot overrides for Camera, Light, Facing, Hero Prop, and TopCard"
    >
      {/* Episode-level controls */}
      <div className="row-between" style={{ marginBottom: 16, flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
        <div className="row" style={{ gap: 16, flexWrap: "wrap", alignItems: "flex-end" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
            <label className="tiny">Episode Set</label>
            <select
              value={episodeSetId}
              onChange={(e) => onUpdateShot(0, { set_id: e.target.value as any })}
              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 200 }}
            >
              {SET_IDS.map((sid) => (
                <option key={sid} value={sid}>{SET_LABELS[sid] || sid}</option>
              ))}
            </select>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
            <label className="tiny">Episode Mood (office sets only)</label>
            <select
              value={episodeMood}
              onChange={(e) => {
                const mood = e.target.value as "day" | "evening";
                // Update all shots' stage_config.mood
                shots.forEach((_, idx) => {
                  const current = (shots[idx].stage_config as { archetype?: string; palette?: string; accent?: string; wall_text?: string; speed?: number; mood?: "day" | "evening" } | undefined);
                  onUpdateShot(idx, {
                    stage_config: { archetype: current?.archetype || "reskinnable_room", ...current, mood },
                  });
                });
              }}
              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 200 }}
            >
              {MOOD_OPTIONS.map((m) => (
                <option key={m} value={m}>{MOOD_LABELS[m]}</option>
              ))}
            </select>
          </div>
        </div>
        <Pill tone="accent">{shots.length} shots</Pill>
      </div>

      {/* Shot strip list */}
      <div className="shot-strip-list" style={{ marginBottom: 16 }}>
        {shots.map((shot, sIdx) => {
          const shotSet = shot.set_id || blueprint.set_id;
          const leadCast = shot.actors?.[0]?.cast_id || "narrator";
          const shotStart = shot.start_sec ?? (shot.a / fps);
          const shotEnd = shot.end_sec ?? (shot.b / fps);
          const active = sIdx === selectedShotIdx;

          // Hero prop info for display
          const heroProp = shot.hero_prop;
          const heroPropLabel = heroProp ? HERO_PROP_LABELS[heroProp.type] : null;
          const heroPropValue = heroProp?.value ? ` · ${heroProp.value}` : "";

          // TopCard info for display
          const topCard = shot.ui_card;
          const topCardBadge = topCard?.badge;
          const topCardTitle = topCard?.title;
          const topCardSubtitle = topCard?.subtitle;

          return (
            <button
              key={shot.id || sIdx}
              type="button"
              className={`shot-strip-row${active ? " active" : ""}`}
              onClick={() => onSelectShot(sIdx)}
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 8,
                padding: "10px 12px",
                border: `1px solid ${active ? "var(--brand)" : "var(--line)"}`,
                borderRadius: 10,
                background: active ? "rgba(31, 23, 18, 0.15)" : "var(--card)",
                cursor: "pointer",
                textAlign: "left",
                width: "100%",
                transition: "border-color 0.15s, background 0.15s",
              }}
            >
              {/* Shot header row */}
              <div className="row-between" style={{ flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  <strong style={{ minWidth: 42, fontSize: 13 }}>#{String(sIdx + 1).padStart(2, "0")}</strong>
                  <span className="tiny" style={{ color: "var(--dim)" }}>
                    {shotStart.toFixed(1)}–{shotEnd.toFixed(1)}s
                    {shot.a !== undefined && shot.b !== undefined && (
                      <> · f{shot.a}–f{shot.b}</>
                    )}
                  </span>
                  <Pill>{SET_LABELS[shotSet] || shotSet}</Pill>
                  <Pill tone="accent">{leadCast}</Pill>
                </div>
                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  {shot.camera_preset && <span className="tiny">{CAMERA_LABELS[shot.camera_preset] || shot.camera_preset}</span>}
                  {shot.light && <Pill tone="warn">{LIGHT_LABELS[shot.light] || shot.light}</Pill>}
                  {heroPropLabel && <Pill tone="accent">{heroPropLabel}{heroPropValue}</Pill>}
                  {topCardBadge && <Pill tone="warn">TopCard: {topCardBadge}</Pill>}
                  {topCardTitle && <Pill tone="accent">{topCardTitle}</Pill>}
                  {topCardSubtitle && <Pill tone="ok">{topCardSubtitle}</Pill>}
                </div>
              </div>

              {/* Expanded editor for selected shot */}
              {active && (
                <div style={{ display: "grid", gap: 10, paddingTop: 8, borderTop: "1px solid var(--line)" }}>
                  {/* Camera & Light row */}
                  <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 160 }}>
                      <label className="tiny">Camera Preset</label>
                      <select
                        value={shot.camera_preset || CAMERA_PRESETS[0]}
                        onChange={(e) => onUpdateShot(sIdx, { camera_preset: e.target.value })}
                        style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 180 }}
                      >
                        {CAMERA_PRESETS.map((cp) => (
                          <option key={cp} value={cp}>{CAMERA_LABELS[cp]}</option>
                        ))}
                      </select>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 160 }}>
                      <label className="tiny">Camera Move</label>
                      <select
                        value={shot.camera_move || CAMERA_MOVES[0]}
                        onChange={(e) => onUpdateShot(sIdx, { camera_move: e.target.value as any })}
                        style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 180 }}
                      >
                        {CAMERA_MOVES.map((cm) => (
                          <option key={cm} value={cm}>{cm.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase())}</option>
                        ))}
                      </select>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                      <label className="tiny">Lighting</label>
                      <select
                        value={shot.light || "day"}
                        onChange={(e) => onUpdateShot(sIdx, { light: e.target.value as any })}
                        style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 140 }}
                      >
                        {LIGHT_PRESETS.map((lp) => (
                          <option key={lp} value={lp}>{LIGHT_LABELS[lp]}</option>
                        ))}
                      </select>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                      <label className="tiny">Facing (lead actor)</label>
                      <select
                        value={shot.actors?.[0]?.facing || "camera"}
                        onChange={(e) => onUpdateShotActor(sIdx, 0, { facing: e.target.value })}
                        style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 140 }}
                      >
                        {FACING_OPTIONS.map((f) => (
                          <option key={f} value={f}>{FACING_LABELS[f]}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Per-character expressions — each visible character tuned independently */}
                  {(shot.actors?.length || 0) > 0 && (
                    <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                      {shot.actors.map((actor, aIdx) => {
                        const cid = actor.cast_id;
                        const member = blueprint.cast?.find(
                          (c) => String(c.id || "").toLowerCase() === String(cid || "").toLowerCase(),
                        );
                        const label = String(member?.name || cid || aIdx + 1)
                          .replace(/[_-]+/g, " ")
                          .replace(/\b\w/g, (l) => l.toUpperCase());
                        const explicit = Object.entries(shot.char_expressions || {}).find(
                          ([k]) => String(k).toLowerCase() === String(cid).toLowerCase(),
                        )?.[1];
                        const value = explicit || actor.expression || "neutral";
                        return (
                          <div key={`${shot.id || sIdx}-expr-${aIdx}`} style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 150 }}>
                            <label className="tiny">{label}</label>
                            <select
                              value={value}
                              onChange={(e) => onUpdateShot(sIdx, {
                                char_expressions: {
                                  ...(shot.char_expressions || {}),
                                  [cid]: e.target.value,
                                },
                              })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 160 }}
                            >
                              {EXPRESSION_OPTIONS.map((expr) => (
                                <option key={expr} value={expr}>
                                  {expr.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase())}
                                </option>
                              ))}
                            </select>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Hero Prop row */}
                  <div className="row-between" style={{ flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
                    <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 160 }}>
                        <label className="tiny">Hero Prop</label>
                        <select
                          value={heroProp?.type || ""}
                          onChange={(e) => {
                            const type = e.target.value as typeof HERO_PROP_TYPES[number] | "";
                            if (!type) {
                              onUpdateShotHeroProp(sIdx, null);
                              return;
                            }
                            // Preserve existing spec or create new with defaults
                            const newSpec = heroProp || { type: "smartphone", title: "", value: "", subtitle: "", accent: "#facc15" };
                            onUpdateShotHeroProp(sIdx, { ...newSpec, type });
                          }}
                          style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", minWidth: 180 }}
                        >
                          <option value="">— None —</option>
                          {HERO_PROP_TYPES.map((hp) => (
                            <option key={hp} value={hp}>{HERO_PROP_LABELS[hp]}</option>
                          ))}
                        </select>
                      </div>
                      {heroProp && (
                        <>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
                            <label className="tiny">Prop Title / Badge</label>
                            <input
                              type="text"
                              value={heroProp.title || ""}
                              placeholder="BREAKING NEWS"
                              onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, title: e.target.value })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                            />
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
                            <label className="tiny">Prop Value (big number/text)</label>
                            <input
                              type="text"
                              value={heroProp.value || ""}
                              placeholder="48 LAWS"
                              onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, value: e.target.value })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                            />
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
                            <label className="tiny">Prop Subtitle</label>
                            <input
                              type="text"
                              value={heroProp.subtitle || ""}
                              placeholder="Law 1: Never Outshine the Master"
                              onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, subtitle: e.target.value })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                            />
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 120 }}>
                            <label className="tiny">Accent Color</label>
                            <input
                              type="color"
                              value={heroProp.accent || "#facc15"}
                              onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, accent: e.target.value })}
                              style={{ width: 60, height: 36, padding: 0, borderRadius: 6, border: "1px solid var(--line)", cursor: "pointer" }}
                            />
                          </div>
                          {heroProp.type === "impact_blocks" && (
                            <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 100 }}>
                              <label className="tiny">Block Count</label>
                              <input
                                type="number"
                                min={1}
                                max={8}
                                value={heroProp.count || 4}
                                onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, count: Number(e.target.value) })}
                                style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 80 }}
                              />
                            </div>
                          )}
                          {heroProp.type === "clock_pie" && (
                            <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 100 }}>
                              <label className="tiny">Progress (0–1)</label>
                              <input
                                type="number"
                                min={0}
                                max={1}
                                step={0.01}
                                value={heroProp.progress || 0}
                                onChange={(e) => onUpdateShotHeroProp(sIdx, { ...heroProp, progress: Number(e.target.value) })}
                                style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 100 }}
                              />
                            </div>
                          )}
                        </>
                      )}
                    </div>
                    <Btn variant="ghost" sm onClick={() => onUpdateShotHeroProp(sIdx, null)} disabled={!heroProp}>
                      Remove Prop
                    </Btn>
                  </div>

                  {/* TopCard row */}
                  <div className="row-between" style={{ flexWrap: "wrap", gap: 12, alignItems: "flex-end", paddingTop: 8, borderTop: "1px solid var(--line)" }}>
                    <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                      <label className="row" style={{ gap: 8, alignItems: "center", cursor: "pointer" }}>
                        <input
                          type="checkbox"
                          checked={!!topCard}
                          onChange={(e) => {
                            if (e.target.checked) {
                              onUpdateShotTopCard(sIdx, { enabled: true, badge: "LIVE", title: "", subtitle: "" });
                            } else {
                              onUpdateShot(sIdx, { ui_card: null });
                            }
                          }}
                          style={{ width: "auto" }}
                        />
                        <span style={{ fontWeight: 600 }}>TopCard Overlay</span>
                      </label>
                      {topCard && (
                        <>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 140 }}>
                            <label className="tiny">Badge</label>
                            <input
                              type="text"
                              value={topCard.badge || ""}
                              placeholder="LIVE"
                              onChange={(e) => onUpdateShotTopCard(sIdx, { enabled: true, badge: e.target.value, title: topCard.title, subtitle: topCard.subtitle })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)", width: 120 }}
                            />
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
                            <label className="tiny">Title</label>
                            <input
                              type="text"
                              value={topCard.title || ""}
                              placeholder="BUNTY VS BOSS"
                              onChange={(e) => onUpdateShotTopCard(sIdx, { enabled: true, badge: topCard.badge, title: e.target.value, subtitle: topCard.subtitle })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                            />
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 180 }}>
                            <label className="tiny">Subtitle</label>
                            <input
                              type="text"
                              value={topCard.subtitle || ""}
                              placeholder="Law 1: Never Outshine the Master"
                              onChange={(e) => onUpdateShotTopCard(sIdx, { enabled: true, badge: topCard.badge, title: topCard.title, subtitle: e.target.value })}
                              style={{ padding: "6px 10px", fontSize: 13, borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
                            />
                          </div>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </button>
          );
        })}
      </div>
    </Card>
  );
};