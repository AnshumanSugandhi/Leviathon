/**
 * make_sfx_track.mjs — deterministic synth SFX bed for ANY chupchaap_2d/v1
 * blueprint. Pure Node, zero dependencies, fixed-seed LCG: byte-identical
 * every run.
 *
 * Reads a blueprint (`--blueprint`, default src/law08_fast_blueprint.json)
 * and renders a SPARSE, purposeful, episode-matched mix (lowered overall so
 * the VO stays dominant):
 *   - normal same-room dialogue cuts are SILENT (no repetitive whoosh)
 *   - whoosh ONLY on major location jumps (set changes, dustbin beats)
 *   - paper slide + soft desk thud on prop macros (envelope/document landing)
 *   - punchy rubber-stamp thump on stamp slams + document_sheet badge slams
 *   - soft UI pop on speech bubbles, card reveals and phone alerts
 *   - crisp clock ticks on calendar deadline beats
 *
 * Output: `--out` (default public/law08_sfx.wav), mono 44.1kHz 16-bit WAV.
 *
 * Usage:
 *   node scripts/make_sfx_track.mjs
 *   node scripts/make_sfx_track.mjs --blueprint /path/episode.json --out public/ep_sfx.wav
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));

// --- CLI flags: --blueprint <path> --out <path> --------------------------
function cliFlag(name) {
  const i = process.argv.indexOf(name);
  if (i === -1 || i + 1 >= process.argv.length) return "";
  const v = String(process.argv[i + 1] || "").trim();
  return v && !v.startsWith("--") ? v : "";
}

const bpPath = resolve(cliFlag("--blueprint") || resolve(HERE, "..", "src", "law08_fast_blueprint.json"));
const outPath = resolve(cliFlag("--out") || resolve(HERE, "..", "public", "law08_sfx.wav"));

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

  // Per-beat SFX override from the blueprint:
  //   "silent" — completely dry beat (e.g. whispered twist, same-room beats)
  //   "soft"   — a single ultra-soft paper rustle, never a whoosh/chime/thud
  if (beat.sfx === "silent") continue;
  if (beat.sfx === "soft") {
    addAt(t0 + 0.05, paperSlide(0.018), 0.2);
    continue;
  }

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
    const macro = beat.prop_macro;
    if (macro === "laptop_prototype") {
      // Live demo boot blip, no paper rustle.
      addAt(t0 + 0.06, uiPop(0.06), 0.24);
    } else if (macro === "dustbin_pull_page") {
      // Whisper twist (normally beat.sfx="silent"): only a faint paper drift.
      addAt(t0 + 0.05, paperSlide(0.03), 0.18);
    } else {
      addAt(t0 + 0.04, paperSlide(0.055), 0.24);
    }
    if (beat.stamp) addAt(t0 + (beat.stamp.at_pct ?? 0.3) * beatSec, thud(0.13), 0.4);
    if (macro === "white_envelope_drop") {
      // Soft desk thud when the envelope lands (~frame 22 into the beat).
      addAt(t0 + 22 / FPS, thud(0.11), 0.32);
    }
    if (macro === "calendar_3days" || macro === "calendar_grid") {
      // Crisp clock ticks while the deadline ring draws on (generic grids
      // only tick when the blueprint actually sets a deadline day).
      const hasDeadline =
        beat.prop_macro === "calendar_3days" ||
        Number((beat.prop_macro_spec || {}).deadline || 0) > 0;
      if (hasDeadline) {
        for (let k = 0; k < 3; k++) addAt(t0 + 0.55 + k * 0.42, clockTick(0.06), 0.09);
      }
    }
    if (macro === "dustbin_teaser" || macro === "dustbin_file") {
      // Major location jump: scene -> dustbin.
      addAt(t0, whoosh(0.07), 0.36);
    }
    if (macro === "phone_alert") {
      // Notification blip as the alert banner springs in (~frame 10).
      addAt(t0 + 10 / FPS, chime(0.07), 0.26);
    }
    if (macro === "document_sheet" && String((beat.prop_macro_spec || {}).badge || "").trim() && !beat.stamp) {
      // Badge slam thud (~frame 36 into the beat).
      addAt(t0 + 36 / FPS, thud(0.11), 0.32);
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
