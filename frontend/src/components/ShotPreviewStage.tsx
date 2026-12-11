import React, { useEffect, useMemo, useState } from "react";
import { api, type CatalogCharacterItem, type DirectorScore } from "../api/client";
import { captionFontStack } from "../captionPresets";
import { drawRoundfolk2d, type Roundfolk2dMember } from "../utils/drawRoundfolk2d";
import { Btn, Pill, Spinner } from "./ui";
import { useStudio } from "../context/StudioContext";
import { requestDesktopNotificationPermission } from "../utils/soundAlerts";

export interface ShotPreviewProps {
  set_id: string;
  character_id: string;
  characterLabel?: string;
  characterMember?: Roundfolk2dMember;
  action: string;
  camera_preset: string;
  light: "day" | "golden" | "night";
  style: string;
  dialogue: string;
  props?: string[];
  captionFont?: string;
  highlightColor?: string;
  director_score?: DirectorScore;
  jobId?: string;
  shotIndex?: number;
  frame?: number;
  showSafeZones?: boolean;
  onToggleLight?: (next: "day" | "golden" | "night") => void;
  notify?: (msg: string, kind?: "ok" | "err" | "info") => void;
}

const CHAR_PALETTE: Record<string, { color: string; hair: string; label: string }> = {
  bunty: { color: "#E05A36", hair: "curly", label: "Bunty" },
  viraj: { color: "#D97706", hair: "short", label: "Rahul" },
  rahul: { color: "#D97706", hair: "short", label: "Rahul" },
  narrator: { color: "#D97706", hair: "short", label: "Rahul" },
  boss: { color: "#2B4C7E", hair: "bald", label: "Boss" },
  coworker: { color: "#2E8B57", hair: "bun", label: "Coworker" },
};

export const ShotPreviewStage: React.FC<ShotPreviewProps> = ({
  set_id,
  character_id,
  characterLabel,
  characterMember,
  action,
  camera_preset,
  light,
  style,
  dialogue,
  props = [],
  captionFont = "Poppins ExtraBold",
  highlightColor = "#FACC15",
  director_score,
  jobId,
  shotIndex = 0,
  frame,
  showSafeZones: initialSafeZones = true,
  onToggleLight,
  notify,
}) => {
  const { showJobPopup } = useStudio();
  const [playing, setPlaying] = useState(true);
  const [safeZones, setSafeZones] = useState(initialSafeZones);
  const [viewMode, setViewMode] = useState<"live" | "still">("live");
  const [renderingStill, setRenderingStill] = useState(false);
  const [stillUrl, setStillUrl] = useState("");
  const [stillFrame, setStillFrame] = useState<number | null>(null);
  const [stillApproved, setStillApproved] = useState(false);
  const [castList, setCastList] = useState<CatalogCharacterItem[]>([]);
  const canvasRef = React.useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const refresh = () => {
      api
        .listCast()
        .then((res) => setCastList(res.characters || []))
        .catch(() => undefined);
    };
    refresh();
    const onUpdated = (ev: Event) => {
      const detail = (ev as CustomEvent<CatalogCharacterItem[] | undefined>).detail;
      if (Array.isArray(detail) && detail.length) {
        setCastList(detail);
      } else {
        refresh();
      }
    };
    window.addEventListener("leviation:cast-updated", onUpdated);
    return () => window.removeEventListener("leviation:cast-updated", onUpdated);
  }, []);

  const activeMember = useMemo<Roundfolk2dMember>(() => {
    if (characterMember) return characterMember;
    const found = castList.find(
      (c) =>
        c.id === character_id ||
        ((character_id === "narrator" || character_id === "rahul") && c.id === "viraj"),
    );
    if (found) return found;
    const fb = CHAR_PALETTE[character_id] || CHAR_PALETTE.bunty;
    return {
      id: character_id || "bunty",
      name: fb.label,
      outfit_color: fb.color,
      hair_style: fb.hair,
      hat: fb.hair,
      scale: 1.0,
    };
  }, [characterMember, castList, character_id]);

  const bossMember = useMemo<Roundfolk2dMember>(
    () => castList.find((c) => c.id === "boss") || { id: "boss", name: "Boss", outfit_style: "coat", outfit_color: "#2B4C7E", accent_color: "#C83E3B", hair_style: "none", accessories: ["tie"] },
    [castList],
  );

  useEffect(() => {
    setStillApproved(false);
  }, [set_id, character_id, activeMember, action, camera_preset, light, style]);

  // Live 60fps Canvas2D composed shot renderer (with all 6 Director cues + camera + character + action + captions)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    const start = performance.now();
    let lastDraw = 0;

    const renderFrame = (now: number) => {
      if (playing || lastDraw === 0) {
        const t = playing ? (now - start) / 1000 : 1.1;
        lastDraw = now;
        const W = canvas.width;
        const H = canvas.height;
        ctx.clearRect(0, 0, W, H);

        ctx.save();
        // Apply camera motion preset
        let camScale = 1.0;
        let camX = 0;
        let camY = 0;
        if (camera_preset === "dramatic_push") {
          camScale = 1.0 + 0.14 * (0.5 - 0.5 * Math.cos(t * 1.4));
        } else if (camera_preset === "closeup_eyes") {
          camScale = 1.38;
          camY = 48;
        } else if (camera_preset === "tracking_side") {
          camX = Math.sin(t * 1.2) * -18;
        } else if (camera_preset === "low_hero") {
          camScale = 1.12;
          camY = -18;
        } else if (camera_preset === "aerial_drop") {
          const drop = Math.max(0, 1 - (t % 3.5) / 1.4);
          camScale = 1.0 + drop * 0.15;
          camY = drop * 32;
        }
        ctx.translate(W / 2 + camX, H / 2 + camY);
        ctx.scale(camScale, camScale);
        ctx.translate(-W / 2, -H / 2);

        // 1. Background sky / room tone (Cue: LIGHT)
        const isGolden = light === "golden";
        const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
        if (set_id === "deserted_classroom") {
          bgGrad.addColorStop(0, isGolden ? "#291D14" : "#1E222B");
          bgGrad.addColorStop(1, isGolden ? "#452A14" : "#2D3342");
        } else if (set_id === "indian_street_view" || set_id === "city_street") {
          bgGrad.addColorStop(0, isGolden ? "#451A03" : "#1E3A5F");
          bgGrad.addColorStop(0.65, isGolden ? "#B45309" : "#3B6998");
          bgGrad.addColorStop(1, "#1F2937");
        } else if (set_id === "town_river" || set_id === "park_hill") {
          bgGrad.addColorStop(0, isGolden ? "#7C2D12" : "#0EA5E9");
          bgGrad.addColorStop(0.62, isGolden ? "#F59E0B" : "#BAE6FD");
          bgGrad.addColorStop(1, "#1E293B");
        } else {
          // office_interior / lab_interior / stage_plaza
          bgGrad.addColorStop(0, isGolden ? "#2E2118" : "#162032");
          bgGrad.addColorStop(1, isGolden ? "#432F21" : "#25344E");
        }
        ctx.fillStyle = bgGrad;
        ctx.fillRect(-40, -40, W + 80, H + 80);

        // 2. Set architectural props (Cue: DEPTH - background plane)
        const floorY = H * 0.69;
        ctx.fillStyle = set_id.includes("street") ? "#27272A" : set_id === "town_river" ? "#0369A1" : "#1E2534";
        ctx.fillRect(-40, floorY, W + 80, H - floorY + 40);

        if (set_id === "office_interior") {
          // Glass Boss Cabin + monitors + whiteboard
          ctx.fillStyle = "rgba(148, 163, 184, 0.14)";
          ctx.fillRect(24, 90, 128, floorY - 90);
          ctx.strokeStyle = "rgba(226, 232, 240, 0.3)";
          ctx.lineWidth = 2;
          ctx.strokeRect(24, 90, 128, floorY - 90);
          // Whiteboard
          ctx.fillStyle = "#F8FAFC";
          ctx.fillRect(172, 130, 118, 76);
          ctx.strokeStyle = "#475569";
          ctx.strokeRect(172, 130, 118, 76);
          ctx.strokeStyle = "#E05A36";
          ctx.beginPath();
          ctx.moveTo(186, 182);
          ctx.lineTo(222, 162);
          ctx.lineTo(246, 174);
          ctx.lineTo(276, 146);
          ctx.stroke();
          // Office desk
          ctx.fillStyle = "#475569";
          ctx.fillRect(200, floorY - 46, 110, 46);
          ctx.fillStyle = "#38BDF8";
          ctx.fillRect(224, floorY - 78, 42, 28);
        } else if (set_id === "deserted_classroom") {
          ctx.fillStyle = "#14532D";
          ctx.fillRect(36, 115, W - 72, 92);
          ctx.strokeStyle = "#78350F";
          ctx.lineWidth = 5;
          ctx.strokeRect(36, 115, W - 72, 92);
          // Wooden desks
          ctx.fillStyle = "#78350F";
          ctx.fillRect(32, floorY - 42, 74, 42);
          ctx.fillRect(226, floorY - 42, 74, 42);
        } else if (set_id === "indian_street_view") {
          // Chai stall awning + crosswalk stripes
          ctx.fillStyle = "#9A3412";
          ctx.fillRect(20, 140, 130, floorY - 140);
          for (let i = 0; i < 6; i++) {
            ctx.fillStyle = i % 2 === 0 ? "#FACC15" : "#DC2626";
            ctx.fillRect(16 + i * 24, 132, 24, 20);
          }
          ctx.fillStyle = "rgba(255,255,255,0.65)";
          for (let i = 0; i < 4; i++) {
            ctx.fillRect(34 + i * 74, floorY + 24, 44, 12);
          }
        } else if (set_id === "town_river") {
          ctx.fillStyle = "#94A3B8";
          ctx.fillRect(0, floorY - 16, W, 24);
          ctx.strokeStyle = "#CBD5E1";
          ctx.lineWidth = 5;
          ctx.beginPath();
          ctx.arc(W / 2, floorY + 8, 92, Math.PI, 0);
          ctx.stroke();
        } else {
          ctx.fillStyle = "rgba(255,255,255,0.08)";
          ctx.fillRect(36, 120, 96, floorY - 120);
          ctx.fillRect(190, 140, 108, floorY - 140);
        }

        // 3. Directional key light beam (Cue: LIGHT)
        const beamGrad = ctx.createLinearGradient(0, 0, W * 0.85, floorY);
        beamGrad.addColorStop(0, isGolden ? "rgba(251, 191, 36, 0.28)" : "rgba(224, 242, 254, 0.18)");
        beamGrad.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = beamGrad;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(W * 0.55, 0);
        ctx.lineTo(W, floorY + 40);
        ctx.lineTo(W * 0.12, floorY + 40);
        ctx.closePath();
        ctx.fill();

        // 3b. Contextual 3D Props preview silhouettes
        const activeProps = (props || []).slice(0, 3);
        activeProps.forEach((pk, pi) => {
          const px = pi === 0 ? 48 : pi === 1 ? W - 92 : W / 2 - 22;
          const py = floorY - 2;
          ctx.save();
          if (pk === "road") {
            ctx.fillStyle = "#333844";
            ctx.fillRect(0, floorY - 6, W, 28);
            ctx.fillStyle = "#FACC15";
            ctx.fillRect(0, floorY - 6, W, 2);
            ctx.fillStyle = "#F8FAFC";
            for (let dx = 12; dx < W; dx += 36) {
              ctx.fillRect(dx, floorY + 6, 18, 3);
            }
          } else if (pk === "car") {
            ctx.fillStyle = "#3B82F6";
            ctx.fillRect(px - 10, py - 24, 64, 18);
            ctx.fillStyle = "#60A5FA";
            ctx.fillRect(px + 2, py - 38, 40, 16);
            ctx.fillStyle = "#18181B";
            ctx.beginPath();
            ctx.arc(px + 4, py - 4, 6, 0, Math.PI * 2);
            ctx.arc(px + 40, py - 4, 6, 0, Math.PI * 2);
            ctx.fill();
          } else if (pk === "scooter") {
            ctx.fillStyle = "#F97316";
            ctx.fillRect(px, py - 18, 34, 10);
            ctx.fillRect(px + 24, py - 34, 8, 22);
            ctx.fillStyle = "#18181B";
            ctx.beginPath();
            ctx.arc(px + 6, py - 4, 5, 0, Math.PI * 2);
            ctx.arc(px + 28, py - 4, 5, 0, Math.PI * 2);
            ctx.fill();
          } else if (pk === "auto_rickshaw") {
            ctx.fillStyle = "#15803D";
            ctx.fillRect(px - 4, py - 20, 48, 16);
            ctx.fillStyle = "#FACC15";
            ctx.fillRect(px - 2, py - 42, 44, 24);
            ctx.fillStyle = "#18181B";
            ctx.beginPath();
            ctx.arc(px + 6, py - 3, 5, 0, Math.PI * 2);
            ctx.arc(px + 34, py - 3, 5, 0, Math.PI * 2);
            ctx.fill();
          } else if (pk === "laptop") {
            ctx.fillStyle = "#94A3B8";
            ctx.fillRect(px, py - 24, 34, 20);
            ctx.fillStyle = "#38BDF8";
            ctx.fillRect(px + 3, py - 21, 28, 14);
          } else if (pk === "smartphone") {
            ctx.fillStyle = "#0F172A";
            ctx.fillRect(px + 8, py - 26, 16, 26);
            ctx.fillStyle = "#60A5FA";
            ctx.fillRect(px + 10, py - 23, 12, 19);
          } else if (pk === "chai_cup" || pk === "coffee_mug") {
            ctx.fillStyle = pk === "chai_cup" ? "#C2784A" : "#F8FAFC";
            ctx.fillRect(px + 6, py - 20, 18, 18);
            ctx.fillStyle = pk === "chai_cup" ? "#B45309" : "#451A03";
            ctx.fillRect(px + 8, py - 22, 14, 4);
          } else if (pk === "briefcase") {
            ctx.fillStyle = "#5C3A21";
            ctx.fillRect(px, py - 22, 32, 20);
            ctx.fillStyle = "#FBBF24";
            ctx.fillRect(px + 13, py - 15, 6, 4);
          } else if (pk === "stack_of_files") {
            ctx.fillStyle = "#EF4444";
            ctx.fillRect(px, py - 6, 28, 5);
            ctx.fillStyle = "#3B82F6";
            ctx.fillRect(px + 2, py - 12, 26, 5);
            ctx.fillStyle = "#10B981";
            ctx.fillRect(px - 1, py - 18, 28, 5);
          } else {
            ctx.fillStyle = "#A855F7";
            ctx.fillRect(px, py - 18, 24, 18);
          }
          ctx.restore();
        });

        // 4. Character + Action animation (Cue: MOTION)
        const charColor = activeMember.outfit_color || CHAR_PALETTE[character_id]?.color || "#E05A36";
        const speed = action === "panic" ? 12 : action === "walk" ? 5.5 : 3.2;
        const walkTravel = action === "walk" ? ((t * 54) % (W * 0.66)) - W * 0.33 : 0;
        const cx =
          W / 2 +
          walkTravel +
          (action === "panic" ? Math.sin(t * 28) * 5 : 0) +
          (camera_preset === "medium_two_shot" ? -42 : 0);
        const cy = floorY - 62;

        // Optional secondary character in two-shot / over-shoulder
        if (camera_preset === "medium_two_shot" || camera_preset === "over_shoulder") {
          drawRoundfolk2d({
            ctx,
            cx: cx + 102,
            baseY: floorY + 8,
            scale: 0.88,
            timeSec: t,
            action: "idle",
            expression: "smug",
            member: bossMember,
            facing: "left",
          });
        }

        drawRoundfolk2d({
          ctx,
          cx,
          baseY: floorY + 8,
          scale: 1.0,
          timeSec: t,
          action,
          expression: action === "panic" ? "panicked" : action === "celebrate" ? "happy" : "neutral",
          member: activeMember,
        });

        // 4b. 3D-style Floating Character Name Tag above active character head
        const charLabel = (
          characterLabel ||
          activeMember.name ||
          CHAR_PALETTE[character_id]?.label ||
          character_id ||
          "BUNTY"
        )
          .replace(/[_-]+/g, " ")
          .toUpperCase();
        ctx.save();
        ctx.font = '800 10px "Poppins ExtraBold", "Poppins", Inter, sans-serif';
        const txtW = ctx.measureText(charLabel).width;
        const pillW = txtW + 24;
        const pillH = 20;
        const tagY = Math.max(36, cy - 82);
        const tagX = Math.max(pillW / 2 + 8, Math.min(W - pillW / 2 - 8, cx));

        ctx.fillStyle = "rgba(12, 14, 20, 0.84)";
        ctx.strokeStyle = "rgba(255, 255, 255, 0.24)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(tagX - pillW / 2, tagY - pillH, pillW, pillH, 999);
        ctx.fill();
        ctx.stroke();

        // Downward pointer triangle toward character head
        ctx.beginPath();
        ctx.moveTo(tagX - 4, tagY);
        ctx.lineTo(tagX + 4, tagY);
        ctx.lineTo(tagX, tagY + 4);
        ctx.closePath();
        ctx.fill();

        // Outfit color dot
        ctx.fillStyle = charColor || "#FACC15";
        ctx.beginPath();
        ctx.arc(tagX - pillW / 2 + 9, tagY - pillH / 2, 3, 0, Math.PI * 2);
        ctx.fill();

        // Label text
        ctx.fillStyle = "#FFFFFF";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(charLabel, tagX - pillW / 2 + 16, tagY - pillH / 2 + 0.5);
        ctx.restore();

        // 5. Ambient particles & effects (Cue: EFFECTS)
        ctx.fillStyle = isGolden ? "rgba(253, 230, 138, 0.45)" : "rgba(255, 255, 255, 0.25)";
        for (let i = 0; i < 14; i++) {
          const px = ((i * 53 + t * 14) % W);
          const py = ((i * 89 + Math.sin(t + i) * 18) % (H * 0.85));
          ctx.beginPath();
          ctx.arc(px, py, 1.6, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.restore();

        // Style overlays (chat_story / versus_split / evidence_board / stream_clips)
        if (style === "versus_split") {
          ctx.fillStyle = "#FACC15";
          ctx.fillRect(W / 2 - 2, 0, 4, H * 0.72);
        } else if (style === "chat_story") {
          ctx.fillStyle = "rgba(37, 99, 235, 0.92)";
          ctx.beginPath();
          ctx.roundRect(22, 64, 210, 40, 14);
          ctx.fill();
          ctx.fillStyle = "#FFFFFF";
          ctx.font = "600 12px sans-serif";
          ctx.fillText("Wait... did Bunty just deploy to prod?!", 34, 88);
        } else if (style === "stream_clips") {
          ctx.strokeStyle = "#FF8B33";
          ctx.lineWidth = 3;
          ctx.strokeRect(16, 20, W - 32, 165);
          ctx.fillStyle = "#FF8B33";
          ctx.font = "700 10px sans-serif";
          ctx.fillText("FACECAM TOP", 24, 38);
        }

        // Soft vignette (Cue: EFFECTS)
        const vig = ctx.createRadialGradient(W / 2, H / 2, W * 0.28, W / 2, H / 2, H * 0.65);
        vig.addColorStop(0, "rgba(0,0,0,0)");
        vig.addColorStop(1, "rgba(0,0,0,0.44)");
        ctx.fillStyle = vig;
        ctx.fillRect(0, 0, W, H);
      }

      raf = requestAnimationFrame(renderFrame);
    };

    raf = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(raf);
  }, [set_id, character_id, characterLabel, activeMember, bossMember, action, camera_preset, light, style, playing, props]);

  const handleRenderStill = async () => {
    requestDesktopNotificationPermission();
    setRenderingStill(true);
    try {
      const res = await api.renderStill({
        job_id: jobId || undefined,
        shot_index: shotIndex,
        frame,
        set_id,
        character_id,
        cast: !jobId && activeMember
          ? [
              {
                id: activeMember.id || character_id || "bunty",
                name: characterLabel || activeMember.name,
                role: activeMember.id || character_id || "character",
                outfit_style: activeMember.outfit_style,
                outfit_color: activeMember.outfit_color || "#E05A36",
                accent_color: activeMember.accent_color,
                hair_style: activeMember.hair_style,
                hair_color: activeMember.hair_color,
                hat: activeMember.hair_style || activeMember.hat || "short",
                accessories: activeMember.accessories,
                scale: activeMember.scale,
              },
            ]
          : undefined,
        action,
        camera_preset,
        light,
        style,
        visual_style: style,
        caption_text: dialogue,
        font: captionFont,
        scale: 0.6,
        props: (props || []).slice(0, 3),
        director_score,
      });
      setStillUrl(`${res.still_url}?t=${Date.now()}`);
      setStillFrame(res.frame);
      setViewMode("still");
      showJobPopup({
        title: "Scene Still Ready",
        msg: `Rendered 1-frame Remotion still (frame ${res.frame}).`,
        kind: "ok",
        layerTag: "Scene Preview",
        elapsedSec: res.elapsed_s,
      });
    } catch (e) {
      showJobPopup({ title: "Still Preview Failed", msg: String(e), kind: "err", layerTag: "Scene Preview" });
    } finally {
      setRenderingStill(false);
    }
  };

  const words = (dialogue || "BUNTY NE OFFICE HILA DIYA!").trim().split(/\s+/).slice(0, 4);

  return (
    <div>
      {/* Stage Controls */}
      <div className="row-between" style={{ marginBottom: 8, flexWrap: "wrap", gap: 6 }}>
        <div className="toggle">
          <button className={viewMode === "live" ? "active" : ""} onClick={() => setViewMode("live")}>
            Live Stage
          </button>
          <button
            className={viewMode === "still" ? "active" : ""}
            onClick={() => setViewMode("still")}
            disabled={!stillUrl}
          >
            Real Still {stillFrame !== null ? `(f${stillFrame})` : ""}
          </button>
        </div>

        <div className="row" style={{ gap: 6 }}>
          <Btn variant="ghost" sm onClick={() => setPlaying((p) => !p)}>
            {playing ? "Pause" : "Play"}
          </Btn>
          {onToggleLight && (
            <Btn
              variant="ghost"
              sm
              onClick={() =>
                onToggleLight(light === "day" ? "golden" : light === "golden" ? "night" : "day")
              }
            >
              {light === "day" ? "☀ Day" : light === "golden" ? "🌅 Golden" : "🌙 Night"}
            </Btn>
          )}
          <Btn variant="ghost" sm onClick={() => setSafeZones((s) => !s)}>
            {safeZones ? "Safe Zones On" : "Safe Zones Off"}
          </Btn>
        </div>
      </div>

      {/* 9:16 Viewport */}
      <div className="shot-stage-frame">
        {viewMode === "still" && stillUrl ? (
          <img
            src={stillUrl}
            alt="Rendered Remotion 3D Still"
            style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
          />
        ) : (
          <>
            <canvas
              ref={canvasRef}
              width={324}
              height={576}
              style={{ width: "100%", height: "100%", display: "block" }}
            />
            {/* Synced Caption Overlay */}
            <div className="shot-stage-caption">
              <div
                style={{
                  display: "inline-flex",
                  gap: 6,
                  flexWrap: "wrap",
                  justifyContent: "center",
                  background: "rgba(11,13,20,0.74)",
                  padding: "5px 10px",
                  borderRadius: 9,
                }}
              >
                {words.map((w, idx) => (
                  <span
                    key={`${w}-${idx}`}
                    style={{
                      fontFamily: captionFontStack(captionFont),
                      fontWeight: 900,
                      fontSize: 15,
                      color: idx === words.length - 1 ? highlightColor : "#FFFFFF",
                      textTransform: "uppercase",
                      textShadow: "0 2px 6px rgba(0,0,0,0.9)",
                    }}
                  >
                    {w}
                  </span>
                ))}
              </div>
            </div>
          </>
        )}

        {/* Reels / Shorts 9:16 Safe Zones */}
        {safeZones && (
          <>
            <div className="caption-safe-band" style={{ top: 0, height: "9%" }} />
            <div className="caption-safe-band" style={{ bottom: 0, height: "14%" }} />
            <div
              style={{
                position: "absolute",
                right: 6,
                bottom: "18%",
                width: 26,
                height: "36%",
                border: "1px dashed rgba(255,255,255,0.22)",
                borderRadius: 6,
                pointerEvents: "none",
              }}
            />
          </>
        )}

        <div className="shot-stage-hud">
          <Pill tone="accent">{set_id}</Pill>
          <Pill>{character_id} · {action}</Pill>
        </div>
      </div>

      {/* 1-Frame Real Remotion Still Gate */}
      <div className="row-between" style={{ marginTop: 10, gap: 8, flexWrap: "wrap" }}>
        <Btn variant="primary" sm onClick={handleRenderStill} disabled={renderingStill}>
          {renderingStill ? (
            <>
              <Spinner /> Rendering Real Frame…
            </>
          ) : (
            "Render 1-Frame Real Still"
          )}
        </Btn>

        {stillUrl && (
          <Btn
            variant={stillApproved ? "ok" : "ghost"}
            sm
            onClick={() => setStillApproved((a) => !a)}
          >
            {stillApproved ? "Still Approved ✓" : "Approve Still"}
          </Btn>
        )}
      </div>
    </div>
  );
};
