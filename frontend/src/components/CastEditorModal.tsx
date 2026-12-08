import React, { useEffect, useRef, useState } from "react";
import { api, CastMemberInput, CatalogCharacterItem } from "../api/client";
import { drawRoundfolk2d } from "../utils/drawRoundfolk2d";
import { Pill } from "./ui";

export interface CastEditorModalProps {
  open: boolean;
  initial?: CatalogCharacterItem | null;
  canDelete?: boolean;
  onClose: () => void;
  onSaved: (character: CatalogCharacterItem) => void;
  onDeleted?: (charId: string) => void;
}

const OUTFIT_STYLES = [
  { id: "tshirt", label: "T-Shirt" },
  { id: "shirt", label: "Shirt" },
  { id: "coat", label: "Coat" },
  { id: "hoodie", label: "Hoodie" },
] as const;

const HAIR_STYLES = [
  { id: "none", label: "None" },
  { id: "short", label: "Short" },
  { id: "messy", label: "Messy" },
  { id: "slick", label: "Slick" },
  { id: "bun", label: "Bun" },
  { id: "long", label: "Long" },
  { id: "curly", label: "Curly" },
] as const;

const ACCESSORY_CHIPS = [
  { id: "glasses", label: "Glasses" },
  { id: "sunglasses", label: "Sunglasses" },
  { id: "tie", label: "Tie" },
  { id: "lanyard", label: "Lanyard" },
  { id: "headphones", label: "Headphones" },
  { id: "cap", label: "Cap" },
  { id: "beard", label: "Beard" },
] as const;

const OUTFIT_SWATCHES = ["#E05A36", "#2B4C7E", "#2E8B57", "#D97706", "#7C3AED", "#DB2777", "#0F172A", "#475569"];
const ACCENT_SWATCHES = ["#F8FAFC", "#C83E3B", "#FACC15", "#38BDF8", "#10B981", "#F472B6", "#1E293B"];
const HAIR_SWATCHES = ["#1C1917", "#2B2229", "#4A3228", "#78350F", "#94A3B8", "#D97706", "#312E81"];

export const CastEditorModal: React.FC<CastEditorModalProps> = ({
  open,
  initial,
  canDelete = true,
  onClose,
  onSaved,
  onDeleted,
}) => {
  const isEditing = Boolean(initial?.id);
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [outfitStyle, setOutfitStyle] = useState("tshirt");
  const [outfitColor, setOutfitColor] = useState("#E05A36");
  const [accentColor, setAccentColor] = useState("#F8FAFC");
  const [hairStyle, setHairStyle] = useState("short");
  const [hairColor, setHairColor] = useState("#1C1917");
  const [accessories, setAccessories] = useState<string[]>([]);
  const [scale, setScale] = useState(1.0);

  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [stillLoading, setStillLoading] = useState(false);
  const [stillUrl, setStillUrl] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(initial?.name || "");
    setRole(initial?.role || "Custom character");
    setVoiceId(initial?.voice_id || initial?.default_voice_id || "");
    setOutfitStyle(initial?.outfit_style || "tshirt");
    setOutfitColor(initial?.outfit_color || "#E05A36");
    setAccentColor(initial?.accent_color || "#F8FAFC");
    setHairStyle(initial?.hair_style || initial?.hat || "short");
    setHairColor(initial?.hair_color || "#1C1917");
    setAccessories(Array.isArray(initial?.accessories) ? initial!.accessories : []);
    setScale(typeof initial?.scale === "number" ? initial.scale : 1.0);
    setStillUrl(null);
    setConfirmDelete(false);
    setErr(null);
  }, [open, initial]);

  useEffect(() => {
    if (!open || stillUrl) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    const start = performance.now();
    const render = (now: number) => {
      const t = (now - start) / 1000;
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const bg = ctx.createLinearGradient(0, 0, 0, h);
      bg.addColorStop(0, "#141824");
      bg.addColorStop(1, "#22293D");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);

      // Subtle floor stage disc
      ctx.fillStyle = "rgba(0,0,0,0.34)";
      ctx.fillRect(0, h * 0.78, w, h * 0.22);

      drawRoundfolk2d({
        ctx,
        cx: w / 2,
        baseY: h * 0.84,
        scale: 1.18,
        timeSec: t,
        action: "talk",
        expression: "happy",
        label: name || "CHARACTER",
        showLabel: true,
        member: {
          id: initial?.id || "custom",
          name: name || "Character",
          outfit_style: outfitStyle,
          outfit_color: outfitColor,
          accent_color: accentColor,
          hair_style: hairStyle,
          hair_color: hairColor,
          accessories,
          scale,
        },
      });
      raf = requestAnimationFrame(render);
    };
    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, [open, stillUrl, name, outfitStyle, outfitColor, accentColor, hairStyle, hairColor, accessories, scale, initial?.id]);

  if (!open) return null;

  const toggleAccessory = (accId: string) => {
    setAccessories((prev) => (prev.includes(accId) ? prev.filter((x) => x !== accId) : [...prev, accId]));
  };

  const buildPayload = (): CastMemberInput => ({
    id: initial?.id,
    name: name.trim() || "New Character",
    role: role.trim() || "Custom character",
    outfit_style: outfitStyle,
    outfit_color: outfitColor,
    accent_color: accentColor,
    hair_style: hairStyle,
    hair_color: hairColor,
    accessories,
    voice_id: voiceId.trim(),
    scale,
  });

  const handleSave = async () => {
    if (!name.trim()) {
      setErr("Character name is required.");
      return;
    }
    setSaving(true);
    setErr(null);
    try {
      const payload = buildPayload();
      const res = isEditing && initial?.id
        ? await api.updateCastMember(initial.id, payload)
        : await api.createCastMember(payload);
      onSaved(res.character);
      onClose();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!initial?.id) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      setTimeout(() => setConfirmDelete(false), 4000);
      return;
    }
    setDeleting(true);
    setErr(null);
    try {
      await api.deleteCastMember(initial.id);
      onDeleted?.(initial.id);
      onClose();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setDeleting(false);
    }
  };

  const handleRenderStill = async () => {
    setStillLoading(true);
    setErr(null);
    try {
      const p = buildPayload();
      const cid = initial?.id || "custom_preview";
      const res = await api.renderStill({
        set_id: "indian_office_modern",
        character_id: cid,
        action: "talk",
        camera_preset: "medium_two_shot",
        light: "day",
        style: "roundfolk_3d",
        visual_style: "roundfolk_3d",
        cast: [
          {
            id: cid,
            name: p.name,
            role: p.role,
            outfit_style: p.outfit_style,
            outfit_color: p.outfit_color,
            accent_color: p.accent_color,
            hair_style: p.hair_style,
            hair_color: p.hair_color,
            hat: p.hair_style,
            accessories: p.accessories,
            voice_id: p.voice_id,
            scale: p.scale,
          },
        ],
      });
      setStillUrl(`${res.still_url}?t=${Date.now()}`);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setStillLoading(false);
    }
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 1200,
        background: "rgba(6, 8, 14, 0.78)",
        backdropFilter: "blur(6px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 16,
      }}
      onClick={onClose}
    >
      <div
        className="card"
        style={{
          width: "min(860px, 100%)",
          maxHeight: "92vh",
          overflowY: "auto",
          padding: 20,
          background: "#121521",
          border: "1px solid rgba(255,255,255,0.12)",
          boxShadow: "0 24px 60px rgba(0,0,0,0.65)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="row-between" style={{ marginBottom: 14 }}>
          <div className="row" style={{ gap: 8, alignItems: "center" }}>
            <strong style={{ fontSize: 16 }}>{isEditing ? `Edit Character · ${initial?.name}` : "Create 3D Roundfolk Character"}</strong>
            <Pill tone="accent">Wardrobe Studio</Pill>
          </div>
          <button type="button" className="btn btn-sm btn-ghost" onClick={onClose}>
            ✕ Close
          </button>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "260px 1fr",
            gap: 20,
            alignItems: "start",
          }}
        >
          {/* Left Preview Column */}
          <div className="col" style={{ gap: 10 }}>
            <div
              style={{
                width: "100%",
                aspectRatio: "3 / 4",
                borderRadius: 12,
                overflow: "hidden",
                border: "1px solid rgba(255,255,255,0.12)",
                background: "#0B0D14",
                position: "relative",
              }}
            >
              {stillUrl ? (
                <img src={stillUrl} alt="3D Render Still" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
              ) : (
                <canvas ref={canvasRef} width={260} height={340} style={{ width: "100%", height: "100%", display: "block" }} />
              )}
            </div>

            <button
              type="button"
              className="btn btn-sm"
              style={{ width: "100%" }}
              disabled={stillLoading}
              onClick={handleRenderStill}
            >
              {stillLoading ? "Rendering 3D frame..." : "Render 1-Frame 3D Preview"}
            </button>
            {stillUrl && (
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                style={{ width: "100%" }}
                onClick={() => setStillUrl(null)}
              >
                Back to Live Animated Preview
              </button>
            )}
          </div>

          {/* Right Wardrobe Controls Column */}
          <div className="col" style={{ gap: 12 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <label className="col" style={{ gap: 4 }}>
                <span className="tiny">Display Name (On-Screen Tag)</span>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. HR Priya"
                  maxLength={40}
                />
              </label>
              <label className="col" style={{ gap: 4 }}>
                <span className="tiny">Role / Subtitle</span>
                <input
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  placeholder="e.g. Policy Enforcer · teal"
                  maxLength={80}
                />
              </label>
            </div>

            <div className="col" style={{ gap: 4 }}>
              <span className="tiny">Voice ID (optional ElevenLabs / Edge TTS ID)</span>
              <input
                value={voiceId}
                onChange={(e) => setVoiceId(e.target.value)}
                placeholder="Leave blank for channel default voice"
              />
            </div>

            {/* Outfit Style */}
            <div className="col" style={{ gap: 6 }}>
              <span className="tiny">Outfit Style</span>
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                {OUTFIT_STYLES.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    className={`btn btn-sm${outfitStyle === st.id ? " btn-primary" : ""}`}
                    onClick={() => setOutfitStyle(st.id)}
                  >
                    {st.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Outfit & Accent Colors */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div className="col" style={{ gap: 6 }}>
                <span className="tiny">Outfit Color</span>
                <div className="row" style={{ gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  {OUTFIT_SWATCHES.map((hex) => (
                    <button
                      key={hex}
                      type="button"
                      onClick={() => setOutfitColor(hex)}
                      title={hex}
                      style={{
                        width: 22,
                        height: 22,
                        borderRadius: "50%",
                        background: hex,
                        border: outfitColor.toUpperCase() === hex.toUpperCase() ? "2px solid #fff" : "1px solid rgba(255,255,255,0.25)",
                        cursor: "pointer",
                      }}
                    />
                  ))}
                  <input
                    type="color"
                    value={outfitColor}
                    onChange={(e) => setOutfitColor(e.target.value)}
                    style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent", cursor: "pointer" }}
                  />
                </div>
              </div>

              <div className="col" style={{ gap: 6 }}>
                <span className="tiny">Accent Color (Tie / Trim / Cap)</span>
                <div className="row" style={{ gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  {ACCENT_SWATCHES.map((hex) => (
                    <button
                      key={hex}
                      type="button"
                      onClick={() => setAccentColor(hex)}
                      title={hex}
                      style={{
                        width: 22,
                        height: 22,
                        borderRadius: "50%",
                        background: hex,
                        border: accentColor.toUpperCase() === hex.toUpperCase() ? "2px solid #FF6B4A" : "1px solid rgba(255,255,255,0.25)",
                        cursor: "pointer",
                      }}
                    />
                  ))}
                  <input
                    type="color"
                    value={accentColor}
                    onChange={(e) => setAccentColor(e.target.value)}
                    style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent", cursor: "pointer" }}
                  />
                </div>
              </div>
            </div>

            {/* Hair Style + Color */}
            <div className="col" style={{ gap: 6 }}>
              <span className="tiny">Hair Style</span>
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                {HAIR_STYLES.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    className={`btn btn-sm${hairStyle === h.id ? " btn-primary" : ""}`}
                    onClick={() => setHairStyle(h.id)}
                  >
                    {h.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="col" style={{ gap: 6 }}>
              <span className="tiny">Hair Color</span>
              <div className="row" style={{ gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                {HAIR_SWATCHES.map((hex) => (
                  <button
                    key={hex}
                    type="button"
                    onClick={() => setHairColor(hex)}
                    title={hex}
                    style={{
                      width: 22,
                      height: 22,
                      borderRadius: "50%",
                      background: hex,
                      border: hairColor.toUpperCase() === hex.toUpperCase() ? "2px solid #fff" : "1px solid rgba(255,255,255,0.25)",
                      cursor: "pointer",
                    }}
                  />
                ))}
                <input
                  type="color"
                  value={hairColor}
                  onChange={(e) => setHairColor(e.target.value)}
                  style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent", cursor: "pointer" }}
                />
              </div>
            </div>

            {/* Accessories Multi-toggle */}
            <div className="col" style={{ gap: 6 }}>
              <span className="tiny">Accessories</span>
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                {ACCESSORY_CHIPS.map((acc) => {
                  const active = accessories.includes(acc.id);
                  return (
                    <button
                      key={acc.id}
                      type="button"
                      className={`btn btn-sm${active ? " btn-primary" : ""}`}
                      onClick={() => toggleAccessory(acc.id)}
                    >
                      {active ? "✓ " : ""}{acc.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Height / Scale Slider */}
            <div className="col" style={{ gap: 4 }}>
              <div className="row-between">
                <span className="tiny">Height / Scale</span>
                <span className="tiny">{scale.toFixed(2)}×</span>
              </div>
              <input
                type="range"
                min={0.85}
                max={1.15}
                step={0.01}
                value={scale}
                onChange={(e) => setScale(parseFloat(e.target.value))}
              />
            </div>

            {err && (
              <div style={{ color: "#F87171", fontSize: 12, padding: "6px 10px", background: "rgba(239,68,68,0.12)", borderRadius: 6 }}>
                {err}
              </div>
            )}

            <div className="row-between" style={{ marginTop: 8, paddingTop: 12, borderTop: "1px solid rgba(255,255,255,0.08)" }}>
              <div>
                {isEditing && canDelete && (
                  <button
                    type="button"
                    className={`btn btn-sm${confirmDelete ? " btn-danger" : ""}`}
                    style={confirmDelete ? undefined : { color: "#FCA5A5", borderColor: "rgba(239,68,68,0.35)" }}
                    disabled={deleting}
                    onClick={handleDelete}
                  >
                    {deleting ? "Deleting..." : confirmDelete ? "Confirm Delete?" : "Delete Character"}
                  </button>
                )}
              </div>
              <div className="row" style={{ gap: 8 }}>
                <button type="button" className="btn btn-sm" onClick={onClose}>
                  Cancel
                </button>
                <button type="button" className="btn btn-sm btn-primary" disabled={saving} onClick={handleSave}>
                  {saving ? "Saving..." : isEditing ? "Save Character" : "Create Character"}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
