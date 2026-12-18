/**
 * make_sfx_track.mjs — deterministic synth SFX bed for the fast blueprint.
 * Pure Node, zero dependencies, fixed-seed LCG: byte-identical every run.
 *
 * Reads src/law08_fast_blueprint.json and renders a SPARSE, purposeful mix
 * (lowered overall so Viraj's VO stays dominant):
 *   - normal same-room dialogue cuts are SILENT (no repetitive whoosh)
 *   - whoosh ONLY on major location jumps (office -> rooftop, rooftop ->
 *     dustbin teaser)
 *   - paper slide + soft desk thud on prop macros (envelope landing)
 *   - punchy rubber-stamp thump on stamp slams (0% CHAHIYE, 35% HIKE,
 *     COMMENT: LAW 8)
 *   - soft UI pop on speech bubbles and the LIFAFA KE ANDAR card reveal
 *   - 3 crisp clock ticks on the 3 DIN DOOR calendar beat
 *
 * Output: public/law08_sfx.wav (mono 44.1kHz 16-bit).
 *
 * Usage: node scripts/make_sfx_track.mjs
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const bpPath = resolve(HERE, "..", "src", "law08_fast_blueprint.json");
const outPath = resolve(HERE, "..", "public", "law08_sfx.wav");

const SR = 44100;
const bp = JSON.parse(readFileSync(bpPath, "utf8"));
const FPS = bp.fps || 30;
const DURATION = bp.total_frames / FPS + 0.3;
const N = Math.round(SR * DURATION);
const samples = new Float64Array(N);

// --- deterministic noise ---
let state = 0xC0FFEE >>> 0;
function rng() {
  state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
  return state / 0x100000000;
}

function addAt(tSec, fn, lenSec) {
  const start = Math.round(tSec * SR);
  const len = Math.round(lenSec * SR);
  for (let i = 0; i < len; i++) {
    const idx = start + i;
    if (idx < 0 || idx >= N) continue;
    samples[idx] += fn(i / SR, i / len);
  }
}

// Band-limited noise whoosh: amplitude envelope * smoothed noise.
function whoosh(peak = 0.12, dur = 0.34) {
  let lp = 0;
  return (t, p) => {
    const env = Math.sin(Math.PI * Math.min(1, p)) ** 2;
    lp = lp * 0.86 + (rng() * 2 - 1) * 0.14; // cheap low-pass
    return lp * env * peak * 6;
  };
}

// Rubber-stamp thud: pitch-dropping sine + tiny click.
function thud(peak = 0.16) {
  return (t) => {
    const f = 120 * Math.exp(-t * 14) + 46;
    const env = Math.exp(-t * 11);
    const click = t < 0.012 ? (rng() * 2 - 1) * 0.5 : 0;
    return (Math.sin(2 * Math.PI * f * t) * env + click * Math.exp(-t * 90)) * peak;
  };
}

// Pop chime: two quick decaying sines (a fifth apart).
function chime(peak = 0.09) {
  return (t) => {
    const env = Math.exp(-t * 16);
    return (Math.sin(2 * Math.PI * 880 * t) * 0.6 + Math.sin(2 * Math.PI * 1318 * t) * 0.4) * env * peak;
  };
}

// Paper slide: short bright noise burst (prop macros / document reveals).
function paperSlide(peak = 0.06) {
  return (t, p) => {
    const env = Math.sin(Math.PI * Math.min(1, p)) ** 1.5;
    return (rng() * 2 - 1) * env * peak;
  };
}

// Soft UI pop: single warm blip (speech bubbles / card reveals).
function uiPop(peak = 0.055) {
  return (t) => {
    const env = Math.exp(-t * 22);
    return (Math.sin(2 * Math.PI * 660 * t) * 0.7 + Math.sin(2 * Math.PI * 990 * t) * 0.3) * env * peak;
  };
}

// Crisp clock tick: tiny click + high ping (calendar deadline beat).
function clockTick(peak = 0.06) {
  return (t) => {
    const env = Math.exp(-t * 70);
    return ((rng() * 2 - 1) * 0.5 + Math.sin(2 * Math.PI * 2100 * t) * 0.5) * env * peak;
  };
}

// --- place events from the blueprint ------------------------------------
// QA rule: normal dialogue cuts inside the same room are SILENT (no whoosh).
// Whooshes fire ONLY on major location jumps (office -> rooftop, rooftop ->
// dustbin teaser). Everything else is sparse + purposeful, and the whole
// mix sits low so Viraj's VO stays dominant.
let lastSet = null;
for (const beat of bp.beats) {
  const t0 = beat.a / FPS;
  const beatSec = (beat.b - beat.a) / FPS;

  if (beat.kind === "scene") {
    // Location jump whoosh only when the set changes from the previous scene.
    if (beat.set && beat.set !== lastSet) {
      addAt(t0, whoosh(0.07), 0.36);
    }
    lastSet = beat.set;
    if (beat.stamp) addAt(t0 + (beat.stamp.at_pct ?? 0.3) * beatSec, thud(0.13), 0.4);
    if (beat.speech_bubble) addAt(t0 + (beat.speech_bubble.at_pct ?? 0.15) * beatSec, uiPop(0.055), 0.22);
    // Callout tags: silent (chime removed — was firing on every shot).
  } else if (beat.kind === "prop_macro") {
    addAt(t0 + 0.04, paperSlide(0.055), 0.24);
    if (beat.prop_macro === "white_envelope_drop") {
      // Soft desk thud when the envelope lands (~frame 22 into the beat).
      addAt(t0 + 22 / FPS, thud(0.11), 0.32);
    }
    if (beat.prop_macro === "calendar_3days") {
      // 3 crisp clock ticks while the deadline ring draws on.
      for (let k = 0; k < 3; k++) addAt(t0 + 0.55 + k * 0.42, clockTick(0.06), 0.09);
    }
    if (beat.prop_macro === "dustbin_teaser") {
      // Major location jump: rooftop -> dustbin teaser.
      addAt(t0, whoosh(0.07), 0.36);
    }
  } else if (beat.kind === "info_card") {
    if (beat.layout === "split_compare") {
      // LIFAFA KE ANDAR document reveal: short soft UI pop.
      addAt(t0 + 0.05, uiPop(0.06), 0.22);
    }
    if (beat.layout === "stamp_verdict") {
      // COMMENT: LAW 8 CTA keeps its punchy stamp thump at 0.45.
      addAt(t0 + 0.45 * beatSec, thud(0.13), 0.4);
    }
    // law_title cards: silent.
  }
}

// --- WAV write (mono 16-bit) ---
const buffer = Buffer.alloc(44 + N * 2);
buffer.write("RIFF", 0);
buffer.writeUInt32LE(36 + N * 2, 4);
buffer.write("WAVE", 8);
buffer.write("fmt ", 12);
buffer.writeUInt32LE(16, 16);
buffer.writeUInt16LE(1, 20);
buffer.writeUInt16LE(1, 22);
buffer.writeUInt32LE(SR, 24);
buffer.writeUInt32LE(SR * 2, 28);
buffer.writeUInt16LE(16, 34);
buffer.write("data", 36);
buffer.writeUInt32LE(N * 2, 40);
let peakSeen = 0;
for (let i = 0; i < N; i++) {
  const v = Math.max(-1, Math.min(1, samples[i]));
  peakSeen = Math.max(peakSeen, Math.abs(v));
  buffer.writeInt16LE(Math.round(v * 32767), 44 + i * 2);
}
writeFileSync(outPath, buffer);
console.log(
  `wrote ${outPath} (${(buffer.length / 1024 / 1024).toFixed(2)} MB, ${DURATION.toFixed(2)}s, peak ${peakSeen.toFixed(3)})`
);
