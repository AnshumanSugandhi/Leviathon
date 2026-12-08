import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type CatalogActionItem,
  type CatalogCameraItem,
  type CatalogCharacterItem,
  type CatalogSetItem,
  type CatalogStyleItem,
  type VisualAssetCatalog,
} from "../api/client";
import { Pill } from "./ui";

export type PickerTab = "sets" | "characters" | "actions" | "styles" | "cameras";

export interface ShotComposition {
  set_id: string;
  character_id: string;
  action: string;
  style: string;
  camera_preset: string;
}

interface Props {
  value: ShotComposition;
  onChange: (patch: Partial<ShotComposition>) => void;
  catalog?: VisualAssetCatalog | null;
}

export const FALLBACK_VISUAL_CATALOG: VisualAssetCatalog = {
  sets: [
    {
      id: "office_interior",
      label: "Office Interior",
      desc: "Modern corporate office with Boss Cabin & cubicle desks",
      anchors: ["bunty_desk", "boss_cabin", "conference_table", "cubicle_aisle", "watercooler", "whiteboard_front"],
      default_light: "day",
      palette: ["#1E293B", "#3B82F6", "#F8FAFC", "#E05A36"],
      source: "builtin",
      preview_url: null,
    },
    {
      id: "indian_street_view",
      label: "Indian Street View",
      desc: "Vibrant urban street with chai stall, crosswalk & warm lamps",
      anchors: ["sidewalk_left", "crosswalk_center", "chai_stall", "bus_stop", "shopfront_right", "alley_entrance"],
      default_light: "golden",
      palette: ["#451A03", "#F59E0B", "#FEF3C7", "#EA580C"],
      source: "builtin",
      preview_url: null,
    },
    {
      id: "deserted_classroom",
      label: "Deserted Classroom",
      desc: "Abandoned schoolroom with dusty sunbeams & cracked chalkboard",
      anchors: ["desk_front", "chalkboard", "aisle_center", "window_sill"],
      default_light: "golden",
      palette: ["#1F1A17", "#A16207", "#FDE68A", "#991B1B"],
      source: "replicated",
      preview_url: null,
    },
    {
      id: "town_river",
      label: "Town River Bridge",
      desc: "Brick & cream town beside river with stone crossing bridge",
      anchors: ["bridge_west", "bridge_center", "bridge_east", "riverbank", "town_square", "balcony_lookout"],
      default_light: "day",
      palette: ["#1E3A8A", "#38BDF8", "#F1F5F9", "#D97706"],
      source: "builtin",
      preview_url: null,
    },
    {
      id: "city_street",
      label: "City Street",
      desc: "Sunlit brick terraced street with shopfronts & alleys",
      anchors: ["street_start", "crosswalk", "shopfront", "alley_corner", "rooftop_view"],
      default_light: "day",
      palette: ["#334155", "#64748B", "#FEF08A", "#EF4444"],
      source: "builtin",
      preview_url: null,
    },
    {
      id: "lab_interior",
      label: "Lab / Workshop",
      desc: "Wooden workbench workshop with chalkboard & arched windows",
      anchors: ["workbench", "chalkboard", "window_side", "doorway"],
      default_light: "golden",
      palette: ["#292524", "#D97706", "#FDE68A", "#10B981"],
      source: "builtin",
      preview_url: null,
    },
    {
      id: "stage_plaza",
      label: "Stage Plaza",
      desc: "Open cobblestone plaza with stone steps & flagpole",
      anchors: ["plaza_center", "steps_top", "crowd_front", "flagpole"],
      default_light: "golden",
      palette: ["#312E81", "#F59E0B", "#FEF3C7", "#EC4899"],
      source: "builtin",
      preview_url: null,
    },
  ],
  characters: [
    { id: "bunty", name: "Bunty", role: "Protagonist · loud orange", outfit_color: "#E05A36", accessory: "curly hair", hat: "curly", default_voice_id: "ibbx9zDYGvLgtYzRbqqG", preview_url: null },
    { id: "viraj", name: "Viraj", role: "Storyteller / lead voice", outfit_color: "#D97706", accessory: "glasses & blazer", hat: "short", default_voice_id: "evQzTzga6HvqLviqWOo6", preview_url: null },
    { id: "boss", name: "Boss", role: "Authority · navy suit", outfit_color: "#2B4C7E", accessory: "bald / tie", hat: "bald", default_voice_id: "FmBhnvP58BK0vz65OOj7", preview_url: null },
    { id: "coworker", name: "Coworker", role: "Side character · emerald", outfit_color: "#2E8B57", accessory: "bun / badge", hat: "bun", default_voice_id: "m8xuPUrPnV7Qel198nAA", preview_url: null },
  ],
  actions: [
    { id: "walk", label: "Walking", desc: "Brisk stride with arm swing", engine_action: "walk", engine_expr: "determined", preview_url: null },
    { id: "talk", label: "Talking", desc: "Dialogue gestures & lip bounce", engine_action: "talk", engine_expr: "neutral", preview_url: null },
    { id: "type", label: "Typing", desc: "Focused desk typing posture", engine_action: "sit", engine_expr: "curious", preview_url: null },
    { id: "point", label: "Pointing", desc: "Sharp directional callout", engine_action: "point", engine_expr: "proud", preview_url: null },
    { id: "panic", label: "Panicking", desc: "Sweat drops & frantic shake", engine_action: "shock", engine_expr: "panicked", preview_url: null },
    { id: "celebrate", label: "Celebrating", desc: "Victory jump & sparkles", engine_action: "jump", engine_expr: "happy", preview_url: null },
    { id: "idle", label: "Idle", desc: "Relaxed breathing & blink", engine_action: "idle", engine_expr: "neutral", preview_url: null },
    { id: "think", label: "Thinking", desc: "Side-glance & puzzled pause", engine_action: "idle", engine_expr: "confused", preview_url: null },
  ],
  styles: [
    { id: "roundfolk_3d", label: "Roundfolk 3D", desc: "Sculpted 3D cel characters", badge: "ChupChaap", preview_url: null },
    { id: "deadlock_2d", label: "Deadlock 2D", desc: "High-contrast 2D suspense", badge: "Deadlock.2D", preview_url: null },
    { id: "chat_story", label: "Chat Story", desc: "Message bubbles over scene", badge: "Social", preview_url: null },
    { id: "versus_split", label: "Versus Split", desc: "Dual-panel VS comparison", badge: "Split", preview_url: null },
    { id: "evidence_board", label: "Evidence Board", desc: "Pinned clues & red string", badge: "Mystery", preview_url: null },
    { id: "stream_clips", label: "Stream Clips", desc: "Facecam-top vertical split", badge: "Clipper", preview_url: null },
  ],
  cameras: [
    { id: "tracking_side", label: "Tracking Side", desc: "Lateral dolly follow", preview_url: null },
    { id: "dramatic_push", label: "Dramatic Push", desc: "Smooth eased zoom-in", preview_url: null },
    { id: "establishing_wide", label: "Establishing Wide", desc: "Full room geography", preview_url: null },
    { id: "low_hero", label: "Low Hero", desc: "Upward heroic angle", preview_url: null },
    { id: "over_shoulder", label: "Over Shoulder", desc: "Dialogue OTS framing", preview_url: null },
    { id: "closeup_eyes", label: "Closeup Eyes", desc: "Tight reaction crop", preview_url: null },
    { id: "aerial_drop", label: "Aerial Drop", desc: "Overhead sweep settle", preview_url: null },
    { id: "medium_two_shot", label: "Medium Two-Shot", desc: "Balanced two-character shot", preview_url: null },
  ],
  lighting_presets: ["day", "golden"],
  expressions: ["neutral", "smug", "proud", "curious", "worried", "shocked", "panicked", "happy", "angry", "confused"],
  default_director_score: {
    light: "Warm key from left, cool blue shadows, grounded contact shadow",
    texture: "Matte cel paper grain, crisp ink outlines",
    depth: "Foreground desk blur, sharp subject, soft background haze",
    motion: "Ease-out anticipation, subtle squash-and-stretch, eased camera",
    effects: "Soft rim glow, subtle vignette, fine air dust",
    sound: "Office room tone + footsteps & pop SFX locked to cuts",
  },
};

/** Compact animated Canvas2D preview card for any asset category when no cached PNG exists. */
const MiniAssetCanvas: React.FC<{
  kind: PickerTab;
  id: string;
  color?: string;
  palette?: string[];
  active: boolean;
}> = ({ kind, id, color = "#E05A36", palette, active }) => {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let raf = 0;
    const start = performance.now();

    const draw = (now: number) => {
      const t = (now - start) / 1000;
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const p0 = palette?.[0] || "#161B28";
      const p1 = palette?.[1] || "#2D3B55";
      const p2 = palette?.[2] || "#F8FAFC";
      const p3 = palette?.[3] || color;

      // Sky / background gradient
      const grad = ctx.createLinearGradient(0, 0, 0, h);
      grad.addColorStop(0, p0);
      grad.addColorStop(1, p1);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);

      if (kind === "sets") {
        // Horizon floor
        ctx.fillStyle = "rgba(0,0,0,0.28)";
        ctx.fillRect(0, h * 0.68, w, h * 0.32);
        if (id.includes("office") || id.includes("lab")) {
          // Glass partition / window + glowing desk monitor
          ctx.fillStyle = "rgba(255,255,255,0.12)";
          ctx.fillRect(10, 12, w * 0.42, h * 0.48);
          ctx.fillStyle = p2;
          ctx.globalAlpha = 0.25 + 0.1 * Math.sin(t * 2);
          ctx.fillRect(w * 0.56, h * 0.34, 34, 22);
          ctx.globalAlpha = 1;
          ctx.fillStyle = p3;
          ctx.fillRect(w * 0.52, h * 0.58, 46, 12);
        } else if (id.includes("classroom")) {
          // Diagonal sunbeam + chalkboard
          ctx.fillStyle = "#14532D";
          ctx.fillRect(18, 12, w - 36, 30);
          ctx.fillStyle = "rgba(253, 230, 138, 0.22)";
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(w * 0.55, 0);
          ctx.lineTo(w * 0.85, h);
          ctx.lineTo(w * 0.2, h);
          ctx.closePath();
          ctx.fill();
        } else if (id.includes("river")) {
          ctx.fillStyle = "#38BDF8";
          ctx.fillRect(0, h * 0.72, w, h * 0.28);
          ctx.strokeStyle = p2;
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.arc(w / 2, h * 0.72, 34, Math.PI, 0);
          ctx.stroke();
        } else {
          // Street buildings + animated lamp glow
          ctx.fillStyle = "rgba(0,0,0,0.35)";
          ctx.fillRect(10, 16, 32, h * 0.52);
          ctx.fillRect(52, 24, 36, h * 0.44);
          ctx.fillRect(98, 12, 34, h * 0.56);
          ctx.fillStyle = p3;
          ctx.beginPath();
          ctx.arc(w * 0.78, 22, 6 + Math.sin(t * 3) * 1.5, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (kind === "characters" || kind === "actions") {
        // Floor shadow
        const phase = t * (id === "panic" ? 12 : id === "walk" ? 6 : 3);
        const bob =
          kind === "actions" && id === "celebrate"
            ? -Math.abs(Math.sin(phase)) * 12
            : kind === "actions" && id === "walk"
              ? Math.abs(Math.sin(phase)) * -4
              : Math.sin(phase) * 1.5;
        const cx =
          kind === "actions" && id === "walk"
            ? w * 0.5 + Math.sin(t * 2) * 18
            : kind === "actions" && id === "panic"
              ? w * 0.5 + Math.sin(t * 24) * 3
              : w * 0.5;
        const cy = h * 0.62 + bob;

        ctx.fillStyle = "rgba(0,0,0,0.35)";
        ctx.beginPath();
        ctx.ellipse(cx, h * 0.84, 18, 5, 0, 0, Math.PI * 2);
        ctx.fill();

        // Torso
        const charColor =
          kind === "characters"
            ? color
            : id === "panic"
              ? "#EF4444"
              : id === "celebrate"
                ? "#10B981"
                : "#E05A36";
        ctx.fillStyle = charColor;
        ctx.strokeStyle = "#0B0D14";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(cx - 12, cy - 8, 24, 26, 8);
        ctx.fill();
        ctx.stroke();

        // Arms for actions
        ctx.strokeStyle = charColor;
        ctx.lineWidth = 4;
        ctx.lineCap = "round";
        ctx.beginPath();
        if (id === "celebrate" || id === "panic") {
          ctx.moveTo(cx - 12, cy);
          ctx.lineTo(cx - 22, cy - 14 + Math.sin(phase) * 4);
          ctx.moveTo(cx + 12, cy);
          ctx.lineTo(cx + 22, cy - 14 - Math.sin(phase) * 4);
        } else if (id === "point") {
          ctx.moveTo(cx + 12, cy);
          ctx.lineTo(cx + 28, cy - 3);
        } else {
          ctx.moveTo(cx - 12, cy);
          ctx.lineTo(cx - 18, cy + 12 + Math.sin(phase) * 5);
          ctx.moveTo(cx + 12, cy);
          ctx.lineTo(cx + 18, cy + 12 - Math.sin(phase) * 5);
        }
        ctx.stroke();

        // White bean head
        ctx.fillStyle = "#FFFDF7";
        ctx.strokeStyle = "#0B0D14";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.ellipse(cx, cy - 22, 13, 15, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Eyes
        ctx.fillStyle = "#0B0D14";
        const blink = Math.sin(t * 2.1) > 0.96 ? 0.2 : 1;
        ctx.beginPath();
        ctx.ellipse(cx - 4, cy - 24, 2, 2.5 * blink, 0, 0, Math.PI * 2);
        ctx.ellipse(cx + 4, cy - 24, 2, 2.5 * blink, 0, 0, Math.PI * 2);
        ctx.fill();

        if (id === "talk" || id === "celebrate") {
          ctx.beginPath();
          ctx.arc(cx, cy - 16, 3 + Math.abs(Math.sin(t * 8)) * 2, 0, Math.PI);
          ctx.fill();
        }
      } else if (kind === "styles") {
        if (id === "versus_split") {
          ctx.fillStyle = "#E05A36";
          ctx.fillRect(0, 0, w / 2, h);
          ctx.fillStyle = "#2B4C7E";
          ctx.fillRect(w / 2, 0, w / 2, h);
          ctx.fillStyle = "#FACC15";
          ctx.fillRect(w / 2 - 2, 0, 4, h);
        } else if (id === "chat_story") {
          ctx.fillStyle = "#2563EB";
          ctx.beginPath();
          ctx.roundRect(14, 16, 86, 20, 8);
          ctx.fill();
          ctx.fillStyle = "#334155";
          ctx.beginPath();
          ctx.roundRect(42, 44, 86, 20, 8);
          ctx.fill();
        } else if (id === "evidence_board") {
          ctx.fillStyle = "#78350F";
          ctx.fillRect(0, 0, w, h);
          ctx.strokeStyle = "#EF4444";
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(26, 24);
          ctx.lineTo(110, 56);
          ctx.lineTo(44, 68);
          ctx.stroke();
        } else if (id === "stream_clips") {
          ctx.fillStyle = "#1E293B";
          ctx.fillRect(0, 0, w, h * 0.42);
          ctx.fillStyle = "#FF8B33";
          ctx.fillRect(0, h * 0.42, w, 2);
        } else {
          ctx.fillStyle = id === "deadlock_2d" ? "#FACC15" : "#FF8B33";
          ctx.beginPath();
          ctx.arc(w / 2, h / 2, 18 + Math.sin(t * 2) * 2, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (kind === "cameras") {
        // Animated viewfinder box showing camera movement
        const zoom = id === "dramatic_push" || id === "closeup_eyes" ? 0.68 + 0.12 * Math.sin(t * 2) : 0.85;
        const panX = id === "tracking_side" ? Math.sin(t * 2.5) * 14 : 0;
        const panY = id === "aerial_drop" ? Math.sin(t * 2) * 8 : 0;
        const bw = w * 0.56 * zoom;
        const bh = h * 0.56 * zoom;
        ctx.strokeStyle = "#FACC15";
        ctx.lineWidth = 2;
        ctx.strokeRect(w / 2 - bw / 2 + panX, h / 2 - bh / 2 + panY, bw, bh);
        ctx.fillStyle = "rgba(250,204,21,0.18)";
        ctx.fillRect(w / 2 - bw / 2 + panX, h / 2 - bh / 2 + panY, bw, bh);
      }

      if (active) {
        raf = requestAnimationFrame(draw);
      }
    };

    draw(performance.now());
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  }, [kind, id, color, palette, active]);

  return (
    <canvas
      ref={ref}
      width={144}
      height={84}
      style={{ width: "100%", height: 76, borderRadius: 7, display: "block", objectFit: "cover" }}
    />
  );
};

export const AssetPreviewPicker: React.FC<Props> = ({ value, onChange, catalog: propCatalog }) => {
  const [tab, setTab] = useState<PickerTab>("sets");
  const [fetched, setFetched] = useState<VisualAssetCatalog | null>(null);
  const [hovered, setHovered] = useState("");

  useEffect(() => {
    if (propCatalog) return;
    api
      .assetCatalog()
      .then(setFetched)
      .catch(() => undefined);
  }, [propCatalog]);

  const cat = propCatalog || fetched || FALLBACK_VISUAL_CATALOG;

  const tabs: Array<{ id: PickerTab; label: string; count: number }> = useMemo(
    () => [
      { id: "sets", label: "Sets", count: cat.sets.length },
      { id: "characters", label: "Cast", count: cat.characters.length },
      { id: "actions", label: "Actions", count: cat.actions.length },
      { id: "styles", label: "Styles", count: cat.styles.length },
      { id: "cameras", label: "Camera", count: cat.cameras.length },
    ],
    [cat],
  );

  const renderThumb = (
    kind: PickerTab,
    id: string,
    previewUrl: string | null,
    isSelected: boolean,
    color?: string,
    palette?: string[],
  ) => {
    if (previewUrl) {
      return (
        <img
          src={previewUrl}
          alt={id}
          style={{ width: "100%", height: 76, objectFit: "cover", borderRadius: 7, display: "block" }}
        />
      );
    }
    return (
      <MiniAssetCanvas
        kind={kind}
        id={id}
        color={color}
        palette={palette}
        active={isSelected || hovered === `${kind}:${id}`}
      />
    );
  };

  return (
    <div>
      <div className="row" style={{ flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`chip ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label} · {t.count}
          </button>
        ))}
      </div>

      <div className="asset-picker-grid">
        {tab === "sets" &&
          cat.sets.map((s: CatalogSetItem) => {
            const sel = value.set_id === s.id;
            return (
              <button
                key={s.id}
                type="button"
                className={`asset-card${sel ? " active" : ""}`}
                onMouseEnter={() => setHovered(`sets:${s.id}`)}
                onMouseLeave={() => setHovered("")}
                onClick={() => onChange({ set_id: s.id })}
              >
                {renderThumb("sets", s.id, s.preview_url, sel, undefined, s.palette)}
                <div className="row-between" style={{ width: "100%", marginTop: 6 }}>
                  <strong style={{ fontSize: 12 }}>{s.label}</strong>
                  {s.source === "replicated" && <Pill tone="accent">Style</Pill>}
                </div>
                <span className="tiny" style={{ textAlign: "left", lineHeight: 1.35 }}>
                  {s.desc.slice(0, 64)}
                </span>
              </button>
            );
          })}

        {tab === "characters" &&
          cat.characters.map((c: CatalogCharacterItem) => {
            const sel = value.character_id === c.id;
            return (
              <button
                key={c.id}
                type="button"
                className={`asset-card${sel ? " active" : ""}`}
                onMouseEnter={() => setHovered(`characters:${c.id}`)}
                onMouseLeave={() => setHovered("")}
                onClick={() => onChange({ character_id: c.id })}
              >
                {renderThumb("characters", c.id, c.preview_url, sel, c.outfit_color)}
                <div className="row-between" style={{ width: "100%", marginTop: 6 }}>
                  <strong style={{ fontSize: 12 }}>{c.name}</strong>
                  <span
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: "50%",
                      background: c.outfit_color,
                    }}
                  />
                </div>
                <span className="tiny" style={{ textAlign: "left" }}>
                  {c.role}
                </span>
              </button>
            );
          })}

        {tab === "actions" &&
          cat.actions.map((a: CatalogActionItem) => {
            const sel = value.action === a.id;
            return (
              <button
                key={a.id}
                type="button"
                className={`asset-card${sel ? " active" : ""}`}
                onMouseEnter={() => setHovered(`actions:${a.id}`)}
                onMouseLeave={() => setHovered("")}
                onClick={() => onChange({ action: a.id })}
              >
                {renderThumb("actions", a.id, a.preview_url, sel)}
                <div className="row-between" style={{ width: "100%", marginTop: 6 }}>
                  <strong style={{ fontSize: 12 }}>{a.label}</strong>
                  <Pill>{a.id}</Pill>
                </div>
                <span className="tiny" style={{ textAlign: "left" }}>
                  {a.desc}
                </span>
              </button>
            );
          })}

        {tab === "styles" &&
          cat.styles.map((st: CatalogStyleItem) => {
            const sel = value.style === st.id;
            return (
              <button
                key={st.id}
                type="button"
                className={`asset-card${sel ? " active" : ""}`}
                onMouseEnter={() => setHovered(`styles:${st.id}`)}
                onMouseLeave={() => setHovered("")}
                onClick={() => onChange({ style: st.id })}
              >
                {renderThumb("styles", st.id, st.preview_url, sel)}
                <div className="row-between" style={{ width: "100%", marginTop: 6 }}>
                  <strong style={{ fontSize: 12 }}>{st.label}</strong>
                  <Pill tone="accent">{st.badge}</Pill>
                </div>
                <span className="tiny" style={{ textAlign: "left" }}>
                  {st.desc}
                </span>
              </button>
            );
          })}

        {tab === "cameras" &&
          cat.cameras.map((cam: CatalogCameraItem) => {
            const sel = value.camera_preset === cam.id;
            return (
              <button
                key={cam.id}
                type="button"
                className={`asset-card${sel ? " active" : ""}`}
                onMouseEnter={() => setHovered(`cameras:${cam.id}`)}
                onMouseLeave={() => setHovered("")}
                onClick={() => onChange({ camera_preset: cam.id })}
              >
                {renderThumb("cameras", cam.id, cam.preview_url, sel)}
                <div className="row-between" style={{ width: "100%", marginTop: 6 }}>
                  <strong style={{ fontSize: 12 }}>{cam.label}</strong>
                </div>
                <span className="tiny" style={{ textAlign: "left" }}>
                  {cam.desc}
                </span>
              </button>
            );
          })}
      </div>
    </div>
  );
};
