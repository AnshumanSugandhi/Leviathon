import React, { useMemo, useState } from "react";
import { type SkillItem } from "../api/client";
import { Btn, Card, Empty, Pill, Spinner } from "./ui";

const CATEGORY_FILTERS: Array<{ key: string; label: string }> = [
  { key: "all", label: "All" },
  { key: "instagram", label: "Instagram Agent" },
  { key: "youtube", label: "YouTube" },
  { key: "animation", label: "Animation" },
];

const LAYER_LABELS: Record<string, string> = {
  story: "Story",
  director: "Director",
  visuals: "Director",
  publish: "Publish",
};

interface Props {
  skills: SkillItem[];
  selected: string[];
  onToggle: (id: string) => void;
  onUpload: (file: File) => Promise<void>;
  onReplicateFromReference?: (file: File) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

export const SkillsHub: React.FC<Props> = ({
  skills,
  selected,
  onToggle,
  onUpload,
  onReplicateFromReference,
  onDelete,
}) => {
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [replicating, setReplicating] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return skills.filter((sk) => {
      const catOk = filter === "all" || (sk.category || "animation") === filter;
      const textOk =
        !q ||
        sk.name.toLowerCase().includes(q) ||
        sk.id.includes(q) ||
        (sk.desc || "").toLowerCase().includes(q);
      return catOk && textOk;
    });
  }, [skills, filter, query]);

  const counts = useMemo(() => {
    const out: Record<string, number> = { all: skills.length };
    for (const sk of skills) out[sk.category || "animation"] = (out[sk.category || "animation"] || 0) + 1;
    return out;
  }, [skills]);

  return (
    <Card
      title="Skills & Instagram Agent"
      sub="Drop-in Markdown skills. Each one declares which pipeline layers it drives, so one skill can rewrite the script, redirect the 3D director and reshape the publish pack at once."
      right={
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          {onReplicateFromReference && (
            <label
              className={`btn btn-ghost btn-sm ${replicating ? "disabled" : ""}`}
              style={{ cursor: replicating ? "wait" : "pointer" }}
              title="Extract palette, lighting, camera pacing & captions from any reference Reel/Short (.mp4)"
            >
              {replicating ? (
                <>
                  <Spinner /> Analyzing reference…
                </>
              ) : (
                "Replicate Style from Reference Video (.mp4)"
              )}
              <input
                type="file"
                accept=".mp4,.mov,.webm,.mkv,video/*"
                disabled={replicating}
                style={{ display: "none" }}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  e.currentTarget.value = "";
                  if (!file) return;
                  setReplicating(true);
                  try {
                    await onReplicateFromReference(file);
                  } finally {
                    setReplicating(false);
                  }
                }}
              />
            </label>
          )}
          <label className="btn btn-primary btn-sm" style={{ cursor: "pointer" }}>
            Upload .md skill
            <input
              type="file"
              accept=".md"
              style={{ display: "none" }}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (file) await onUpload(file);
                e.currentTarget.value = "";
              }}
            />
          </label>
        </div>
      }
    >
      <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
        {CATEGORY_FILTERS.map((c) => (
          <button
            key={c.key}
            className={`chip ${filter === c.key ? "active" : ""}`}
            onClick={() => setFilter(c.key)}
          >
            {c.label} · {counts[c.key] || 0}
          </button>
        ))}
        <input
          placeholder="Search skills…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ marginLeft: "auto", maxWidth: 240 }}
        />
      </div>

      <div className="row" style={{ marginBottom: 14, flexWrap: "wrap", gap: 8 }}>
        <span className="tiny">Active in this session: {selected.length}</span>
        {selected.map((id) => (
          <span key={id} className="pill accent">
            {skills.find((s) => s.id === id)?.name || id}
            <button
              className="btn btn-ghost btn-sm"
              style={{ padding: "0 4px", border: "none", background: "transparent" }}
              onClick={() => onToggle(id)}
            >
              ✕
            </button>
          </span>
        ))}
      </div>

      {filtered.length === 0 && <Empty>No skills match that filter.</Empty>}

      <div className="grid-2" style={{ gap: 12 }}>
        {filtered.map((sk) => {
          const active = selected.includes(sk.id);
          const layers = Array.from(new Set(sk.layers.map((l) => LAYER_LABELS[l] || l)));
          return (
            <div key={sk.id} className={`skill-card ${active ? "active" : ""}`}>
              <div className="row-between" style={{ marginBottom: 6, alignItems: "flex-start" }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 13.5 }}>{sk.name}</div>
                  <div className="tiny" style={{ marginTop: 2 }}>{sk.id}</div>
                </div>
                <span className="pill">{sk.category_label || sk.category}</span>
              </div>
              <div style={{ fontSize: 12, color: "var(--dim)", lineHeight: 1.55, marginBottom: 10 }}>
                {sk.desc}
              </div>
              <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
                {layers.map((l) => (
                  <Pill key={l} tone="accent">{l}</Pill>
                ))}
                {sk.captions && <Pill tone="ok">captions</Pill>}
                <span className="spacer" />
                <Btn variant={active ? "ok" : "ghost"} sm onClick={() => onToggle(sk.id)}>
                  {active ? "Active" : "Activate"}
                </Btn>
                {sk.source === "uploaded" && (
                  <Btn variant="danger" sm onClick={() => onDelete(sk.id)}>
                    Delete
                  </Btn>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};
