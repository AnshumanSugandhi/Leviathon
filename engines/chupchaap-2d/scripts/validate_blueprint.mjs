/**
 * validate_blueprint.mjs — standalone CLI validator for the ChupChaap 2D
 * fast blueprint. Pure Node, zero dependencies (mirrors src/validate.ts):
 *
 *   - contiguous, gap-free frame coverage 0..1871 (zero gaps/overlaps)
 *   - every beat 45-90 frames (1.5-3.0s @ 30fps)
 *   - explicit kind-specific fields, camera/pose/prop/theme enums
 *   - 180-degree screen-direction lock (Bunty left of Boss)
 *   - ALL 172 words preserved byte-for-byte vs the source timing JSON
 *     (lab/morning_batch/chupchaap_law08_gullak_demo.json)
 *
 * Usage: node scripts/validate_blueprint.mjs [blueprint.json]
 * Exit code 0 = valid, 1 = errors printed.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const bpPath = resolve(process.argv[2] || join(HERE, "..", "src", "law08_fast_blueprint.json"));
const bp = JSON.parse(readFileSync(bpPath, "utf8"));
// Episode-matched word source: prefer an explicit meta.words_source, then a
// sibling <episode_id>_words.json in lab/morning_batch, then the Law #8 demo.
const epId = typeof bp.episode_id === "string" ? bp.episode_id : "";
const candidates = [];
if (typeof bp.meta?.words_source === "string") candidates.push(resolve(HERE, "..", "..", "..", bp.meta.words_source));
if (epId) candidates.push(resolve(HERE, "..", "..", "..", "lab", "morning_batch", `${epId}_words.json`));
candidates.push(resolve(HERE, "..", "..", "..", "lab", "morning_batch", "chupchaap_law08_gullak_demo.json"));
const demoPath = candidates.find((p) => existsSync(p)) || candidates[candidates.length - 1];

const errors = [];

const CAMERAS = ["hold", "push_in", "pull_out", "whip_left", "whip_right", "tight_left", "tight_right"];
const EXPRESSIONS = ["calm", "composed", "smug", "stern", "shocked", "warm"];
const POSES = ["rest", "hands_on_hips", "present_prop", "arms_up_shock", "point_out"];
const MACROS = [
  "appraisal_5pct", "white_envelope_drop", "offer_letter_40pct", "calendar_3days", "dustbin_teaser",
  // Generic reusable macros (text/labels via beat.prop_macro_spec).
  "document_sheet", "dustbin_file", "phone_alert", "email_screen", "calendar_grid",
  "dustbin_pull_page", "laptop_prototype",
];
const LAYOUTS = ["split_compare", "ledger_math", "calendar_check", "stamp_verdict", "law_title"];
const TAGS = ["yellow", "green", "red", "white"];
const STAMPS = ["red", "green", "ink"];
const HAND_PROPS = [
  "appraisal_paper", "white_envelope", "offer_letter", "paper", "chai_cup",
  "thick_file", "single_page", "tablet_demo", "signed_contract",
];
const BACKDROPS = ["teal", "mustard", "crimson", "slate"];
const SETS = ["boss_cabin", "worli_rooftop", "boardroom", "late_night_desk"];
const SCREENS = ["boss_slides_x", "bunty_live_demo"];
const ICONS = ["resignation", "offer_letter", "check", "cross", "bolt", "chart", "laptop"];
const SCREEN_ORDER = { bunty: 0, kabir: 1, boss: 2, client: 3 };
/** Unicode emoji / checkmark glyphs are forbidden in blueprint strings (tofu on Colab). */
const FORBIDDEN_GLYPH_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{20E3}]/u;

const inList = (v, list) => typeof v === "string" && list.includes(v);

if (bp.schema_version !== "chupchaap_2d/v1") errors.push(`schema_version ${bp.schema_version}`);
if (bp.engine !== "chupchaap_2d") errors.push(`engine ${bp.engine}`);
if (bp.width !== 1080 || bp.height !== 1920) errors.push(`dims ${bp.width}x${bp.height}`);
if (bp.fps !== 30) errors.push(`fps ${bp.fps}`);

const castIds = new Set((bp.cast || []).map((c) => c.id));
const beats = bp.beats || [];
if (!Array.isArray(beats) || beats.length === 0) errors.push("beats[] empty");

let prev = 0;
for (const [i, beat] of beats.entries()) {
  const at = `beat[${i}] ${beat.id || "?"}`;
  if (i === 0 && beat.a !== 0) errors.push(`${at}: a != 0`);
  if (beat.a !== prev) errors.push(`${at}: gap/overlap (a=${beat.a}, prev b=${prev})`);
  prev = beat.b;
  const dur = beat.b - beat.a;
  if (!(dur >= 45 && dur <= 90)) errors.push(`${at}: ${dur}f outside 45-90`);
  if (!["scene", "prop_macro", "info_card"].includes(beat.kind)) errors.push(`${at}: kind ${beat.kind}`);
  if (beat.backdrop !== undefined && !BACKDROPS.includes(beat.backdrop)) errors.push(`${at}: backdrop ${beat.backdrop}`);
  if (beat.sfx !== undefined && !["silent", "normal", "soft"].includes(beat.sfx)) errors.push(`${at}: sfx ${beat.sfx}`);

  if (beat.kind === "scene") {
    if (!SETS.includes(beat.set)) errors.push(`${at}: set ${beat.set}`);
    if (beat.screen !== undefined && !inList(beat.screen, SCREENS)) errors.push(`${at}: screen ${beat.screen}`);
    if (!inList(beat.camera, CAMERAS)) errors.push(`${at}: camera ${beat.camera}`);
    const actors = beat.actors || [];
    if (actors.length === 0) errors.push(`${at}: no actors`);
    const pos = actors.map((a) => ({ id: a.cast_id, x: a.anchor?.x ?? 0.5 }));
    for (let p = 0; p < pos.length; p++) {
      for (let q = p + 1; q < pos.length; q++) {
        const oa = SCREEN_ORDER[pos[p].id];
        const ob = SCREEN_ORDER[pos[q].id];
        if (oa === undefined || ob === undefined) continue;
        const ok = oa < ob ? pos[p].x < pos[q].x : pos[p].x > pos[q].x;
        if (!ok) errors.push(`${at}: 180-deg lock ${pos[p].id}@${pos[p].x} vs ${pos[q].id}@${pos[q].x}`);
      }
    }
    for (const a of actors) {
      if (!castIds.has(a.cast_id)) errors.push(`${at}: cast ${a.cast_id}`);
      if (!inList(a.expression, EXPRESSIONS)) errors.push(`${at}.${a.cast_id}: expression ${a.expression}`);
      if (a.pose !== undefined && !inList(a.pose, POSES)) errors.push(`${at}.${a.cast_id}: pose ${a.pose}`);
      if (!["left", "right", "camera"].includes(a.facing)) errors.push(`${at}.${a.cast_id}: facing ${a.facing}`);
      if (a.speaking !== undefined && typeof a.speaking !== "boolean") errors.push(`${at}.${a.cast_id}: speaking not boolean`);
      if (a.prop !== undefined && !inList(a.prop, HAND_PROPS)) errors.push(`${at}.${a.cast_id}: prop ${a.prop}`);
    }
    if (beat.callout_tag) {
      if (!inList(beat.callout_tag.theme, TAGS)) errors.push(`${at}: tag theme`);
      if (beat.callout_tag.variant !== undefined && !["pill", "stat"].includes(beat.callout_tag.variant)) {
        errors.push(`${at}: tag variant`);
      }
      if (String(beat.callout_tag.text || "").split(/\s+/).filter(Boolean).length > 4) errors.push(`${at}: tag > 4 words`);
    }
    if (beat.speech_bubble && !actors.some((a) => a.cast_id === beat.speech_bubble.cast_id)) {
      errors.push(`${at}: bubble cast ${beat.speech_bubble.cast_id} not in actors`);
    }
    if (beat.stamp && !inList(beat.stamp.theme ?? "red", STAMPS)) errors.push(`${at}: stamp theme`);
    if (beat.punch_text && String(beat.punch_text).split(/\s+/).filter(Boolean).length > 3) {
      errors.push(`${at}: punch_text > 3 words`);
    }
  }
  if (beat.kind === "prop_macro") {
    if (!inList(beat.prop_macro, MACROS)) errors.push(`${at}: prop_macro ${beat.prop_macro}`);
    if (!beat.backdrop) errors.push(`${at}: missing backdrop`);
  }
  if (beat.kind === "info_card") {
    if (!inList(beat.layout, LAYOUTS)) errors.push(`${at}: layout ${beat.layout}`);
    if (!beat.backdrop) errors.push(`${at}: missing backdrop`);
    if (!beat.card) errors.push(`${at}: missing card`);
    if (beat.punch_text) errors.push(`${at}: info_card must not have punch_text`);
    for (const sideKey of ["left", "right"]) {
      const side = sideKey === "left" ? beat.card?.left : beat.card?.right;
      const icon = side?.icon;
      if (icon !== undefined && !inList(icon, ICONS)) errors.push(`${at}: card.${sideKey}.icon ${icon}`);
    }
    if (beat.card?.eyebrow !== undefined && typeof beat.card.eyebrow !== "string") {
      errors.push(`${at}: card.eyebrow must be string`);
    }
  }
}
if (beats.length && beats[beats.length - 1].b !== bp.total_frames) {
  errors.push(`last b ${beats[beats.length - 1].b} != total_frames ${bp.total_frames}`);
}

// Zero Unicode emoji / checkmark glyphs anywhere in the blueprint payload.
const badGlyph = JSON.stringify(bp).match(FORBIDDEN_GLYPH_RE);
if (badGlyph) {
  errors.push(`blueprint contains forbidden Unicode emoji/checkmark glyph "${badGlyph[0]}" — use inline SVG icons`);
}

// Words preserved verbatim vs the source timing JSON (only enforced when the
// lab source file is present — production episodes bring their own words.json).
const words = bp.words || [];
let demoWords = null;
try {
  demoWords = JSON.parse(readFileSync(demoPath, "utf8")).words;
} catch {
  // Missing source is fine for generic episodes; just note it.
  console.log(`note: source words JSON not found at ${demoPath} — verbatim word check skipped`);
}
if (demoWords) {
  if (words.length !== demoWords.length) {
    errors.push(`word count ${words.length} != source ${demoWords.length}`);
  }
  const n = Math.min(words.length, demoWords.length);
  for (let i = 0; i < n; i++) {
    const a = words[i];
    const b = demoWords[i];
    if (a.w !== b.w || Math.abs(a.s - b.s) > 1e-9 || Math.abs(a.e - b.e) > 1e-9) {
      errors.push(`words[${i}] diverges: ${JSON.stringify(a)} vs ${JSON.stringify({ w: b.w, s: b.s, e: b.e })}`);
    }
  }
}

// Summary.
const kindCounts = {};
for (const b of beats) kindCounts[b.kind] = (kindCounts[b.kind] || 0) + 1;
const avg = beats.length ? (bp.total_frames / beats.length / 30).toFixed(3) : "-";
console.log(`blueprint: ${bpPath}`);
console.log(`beats: ${beats.length} (${Object.entries(kindCounts).map(([k, v]) => `${k}=${v}`).join(", ")})`);
console.log(`frames: 0..${prev} contiguous | avg beat: ${avg}s | words: ${words.length}`);

if (errors.length) {
  console.error(`\nINVALID — ${errors.length} error(s):`);
  for (const e of errors) console.error("  - " + e);
  process.exit(1);
}
console.log("VALID ✓");
