/**
 * make_sfx_track.mjs — deterministic synth SFX bed for the fast blueprint.
 * Pure Node, zero dependencies, fixed-seed LCG: byte-identical every run.
 *
 * Reads src/law08_fast_blueprint.json and renders, at LOW volume (peak
 * ~0.16, sits behind Viraj's voice):
 *   - whoosh    at every scene-beat start (band-limited noise sweep)
 *   - thud      at stamp hits (scene `stamp` + info_card `stamp_verdict`)
 *   - pop chime at callout tags and speech bubbles (2-tone blip)
 *   - paper swish at prop_macro beats (short filtered noise)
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

// Paper swish: short bright noise burst.
function swish(peak = 0.07) {
  return (t, p) => {
    const env = Math.sin(Math.PI * Math.min(1, p)) ** 1.5;
    return (rng() * 2 - 1) * env * peak;
  };
}

// --- place events from the blueprint ---
for (const beat of bp.beats) {
  const t0 = beat.a / FPS;
  if (beat.kind === "scene") {
    addAt(t0, whoosh(0.1), 0.32);
    if (beat.stamp) addAt(t0 + (beat.stamp.at_pct ?? 0.3) * (beat.b - beat.a) / FPS, thud(0.15), 0.4);
    if (beat.callout_tag) addAt(t0 + (beat.callout_tag.at_pct ?? 0.12) * (beat.b - beat.a) / FPS, chime(0.085), 0.3);
    if (beat.speech_bubble) addAt(t0 + (beat.speech_bubble.at_pct ?? 0.15) * (beat.b - beat.a) / FPS, chime(0.075), 0.26);
  } else if (beat.kind === "prop_macro") {
    addAt(t0 + 0.04, swish(0.06), 0.26);
    if (beat.prop_macro === "white_envelope_drop") {
      // Landing thud when the envelope hits the desk (~frame 22 into the beat).
      addAt(t0 + 22 / FPS, thud(0.13), 0.34);
    }
  } else if (beat.kind === "info_card") {
    addAt(t0 + 0.03, swish(0.055), 0.24);
    if (beat.layout === "stamp_verdict" && beat.card?.stamp) {
      addAt(t0 + 0.45 * (beat.b - beat.a) / FPS, thud(0.15), 0.4);
    }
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
