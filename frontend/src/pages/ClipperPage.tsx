import React, { useEffect, useRef, useState } from "react";
import { Btn, Card, Field, Pill } from "../components/ui";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

interface LayoutOption {
  id: string;
  label: string;
  hint: string;
  boxes: Array<{ flex: number; label: string }>;
}

const PEAKCUT_LAYOUTS: LayoutOption[] = [
  {
    id: "facecam_top",
    label: "Facecam Top",
    hint: "Speaker / reaction cam in top 35%, gameplay or B-roll below",
    boxes: [
      { flex: 35, label: "Cam" },
      { flex: 65, label: "Content" },
    ],
  },
  {
    id: "split_50_50",
    label: "Split 50/50",
    hint: "Balanced dual-stack for podcasts, reactions & explainers",
    boxes: [
      { flex: 50, label: "Top" },
      { flex: 50, label: "Bottom" },
    ],
  },
  {
    id: "center_crop",
    label: "Center 9:16 Crop",
    hint: "Full-bleed vertical crop with active speaker tracking",
    boxes: [{ flex: 100, label: "9:16 Full" }],
  },
  {
    id: "podcast_two_cam",
    label: "Two-Host Stack",
    hint: "Auto-crops two speakers into stacked 9:16 frames",
    boxes: [
      { flex: 48, label: "Host A" },
      { flex: 52, label: "Host B" },
    ],
  },
];

export const ClipperPage: React.FC = () => {
  const { channelPresets } = useChannel();
  const { notify } = useStudio();
  const clipperPreset = channelPresets.clipper;

  const [sourceUrl, setSourceUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [layout, setLayout] = useState<string>(clipperPreset?.default_layout || "facecam_top");
  const [clipCount, setClipCount] = useState(3);
  const [minSec, setMinSec] = useState(25);
  const [maxSec, setMaxSec] = useState(55);
  const [lang, setLang] = useState("hinglish");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (clipperPreset?.default_layout) {
      setLayout(clipperPreset.default_layout);
    }
  }, [clipperPreset?.default_layout]);

  const handleFile = (f?: File) => {
    if (!f) return;
    setSelectedFile(f);
    notify(`Staged "${f.name}" (${(f.size / (1024 * 1024)).toFixed(1)} MB) for clipping.`, "info");
  };

  const handleSubmitPreview = () => {
    if (!sourceUrl.trim() && !selectedFile) {
      notify("Paste a video URL or drop a source video file first.", "err");
      return;
    }
    notify(
      `Clipper config staged (${layout} · ${clipCount} clips · ${minSec}–${maxSec}s). Backend clipper pipeline arrives in Phase 4.`,
      "info",
    );
  };

  return (
    <div className="grid-2">
      <div>
        <Card
          className="hero"
          title="Source Video Input"
          sub="Paste a YouTube / podcast / stream URL or drop a local MP4 to detect high-retention clip windows."
          right={<Pill tone="accent">Channel: {clipperPreset?.label || "Viral Clips #3"}</Pill>}
        >
          <Field label="Video URL (YouTube, Twitch, Drive, or direct MP4)">
            <input
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
            />
          </Field>

          <div
            className={`dropzone${dragging ? " drag" : ""}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFile(e.dataTransfer.files?.[0]);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/*"
              style={{ display: "none" }}
              onChange={(e) => {
                handleFile(e.target.files?.[0]);
                e.currentTarget.value = "";
              }}
            />
            <div style={{ fontWeight: 700, marginBottom: 4 }}>
              {selectedFile ? selectedFile.name : "Drop long-form .mp4 / .mov here or click to browse"}
            </div>
            <div className="tiny">
              {selectedFile
                ? `${(selectedFile.size / (1024 * 1024)).toFixed(1)} MB · Ready for Phase 4 ingestion`
                : "Supports 16:9 podcasts, commentary, interviews & stream VODs"}
            </div>
          </div>

          <div className="grid-3" style={{ marginTop: 14 }}>
            <Field label="Target clips">
              <input
                type="number"
                min={1}
                max={10}
                value={clipCount}
                onChange={(e) => setClipCount(Math.max(1, Number(e.target.value) || 3))}
              />
            </Field>
            <Field label="Min duration (s)">
              <input
                type="number"
                min={10}
                max={90}
                value={minSec}
                onChange={(e) => setMinSec(Math.max(10, Number(e.target.value) || 25))}
              />
            </Field>
            <Field label="Max duration (s)">
              <input
                type="number"
                min={15}
                max={120}
                value={maxSec}
                onChange={(e) => setMaxSec(Math.max(15, Number(e.target.value) || 55))}
              />
            </Field>
          </div>

          <div className="row-between" style={{ marginTop: 8, flexWrap: "wrap", gap: 10 }}>
            <div className="row" style={{ gap: 8 }}>
              <select value={lang} onChange={(e) => setLang(e.target.value)} style={{ width: "auto" }}>
                <option value="hinglish">Hinglish</option>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
              </select>
              <Pill>Font: {clipperPreset?.default_font || "Poppins Black"}</Pill>
            </div>
            <Btn variant="primary" onClick={handleSubmitPreview}>
              Find Viral Moments
            </Btn>
          </div>
        </Card>
      </div>

      <div>
        <Card
          title="PeakCut Layout Preview"
          sub="Choose how horizontal 16:9 footage is reframed into vertical 9:16 shorts."
          right={<Pill tone="ok">{layout}</Pill>}
        >
          <div className="layout-preview-grid">
            {PEAKCUT_LAYOUTS.map((opt) => {
              const active = layout === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  className={`layout-card${active ? " active" : ""}`}
                  onClick={() => setLayout(opt.id)}
                >
                  <div className="layout-wireframe">
                    {opt.boxes.map((b, i) => (
                      <div
                        key={i}
                        className="layout-box"
                        style={{
                          flex: b.flex,
                          display: "grid",
                          placeItems: "center",
                          fontSize: 9,
                          fontWeight: 700,
                          color: "var(--side-text)",
                        }}
                      >
                        {b.label}
                      </div>
                    ))}
                  </div>
                  <div style={{ fontWeight: 700, fontSize: 12.5 }}>{opt.label}</div>
                  <div className="tiny" style={{ lineHeight: 1.4 }}>{opt.hint}</div>
                </button>
              );
            })}
          </div>
        </Card>

        <Card title="Phase 4 Engine Roadmap">
          <div className="kv">
            <span>Ingestion</span>
            <span>yt-dlp / local MP4 probe + audio extract</span>
            <span>Diarization &amp; Transcript</span>
            <span>Groq whisper-large-v3-turbo word timestamps</span>
            <span>Moment Scoring</span>
            <span>Hook + punchline retention scorer</span>
            <span>Reframing</span>
            <span>FFmpeg {layout} 1080×1920 + {clipperPreset?.default_font || "Poppins Black"}</span>
          </div>
        </Card>
      </div>
    </div>
  );
};
