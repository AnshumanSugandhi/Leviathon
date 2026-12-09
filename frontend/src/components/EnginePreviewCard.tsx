import React, { useRef, useState } from "react";

export interface EngineMeta {
  id: string;
  aliases: string[];
  name: string;
  tagline: string;
  gradient: string;
  accent: string;
  icon: string;
}

interface Props {
  engine: EngineMeta;
  selected: boolean;
  onSelect: () => void;
}

export const EnginePreviewCard: React.FC<Props> = ({ engine, selected, onSelect }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [imgFailed, setImgFailed] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);
  const [hovering, setHovering] = useState(false);

  const handleEnter = () => {
    setHovering(true);
    if (!videoFailed && videoRef.current) {
      videoRef.current.currentTime = 0;
      void videoRef.current.play().catch(() => setVideoFailed(true));
    }
  };

  const handleLeave = () => {
    setHovering(false);
    if (videoRef.current) {
      videoRef.current.pause();
    }
  };

  return (
    <button
      type="button"
      onClick={onSelect}
      onMouseEnter={handleEnter}
      onMouseLeave={handleLeave}
      style={{
        display: "flex",
        flexDirection: "column",
        textAlign: "left",
        padding: 0,
        borderRadius: 12,
        overflow: "hidden",
        cursor: "pointer",
        background: "var(--card, #141720)",
        border: selected ? `2px solid ${engine.accent}` : "1px solid var(--line, rgba(255,255,255,0.12))",
        boxShadow: selected ? `0 0 0 2px ${engine.accent}33` : "none",
        transition: "transform 120ms ease, border-color 120ms ease",
        width: "100%",
      }}
    >
      {/* 9:16 Preview Stage */}
      <div
        style={{
          position: "relative",
          width: "100%",
          aspectRatio: "9 / 16",
          background: engine.gradient,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {!imgFailed ? (
          <img
            src={`/previews/${engine.id}.webp`}
            alt={engine.name}
            onError={() => setImgFailed(true)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              display: "block",
            }}
          />
        ) : (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 8,
              padding: 12,
              textAlign: "center",
            }}
          >
            <span style={{ fontSize: 28, lineHeight: 1 }}>{engine.icon}</span>
            <span
              style={{
                fontSize: 10,
                fontWeight: 700,
                letterSpacing: 1,
                textTransform: "uppercase",
                color: "rgba(255,255,255,0.85)",
                background: "rgba(0,0,0,0.35)",
                padding: "3px 8px",
                borderRadius: 999,
              }}
            >
              9:16 Preview
            </span>
          </div>
        )}

        {!videoFailed && (
          <video
            ref={videoRef}
            src={`/previews/${engine.id}.mp4`}
            muted
            loop
            playsInline
            preload="none"
            onError={() => setVideoFailed(true)}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
              opacity: hovering ? 1 : 0,
              transition: "opacity 160ms ease",
              pointerEvents: "none",
            }}
          />
        )}

        {selected && (
          <span
            style={{
              position: "absolute",
              top: 8,
              right: 8,
              fontSize: 10,
              fontWeight: 800,
              padding: "2px 7px",
              borderRadius: 999,
              background: engine.accent,
              color: "#0B0D14",
            }}
          >
            ACTIVE
          </span>
        )}
      </div>

      {/* Label + 1-line tagline */}
      <div style={{ padding: "8px 10px 10px" }}>
        <div
          style={{
            fontSize: 12,
            fontWeight: 700,
            color: "var(--text)",
            lineHeight: 1.25,
            marginBottom: 3,
          }}
        >
          {engine.name}
        </div>
        <div
          className="tiny"
          style={{
            fontSize: 11,
            lineHeight: 1.3,
            display: "-webkit-box",
            WebkitLineClamp: 1,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}
        >
          {engine.tagline}
        </div>
      </div>
    </button>
  );
};