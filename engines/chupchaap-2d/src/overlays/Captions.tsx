/**
 * Captions — switchable bottom-caption layer for ChupChaap2DShort.
 *
 * Four styles (`captionStyle` prop; CPU-safe — SVG/HTML only, ZERO CSS
 * blur()/drop-shadow(), hard ink outlines instead):
 *
 *   punch_pills (default) — 2-3 word bold punch pills on `scene` beats only
 *                           (the beat's `punch_text`, ink pill + gold border).
 *   karaoke_gold          — word-synced active-gold karaoke, 3-4 words per
 *                           line, bottom safe zone; active word pops gold.
 *   comic_minimal         — compact high-contrast subtitle strip (cream text,
 *                           dark ink outline) so CalloutTag/SpeechBubble lead.
 *   none                  — no bottom captions at all (CalloutTag,
 *                           SpeechBubble, StampOverlay and InfoCard remain).
 *
 * Karaoke/comic read the blueprint's Whisper word timings directly
 * (`bp.words`), so they stay perfectly VO-synced with zero per-frame cost
 * beyond a linear scan (memoised line chunking).
 */
import React, { useMemo } from "react";
import { INK } from "../spec";
import type { ChupBeat, ChupCaptionStyle, WordTiming } from "../types";

export interface CaptionsProps {
  captionStyle: ChupCaptionStyle;
  /** All Whisper-aligned word timestamps from the blueprint. */
  words: WordTiming[];
  /** Episode time in seconds (frame / fps). */
  timeSec: number;
  beat: ChupBeat;
  beatLocalFrame: number;
  beatFrames: number;
}

/** A 3-4 word karaoke line derived from the word timeline. */
interface KaraokeLine {
  words: WordTiming[];
  start: number;
  end: number;
}

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/**
 * Greedy phrase chunker: 3-4 words per line. A line breaks early on a
 * natural narration pause (>= pauseSec of silence) once it has >= min words.
 */
export function buildKaraokeLines(
  words: WordTiming[],
  maxPerLine = 4,
  minPerLine = 3,
  pauseSec = 0.32
): KaraokeLine[] {
  const lines: KaraokeLine[] = [];
  let cur: WordTiming[] = [];
  const flush = () => {
    if (cur.length === 0) return;
    lines.push({
      words: cur,
      start: cur[0].s,
      end: cur[cur.length - 1].e,
    });
    cur = [];
  };
  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    if (cur.length > 0) {
      const gap = w.s - cur[cur.length - 1].e;
      const full = cur.length >= maxPerLine;
      const phraseBreak = cur.length >= minPerLine && gap >= pauseSec;
      if (full || phraseBreak) flush();
    }
    cur.push(w);
  }
  flush();
  return lines;
}

/** Minimal 2-3 word bottom punch highlight (scene beats only). */
const PunchPills: React.FC<{ text: string; beatLocalFrame: number; beatFrames: number }> = ({
  text,
  beatLocalFrame,
  beatFrames,
}) => {
  const appearAt = Math.round(beatFrames * 0.12);
  if (beatLocalFrame < appearAt) return null;
  return (
    <div
      style={{
        position: "absolute",
        bottom: "6.5%",
        left: "50%",
        transform: "translateX(-50%)",
        background: INK,
        color: "#FFD166",
        fontFamily: "BebasNeue, Poppins, sans-serif",
        fontSize: 64,
        letterSpacing: 3,
        padding: "14px 44px",
        borderRadius: 999,
        border: "6px solid #FFD166",
        zIndex: 88,
        whiteSpace: "nowrap",
      }}
    >
      {text.toUpperCase()}
    </div>
  );
};

/** Word-synced gold karaoke: 3-4 word lines, active word pops gold. */
const KaraokeGold: React.FC<{ lines: KaraokeLine[]; timeSec: number }> = ({ lines, timeSec }) => {
  if (lines.length === 0) return null;
  // Active line: last line started (small lookahead), hidden 0.5s after the last word.
  let line: KaraokeLine | null = null;
  for (const l of lines) {
    if (l.start <= timeSec + 0.15) line = l;
    else break;
  }
  const last = lines[lines.length - 1];
  if (!line || timeSec > last.end + 0.5) return null;
  if (line.start > timeSec + 0.15) return null; // narration hasn't reached the first line yet

  // Active word: currently spoken, else the latest word already started.
  let activeIdx = -1;
  for (let i = 0; i < line.words.length; i++) {
    const w = line.words[i];
    if (timeSec >= w.s && timeSec <= w.e) activeIdx = i;
    else if (timeSec > w.s && i > activeIdx) activeIdx = i;
  }

  return (
    <div
      style={{
        position: "absolute",
        bottom: "7%",
        left: 0,
        width: "100%",
        display: "flex",
        justifyContent: "center",
        alignItems: "baseline",
        gap: 16,
        zIndex: 88,
        pointerEvents: "none",
      }}
    >
      {line.words.map((w, i) => {
        const active = i === activeIdx;
        const prog = active ? clamp01((timeSec - w.s) / Math.max(0.08, w.e - w.s)) : 0;
        // Deterministic pulse: scale up as the word is spoken, settle at its end.
        const scale = active ? 1 + 0.16 * Math.sin(Math.PI * prog) : 1;
        return (
          <span
            key={i}
            style={{
              fontFamily: "BebasNeue, Poppins, sans-serif",
              fontSize: 62,
              letterSpacing: 2,
              textTransform: "uppercase",
              color: active ? "#FFD166" : "#FFFDF7",
              WebkitTextStroke: `4px ${INK}`,
              paintOrder: "stroke fill",
              transform: `scale(${scale.toFixed(3)})`,
              transformOrigin: "50% 80%",
              display: "inline-block",
              whiteSpace: "nowrap",
            }}
          >
            {w.w}
          </span>
        );
      })}
    </div>
  );
};

/** Compact high-contrast subtitle strip: cream text, dark ink outline. */
const ComicMinimal: React.FC<{ words: WordTiming[]; timeSec: number }> = ({ words, timeSec }) => {
  if (words.length === 0) return null;
  // Active word index (-1 before narration starts).
  let idx = -1;
  for (let i = 0; i < words.length; i++) {
    if (timeSec >= words[i].s) idx = i;
    else break;
  }
  if (idx < 0) return null;
  const lastWord = words[words.length - 1];
  if (timeSec > lastWord.e + 0.6) return null;

  // 6-word window centered on the active word (compact strip, never a paragraph).
  const from = Math.max(0, idx - 3);
  const to = Math.min(words.length, idx + 4);
  const text = words
    .slice(from, to)
    .map((w) => w.w)
    .join(" ")
    .toUpperCase();
  if (!text.trim()) return null;
  const long = text.length > 26;

  return (
    <div
      style={{
        position: "absolute",
        bottom: "7%",
        left: "50%",
        transform: "translateX(-50%)",
        maxWidth: "94%",
        textAlign: "center",
        fontFamily: "Poppins, sans-serif",
        fontWeight: 800,
        fontSize: long ? 38 : 46,
        letterSpacing: 1,
        lineHeight: 1.18,
        color: "#FFFDF7",
        WebkitTextStroke: `6px ${INK}`,
        paintOrder: "stroke fill",
        zIndex: 88,
        pointerEvents: "none",
      }}
    >
      {text}
    </div>
  );
};

export const Captions: React.FC<CaptionsProps> = ({
  captionStyle,
  words,
  timeSec,
  beat,
  beatLocalFrame,
  beatFrames,
}) => {
  // Karaoke lines are pure functions of the word timeline — memoise once.
  const lines = useMemo(() => buildKaraokeLines(words || []), [words]);

  if (captionStyle === "none") return null;
  // Info cards carry their own big typography; bottom captions would clutter.
  if (beat.kind === "info_card") return null;

  if (captionStyle === "karaoke_gold") {
    return <KaraokeGold lines={lines} timeSec={timeSec} />;
  }
  if (captionStyle === "comic_minimal") {
    return <ComicMinimal words={words || []} timeSec={timeSec} />;
  }
  // Default: punch_pills — bold 2-3 word pills on scene beats only.
  if (beat.kind !== "scene" || !beat.punch_text) return null;
  return <PunchPills text={beat.punch_text} beatLocalFrame={beatLocalFrame} beatFrames={beatFrames} />;
};