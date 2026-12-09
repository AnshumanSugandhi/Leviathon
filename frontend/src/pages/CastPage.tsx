import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, type CatalogCharacterItem } from "../api/client";
import { CastWardrobeForm } from "../components/CastWardrobeForm";
import { Btn, Card, Empty, Pill, Spinner } from "../components/ui";
import { useStudio } from "../context/StudioContext";
import { drawRoundfolk2d } from "../utils/drawRoundfolk2d";

const CastCardPreview: React.FC<{ member: CatalogCharacterItem; active: boolean }> = ({ member, active }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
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
        baseY: h * 0.86,
        scale: 0.78,
        timeSec: t,
        action: active ? "talk" : "idle",
        expression: active ? "happy" : "neutral",
        member,
      });

      if (active) {
        raf = requestAnimationFrame(render);
      }
    };
    render(performance.now());
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  }, [member, active]);

  return (
    <canvas
      ref={canvasRef}
      width={220}
      height={160}
      style={{ width: "100%", height: 150, borderRadius: "var(--r-sm)", display: "block", objectFit: "cover" }}
    />
  );
};

export const CastPage: React.FC = () => {
  const { notify } = useStudio();
  const [cast, setCast] = useState<CatalogCharacterItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [creatingNew, setCreatingNew] = useState(false);

  const loadCast = useCallback(async () => {
    try {
      const res = await api.listCast();
      const chars = res.characters || [];
      setCast(chars);
      setSelectedId((cur) => {
        if (cur && chars.some((c) => c.id === cur)) return cur;
        return chars[0]?.id || null;
      });
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadCast();
  }, [loadCast]);

  const activeMember = creatingNew ? null : cast.find((c) => c.id === selectedId) || cast[0] || null;

  return (
    <div>
      <header className="page-head" style={{ marginBottom: "var(--sp-4)" }}>
        <div>
          <h1>Cast Wardrobe Studio</h1>
          <p>
            Create and customize 3D Roundfolk actors (outfits, hair styles, accessories, colors & voices) used across
            Shorts Studio and Frame Editor.
          </p>
        </div>
        <Btn
          variant="primary"
          onClick={() => {
            setCreatingNew(true);
            setSelectedId(null);
          }}
        >
          + New Character
        </Btn>
      </header>

      <div className="split-inspector-wide">
        {/* Left Pane: Saved Character Grid */}
        <Card
          title={`Saved Cast · ${cast.length} characters`}
          sub="Click any character card to customize their 3D wardrobe in the inspector."
        >
          {loading ? (
            <div className="row" style={{ gap: 8 }}>
              <Spinner />
              <span className="tiny">Loading cast roster…</span>
            </div>
          ) : cast.length === 0 ? (
            <Empty>No characters found. Click + New Character to create one.</Empty>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))",
                gap: "var(--sp-3)",
              }}
            >
              {cast.map((member) => {
                const isSel = !creatingNew && activeMember?.id === member.id;
                return (
                  <button
                    key={member.id}
                    type="button"
                    className={`asset-card${isSel ? " active" : ""}`}
                    onClick={() => {
                      setCreatingNew(false);
                      setSelectedId(member.id);
                    }}
                    style={{ padding: "var(--sp-3)", gap: "var(--sp-2)", textAlign: "left" }}
                  >
                    <CastCardPreview member={member} active={isSel} />
                    <div className="row-between" style={{ width: "100%", marginTop: 4 }}>
                      <strong style={{ fontSize: 13.5 }}>{member.name}</strong>
                      <span
                        className="dot"
                        style={{ background: member.outfit_color, width: 10, height: 10, flex: "0 0 10px" }}
                      />
                    </div>
                    <span className="tiny">{member.role}</span>
                    <div className="row" style={{ gap: 4, flexWrap: "wrap", marginTop: 2 }}>
                      <Pill tone="accent">{member.outfit_style || "tshirt"}</Pill>
                      <Pill>{member.hair_style || member.hat || "short"}</Pill>
                      {(member.accessories || []).slice(0, 2).map((acc) => (
                        <Pill key={acc}>{acc}</Pill>
                      ))}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {/* Right Sticky Pane: Full Wardrobe Inspector */}
        <div className="sticky-pane">
          <Card
            className="hero"
            title={creatingNew ? "New Character" : activeMember ? `Wardrobe · ${activeMember.name}` : "Wardrobe Editor"}
            sub={creatingNew ? "Design a new Roundfolk actor from scratch." : `ID: ${activeMember?.id || "—"}`}
          >
            <CastWardrobeForm
              initial={activeMember}
              canDelete={cast.length > 1}
              layout="vertical"
              onCancel={creatingNew ? () => setCreatingNew(false) : undefined}
              onSaved={(saved) => {
                setCreatingNew(false);
                setSelectedId(saved.id);
                loadCast();
                notify(`Saved character "${saved.name}".`, "ok");
              }}
              onDeleted={(deletedId) => {
                setCreatingNew(false);
                if (selectedId === deletedId) setSelectedId(null);
                loadCast();
                notify(`Deleted character "${deletedId}".`, "ok");
              }}
            />
          </Card>
        </div>
      </div>
    </div>
  );
};
