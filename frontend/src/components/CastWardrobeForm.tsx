import React, { useEffect, useRef, useState } from "react";
import { api, CastMemberInput, CatalogCharacterItem } from "../api/client";
import { drawRoundfolk2d } from "../utils/drawRoundfolk2d";

export interface CastWardrobeFormProps {
  initial?: CatalogCharacterItem | null;
  canDelete?: boolean;
  layout?: "horizontal" | "vertical";
  onCancel?: () => void;
  onSaved: (character: CatalogCharacterItem) => void;
  onDeleted?: (charId: string) => void;
}

export const OUTFIT_STYLES = [
  { id: "tshirt", label: "T-Shirt" },
  { id: "shirt", label: "Shirt" },
  { id: "coat", label: "Coat" },
  { id: "hoodie", label: "Hoodie" },
] as const;

export const HAIR_STYLES = [
  { id: "none", label: "None" },
  { id: "short", label: "Short" },
  { id: "messy", label: "Messy" },
  { id: "slick", label: "Slick" },
  { id: "bun", label: "Bun" },
  { id: "long", label: "Long" },
  { id: "curly", label: "Curly" },
] as const;

export const ACCESSORY_CHIPS = [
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

export const CastWardrobeForm: React.FC<CastWardrobeFormProps> = ({
  initial,
  canDelete = true,
  layout = "horizontal",
  onCancel,
  onSaved,
  onDeleted,
}) => {
  const isEditing = Boolean(initial?.id);
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [voiceProvider, setVoiceProvider] = useState("elevenlabs");
  const [voiceName, setVoiceName] = useState("");
  const [stylePrompt, setStylePrompt] = useState("");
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
    setName(initial?.name || "");
    setRole(initial?.role || "Custom character");
    setVoiceId(initial?.voice_id || initial?.default_voice_id || "");
    setVoiceProvider(initial?.provider || "elevenlabs");
    setVoiceName(initial?.voice_name || "");
    setStylePrompt(initial?.style_prompt || "");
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
  }, [initial]);

  useEffect(() => {
    if (stillUrl) return;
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

      ctx.fillStyle = "rgba(0,0,0,0.34)";
      ctx.fillRect(0, h * 0.78, w, h * 0.22);

      drawRoundfolk2d({
        ctx,
        cx: w / 2,
        baseY: h * 0.85,
        scale: layout === "vertical" ? 1.05 : 1.18,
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
  }, [stillUrl, layout, name, outfitStyle, outfitColor, accentColor, hairStyle, hairColor, accessories, scale, initial?.id]);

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
    provider: voiceProvider,
    voice_name: voiceName.trim(),
    style_prompt: stylePrompt.trim(),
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
      const res =
        isEditing && initial?.id
          ? await api.updateCastMember(initial.id, payload)
          : await api.createCastMember(payload);
      window.dispatchEvent(new Event("leviation:cast-updated"));
      onSaved(res.character);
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
      window.dispatchEvent(new Event("leviation:cast-updated"));
      onDeleted?.(initial.id);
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
        set_id: "office_interior",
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

  const previewHeight = layout === "vertical" ? 230 : 320;

  return (
    <div
      style={
        layout === "horizontal"
          ? { display: "grid", gridTemplateColumns: "250px 1fr", gap: "var(--sp-5)", alignItems: "start" }
          : { display: "grid", gap: "var(--sp-4)" }
      }
    >
      {/* Preview Column */}
      <div style={{ display: "grid", gap: "var(--sp-2)" }}>
        <div
          style={{
            width: "100%",
            height: previewHeight,
            borderRadius: "var(--r)",
            overflow: "hidden",
            border: "1px solid var(--stage-line)",
            background: "var(--stage)",
            position: "relative",
          }}
        >
          {stillUrl ? (
            <img src={stillUrl} alt="3D Render Still" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          ) : (
            <canvas ref={canvasRef} width={300} height={previewHeight} style={{ width: "100%", height: "100%", display: "block" }} />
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
          <button type="button" className="btn btn-sm btn-ghost" style={{ width: "100%" }} onClick={() => setStillUrl(null)}>
            Back to Live Animated Preview
          </button>
        )}
      </div>

      {/* Controls Column */}
      <div style={{ display: "grid", gap: "var(--sp-3)" }}>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--sp-3)" }}>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="tiny">Display Name (Tag)</span>
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. HR Priya" maxLength={40} />
          </label>
          <label style={{ display: "grid", gap: 4 }}>
            <span className="tiny">Role / Subtitle</span>
            <input value={role} onChange={(e) => setRole(e.target.value)} placeholder="e.g. Policy Enforcer" maxLength={80} />
          </label>
        </div>

        <label style={{ display: "grid", gap: 4 }}>
          <span className="tiny">Voice ID (optional ElevenLabs / Sarvam voice)</span>
          <input value={voiceId} onChange={(e) => setVoiceId(e.target.value)} placeholder="Blank = channel default voice" />
        </label>

        <div style={{ display: "grid", gap: 6 }}>
          <span className="tiny">Voice Provider</span>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            {[
              { id: "elevenlabs", label: "ElevenLabs" },
              { id: "sarvam", label: "Sarvam" },
              { id: "edge", label: "Edge TTS" },
              { id: "google_ai_studio", label: "Google AI Studio (Gemini TTS)" },
            ].map((p) => (
              <button
                key={p.id}
                type="button"
                className={`chip${voiceProvider === p.id ? " active" : ""}`}
                onClick={() => setVoiceProvider(p.id)}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {voiceProvider === "google_ai_studio" && (
          <>
            <div style={{ display: "grid", gap: 4 }}>
              <span className="tiny">Voice Name (Gemini Prebuilt)</span>
              <select
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                style={{ padding: "6px 10px", borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg)", color: "var(--fg)" }}
              >
                <option value="">Select a voice…</option>
                <option value="Puck">Puck</option>
                <option value="Charon">Charon</option>
                <option value="Fenrir">Fenrir</option>
                <option value="Kore">Kore</option>
                <option value="Zephyr">Zephyr</option>
                <option value="Orus">Orus</option>
              </select>
            </div>

            <div style={{ display: "grid", gap: 4 }}>
              <span className="tiny">Style Prompt (optional)</span>
              <input
                value={stylePrompt}
                onChange={(e) => setStylePrompt(e.target.value)}
                placeholder="e.g. Warm, energetic, street-smart delivery with a playful edge."
                maxLength={200}
              />
            </div>
          </>
        )}

        <div style={{ display: "grid", gap: 6 }}>
          <span className="tiny">Outfit Style</span>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            {OUTFIT_STYLES.map((st) => (
              <button
                key={st.id}
                type="button"
                className={`chip${outfitStyle === st.id ? " active" : ""}`}
                onClick={() => setOutfitStyle(st.id)}
              >
                {st.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--sp-3)" }}>
          <div style={{ display: "grid", gap: 6 }}>
            <span className="tiny">Outfit Color</span>
            <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              {OUTFIT_SWATCHES.map((hex) => (
                <button
                  key={hex}
                  type="button"
                  onClick={() => setOutfitColor(hex)}
                  title={hex}
                  className={`caption-swatch${outfitColor.toUpperCase() === hex.toUpperCase() ? " active" : ""}`}
                  style={{ width: 22, height: 22, background: hex }}
                />
              ))}
              <input
                type="color"
                value={outfitColor}
                onChange={(e) => setOutfitColor(e.target.value)}
                style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent" }}
              />
            </div>
          </div>

          <div style={{ display: "grid", gap: 6 }}>
            <span className="tiny">Accent Color</span>
            <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              {ACCENT_SWATCHES.map((hex) => (
                <button
                  key={hex}
                  type="button"
                  onClick={() => setAccentColor(hex)}
                  title={hex}
                  className={`caption-swatch${accentColor.toUpperCase() === hex.toUpperCase() ? " active" : ""}`}
                  style={{ width: 22, height: 22, background: hex }}
                />
              ))}
              <input
                type="color"
                value={accentColor}
                onChange={(e) => setAccentColor(e.target.value)}
                style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent" }}
              />
            </div>
          </div>
        </div>

        <div style={{ display: "grid", gap: 6 }}>
          <span className="tiny">Hair Style</span>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            {HAIR_STYLES.map((h) => (
              <button
                key={h.id}
                type="button"
                className={`chip${hairStyle === h.id ? " active" : ""}`}
                onClick={() => setHairStyle(h.id)}
              >
                {h.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "grid", gap: 6 }}>
          <span className="tiny">Hair Color</span>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            {HAIR_SWATCHES.map((hex) => (
              <button
                key={hex}
                type="button"
                onClick={() => setHairColor(hex)}
                title={hex}
                className={`caption-swatch${hairColor.toUpperCase() === hex.toUpperCase() ? " active" : ""}`}
                style={{ width: 22, height: 22, background: hex }}
              />
            ))}
            <input
              type="color"
              value={hairColor}
              onChange={(e) => setHairColor(e.target.value)}
              style={{ width: 28, height: 24, padding: 0, border: "none", background: "transparent" }}
            />
          </div>
        </div>

        <div style={{ display: "grid", gap: 6 }}>
          <span className="tiny">Accessories</span>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            {ACCESSORY_CHIPS.map((acc) => {
              const active = accessories.includes(acc.id);
              return (
                <button
                  key={acc.id}
                  type="button"
                  className={`chip${active ? " active" : ""}`}
                  onClick={() => toggleAccessory(acc.id)}
                >
                  {active ? "✓ " : ""}{acc.label}
                </button>
              );
            })}
          </div>
        </div>

        <div style={{ display: "grid", gap: 4 }}>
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
          <div style={{ color: "var(--bad)", fontSize: 12, padding: "6px 10px", background: "var(--bad-soft)", borderRadius: 6 }}>
            {err}
          </div>
        )}

        <div className="row-between" style={{ paddingTop: 10, borderTop: "1px solid var(--line)", flexWrap: "wrap", gap: 8 }}>
          <div>
            {isEditing && canDelete && (
              <button
                type="button"
                className={`btn btn-sm${confirmDelete ? " btn-danger" : ""}`}
                disabled={deleting}
                onClick={handleDelete}
              >
                {deleting ? "Deleting..." : confirmDelete ? "Confirm Delete?" : "Delete"}
              </button>
            )}
          </div>
          <div className="row" style={{ gap: 8 }}>
            {onCancel && (
              <button type="button" className="btn btn-sm btn-ghost" onClick={onCancel}>
                Cancel
              </button>
            )}
            <button type="button" className="btn btn-sm btn-primary" disabled={saving} onClick={handleSave}>
              {saving ? "Saving..." : isEditing ? "Save Character" : "Create Character"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
