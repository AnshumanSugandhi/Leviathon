/**
 * make_audio_bed.mjs — deterministic synthesized audio for the Law #8
 * cartoon_3d test render. Pure Node, zero dependencies, fixed-seed PRNG:
 * every run produces byte-identical WAVs.
 *
 * Outputs (public/):
 *   bed_ambient.wav — low-volume background bed. Office drone (0–41.4s)
 *                     crossfading into a brighter rooftop pad + sea hush.
 *   sfx_cuts.wav    — soft pulse on every shot cut (per director_score
 *                     "soft pulse per cut") + a paper-slide accent when
 *                     Bunty places the white envelope on the desk (~24.6s).
 *
 * The composition plays bed + SFX at HALF the voice level (AUDIO_MIX in
 * src/blueprint.ts), per the skill's audio mix rules.
 */
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SR = 44100;
const DURATION = 62.4; // matches 1871 frames @ 30fps (62.367s) + tail
const N = Math.round(SR * DURATION);

// Fixed-seed LCG (deterministic noise).
function makeRng(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 0x100000000;
  };
}

function writeWav(path, samples) {
  const n = samples.length;
  const buffer = Buffer.alloc(44 + n * 2);
  buffer.write("RIFF", 0);
  buffer.writeUInt32LE(36 + n * 2, 4);
  buffer.write("WAVE", 8);
  buffer.write("fmt ", 12);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20); // PCM
  buffer.writeUInt16LE(1, 22); // mono
  buffer.writeUInt32LE(SR, 24);
  buffer.writeUInt32LE(SR * 2, 28);
  buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34);
  buffer.write("data", 36);
  buffer.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    buffer.writeInt16LE(Math.round(v * 32767), 44 + i * 2);
  }
  writeFileSync(path, buffer);
  console.log(`wrote ${path} (${(buffer.length / 1024 / 1024).toFixed(2)} MB, ${DURATION}s)`);
}

const publicDir = join(dirname(fileURLToPath(import.meta.url)), "..", "public");

// ---------------------------------------------------------------------------
// 1) Ambient bed
// ---------------------------------------------------------------------------
{
  const out = new Float64Array(N);
  const rand = makeRng(20261218);

  const officeEnd = 41.433; // shot 7 start (frames 1243 / 30)
  const xfade = 1.5;

  // Office drone: A2 + E3 with gentle detune pair + slow tremolo.
  // Rooftop pad: A2 + C#3 + A3, brighter, with a low "sea hush" (leaky
  // brown noise, one-pole low-passed).
  let brown = 0;
  let lp = 0;
  for (let i = 0; i < N; i++) {
    const t = i / SR;

    const office =
      0.5 * Math.sin(2 * Math.PI * 110.0 * t) +
      0.34 * Math.sin(2 * Math.PI * 164.81 * t + 0.7) +
      0.18 * Math.sin(2 * Math.PI * 220.0 * t + 1.9);
    const officeAmp = 0.5 + 0.5 * Math.sin(2 * Math.PI * 0.07 * t);

    const roof =
      0.42 * Math.sin(2 * Math.PI * 110.0 * t + 0.3) +
      0.3 * Math.sin(2 * Math.PI * 138.59 * t + 1.2) +
      0.22 * Math.sin(2 * Math.PI * 220.0 * t + 2.4) +
      0.14 * Math.sin(2 * Math.PI * 277.18 * t + 0.4);
    const roofAmp = 0.6 + 0.4 * Math.sin(2 * Math.PI * 0.05 * t + 1.1);

    // Sea hush: white -> leaky integrator -> one-pole LP.
    const white = rand() * 2 - 1;
    brown = brown * 0.985 + white * 0.015;
    lp += 0.06 * (brown - lp);

    const toRoof = Math.max(0, Math.min(1, (t - (officeEnd - xfade / 2)) / xfade));
    const officeW = 1 - toRoof;

    const bed =
      office * officeAmp * 0.16 * officeW +
      roof * roofAmp * 0.15 * toRoof +
      lp * 3.2 * (0.35 + 0.65 * toRoof) * 0.1;

    out[i] = bed;
  }

  // 80ms fade-in / 400ms fade-out edges.
  const fadeIn = Math.round(SR * 0.08);
  const fadeOut = Math.round(SR * 0.4);
  for (let i = 0; i < fadeIn; i++) out[i] *= i / fadeIn;
  for (let i = 0; i < fadeOut; i++) out[N - 1 - i] *= i / fadeOut;

  writeWav(join(publicDir, "bed_ambient.wav"), out);
}

// ---------------------------------------------------------------------------
// 2) Cut SFX: soft pulse per shot cut + paper-slide accent
// ---------------------------------------------------------------------------
{
  const out = new Float64Array(N);
  const shotStartsSec = [0, 6.8, 12.633, 19.233, 26.9, 33.3, 41.433, 53.1];

  const addPulse = (t0, freqStart, freqEnd, dur, amp) => {
    const start = Math.round(t0 * SR);
    const len = Math.round(dur * SR);
    let phase = 0;
    for (let i = 0; i < len; i++) {
      const idx = start + i;
      if (idx < 0 || idx >= N) continue;
      const t = i / SR;
      const f = freqStart + (freqEnd - freqStart) * (t / dur);
      phase += (2 * Math.PI * f) / SR;
      const env = Math.exp(-t * 14) * Math.min(1, t * 220); // fast attack, exp decay
      // Tiny click transient in the first 4ms (deterministic, no RNG).
      const click = t < 0.004 ? (1 - t / 0.004) * 0.35 : 0;
      out[idx] += (Math.sin(phase) + click) * env * amp;
    }
  };

  // Soft descending pulse on every cut (skipping frame 0 — the VO opens clean).
  for (const t of shotStartsSec.slice(1)) {
    addPulse(t, 240, 118, 0.24, 0.3);
  }
  // Slightly deeper pulse for the rooftop reveal (Law #8 drop).
  addPulse(41.433, 180, 92, 0.34, 0.34);

  // Paper-slide accent at ~24.6s: "Bunty ne wahi safed lifafa desk par rakh diya".
  {
    const t0 = 24.6;
    const start = Math.round(t0 * SR);
    const len = Math.round(0.32 * SR);
    const rand = makeRng(777);
    let lp2 = 0;
    for (let i = 0; i < len; i++) {
      const idx = start + i;
      if (idx < 0 || idx >= N) continue;
      const t = i / SR;
      const white = rand() * 2 - 1;
      lp2 += 0.25 * (white - lp2);
      const env = Math.sin(Math.PI * (t / 0.32)) * 0.11;
      out[idx] += lp2 * env * 3.0;
    }
  }

  // Soft limit.
  for (let i = 0; i < N; i++) out[i] = Math.max(-0.9, Math.min(0.9, out[i]));

  writeWav(join(publicDir, "sfx_cuts.wav"), out);
}

console.log("audio bed + SFX generated (bed/SFX play at half voice level).");