import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { EnginePreviewCard, type EngineMeta } from "./EnginePreviewCard";
import {
  api,
  type ActiveChannel,
  type AssetCatalog,
  type BatchStatusResponse,
  type BlueprintActor,
  type BlueprintCastMember,
  type BlueprintShot,
  type CaptionConfig,
  type CaptionStyle,
  type CatalogCharacterItem,
  type ChannelId,
  type ChannelPresetsMap,
  type DirectorScore,
  type EpisodeBlueprint,
  type FarmSnapshot,
  type HookOption,
  type HumanizeResult,
  type ScoredHook,
  type ScriptStyle,
  type TtsScriptResult,
  type InstagramQueueItem,
  type JobClipInfo,
  type JobFrameInfo,
  type PublishPack,
  type RenderQueueItem,
  type SkillItem,
  type StoryboardScene,
  type StudioJob,
  type VisualRenderMode,
  type VoiceoverScene,
} from "../api/client";
import { Bar, Btn, Card, Dot, Empty, Field, LayerRail, Pill, Spinner, fmtTime, statusClass } from "./ui";
import { PublishModal } from "./PublishModal";
import { AssetPreviewPicker, type ShotComposition } from "./AssetPreviewPicker";
import { DEFAULT_SCORE, DirectorScoreCard } from "./DirectorScoreCard";
import { ShotPreviewStage } from "./ShotPreviewStage";
import { RenderFarmDrawer, farmSummary } from "./RenderFarmDrawer";
import { useStudio } from "../context/StudioContext";
import { requestDesktopNotificationPermission } from "../utils/soundAlerts";
import {
  CAPTION_PRESETS,
  FONT_FAMILIES,
  applyCaptionPreset,
  captionFontStack,
  presetIsActive,
} from "../captionPresets";

type StepNum = 1 | 2 | 3 | 4 | 5;

export type AspectRatio = "9:16" | "16:9" | "1:1";

const ASPECT_OPTIONS: Array<{ id: AspectRatio; label: string }> = [
  { id: "9:16", label: "9:16 Shorts" },
  { id: "16:9", label: "16:9 Video" },
  { id: "1:1", label: "1:1 Square" },
];

function normalizeAspectRatio(value?: string | null): AspectRatio {
  return value === "16:9" || value === "1:1" ? value : "9:16";
}

const SCRIPT_STYLE_OPTIONS: Array<{ id: ScriptStyle; label: string }> = [
  { id: "witty", label: "Witty" },
  { id: "closed_loop", label: "Closed Loop" },
  { id: "open_loop", label: "Open Loop" },
  { id: "dark_thriller", label: "Dark Thriller" },
];

const CHANNEL_CTA_DEFAULTS: Record<string, string> = {
  chupchaap: "Law {next_num} ke liye follow karo... chupchaap!",
  chitraverse: "Part {next_num} ke liye follow karo!",
  deadlock: "Part {next_num} ke liye follow karo!",
  clipper: "Part {next_num} ke liye follow karo!",
};

const CHANNEL_SCRIPT_STYLE_DEFAULTS: Record<string, ScriptStyle> = {
  chupchaap: "witty",
  chitraverse: "dark_thriller",
  deadlock: "dark_thriller",
  clipper: "witty",
};

function normalizeScriptStyle(value?: string | null, cid?: string | null): ScriptStyle {
  const v = String(value || "").trim().toLowerCase();
  if (SCRIPT_STYLE_OPTIONS.some((o) => o.id === v)) return v as ScriptStyle;
  return CHANNEL_SCRIPT_STYLE_DEFAULTS[String(cid || "chupchaap")] || "witty";
}

function buildInstagramCaption(firstLine: string, body: string, hashtags: string, reelsFirstLine?: string, reelsBody?: string, reelsHashtags?: string): string {
  const useReels = Boolean(reelsFirstLine || reelsBody || reelsHashtags);
  const fl = useReels ? (reelsFirstLine || firstLine) : firstLine;
  const bd = useReels ? (reelsBody || body) : body;
  const ht = useReels ? (reelsHashtags || hashtags) : hashtags;
  const formattedTags = ht
    .split(/[\s,]+/)
    .map((tag) => tag.replace(/^#/, "").trim())
    .filter(Boolean)
    .map((tag) => `#${tag}`)
    .join(" ");
  return [fl.trim(), bd.trim(), formattedTags].filter(Boolean).join("\n\n").slice(0, 2200);
}

const STEPS: Array<{ num: StepNum; code: string; title: string; layerKey: string }> = [
  { num: 1, code: "01", title: "Story", layerKey: "story" },
  { num: 2, code: "02", title: "Voice", layerKey: "voice" },
  { num: 3, code: "03", title: "Visuals & 3D", layerKey: "visuals" },
  { num: 4, code: "04", title: "Thumbnail", layerKey: "thumbnail" },
  { num: 5, code: "05", title: "Publish", layerKey: "publish" },
];

/** Mirrors engines/remotion-3d/src/types.ts DEFAULT_CAPTION_CONFIG. */
const DEFAULT_CAPTION: CaptionConfig = {
  enabled: true,
  position: "bottom",
  bottomPct: 15,
  style: "pill",
  fontSize: 52,
  highlightColor: "#FACC15",
  fontFamily: "Poppins ExtraBold",
  wordsPerLine: 3,
  uppercase: true,
  outlineWidth: 4,
};

const CAPTION_STYLES: Array<{ id: CaptionStyle; name: string; hint: string }> = [
  { id: "pill", name: "Dark Pill", hint: "Translucent rounded box · white bold" },
  { id: "bold", name: "MrBeast Bold", hint: "Thick stroke · no box · punchy caps" },
  { id: "karaoke", name: "Karaoke Box", hint: "Accent fills only the spoken word" },
  { id: "minimal", name: "Clean Minimal", hint: "Crisp shadow · subtle lower-third" },
];

const CAPTION_COLORS: Array<{ hex: string; label: string }> = [
  { hex: "#FACC15", label: "Yellow" },
  { hex: "#FF8B33", label: "Brand Orange" },
  { hex: "#22C55E", label: "Green" },
  { hex: "#38BDF8", label: "Cyan" },
  { hex: "#FFFFFF", label: "White" },
];

const CAPTION_SAMPLE = ["BUNTY", "NE", "KAHA"];

export const TEXT_ANIMATION_OPTIONS: Array<{ id: string; label: string }> = [
  { id: "bold_bounce", label: "Bold Bounce" },
  { id: "typewriter", label: "Typewriter" },
  { id: "hype_pop", label: "Hype Pop" },
  { id: "glitch", label: "Glitch" },
  { id: "fade_slide", label: "Fade Slide" },
  { id: "none", label: "None" },
];

export const TEXT_POSITION_OPTIONS: Array<{ id: string; label: string }> = [
  { id: "top", label: "Top" },
  { id: "center", label: "Center" },
];

/** Vertical placement shared by the mini preview and (identically) the burned-in CaptionBar. */
function captionPlacement(cfg: CaptionConfig): React.CSSProperties {
  if (cfg.position === "top") return { top: `${cfg.bottomPct}%` };
  if (cfg.position === "middle") return { top: "50%", transform: "translateY(-50%)" };
  return { bottom: `${cfg.bottomPct}%` };
}

/** Live sample of the burned-in caption styling (mirrors EpisodePlayer's CaptionBar CSS). */
const CaptionSample: React.FC<{ cfg: CaptionConfig; px: number }> = ({ cfg, px }) => {
  const size = Math.max(9, Math.round(px));
  // Respect Words/Line so "One Word" presets preview a single huge word.
  const perLine = Math.min(4, Math.max(1, Math.round(cfg.wordsPerLine || 3)));
  const sample = CAPTION_SAMPLE.slice(Math.max(0, CAPTION_SAMPLE.length - perLine));
  const activeIdx = sample.length - 1;
  const isKaraoke = cfg.style === "karaoke";
  const isMinimal = cfg.style === "minimal";
  const isBold = cfg.style === "bold";
  const isPill = cfg.style === "pill";
  const family = captionFontStack(cfg.fontFamily);
  const transform = cfg.uppercase === false ? "none" : "uppercase";
  const stroke = Math.max(0, Math.min(10, cfg.outlineWidth ?? 4));
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        alignItems: "center",
        columnGap: Math.max(3, size * 0.24),
        rowGap: Math.max(2, size * 0.1),
        maxWidth: "94%",
        width: "fit-content",
        margin: "0 auto",
        ...(isPill
          ? {
              background: "rgba(11, 13, 20, 0.72)",
              padding: `${Math.max(3, size * 0.16)}px ${Math.max(7, size * 0.38)}px`,
              borderRadius: Math.max(7, size * 0.3),
            }
          : { padding: `${Math.max(2, size * 0.12)}px ${Math.max(4, size * 0.24)}px` }),
      }}
    >
      {sample.map((word, idx) => {
        const isCurrent = idx === activeIdx;
        if (isKaraoke) {
          return (
            <span
              key={word}
              style={{
                fontFamily: family,
                fontWeight: 800,
                fontSize: size,
                lineHeight: 1.15,
                textTransform: transform,
                color: isCurrent ? "#0B0D14" : "#FFFFFF",
                background: isCurrent ? cfg.highlightColor : "rgba(11, 13, 20, 0.62)",
                padding: `${Math.max(1, size * 0.05)}px ${Math.max(4, size * 0.26)}px`,
                borderRadius: Math.max(5, size * 0.18),
                opacity: isCurrent ? 1 : 0.7,
                WebkitTextStroke:
                  isCurrent || stroke === 0
                    ? "0"
                    : `${Math.max(1, Math.min(4, stroke * 0.6))}px rgba(11,13,20,0.85)`,
                boxShadow: isCurrent ? `0 0 ${Math.max(8, size * 0.5)}px ${cfg.highlightColor}55` : "none",
              }}
            >
              {word}
            </span>
          );
        }
        return (
          <span
            key={word}
            style={{
              fontFamily: family,
              fontWeight: isMinimal ? 700 : 900,
              fontSize: isCurrent ? size * 1.06 : size,
              lineHeight: 1.15,
              textTransform: isMinimal && cfg.uppercase === false ? "none" : transform,
              letterSpacing: isBold ? Math.max(0.4, size * 0.03) : 0,
              color: isCurrent ? cfg.highlightColor : isMinimal ? "rgba(255,255,255,0.94)" : "#FFFFFF",
              WebkitTextStroke:
                stroke === 0 || isMinimal
                  ? "0"
                  : `${Math.max(1, Math.round((stroke / 4) * Math.max(1, size * 0.08)))}px #0B0D14`,
              textShadow: isBold
                ? "0 6px 16px rgba(0,0,0,0.95)"
                : isMinimal
                  ? "0 1px 6px rgba(0,0,0,0.75)"
                  : "0 4px 12px rgba(0,0,0,0.85)",
            }}
          >
            {word}
          </span>
        );
      })}
    </div>
  );
};

const CORE_REQUIRED_SKILL = "animation-director";

const ENGINE_CARDS: EngineMeta[] = [
  {
    id: "cartoon-3d-short",
    aliases: ["cartoon_3d_short", "cartoon-3d-short"],
    name: "Cartoon 3D World Studio",
    tagline: "2D bean-head characters in colourful 3D ink worlds",
    gradient: "linear-gradient(150deg, #1E3A8A 0%, #3B82F6 55%, #F59E0B 100%)",
    accent: "#FACC15",
    icon: "🧊",
  },
  {
    id: "deadlock-2d-shorts",
    aliases: ["deadlock_2d_shorts", "deadlock-2d-shorts"],
    name: "Deadlock.2D Graphic Novel Shorts",
    tagline: "Dark cel-shaded survival & thriller panels",
    gradient: "linear-gradient(150deg, #09090B 0%, #450A0A 55%, #DC2626 100%)",
    accent: "#EF4444",
    icon: "🩸",
  },
  {
    id: "lemo-opuscar",
    aliases: ["lemo_opuscar", "lemo-opuscar"],
    name: "Lemo-OpusCar Style Lab",
    tagline: "Impasto oil, ukiyo-e & prestige visual essays",
    gradient: "linear-gradient(150deg, #1C1917 0%, #78350F 55%, #D97706 100%)",
    accent: "#F59E0B",
    icon: "🎨",
  },
  {
    id: "toonshorts",
    aliases: ["toonshorts", "toon_shorts"],
    name: "ToonShorts Comedy Engine",
    tagline: "Snappy 2D comedy skits & punchline pacing",
    gradient: "linear-gradient(150deg, #3B0764 0%, #9333EA 55%, #EC4899 100%)",
    accent: "#F472B6",
    icon: "🎭",
  },
  {
    id: "pixelfx",
    aliases: ["pixelfx", "pixel_fx"],
    name: "PixelFX Impact Animation",
    tagline: "Retro pixel VFX, hit-stop & arcade energy",
    gradient: "linear-gradient(150deg, #064E3B 0%, #059669 55%, #22D3EE 100%)",
    accent: "#22D3EE",
    icon: "👾",
  },
  {
    id: "video-shotcraft",
    aliases: ["video_shotcraft", "video-shotcraft"],
    name: "Video Shotcraft & Coverage",
    tagline: "Cinematic product promos & beat-synced UI shots",
    gradient: "linear-gradient(150deg, #0F172A 0%, #334155 55%, #38BDF8 100%)",
    accent: "#38BDF8",
    icon: "🎬",
  },
];

const PLAYLIST_PRESETS: Array<{
  id: string;
  label: string;
  engineId: string;
  defaultSetId?: string;
  duration: number;
  notes: string;
}> = [
  {
    id: "deadlock-survival",
    label: "Deadlock Survival",
    engineId: "deadlock-2d-shorts",
    duration: 50,
    notes: "High-tension survival pacing, dark graphic-novel beats, sharp cliffhanger.",
  },
  {
    id: "48-laws",
    label: "48 Laws of Power",
    engineId: "lemo-opuscar",
    duration: 55,
    notes: "Authoritative storytelling, dramatic historical framing, crisp power takeaway.",
  },
  {
    id: "everyday-explainers",
    label: "Everyday Explainers",
    engineId: "cartoon-3d-short",
    defaultSetId: "train-coach",
    duration: 50,
    notes: "Relatable everyday breakdown, clear visual metaphors, upbeat tempo.",
  },
  {
    id: "comedy-skits",
    label: "Comedy / Skits",
    engineId: "toonshorts",
    duration: 45,
    notes: "Fast setup-punchline rhythm, exaggerated reactions, twist ending.",
  },
];

const EXCLUDED_ENGINE_KEYS = new Set([
  "reference_style_replicator",
  "deserted_classroom",
  "animation_director",
]);

const DEFAULT_ON_AGENT_NAMES = [
  "instagram reels - hook + retention",
  "instagram caption writer",
  "anti-slop human voice",
  "youtube shorts & seo pack",
  "youtube shorts retention",
];

const DEFAULT_ON_AGENT_IDS = [
  "ig_reel",
  "ig_caption",
  "ig_human",
  "youtube_publishing_and_metadata",
  "youtube_shorts",
];

const SECONDARY_AGENT_NAMES = [
  "hook writer (8 openers)",
  "instagram story frames",
  "instagram carousel builder",
  "instagram viral mechanics",
];

const SECONDARY_AGENT_IDS = [
  "hook_writer",
  "ig_story",
  "ig_carousel",
  "ig_viral",
];

const CARTOON_3D_SET_OPTIONS = [
  { id: "deserted-classroom", label: "Deserted Classroom" },
  { id: "train-coach", label: "Train Coach" },
];

const normKey = (v: string) => v.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

/** Canonical cast identity: `narrator`/`rahul` are aliases of the Cast Studio `viraj` member. */
const canonicalCastKey = (v: string) => {
  const k = normKey(v || "");
  return k === "narrator" || k === "rahul" ? "viraj" : k;
};

/** Map a global Cast Studio character onto the blueprint cast shape the Remotion render consumes. */
function catalogToBlueprintCast(c: CatalogCharacterItem): BlueprintCastMember {
  return {
    id: c.id,
    name: c.name,
    role: c.role || c.id,
    outfit_style: c.outfit_style,
    outfit_color: c.outfit_color || "#E05A36",
    accent_color: c.accent_color,
    hair_style: c.hair_style || c.hat,
    hair_color: c.hair_color,
    hat: c.hat || c.hair_style,
    accessories: c.accessories ? [...c.accessories] : [],
    voice_id: c.voice_id || c.default_voice_id || undefined,
    scale: c.scale ?? 1.0,
  };
}

const DEFAULT_CATALOG: AssetCatalog = {
  sets: {
    office_interior: {
      desc: "Corporate/startup office interior",
      anchors: ["bunty_desk", "boss_cabin", "conference_table", "cubicle_aisle", "watercooler", "whiteboard_front"],
      default_light: "day",
    },
    indian_street_view: {
      desc: "Vibrant urban street with chai stall & crosswalk",
      anchors: ["sidewalk_left", "crosswalk_center", "chai_stall", "bus_stop", "shopfront_right", "alley_entrance"],
      default_light: "golden",
    },
    town_river: {
      desc: "Brick & cream town beside river bridge",
      anchors: ["bridge_west", "bridge_center", "bridge_east", "riverbank", "town_square", "balcony_lookout"],
      default_light: "day",
    },
    city_street: {
      desc: "Sunlit brick terraced street",
      anchors: ["street_start", "crosswalk", "shopfront", "alley_corner", "rooftop_view"],
      default_light: "day",
    },
    park_hill: {
      desc: "Green hillside park with swing set",
      anchors: ["swing_set", "hill_crest", "park_bench", "path_bend"],
      default_light: "day",
    },
    lab_interior: {
      desc: "Wooden workbench workshop",
      anchors: ["workbench", "chalkboard", "window_side", "doorway"],
      default_light: "golden",
    },
    stage_plaza: {
      desc: "Open cobblestone plaza",
      anchors: ["plaza_center", "steps_top", "crowd_front", "flagpole"],
      default_light: "golden",
    },
  },
  lighting_presets: ["day", "golden", "night"],
  expressions: [
    "neutral", "smug", "proud", "curious", "worried", "shocked", "panicked",
    "deadpan", "happy", "angry", "confused", "determined", "relieved", "awkward",
  ],
  actions: [
    "idle", "talk", "march", "walk", "run", "point", "wave", "jump", "fall", "sit", "swing",
    "pointing", "waving", "typing", "holding_phone", "crossed_arms", "shrug", "fist_pump",
    "nod", "head_shake", "shout"
  ],
  camera_presets: [
    "establishing_wide", "medium_two_shot", "closeup_eyes", "low_hero",
    "tracking_side", "over_shoulder", "aerial_drop", "dramatic_push",
  ],
  sfx_cues: ["whoosh_cut", "march_drum", "wood_creak", "metal_snap", "splash_big", "crowd_gasp", "impact_boom"],
  props: ["road", "car", "scooter", "auto_rickshaw", "laptop", "smartphone", "chai_cup", "coffee_mug", "briefcase", "stack_of_files"],
};

const STUDIO_JOB_STORAGE = "leviathon.studioJobId";

interface Props {
  skills: SkillItem[];
  selectedSkills?: string[];
  onToggleSkill?: (id: string) => void;
  jobs?: StudioJob[];
  latestJob?: StudioJob;
  activeChannel: ActiveChannel;
  channelPresets: ChannelPresetsMap;
  showRemoteGpu?: boolean;
  onLaunched: (job: StudioJob) => void;
  onRefreshJobs?: () => void;
  onOpenEditor: (jobId: string) => void;
  notify: (msg: string, kind?: "ok" | "err" | "info") => void;
}

export const StudioWorkspace: React.FC<Props> = ({
  skills,
  selectedSkills,
  onToggleSkill,
  jobs = [],
  latestJob,
  activeChannel,
  channelPresets,
  showRemoteGpu = false,
  onLaunched,
  onRefreshJobs,
  onOpenEditor,
  notify,
}) => {
  const { showJobPopup, markJobAlerted } = useStudio();
  const [step, setStep] = useState<StepNum>(1);
  const [studioJobId, setStudioJobId] = useState<string>(() => localStorage.getItem(STUDIO_JOB_STORAGE) || "");
  const [channelId, setChannelId] = useState<ChannelId>(
    activeChannel === "all" ? "chupchaap" : activeChannel,
  );

  // Layer 01 state
  const [storyMode, setStoryMode] = useState<"topic" | "paste">("topic");
  const [topic, setTopic] = useState("");
  const [verbalHook, setVerbalHook] = useState("");
  const [textHook, setTextHook] = useState("");
  const [rawScript, setRawScript] = useState("");
  const [lang, setLang] = useState("hinglish");
  const [scriptStyle, setScriptStyle] = useState<ScriptStyle>(() =>
    normalizeScriptStyle(null, activeChannel === "all" ? "chupchaap" : activeChannel),
  );
  const [ctaTemplate, setCtaTemplate] = useState<string>(
    () => CHANNEL_CTA_DEFAULTS[activeChannel === "all" ? "chupchaap" : activeChannel] || CHANNEL_CTA_DEFAULTS.chupchaap,
  );
  const [duration, setDuration] = useState(50);
  const [sceneCount, setSceneCount] = useState(8);
  const [notes, setNotes] = useState("");
  const [activePlaylist, setActivePlaylist] = useState<string>("");
  const [activeEngineId, setActiveEngineId] = useState<string>("");
  const [showMoreAgents, setShowMoreAgents] = useState(false);
  const [localSkills, setLocalSkills] = useState<string[]>([...DEFAULT_ON_AGENT_IDS]);
  const [hooks, setHooks] = useState<HookOption[]>([]);
  const [scoredHooks, setScoredHooks] = useState<ScoredHook[]>([]);
  const [showScoredHooks, setShowScoredHooks] = useState(false);
  const [humanizeResult, setHumanizeResult] = useState<HumanizeResult | null>(null);
  const [showHumanize, setShowHumanize] = useState(false);
  const [chosenHook, setChosenHook] = useState("");
  const [scriptTitle, setScriptTitle] = useState("");
  const [scenes, setScenes] = useState<StoryboardScene[]>([]);
  const [scenesDirty, setScenesDirty] = useState(false);
  const [manualDurationOverrides, setManualDurationOverrides] = useState<Set<number>>(new Set());

  const CHAPTER_PRESETS = [
    "HOOK",
    "ESCALATION",
    "FALSE VICTORY",
    "DEADPAN BAIT",
    "THE EXPOSE",
    "THE RECEIPT",
    "WHY IT WORKED",
    "SAVAGE LAW PAYOFF",
  ] as const;

  const LIGHTING_OPTIONS = ["day", "golden", "night"] as const;

  // Layer 02 state
  const [ttsEngine, setTtsEngine] = useState<"edge" | "elevenlabs" | "sarvam" | "google_ai_studio">("google_ai_studio");
  const [voiceovers, setVoiceovers] = useState<VoiceoverScene[]>([]);
  const [masterAudioUrl, setMasterAudioUrl] = useState("");
  const [voiceEngine, setVoiceEngine] = useState("");
  const [voiceDuration, setVoiceDuration] = useState(0);
  const [wordsCount, setWordsCount] = useState(0);
  const [words, setWords] = useState<Array<{ w: string; s: number; e: number; speaker?: string }>>([]);
  const [audioBust, setAudioBust] = useState(() => Date.now());
  const [retakingIdx, setRetakingIdx] = useState<number | null>(null);
  const [isCustomVo, setIsCustomVo] = useState(false);
  const [ttsScript, setTtsScript] = useState<TtsScriptResult | null>(null);
  const [ttsMode, setTtsMode] = useState<"single" | "multi">("multi");
  const customVoInputRef = useRef<HTMLInputElement | null>(null);
  const sceneAudioInputsRef = useRef<Record<number, HTMLInputElement | null>>({});
  const [sceneUploadingIdx, setSceneUploadingIdx] = useState<number | null>(null);
  const [directorScore, setDirectorScore] = useState<DirectorScore>({ ...DEFAULT_SCORE });
  const [scoreDirty, setScoreDirty] = useState(false);

  // Layer 03 state
  const [catalog, setCatalog] = useState<AssetCatalog>(DEFAULT_CATALOG);
  const [blueprint, setBlueprint] = useState<EpisodeBlueprint | null>(null);
  const [blueprintDirty, setBlueprintDirty] = useState(false);
  const [timingDraft, setTimingDraft] = useState<{ shotIdx: number; start: string; end: string } | null>(null);
  const timingStartRef = useRef<HTMLInputElement | null>(null);
  const timingEndRef = useRef<HTMLInputElement | null>(null);
  const timingCommitKeyRef = useRef("");
  const [globalCast, setGlobalCast] = useState<CatalogCharacterItem[]>([]);
  const [selectedShotIdx, setSelectedShotIdx] = useState(0);
  const [previewComp, setPreviewComp] = useState<ShotComposition>({
    set_id: "office_interior",
    character_id: "bunty",
    action: "walk",
    style: "roundfolk_3d",
    camera_preset: "tracking_side",
  });
  const [previewLight, setPreviewLight] = useState<"day" | "golden" | "night">("day");
  const [defaultSet, setDefaultSet] = useState<string>("");
  const [defaultLight, setDefaultLight] = useState<string>("");
  const [bulkSet, setBulkSet] = useState<string>("office_interior");
  const [bulkLight, setBulkLight] = useState<string>("day");
  const [quality, setQuality] = useState<"draft" | "hd">("draft");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("9:16");
  const [renderMode, setRenderMode] = useState<"auto" | "local" | "kaggle" | "colab">("auto");
  // Visual mode (distinct from worker renderMode above): 3D Cartoon (Remotion) vs 2D Frames upload.
  const [visualRenderMode, setVisualRenderMode] = useState<VisualRenderMode>("3d_cartoon");
  const [jobFrames, setJobFrames] = useState<JobFrameInfo[]>([]);
  const [frameBust, setFrameBust] = useState(() => Date.now());
  const [bedName, setBedName] = useState("");
  const [frameUploadBusy, setFrameUploadBusy] = useState("");
  const bulkFramesInputRef = useRef<HTMLInputElement | null>(null);
  const bedInputRef = useRef<HTMLInputElement | null>(null);
  const is2dMode = visualRenderMode === "2d_frames";
  const [strictGpu, setStrictGpu] = useState(false);
  const [videoBust, setVideoBust] = useState(() => Date.now());
  const [caption, setCaption] = useState<CaptionConfig>({ ...DEFAULT_CAPTION });
  const [layer3Mode, setLayer3Mode] = useState<"standard" | "stitcher">("standard");
  const [externalClips, setExternalClips] = useState<Array<JobClipInfo & { localId: string }>>([]);
  const [stitchWatermarkCrop, setStitchWatermarkCrop] = useState(true);
  const [stitchBurnSubtitles, setStitchBurnSubtitles] = useState(true);
  const [stitchClipVolume, setStitchClipVolume] = useState("0.15");
  const [stitchBgmVolume, setStitchBgmVolume] = useState("0.12");
  const [stitchBusy, setStitchBusy] = useState(false);
  const [stitchError, setStitchError] = useState("");
  const [stitchResultUrl, setStitchResultUrl] = useState("");
  const [stitchDragOver, setStitchDragOver] = useState(false);
  const [stitchUploadProgress, setStitchUploadProgress] = useState("");
  const stitchClipInputRef = useRef<HTMLInputElement | null>(null);
  const [customVideoUrl, setCustomVideoUrl] = useState("");
  const [customVideoError, setCustomVideoError] = useState("");
  const [customVideoDragOver, setCustomVideoDragOver] = useState(false);
  const [customVideoDragOverPublish, setCustomVideoDragOverPublish] = useState(false);
  const customVideoInputRef = useRef<HTMLInputElement | null>(null);
  const customVideoPublishInputRef = useRef<HTMLInputElement | null>(null);

  // Layer 04 state
  const [thumbnailText, setThumbnailText] = useState("");
  const [thumbAtSec, setThumbAtSec] = useState<string>("1.0");
  const [thumbUrl, setThumbUrl] = useState("");
  const [thumbBust, setThumbBust] = useState(() => Date.now());
  const [thumbDirty, setThumbDirty] = useState(false);

  // Layer 05 state
  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");
  const [ytTags, setYtTags] = useState("");
  // YouTube Shorts specific
  const [ytShortsTitle, setYtShortsTitle] = useState("");
  const [ytShortsDesc, setYtShortsDesc] = useState("");
  const [ytShortsTags, setYtShortsTags] = useState("");
  const [ytShortsHashtags, setYtShortsHashtags] = useState("");
  const [igFirstLine, setIgFirstLine] = useState("");
  const [igCaption, setIgCaption] = useState("");
  const [igHashtags, setIgHashtags] = useState("");
  // Instagram Reels specific
  const [igReelsFirstLine, setIgReelsFirstLine] = useState("");
  const [igReelsCaption, setIgReelsCaption] = useState("");
  const [igReelsHashtags, setIgReelsHashtags] = useState("");
  const [igReelsAudioName, setIgReelsAudioName] = useState("");
  const [igReelsCoverText, setIgReelsCoverText] = useState("");
  const [igPublishCaption, setIgPublishCaption] = useState<string | null>(null);
  const [igPublishMode, setIgPublishMode] = useState<"now" | "schedule">("now");
  const [igScheduledAt, setIgScheduledAt] = useState("");
  const [instagramQueue, setInstagramQueue] = useState<InstagramQueueItem[]>([]);
  const [instagramQueueError, setInstagramQueueError] = useState("");
  const [pinnedComment, setPinnedComment] = useState("");
  const [seoDirty, setSeoDirty] = useState(false);
  const [copiedKey, setCopiedKey] = useState("");
  const [showPublishModal, setShowPublishModal] = useState(false);

  // Cel-Anime engine state
  const [engineMode, setEngineMode] = useState<"remotion3d" | "celanime">("remotion3d");
  const [celKaands, setCelKaands] = useState<Array<{ id: string; name: string; kaand: string; episodes: Array<{ id: string; title: string; shots: string[] }> }>>([]);
  const [celEpisodeId, setCelEpisodeId] = useState("");
  const [celShots, setCelShots] = useState<Array<{ id: string; prompt: string; frame_path: string; preview_url?: string }>>([]);
  const [celJobId, setCelJobId] = useState("");
  const celJobIdRef = useRef("");
  const ensureCelJobId = () => {
    if (celJobIdRef.current) return celJobIdRef.current;
    const jid = celJobId || studioJobId || `cel-${Date.now()}`;
    celJobIdRef.current = jid;
    setCelJobId(jid);
    return jid;
  };
  const [celStatus, setCelStatus] = useState("");
  const [celResult, setCelResult] = useState<{ final: string; thumbnail: string } | null>(null);
  const [celBusy, setCelBusy] = useState(false);

  // Mode toggle & Phase 3 1-Click Auto Pipeline state
  const [studioMode, setStudioMode] = useState<"stepper" | "auto">("stepper");
  const [batchTopicsText, setBatchTopicsText] = useState("");
  const [autoVoiceEngine, setAutoVoiceEngine] = useState<"edge_tts" | "elevenlabs" | "sarvam" | "google_ai_studio">("google_ai_studio");
  const [autoCaptionFont, setAutoCaptionFont] = useState<string>("Poppins ExtraBold");
  const [autoCaptionAnim, setAutoCaptionAnim] = useState<"pop" | "box" | "fill" | "none">("pop");
  const [autoSnapToBeat, setAutoSnapToBeat] = useState<boolean>(true);
  const [autoProceduralSfx, setAutoProceduralSfx] = useState<boolean>(true);
  const [autoSeoPack, setAutoSeoPack] = useState<boolean>(true);
  const [activeBatchId, setActiveBatchId] = useState<string>("");
  const [batchStatus, setBatchStatus] = useState<BatchStatusResponse | null>(null);
  const [publishModalJob, setPublishModalJob] = useState<StudioJob | null>(null);

  // Busy flags & UI toggles
  const [busyAction, setBusyAction] = useState<string>("");

  // Multi-VM render farm (Kanban per-VM queues; polling only while queued/running)
  const [farmSnapshot, setFarmSnapshot] = useState<FarmSnapshot>({ workers: [], items: [] });
  const [farmOpen, setFarmOpen] = useState(false);
  const refreshFarm = useCallback(async () => {
    try {
      setFarmSnapshot(await api.getFarm());
    } catch {
      /* farm endpoint down — keep last snapshot, next active poll retries */
    }
  }, []);
  useEffect(() => {
    void refreshFarm();
  }, [refreshFarm]);
  const farmHasActive = farmSnapshot.items.some((i) => i.status === "queued" || i.status === "running");
  useEffect(() => {
    if (!farmHasActive) return;
    const timer = window.setInterval(() => void refreshFarm(), 3000);
    return () => window.clearInterval(timer);
  }, [farmHasActive, refreshFarm]);

  // Two-lane background render queue (colab/local); pill stays visible in the header.
  // Polls every 3s only while something is queued/running, then stops when idle.
  const [renderQueueItems, setRenderQueueItems] = useState<RenderQueueItem[]>([]);
  const [renderQueueOpen, setRenderQueueOpen] = useState(false);
  const [renderQueueBusyId, setRenderQueueBusyId] = useState("");
  const [queueRenderBusy, setQueueRenderBusy] = useState(false);
  const refreshRenderQueue = useCallback(async () => {
    try {
      const res = await api.listRenderQueue();
      setRenderQueueItems(res.items || []);
      return res;
    } catch {
      return null;
    }
  }, []);
  useEffect(() => {
    void refreshRenderQueue();
  }, [refreshRenderQueue]);
  const renderQueueActive = renderQueueItems.some((i) => i.status === "queued" || i.status === "running");
  const renderQueueRunningCount = renderQueueItems.filter((i) => i.status === "running").length;
  const renderQueueQueuedCount = renderQueueItems.filter((i) => i.status === "queued").length;
  useEffect(() => {
    if (!renderQueueActive) return;
    const timer = window.setInterval(() => void refreshRenderQueue(), 3000);
    return () => window.clearInterval(timer);
  }, [renderQueueActive, refreshRenderQueue]);
  const handleRenderQueueItemAction = async (item: RenderQueueItem) => {
    setRenderQueueBusyId(item.queue_id);
    try {
      await api.cancelRenderQueueItem(item.queue_id);
      await refreshRenderQueue();
      onRefreshJobs?.();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setRenderQueueBusyId("");
    }
  };
  const openRenderQueueJob = (item: RenderQueueItem) => {
    setRenderQueueOpen(false);
    if (!item.job_id || item.job_id === studioJobId) return;
    const found = jobs.find((j) => j.id === item.job_id);
    if (found) loadJobIntoStudio(found);
    else setStudioJobId(item.job_id);
  };
  const [directorScoreOpen, setDirectorScoreOpen] = useState(false);
  const [showAssetPicker, setShowAssetPicker] = useState(false);

  useEffect(() => {
    if (!activeBatchId) return;
    let alive = true;
    const poll = async () => {
      try {
        const res = await api.batchStatus(activeBatchId);
        if (!alive) return;
        setBatchStatus(res);
        if (res.running === 0) {
          onRefreshJobs?.();
        }
      } catch {
        /* wait for next tick */
      }
    };
    void poll();
    const timer = window.setInterval(() => {
      if (batchStatus && batchStatus.running === 0) return;
      void poll();
    }, 2500);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [activeBatchId, batchStatus?.running]);

  useEffect(() => {
    if (engineMode !== "celanime") return;
    let alive = true;
    api.celAnimeKaands().then((res) => {
      if (!alive) return;
      setCelKaands(res.kaands || []);
      const first = res.kaands?.[0];
      const firstEp = first?.episodes?.[0];
      if (firstEp) {
        setCelEpisodeId(firstEp.id);
        setCelShots(firstEp.shots.map((s, i) => ({ id: `shot-${i + 1}`, prompt: s, frame_path: "", preview_url: "" })));
      }
    }).catch(() => undefined);
    return () => { alive = false; };
  }, [engineMode]);

  useEffect(() => {
    if (engineMode !== "celanime" || !celEpisodeId) return;
    const kaand = celKaands.find((k) => k.episodes?.some((e) => e.id === celEpisodeId));
    const ep = kaand?.episodes?.find((e) => e.id === celEpisodeId);
    if (ep) {
      celJobIdRef.current = "";
      setCelJobId("");
      setCelShots(ep.shots.map((s, i) => ({ id: `shot-${i + 1}`, prompt: s, frame_path: "", preview_url: "" })));
    }
  }, [celEpisodeId, celKaands, engineMode]);

  const parsedBatchTopics = useMemo(
    () =>
      batchTopicsText
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 10),
    [batchTopicsText],
  );

  const handleLaunchAutoBatch = async () => {
    if (parsedBatchTopics.length === 0) {
      notify("Enter at least 1 topic or prompt (one per line, up to 10).", "err");
      return;
    }
    setBusyAction("auto_batch");
    try {
      const res = await api.autoBatch({
        channel_id: channelId,
        topics: parsedBatchTopics,
        voice_engine: autoVoiceEngine,
        caption_font: autoCaptionFont,
        caption_anim: autoCaptionAnim,
        snap_to_beat: autoSnapToBeat,
        procedural_sfx: autoProceduralSfx,
        auto_seo: autoSeoPack,
        aspect: aspectRatio,
        aspect_ratio: aspectRatio,
        quality,
      });
      setActiveBatchId(res.batch_id);
      setBatchStatus({
        batch_id: res.batch_id,
        channel_id: res.channel_id,
        total: res.jobs.length,
        done: 0,
        failed: 0,
        running: res.jobs.length,
        options: {},
        jobs: res.jobs,
      });
      if (res.jobs[0]) onLaunched(res.jobs[0]);
      onRefreshJobs?.();
      notify(`Queued ${res.jobs.length} sequential Shorts job(s) on ${channelId}.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  // Resolve the actual backend skill IDs for default-ON agents once `skills` loads
  const initializedDefaultsRef = useRef(false);
  useEffect(() => {
    if (initializedDefaultsRef.current || skills.length === 0) return;
    initializedDefaultsRef.current = true;

    const coreToEnable = skills
      .filter((sk) => {
        const isPub = sk.category === "instagram" || sk.category === "youtube";
        const isSecondary =
          SECONDARY_AGENT_NAMES.includes(sk.name.toLowerCase()) ||
          SECONDARY_AGENT_IDS.includes(normKey(sk.id));
        return isPub && !isSecondary;
      })
      .map((sk) => sk.id);

    if (selectedSkills && onToggleSkill) {
      coreToEnable.forEach((id) => {
        if (!selectedSkills.includes(id)) onToggleSkill(id);
      });
    } else if (coreToEnable.length > 0) {
      setLocalSkills((prev) => Array.from(new Set([...prev, ...coreToEnable])));
    }
  }, [skills, selectedSkills, onToggleSkill]);
  const rawSelectedSkills = selectedSkills ?? localSkills;
  // Always inject `animation-director` + currently selected engine into backend payloads
  const activeSkills = useMemo(() => {
    const out = new Set<string>(rawSelectedSkills);
    out.add(CORE_REQUIRED_SKILL);
    if (activeEngineId) out.add(activeEngineId);
    return Array.from(out);
  }, [rawSelectedSkills, activeEngineId]);

  const toggleSkill = (id: string) => {
    if (normKey(id) === "animation_director") return;
    if (onToggleSkill) {
      onToggleSkill(id);
    } else {
      setLocalSkills((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
    }
  };

  const handleSetAspectRatio = (next: AspectRatio) => {
    setAspectRatio(next);
    setBlueprint((prev) => (prev ? { ...prev, aspect: next } : prev));
  };

  const selectEngine = (engineId: string) => {
    setActiveEngineId(engineId);
    const allEngineNorms = new Set(ENGINE_CARDS.flatMap((e) => [normKey(e.id), ...e.aliases.map(normKey)]));
    setLocalSkills((prev) => [...prev.filter((id) => !allEngineNorms.has(normKey(id))), engineId]);

    const nextStyle = normKey(engineId) === "deadlock_2d_shorts" ? "deadlock_2d" : "roundfolk_3d";
    setPreviewComp((prev) => ({ ...prev, style: nextStyle }));
    setBlueprint((prev) => (prev ? { ...prev, style: nextStyle, visual_style: nextStyle } : prev));
  };

  const applyPlaylistPreset = (presetId: string) => {
    const preset = PLAYLIST_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    setActivePlaylist(preset.id);
    selectEngine(preset.engineId);
    setDuration(preset.duration);
    if (!notes.trim()) setNotes(preset.notes);
    if (preset.defaultSetId) {
      setDefaultSet(preset.defaultSetId);
      setBulkSet(preset.defaultSetId);
    }
  };

  const isCartoon3DActive = normKey(activeEngineId) === "cartoon_3d_short";

  const activeJob = useMemo(() => {
    if (!studioJobId) return undefined;
    return jobs.find((j) => j.id === studioJobId) || (latestJob?.id === studioJobId ? latestJob : undefined);
  }, [jobs, latestJob, studioJobId]);

  const hasFinalVideo = Boolean(activeJob?.has_video || customVideoUrl || stitchResultUrl);

  useEffect(() => {
    if (step !== 5) return;
    let alive = true;
    let timer = 0;
    const refresh = async () => {
      try {
        const result = await api.instagramQueue(channelId);
        if (!alive) return;
        setInstagramQueue(result.items);
        setInstagramQueueError("");
      } catch (error) {
        if (!alive) return;
        setInstagramQueueError(String(error));
      }
      if (alive) timer = window.setTimeout(refresh, 15000);
    };
    void refresh();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [step, channelId]);

  useEffect(() => {
    setIgPublishCaption(null);
  }, [igFirstLine, igCaption, igHashtags]);

  // Persist selected studio job ID across tab switches.
  useEffect(() => {
    if (studioJobId) {
      localStorage.setItem(STUDIO_JOB_STORAGE, studioJobId);
    } else {
      localStorage.removeItem(STUDIO_JOB_STORAGE);
    }
  }, [studioJobId]);

  // Apply active channel defaults when switching global channel or starting a fresh draft.
  const applyChannelDefaults = (cid: ChannelId) => {
    const preset = channelPresets[cid];
    if (!preset) return;
    if (preset.default_set) {
      setDefaultSet(preset.default_set);
      setBulkSet(preset.default_set);
    }
    if (preset.default_font) {
      setCaption((c) => ({ ...c, fontFamily: preset.default_font }));
    }
    // Deadlock.2D / Chitraverse channels default to uploaded still frames; others to 3D Cartoon.
    setVisualRenderMode(cid === "deadlock" || cid === "chitraverse" ? "2d_frames" : "3d_cartoon");
    const presetStyle = (preset as { default_script_style?: string }).default_script_style;
    setScriptStyle(normalizeScriptStyle(presetStyle, cid));
    const presetCta = (preset as { default_cta_template?: string }).default_cta_template;
    setCtaTemplate(presetCta?.trim() ? presetCta : CHANNEL_CTA_DEFAULTS[cid] || CHANNEL_CTA_DEFAULTS.chupchaap);
  };

  useEffect(() => {
    if (activeChannel !== "all") {
      setChannelId(activeChannel);
      if (!studioJobId) {
        applyChannelDefaults(activeChannel);
      }
    } else if (!studioJobId) {
      applyChannelDefaults(channelId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeChannel, channelPresets]);

  // A configured GPU worker means strict GPU is the safe default: a stale tunnel should surface
  // the exact remote error instead of silently dropping to a slow local CPU render.
  useEffect(() => {
    let alive = true;
    api
      .workerStatus()
      .then((status) => {
        if (!alive) return;
        const hasWorker = Boolean(status.url || status.connected || status.slots?.active);
        setStrictGpu(hasWorker);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  // Global Cast Studio roster (GET /api/assets/cast) merged into the shot CHARACTER dropdowns.
  useEffect(() => {
    let alive = true;
    const refresh = () => {
      api
        .listCast()
        .then((res) => {
          if (alive) setGlobalCast(res.characters || []);
        })
        .catch(() => undefined);
    };
    refresh();
    const onUpdated = (ev: Event) => {
      const detail = (ev as CustomEvent<CatalogCharacterItem[] | undefined>).detail;
      if (Array.isArray(detail) && detail.length) {
        setGlobalCast(detail);
      } else {
        refresh();
      }
    };
    window.addEventListener("leviation:cast-updated", onUpdated);
    return () => {
      alive = false;
      window.removeEventListener("leviation:cast-updated", onUpdated);
    };
  }, []);

  const refreshGlobalCast = async () => {
    setBusyAction("sync_cast");
    try {
      const res = await api.listCast();
      setGlobalCast(res.characters || []);
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  useEffect(() => {
    setStitchResultUrl("");
    setStitchError("");
    setCustomVideoUrl("");
    setCustomVideoError("");
    if (!studioJobId) {
      setExternalClips([]);
      return;
    }
    let alive = true;
    api
      .listJobClips(studioJobId)
      .then((res) => {
        if (!alive) return;
        const raw: unknown = res.clips;
        let uploaded: JobClipInfo[] = [];
        if (Array.isArray(raw) && raw.length > 0) {
          const first = raw[0] as { uploaded?: JobClipInfo[] } | JobClipInfo;
          uploaded = Array.isArray((first as { uploaded?: JobClipInfo[] }).uploaded)
            ? (first as { uploaded: JobClipInfo[] }).uploaded
            : (raw as JobClipInfo[]);
        }
        setExternalClips((prev) => {
          if (prev.length === 0) {
            return uploaded.map((c, i) => ({ ...c, localId: `${c.filename}-${i}` }));
          }
          const known = new Set(prev.map((c) => c.filename));
          const extras = uploaded
            .filter((c) => !known.has(c.filename))
            .map((c, i) => ({ ...c, localId: `${c.filename}-srv-${i}` }));
          return extras.length > 0 ? [...prev, ...extras] : prev;
        });
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [studioJobId]);

  // If no studioJobId yet, adopt an actively running job if one exists.
  useEffect(() => {
    if (!studioJobId && latestJob && (latestJob.status === "running" || latestJob.status === "queued")) {
      setStudioJobId(latestJob.id);
    }
  }, [latestJob, studioJobId]);

  // Hydrate fields from the active job without clobbering unsaved edits.
  useEffect(() => {
    if (!activeJob) return;
    const o = activeJob.options || {};
    if (activeJob.channel_id) setChannelId(activeJob.channel_id);
    if (!topic && o.topic) setTopic(o.topic);
    if (o.lang && !scenesDirty) setLang(o.lang);
    if (o.script_style) setScriptStyle(normalizeScriptStyle(o.script_style, activeJob.channel_id));
    else if (activeJob.script?.script_style) setScriptStyle(normalizeScriptStyle(activeJob.script.script_style, activeJob.channel_id));
    if (o.cta_template) setCtaTemplate(o.cta_template);
    else if (activeJob.script?.cta_template) setCtaTemplate(activeJob.script.cta_template);
    if (o.duration && !scenesDirty) setDuration(o.duration);
    if (o.quality === "draft" || o.quality === "hd") setQuality(o.quality);
    const jobAspect = o.aspect_ratio || o.aspect || activeJob.blueprint?.aspect;
    if (jobAspect) setAspectRatio(normalizeAspectRatio(jobAspect));
    if (o.tts_engine === "edge" || o.tts_engine === "elevenlabs" || o.tts_engine === "sarvam" || o.tts_engine === "google_ai_studio") {
      setTtsEngine(o.tts_engine);
    }
    const jobVoiceEngine = String(activeJob.layers?.voice?.engine || "");
    if (o.tts_engine === "custom_vo" || jobVoiceEngine.startsWith("custom-vo")) {
      setIsCustomVo(true);
    } else if (o.tts_engine === "edge" || o.tts_engine === "elevenlabs" || o.tts_engine === "sarvam" || o.tts_engine === "google_ai_studio") {
      setIsCustomVo(false);
    }
    if (
      o.render_mode === "auto" ||
      o.render_mode === "local" ||
      o.render_mode === "kaggle" ||
      o.render_mode === "colab"
    ) {
      setRenderMode(o.render_mode);
    }
    if (!scenesDirty && activeJob.script?.scenes?.length) {
      setScenes(activeJob.script.scenes);
      setScriptTitle(activeJob.script.title || activeJob.title || "");
    }
    if (activeJob.voiceovers?.length) {
      setVoiceovers(activeJob.voiceovers);
    }
    if (activeJob.has_master) {
      setMasterAudioUrl(`/api/jobs/${activeJob.id}/assets/voice_master.wav`);
    }
    if (activeJob.layers?.voice?.engine) setVoiceEngine(String(activeJob.layers.voice.engine));
    if (activeJob.layers?.voice?.duration) setVoiceDuration(Number(activeJob.layers.voice.duration));
    if (!blueprintDirty && activeJob.blueprint?.shots?.length) {
      setBlueprint(activeJob.blueprint);
    }
    const jobScore = activeJob.director_score || activeJob.blueprint?.director_score;
    if (!scoreDirty && jobScore) {
      setDirectorScore({ ...DEFAULT_SCORE, ...jobScore });
    }
    if (activeJob.options?.caption_config) {
      setCaption((c) => ({ ...c, ...(activeJob.options?.caption_config || {}) }));
    }
    if (!thumbDirty) {
      const tt = activeJob.thumbnail_text || activeJob.script?.thumbnail_text || "";
      if (tt) setThumbnailText(tt);
      if (activeJob.thumbnail_url) setThumbUrl(activeJob.thumbnail_url);
    }
    if (!seoDirty && activeJob.seo) {
      setYtTitle(activeJob.seo.youtube?.title || "");
      setYtDesc(activeJob.seo.youtube?.description || "");
      setYtTags((activeJob.seo.youtube?.tags || []).join(", "));
      setIgFirstLine(activeJob.seo.instagram?.first_line || "");
      setIgCaption(activeJob.seo.instagram?.caption || "");
      setIgHashtags((activeJob.seo.instagram?.hashtags || []).map((h) => h.replace(/^#/, "")).join(", "));
      setPinnedComment(activeJob.seo.pinned_comment || "");
    }
  }, [activeJob]);

  const loadJobIntoStudio = (job: StudioJob) => {
    setStudioJobId(job.id);
    if (job.channel_id) setChannelId(job.channel_id);
    setTopic(job.options?.topic || job.title || "");
    setLang(job.options?.lang || "hinglish");
    setDuration(job.options?.duration || 50);
    setSceneCount(job.options?.scenes || job.script?.scenes?.length || 8);
    setChosenHook(job.options?.chosen_hook || "");
    setScriptStyle(normalizeScriptStyle(job.options?.script_style || job.script?.script_style, job.channel_id));
    setCtaTemplate(job.options?.cta_template || job.script?.cta_template || CHANNEL_CTA_DEFAULTS[job.channel_id || "chupchaap"] || CHANNEL_CTA_DEFAULTS.chupchaap);
    setTtsScript(null);
    setNotes(job.options?.notes || "");
    setHooks([]);
    setScenes(job.script?.scenes || []);
    setScriptTitle(job.script?.title || job.title || "");
    setScenesDirty(false);
    setVoiceovers(job.voiceovers || []);
    setMasterAudioUrl(job.has_master ? `/api/jobs/${job.id}/assets/voice_master.wav` : "");
    setVoiceEngine(String(job.layers?.voice?.engine || ""));
    setVoiceDuration(Number(job.layers?.voice?.duration || 0));
    setIsCustomVo(
      job.options?.tts_engine === "custom_vo" ||
        String(job.layers?.voice?.engine || "").startsWith("custom-vo"),
    );
    setBlueprint(job.blueprint || null);
    setBlueprintDirty(false);
    setSelectedShotIdx(0);
    setDirectorScore({ ...DEFAULT_SCORE, ...(job.director_score || job.blueprint?.director_score || {}) });
    setScoreDirty(false);
    setQuality((job.options?.quality as "draft" | "hd") || "draft");
    setAspectRatio(normalizeAspectRatio(job.options?.aspect_ratio || job.options?.aspect || job.blueprint?.aspect));
    setRenderMode((job.options?.render_mode as typeof renderMode) || "auto");
    const jobVrm = job.render_mode || job.options?.visual_render_mode || job.blueprint?.visual_render_mode;
    setVisualRenderMode(
      jobVrm === "2d_frames" || jobVrm === "3d_cartoon"
        ? jobVrm
        : job.channel_id === "deadlock" || job.channel_id === "chitraverse"
          ? "2d_frames"
          : "3d_cartoon",
    );
    setJobFrames([]);
    setBedName("");
    setFrameBust(Date.now());
    setCaption({ ...DEFAULT_CAPTION, ...(job.options?.caption_config || {}) });
    setThumbnailText(job.thumbnail_text || job.script?.thumbnail_text || "");
    setThumbUrl(job.thumbnail_url || "");
    setThumbDirty(false);
    setYtTitle(job.seo?.youtube?.title || "");
    setYtDesc(job.seo?.youtube?.description || "");
    setYtTags((job.seo?.youtube?.tags || []).join(", "));
    setIgFirstLine(job.seo?.instagram?.first_line || "");
    setIgCaption(job.seo?.instagram?.caption || "");
    setIgHashtags((job.seo?.instagram?.hashtags || []).map((h) => h.replace(/^#/, "")).join(", "));
    setIgPublishCaption(null);
    setPinnedComment(job.seo?.pinned_comment || "");
    setSeoDirty(false);
    setStitchResultUrl("");
    setStitchError("");
    setCustomVideoUrl("");
    setCustomVideoError("");
    setAudioBust(Date.now());
    setVideoBust(Date.now());
    setThumbBust(Date.now());
  };

  const resetDraft = () => {
    const nextChannel: ChannelId = activeChannel === "all" ? channelId : activeChannel;
    setStudioJobId("");
    setChannelId(nextChannel);
    applyChannelDefaults(nextChannel);
    setStep(1);
    setAspectRatio("9:16");
    setTopic("");
    setHooks([]);
    setChosenHook("");
    setScriptTitle("");
    setScenes([]);
    setScenesDirty(false);
    setTtsScript(null);
    setVoiceovers([]);
    setMasterAudioUrl("");
    setVoiceEngine("");
    setVoiceDuration(0);
    setIsCustomVo(false);
    setWordsCount(0);
    setWords([]);
    setBlueprint(null);
    setBlueprintDirty(false);
    setSelectedShotIdx(0);
    setDirectorScore({ ...DEFAULT_SCORE });
    setScoreDirty(false);
    setThumbnailText("");
    setThumbUrl("");
    setThumbDirty(false);
    setYtTitle("");
    setYtDesc("");
    setYtTags("");
    setIgFirstLine("");
    setIgCaption("");
    setIgHashtags("");
    setIgPublishCaption(null);
    setPinnedComment("");
    setSeoDirty(false);
    setExternalClips([]);
    setStitchResultUrl("");
    setStitchError("");
    setCustomVideoUrl("");
    setCustomVideoError("");
    notify("Started a fresh 5-layer episode draft.", "ok");
  };

  const sceneWindows = useMemo(() => {
    let cursor = 0;
    return scenes.map((sc, idx) => {
      const vo = voiceovers.find((v) => v.scene === idx + 1) || voiceovers[idx];
      const dur = Number(vo?.duration || sc.duration || 4.0);
      const start = cursor;
      const end = cursor + dur;
      cursor = end;
      return {
        sceneNum: idx + 1,
        speaker: String(sc.speaker || vo?.speaker || "narrator"),
        voiceover: String(sc.voiceover || "").trim(),
        start,
        end,
      };
    });
  }, [scenes, voiceovers]);

  const sceneSpeakers = useMemo(() => {
    const base: string[] = [];
    for (const c of globalCast) {
      if (c.id) base.push(c.id);
    }
    for (const s of scenes) {
      if (s.speaker) base.push(s.speaker.toLowerCase());
    }
    return Array.from(new Set(base));
  }, [scenes, globalCast]);

  const ensureDraftJob = async (): Promise<string> => {
    if (studioJobId && activeJob) return studioJobId;
    if (!topic.trim() && scenes.length === 0) {
      throw new Error("Write an episode topic first.");
    }
    const { job } = await api.createJob({
      channel_id: channelId,
      topic: topic.trim() || scriptTitle || "Untitled Short",
      duration,
      scenes: Math.max(4, scenes.length || sceneCount),
      lang,
      aspect: aspectRatio, aspect_ratio: aspectRatio,
      chosen_hook: chosenHook, script_style: scriptStyle, cta_template: ctaTemplate,
      skill_ids: activeSkills,
      render_mode: showRemoteGpu ? renderMode : "auto",
      visual_render_mode: visualRenderMode,
      quality,
      tts_engine: ttsEngine,
      script: scenes.length > 0 ? { title: scriptTitle || topic, thumbnail_text: thumbnailText, scenes } : undefined,
      notes,
      caption_config: caption,
      run: false,
    });
    setStudioJobId(job.id);
    onLaunched(job);
    return job.id;
  };

  const ensureUploadJob = async (fallbackTitle: string): Promise<string> => {
    if (studioJobId && activeJob) return studioJobId;
    const { job } = await api.createJob({
      channel_id: channelId,
      topic: topic.trim() || scriptTitle.trim() || fallbackTitle,
      duration,
      scenes: Math.max(4, scenes.length || sceneCount),
      lang,
      aspect: aspectRatio, aspect_ratio: aspectRatio,
      chosen_hook: chosenHook, script_style: scriptStyle, cta_template: ctaTemplate,
      skill_ids: activeSkills,
      render_mode: showRemoteGpu ? renderMode : "auto",
      visual_render_mode: visualRenderMode,
      quality,
      tts_engine: ttsEngine,
      script: scenes.length > 0 ? { title: scriptTitle || topic || fallbackTitle, thumbnail_text: thumbnailText, scenes } : undefined,
      notes,
      caption_config: caption,
      run: false,
    });
    setStudioJobId(job.id);
    onLaunched(job);
    return job.id;
  };

  const refreshTtsScript = async (jidArg?: string, refresh = false) => {
    const jid = jidArg || studioJobId;
    if (!jid) {
      setTtsScript(null);
      return;
    }
    try {
      const res = await api.getTtsScript(jid, { refresh });
      setTtsScript(res);
    } catch {
      setTtsScript(null);
    }
  };

  useEffect(() => {
    if (step === 2 && studioJobId && !scenesDirty) {
      void refreshTtsScript(studioJobId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, studioJobId, scenesDirty]);

  const copyTextToClipboard = async (text: string, label: string) => {
    if (!text) {
      notify(`Nothing to copy yet — ${label}.`, "err");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      notify(`${label} copied to clipboard.`, "ok");
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        notify(`${label} copied to clipboard.`, "ok");
      } catch {
        notify("Copy failed — select the text and copy manually.", "err");
      }
      document.body.removeChild(ta);
    }
  };

  const persistScriptIfNeeded = async (jid: string, force = false) => {
    if (scenes.length === 0 || (!scenesDirty && !force)) return;
    await api.saveScript(jid, {
      title: scriptTitle || topic || "Untitled Short",
      thumbnail_text: thumbnailText,
      scenes,
      script_style: scriptStyle,
      cta_template: ctaTemplate,
    });
    setScenesDirty(false);
    onRefreshJobs?.();
    void refreshTtsScript(jid);
  };

  // --- Layer 01 handlers
  const handleGenerateHooks = async () => {
    if (!topic.trim()) {
      notify("Enter an episode topic first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("hooks");
    try {
      const res = await api.hooks({
        channel_id: channelId,
        topic,
        lang,
        aspect: aspectRatio, aspect_ratio: aspectRatio,
        skill_ids: activeSkills,
        count: 8,
        notes,
        script_style: scriptStyle,
        cta_template: ctaTemplate,
      });
      setHooks(res.hooks || []);
      showJobPopup({
        title: "Opening Hooks Ready",
        msg: `Generated ${(res.hooks || []).length} hooks via ${res.provider}/${res.model}.`,
        kind: "ok",
        layerTag: "Layer 01 · Hooks",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
      });
    } catch (e) {
      showJobPopup({ title: "Hook Generation Failed", msg: String(e), kind: "err", layerTag: "Layer 01" });
    } finally {
      setBusyAction("");
    }
  };

  const layer01SourceText = () =>
    storyMode === "paste"
      ? rawScript.trim() || verbalHook.trim() || topic.trim()
      : scenes.length > 0
        ? scenes.map((s) => s.voiceover || "").join("\n").trim()
        : topic.trim() || rawScript.trim();

  const handleScoredHooks = async () => {
    const source = layer01SourceText();
    if (!source) {
      notify("Enter a topic or paste a draft script first.", "err");
      return;
    }
    setBusyAction("scored_hooks");
    try {
      const res = await api.scoredHooks({
        channel_id: channelId,
        topic: source,
        draft: source,
        lang,
        aspect: aspectRatio, aspect_ratio: aspectRatio,
        skill_ids: activeSkills,
        notes,
      });
      setScoredHooks(res.hooks || []);
      setShowScoredHooks(true);
      notify(`Generated ${(res.hooks || []).length} scored hooks. Click one to lock it as Beat #1.`, "ok");
    } catch (e) {
      notify(`5 Hooks failed: ${String(e)}`, "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleHumanizeScore = async () => {
    const source = layer01SourceText();
    if (!source) {
      notify("Enter a topic, paste a script, or write storyboard scenes first.", "err");
      return;
    }
    setBusyAction("humanize");
    try {
      const res = await api.humanizeScript({
        channel_id: channelId,
        script: source,
        draft: source,
        lang,
      });
      setHumanizeResult(res);
      setShowHumanize(true);
      notify(`Humanize score: ${res.score}/100`, res.score >= 80 ? "ok" : "err");
    } catch (e) {
      notify(`Humanize Score failed: ${String(e)}`, "err");
    } finally {
      setBusyAction("");
    }
  };

  const applyHumanizedScript = () => {
    const humanized = (humanizeResult?.humanized_script || "").trim();
    if (!humanized) return;
    const lines = humanized.split("\n").map((l) => l.trim()).filter(Boolean);
    if (storyMode === "paste" || scenes.length === 0) {
      setRawScript(humanized);
      notify("Humanized script applied to the script box.", "ok");
      return;
    }
    const cleanLine = (l: string) => l.replace(/^\[[^\]]+\]\s*/, "").replace(/^[A-Za-z][\w ]{0,24}:\s*/, "").trim();
    if (lines.length === scenes.length) {
      setScenes((prev) => prev.map((s, i) => ({ ...s, voiceover: cleanLine(lines[i] || s.voiceover) })));
    } else {
      const per = Math.max(1, Math.ceil(lines.length / Math.max(1, scenes.length)));
      setScenes((prev) =>
        prev.map((s, i) => {
          const chunk = lines.slice(i * per, i === prev.length - 1 ? undefined : (i + 1) * per).map(cleanLine).filter(Boolean);
          return chunk.length ? { ...s, voiceover: chunk.join(" ") } : s;
        }),
      );
    }
    setScenesDirty(true);
    notify("Applied humanized script to storyboard scenes.", "ok");
  };

  const lockScoredHook = (hook: ScoredHook) => {
    const text = hook.hook || hook.text || "";
    if (!text) return;
    setChosenHook(text);
    setVerbalHook(text);
    if (scenes.length > 0) {
      updateScene(0, { voiceover: text });
    }
    notify("Hook locked as Beat #1.", "ok");
  };

  const handleWriteStoryboard = async () => {
    if (!topic.trim()) {
      notify("Enter an episode topic first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("script");
    try {
      const jid = await ensureDraftJob();
      const res = await api.script({
        channel_id: channelId,
        topic,
        duration,
        scenes: sceneCount,
        lang,
        aspect: aspectRatio, aspect_ratio: aspectRatio,
        chosen_hook: chosenHook, script_style: scriptStyle, cta_template: ctaTemplate,
        skill_ids: activeSkills,
        notes,
        job_id: jid,
      });
      setScenes(res.scenes || []);
      setScriptTitle(res.script?.title || topic);
      if (res.script?.thumbnail_text) {
        setThumbnailText(res.script.thumbnail_text);
        setThumbDirty(false);
      }
      setScenesDirty(false);
      onRefreshJobs?.();
      showJobPopup({
        title: res.script?.title || topic || "Storyboard Ready",
        msg: `Generated ${res.scenes.length} scenes via ${res.provider}/${res.model}.`,
        kind: "ok",
        layerTag: "Layer 01 · Story",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (e) {
      showJobPopup({ title: "Story Generation Failed", msg: String(e), kind: "err", layerTag: "Layer 01" });
    } finally {
      setBusyAction("");
    }
  };

  const handleParseRawScript = async () => {
    if (!rawScript.trim()) {
      notify("Paste your refined script first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("parse_raw");
    try {
      const existingIdleId =
        studioJobId && activeJob && activeJob.status !== "running" && activeJob.status !== "queued"
          ? studioJobId
          : undefined;
      const res = await api.parseRawScript({
        job_id: existingIdleId,
        channel_id: channelId,
        raw_script: rawScript,
        verbal_hook: verbalHook,
        text_hook: textHook,
        lang,
        aspect: aspectRatio, aspect_ratio: aspectRatio,
        skill_ids: activeSkills,
        script_style: scriptStyle,
        cta_template: ctaTemplate,
      });
      setStudioJobId(res.job.id);
      setScenes(res.scenes || []);
      setScriptTitle(res.script?.title || res.job.title || "");
      setTopic(res.job.options?.topic || res.script?.title || res.job.title || "");
      const thumbHeadline = res.script?.thumbnail_text || textHook || "";
      if (thumbHeadline) {
        setThumbnailText(thumbHeadline);
        setThumbDirty(false);
      }
      setScenesDirty(false);
      onLaunched(res.job);
      onRefreshJobs?.();
      showJobPopup({
        title: res.script?.title || res.job.title || "Verbatim Storyboard",
        msg: `Parsed ${res.scenes.length} verbatim scenes via ${res.provider}/${res.model}.`,
        kind: "ok",
        layerTag: "Layer 01 · Script",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: res.job.id,
      });
    } catch (e) {
      showJobPopup({ title: "Script Parse Failed", msg: String(e), kind: "err", layerTag: "Layer 01" });
    } finally {
      setBusyAction("");
    }
  };

  const handleSaveStoryboard = async () => {
    if (scenes.length === 0) {
      notify("Generate or add at least one scene first.", "err");
      return;
    }
    setBusyAction("save_script");
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid, true);
      notify("Storyboard saved to draft job.", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const updateScene = (idx: number, patch: Partial<StoryboardScene>) => {
    setScenes((prev) => {
      const current = prev[idx];
      const next = [...prev];
      const updated = { ...current, ...patch };
      
      // Auto-calculate duration when voiceover changes, unless manually overridden
      if (patch.voiceover !== undefined && patch.voiceover !== current.voiceover) {
        const hasManualOverride = manualDurationOverrides.has(idx);
        if (!hasManualOverride) {
          const wordCount = (patch.voiceover || "").trim().split(/\s+/).filter(Boolean).length;
          const autoDuration = Math.min(10.0, Math.max(1.8, Number((wordCount / 2.6).toFixed(2))));
          updated.duration = autoDuration || 3.0;
        }
      }
      
      // Track manual duration overrides
      if (patch.duration !== undefined && patch.duration !== current.duration) {
        setManualDurationOverrides((prevOverrides) => {
          const nextOverrides = new Set(prevOverrides);
          nextOverrides.add(idx);
          return nextOverrides;
        });
      }
      
      next[idx] = updated;
      return next;
    });
    setScenesDirty(true);
  };

  const getSmartDefaults = (prevScene: StoryboardScene | null, nextIndex: number): Partial<StoryboardScene> => {
    const prevLight = prevScene?.light || "day";
    const prevSpeaker = prevScene?.speaker || "narrator";
    const speakerCycle: Record<string, string> = {
      boss: "bunty",
      bunty: "boss",
      narrator: "bunty",
      coworker: "narrator",
    };
    const nextSpeaker = speakerCycle[prevSpeaker] || "narrator";
    const chapterPresets = [
      "HOOK",
      "ESCALATION",
      "FALSE VICTORY",
      "DEADPAN BAIT",
      "THE EXPOSE",
      "THE RECEIPT",
      "WHY IT WORKED",
      "SAVAGE LAW PAYOFF",
    ];
    const nextChapter = chapterPresets[Math.min(nextIndex - 1, chapterPresets.length - 1)] || `BEAT ${nextIndex}`;
    return {
      chapter: nextChapter,
      speaker: nextSpeaker,
      voiceover: "",
      expr: "deadpan",
      action: "talk",
      light: prevLight,
      prompt: "Character delivers the next punchline in medium shot",
      duration: 3.0,
    };
  };

  const addScene = () => {
    setScenes((prev) => [
      ...prev,
      {
        chapter: `BEAT ${prev.length + 1}`,
        speaker: "narrator",
        voiceover: "",
        expr: "neutral",
        action: "talk",
        light: "day",
        prompt: "Character delivers the next punchline in medium shot",
        duration: 5.0,
      },
    ]);
    setScenesDirty(true);
  };

  const insertSceneBelow = (idx: number) => {
    setScenes((prev) => {
      const newScene = {
        chapter: `BEAT ${idx + 2}`,
        speaker: "narrator",
        voiceover: "",
        expr: "deadpan",
        action: "talk",
        light: "day",
        prompt: "Character delivers the next punchline in medium shot",
        duration: 3.0,
      };
      const smart = getSmartDefaults(prev[idx], idx + 2);
      const merged = { ...newScene, ...smart };
      const next = [...prev];
      next.splice(idx + 1, 0, merged);
      return next.map((s, i) => ({ ...s, chapter: s.chapter || `BEAT ${i + 1}` }));
    });
    setScenesDirty(true);
    setTimeout(() => {
      const textarea = document.querySelector(`textarea[data-scene-idx="${idx + 1}"]`) as HTMLTextAreaElement;
      textarea?.focus();
    }, 0);
  };

  const moveSceneUp = (idx: number) => {
    if (idx <= 0) return;
    setScenes((prev) => {
      const next = [...prev];
      [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
      return next.map((s, i) => ({ ...s, chapter: s.chapter || `BEAT ${i + 1}` }));
    });
    setScenesDirty(true);
  };

  const moveSceneDown = (idx: number) => {
    if (idx >= scenes.length - 1) return;
    setScenes((prev) => {
      const next = [...prev];
      [next[idx], next[idx + 1]] = [next[idx + 1], next[idx]];
      return next.map((s, i) => ({ ...s, chapter: s.chapter || `BEAT ${i + 1}` }));
    });
    setScenesDirty(true);
  };

  const deleteScene = (idx: number) => {
    if (scenes.length <= 1) {
      notify("Keep at least 1 scene in the storyboard.", "err");
      return;
    }
    setScenes((prev) => prev.filter((_, i) => i !== idx).map((s, i) => ({ ...s, chapter: s.chapter || `BEAT ${i + 1}` })));
    setScenesDirty(true);
  };

  // --- Layer 02 handlers
  const handleSynthesizeAll = async () => {
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("voice_all");
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid, true);
      const res = await api.layer2Voice(jid, {
        tts_engine: ttsEngine,
        scenes,
      });
      setVoiceovers(res.voiceovers || []);
      setMasterAudioUrl(res.audio_url || "");
      setVoiceEngine(res.engine || "");
      setVoiceDuration(res.duration || 0);
      setWords(res.words || []);
      setWordsCount((res.words || []).length);
      setIsCustomVo(true);
      setAudioBust(Date.now());
      onRefreshJobs?.();
      showJobPopup({
        title: scriptTitle || "Voiceover Synthesized",
        msg: `Synthesized ${res.scenes} scenes (${fmtTime(res.duration)}) via ${res.engine}.`,
        kind: "ok",
        layerTag: "Layer 02 · Voice",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (e) {
      showJobPopup({ title: "Voice Synthesis Failed", msg: String(e), kind: "err", layerTag: "Layer 02" });
    } finally {
      setBusyAction("");
    }
  };

  const handleRetakeScene = async (idx: number) => {
    const sc = scenes[idx];
    if (!sc) return;
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setRetakingIdx(idx);
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid);
      const res = await api.layer2Scene(jid, idx, {
        text: sc.voiceover,
        speaker: sc.speaker,
        emotion: sc.expr,
        duration: sc.duration,
        tts_engine: ttsEngine,
      });
      setVoiceovers(res.voiceovers || []);
      setMasterAudioUrl(res.audio_url || "");
      setVoiceEngine(res.engine || "");
      setVoiceDuration(res.duration || 0);
      setWords(res.words || []);
      setWordsCount((res.words || []).length);
      setIsCustomVo(true);
      setAudioBust(Date.now());
      onRefreshJobs?.();
      showJobPopup({
        title: `Scene ${idx + 1} Retaken`,
        msg: `Re-synthesized via ${res.engine} & re-stitched master audio.`,
        kind: "ok",
        layerTag: "Layer 02 · Retake",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (e) {
      showJobPopup({ title: `Scene ${idx + 1} Retake Failed`, msg: String(e), kind: "err", layerTag: "Layer 02" });
    } finally {
      setRetakingIdx(null);
    }
  };

  const handleUploadCustomVo = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("upload_vo");
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid, true);
      const res = await api.layer2UploadVo(jid, file);
      setVoiceovers(res.voiceovers || []);
      setMasterAudioUrl(res.audio_url || "");
      setVoiceEngine(res.engine || "custom-vo");
      setVoiceDuration(res.duration || 0);
      setWords(res.words || []);
      setWordsCount((res.words || []).length);
      setIsCustomVo(true);
      setAudioBust(Date.now());
      onRefreshJobs?.();
      showJobPopup({
        title: "Custom VO Aligned",
        msg: `Synced ${fmtTime(res.duration)} · ${(res.words || []).length} words (${res.engine}).`,
        kind: "ok",
        layerTag: "Layer 02 · Custom VO",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (err) {
      showJobPopup({ title: "Custom VO Sync Failed", msg: String(err), kind: "err", layerTag: "Layer 02" });
    } finally {
      setBusyAction("");
    }
  };

  const handleUploadSceneAudio = async (idx: number) => {
    const input = sceneAudioInputsRef.current[idx];
    const file = input?.files?.[0];
    if (input) input.value = "";
    if (!file) return;
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setSceneUploadingIdx(idx);
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid, true);
      const res = await api.uploadSceneAudio(jid, idx, file);
      setVoiceovers(res.voiceovers || []);
      setMasterAudioUrl(res.master_audio_url || res.master_wav || res.audio_url || "");
      setVoiceDuration(res.duration || 0);
      setAudioBust(Date.now());
      onRefreshJobs?.();
      showJobPopup({
        title: `Scene ${idx + 1} Audio Uploaded`,
        msg: `Uploaded ${file.name} · master rebuilt (${fmtTime(res.duration)}).`,
        kind: "ok",
        layerTag: "Layer 02 · Scene Audio",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (err) {
      showJobPopup({ title: "Scene Audio Upload Failed", msg: String(err), kind: "err", layerTag: "Layer 02" });
    } finally {
      setSceneUploadingIdx(null);
    }
  };

  // --- Layer 03 handlers
  const handleDirectBlueprint = async () => {
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    setBusyAction("direct");
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid);
      const res = await api.layer3Direct(jid, {
        quality,
        aspect_ratio: aspectRatio,
        visual_render_mode: visualRenderMode,
        default_set: defaultSet,
        default_light: defaultLight,
        director_score: directorScore,
      });
      if (res.catalog) setCatalog(res.catalog);
      setBlueprint(res.blueprint);
      if (res.blueprint?.director_score) {
        setDirectorScore({ ...DEFAULT_SCORE, ...res.blueprint.director_score });
        setScoreDirty(false);
      }
      setSelectedShotIdx(0);
      setBulkSet(res.blueprint?.set_id || defaultSet || "office_interior");
      setBulkLight(res.blueprint?.shots?.[0]?.light || defaultLight || "day");
      setBlueprintDirty(false);
      onRefreshJobs?.();
      showJobPopup({
        title: "3D Director Blueprint Ready",
        msg: `Directed ${(res.shots || []).length} shots across ${res.set_id}.`,
        kind: "ok",
        layerTag: "Layer 03 · Director",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        jobId: jid,
      });
    } catch (e) {
      showJobPopup({ title: "3D Director Failed", msg: String(e), kind: "err", layerTag: "Layer 03" });
    } finally {
      setBusyAction("");
    }
  };

  // --- Layer 03: 2D Frames upload (per-shot stills, bulk stills, optional bed music)
  const handleUploadShotFrame = async (fileList: FileList | null, shotIdx: number) => {
    const file = fileList?.[0];
    if (!file) return;
    setFrameUploadBusy(`shot_${shotIdx}`);
    try {
      const jid = await ensureDraftJob();
      const shotId = blueprint?.shots?.[shotIdx]?.id;
      const res = await api.uploadJobFrames(jid, [file], { shot_index: shotIdx, shot_id: shotId });
      setJobFrames(res.frames);
      setVisualRenderMode("2d_frames");
      setFrameBust(Date.now());
      notify(`Frame saved for shot ${shotIdx + 1} (${res.saved[0] || file.name}).`, "ok");
    } catch (e) {
      notify(`Frame upload failed: ${String(e)}`, "err");
    } finally {
      setFrameUploadBusy("");
    }
  };

  const handleUploadBulkFrames = async (fileList: FileList | null) => {
    const files = Array.from(fileList || []).filter((f) => /\.(png|jpe?g|webp)$/i.test(f.name));
    if (files.length === 0) {
      notify("Choose at least one frame image (.png, .jpg, .jpeg, .webp).", "err");
      return;
    }
    setFrameUploadBusy("bulk");
    try {
      const jid = await ensureDraftJob();
      const res = await api.uploadJobFrames(jid, files);
      setJobFrames(res.frames);
      setVisualRenderMode("2d_frames");
      setFrameBust(Date.now());
      notify(`Uploaded ${res.count} frame(s); they map onto shots in filename order (01, 02, …).`, "ok");
    } catch (e) {
      notify(`Bulk frame upload failed: ${String(e)}`, "err");
    } finally {
      setFrameUploadBusy("");
      if (bulkFramesInputRef.current) bulkFramesInputRef.current.value = "";
    }
  };

  const handleUploadBed = async (fileList: FileList | null) => {
    const file = fileList?.[0];
    if (!file) return;
    setFrameUploadBusy("bed");
    try {
      const jid = await ensureDraftJob();
      const res = await api.uploadJobBed(jid, file);
      setBedName(res.filename);
      notify(`Bed audio saved (${res.filename}); it mixes under the voice at −18 dB.`, "ok");
    } catch (e) {
      notify(`Bed audio upload failed: ${String(e)}`, "err");
    } finally {
      setFrameUploadBusy("");
      if (bedInputRef.current) bedInputRef.current.value = "";
    }
  };

  const handleSaveDirectorScore = async () => {
    setBusyAction("save_score");
    try {
      const jid = await ensureDraftJob();
      await api.saveDirectorScore(jid, directorScore);
      setScoreDirty(false);
      if (blueprint) {
        setBlueprint({ ...blueprint, director_score: directorScore });
      }
      onRefreshJobs?.();
      notify("6-Cue Director's Score saved.", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const activeShotForStage = blueprint?.shots?.[selectedShotIdx];
  const stageComposition: ShotComposition = activeShotForStage
    ? {
        set_id: activeShotForStage.set_id || blueprint?.set_id || previewComp.set_id,
        character_id: activeShotForStage.actors?.[0]?.cast_id || previewComp.character_id,
        action: activeShotForStage.actors?.[0]?.action || previewComp.action,
        style: blueprint?.style || previewComp.style,
        camera_preset: activeShotForStage.camera_preset || previewComp.camera_preset,
        props: activeShotForStage.props || previewComp.props,
      }
    : previewComp;

  const stageLight: "day" | "golden" | "night" =
    activeShotForStage?.light === "night" || (!activeShotForStage && previewLight === "night")
      ? "night"
      : activeShotForStage?.light === "golden" || (!activeShotForStage && previewLight === "golden")
        ? "golden"
        : "day";

  // CHARACTER dropdown options: active job's cast first, then the global Cast Studio roster,
  // deduplicated by canonical character id and by normalized name (job entry wins on conflict).
  const mergedCharacterOptions = useMemo<BlueprintCastMember[]>(() => {
    const seenIds = new Set<string>();
    const out: BlueprintCastMember[] = [];
    const add = (member: Partial<BlueprintCastMember> & { id?: string }) => {
      if (!member?.id) return;
      const idKey = canonicalCastKey(member.id);
      if (idKey && seenIds.has(idKey)) return;
      if (idKey) seenIds.add(idKey);
      out.push({
        id: member.id,
        name: member.name,
        role: member.role || member.id,
        outfit_style: member.outfit_style,
        outfit_color: member.outfit_color || "#E05A36",
        accent_color: member.accent_color,
        hair_style: member.hair_style || member.hat,
        hair_color: member.hair_color,
        hat: member.hat || member.hair_style,
        accessories: member.accessories ? [...member.accessories] : undefined,
        voice_id: member.voice_id,
        scale: member.scale ?? 1.0,
      });
    };
    // Global Cast Studio roster is applied first so its current display names win
    // canonical-ID collisions with legacy job-cast aliases (narrator/rahul/viraj, etc.).
    // Dedup is by canonical ID only: job-cast entries never hide a global character
    // unless they share the exact same canonical id (e.g. Coworker stays distinct).
    globalCast.forEach((c) => add(catalogToBlueprintCast(c)));
    (blueprint?.cast || []).forEach(add);
    (activeJob?.blueprint?.cast || []).forEach(add);
    const scriptCast =
      (activeJob?.script as unknown as { cast?: Array<Partial<BlueprintCastMember> & { id?: string }> } | undefined)?.cast || [];
    scriptCast.forEach(add);
    // Keep any cast_id already staged in a shot selectable even if dedup/canonicalization hid it.
    (blueprint?.shots || []).forEach((shot) => {
      (shot.actors || []).forEach((actor) => {
        if (!actor.cast_id || out.some((o) => o.id === actor.cast_id)) return;
        const globalMember = globalCast.find(
          (c) => normKey(c.id) === normKey(actor.cast_id) || canonicalCastKey(c.id) === canonicalCastKey(actor.cast_id),
        );
        out.push(
          globalMember
            ? { ...catalogToBlueprintCast(globalMember), id: actor.cast_id }
            : {
                id: actor.cast_id,
                name: actor.cast_id,
                role: actor.cast_id,
                outfit_color: "#E05A36",
                hat: "short",
                scale: 1.0,
              },
        );
      });
    });
    return out;
  }, [blueprint?.cast, blueprint?.shots, activeJob?.blueprint?.cast, activeJob?.script, globalCast]);

  /** Full wardrobe profile for a character id: global Cast Studio roster first, then merged job cast. */
  const findCastProfile = (castId: string): BlueprintCastMember | null => {
    const idKey = normKey(castId);
    const canonical = canonicalCastKey(castId);
    const globalMember =
      globalCast.find((c) => normKey(c.id) === idKey) ||
      globalCast.find((c) => canonicalCastKey(c.id) === canonical || normKey(c.name) === idKey);
    if (globalMember) return catalogToBlueprintCast(globalMember);
    const merged =
      mergedCharacterOptions.find((c) => normKey(c.id) === idKey) ||
      mergedCharacterOptions.find((c) => canonicalCastKey(c.id) === canonical);
    return merged ? { ...merged, accessories: merged.accessories ? [...merged.accessories] : undefined } : null;
  };

  const castNames = useMemo(() => {
    const out: Record<string, string> = {};
    for (const c of mergedCharacterOptions) {
      if (c?.id && c?.name) out[c.id] = c.name;
    }
    return out;
  }, [mergedCharacterOptions]);

  const handleRenameCast = (cid: string, name: string) => {
    const targets = cid === "viraj" ? ["viraj", "narrator"] : [cid];
    setBlueprint((prev) => {
      if (!prev) return prev;
      const existing = [...(prev.cast || [])];
      targets.forEach((tid) => {
        const idx = existing.findIndex((c) => c.id === tid);
        if (idx >= 0) {
          existing[idx] = { ...existing[idx], name };
        } else if (tid !== "narrator" || cid === "narrator") {
          const profile = findCastProfile(tid);
          existing.push(
            profile
              ? { ...profile, id: tid, name }
              : {
                  id: tid,
                  name,
                  role: tid,
                  outfit_color: tid === "boss" ? "#2B4C7E" : tid === "coworker" ? "#2E8B57" : tid === "bunty" ? "#E05A36" : "#D97706",
                  hat: tid === "bunty" ? "curly" : "short",
                  scale: 1.0,
                },
          );
        }
      });
      return { ...prev, cast: existing };
    });
    if (blueprint) setBlueprintDirty(true);
  };

  const handleCompositionChange = (patch: Partial<ShotComposition>) => {
    setPreviewComp((prev) => ({ ...prev, ...patch }));
    if (patch.set_id && !defaultSet) {
      setDefaultSet(patch.set_id);
    }
    if (!blueprint || !blueprint.shots[selectedShotIdx]) return;
    const castProfile = patch.character_id ? findCastProfile(patch.character_id) : null;
    setBlueprint((prev) => {
      if (!prev) return prev;
      const nextStyle = patch.style ?? prev.style;
      const shots = prev.shots.map((sh, i) => {
        if (i !== selectedShotIdx) return sh;
        const nextSet = patch.set_id ?? sh.set_id ?? prev.set_id;
        const nextCam = patch.camera_preset ?? sh.camera_preset;
        const actors = (sh.actors || []).map((a, ai) =>
          ai === 0
            ? {
                ...a,
                cast_id: patch.character_id ?? a.cast_id,
                action: patch.action ?? a.action,
              }
            : a,
        );
        return { ...sh, set_id: nextSet, camera_preset: nextCam, actors, props: patch.props ?? sh.props };
      });
      let cast = prev.cast;
      if (
        patch.character_id &&
        castProfile &&
        !(prev.cast || []).some((c) => normKey(c.id) === normKey(patch.character_id || ""))
      ) {
        cast = [...(prev.cast || []), { ...castProfile, id: patch.character_id }];
      }
      return { ...prev, style: nextStyle, shots, cast };
    });
    setBlueprintDirty(true);
  };

  const applyBulkSetAndLight = () => {
    if (!blueprint) return;
    const nextSet = bulkSet || blueprint.set_id;
    const nextLight = bulkLight || "day";
    const anchors = catalog.sets[nextSet]?.anchors || [];
    setBlueprint((prev) => {
      if (!prev) return prev;
      const shots = prev.shots.map((s) => ({
        ...s,
        set_id: nextSet,
        light: nextLight,
        actors: (s.actors || []).map((a, ai) => ({
          ...a,
          anchor: anchors.includes(a.anchor) ? a.anchor : anchors[ai % Math.max(1, anchors.length)] || a.anchor,
        })),
      }));
      return { ...prev, set_id: nextSet, shots };
    });
    setBlueprintDirty(true);
    notify(`Applied ${nextSet} · ${nextLight} to all ${blueprint.shots.length} shots.`, "ok");
  };

  const updateShot = (shotIdx: number, patch: Partial<BlueprintShot>) => {
    setBlueprint((prev) => {
      if (!prev) return prev;
      const shots = prev.shots.map((s, i) => (i === shotIdx ? { ...s, ...patch } : s));
      return { ...prev, shots };
    });
    setBlueprintDirty(true);
  };

  /** Persist a discrete shot patch (kinetic text animation/position, text on blur) via saveBlueprint. */
  const persistShotPatch = async (shotIdx: number, patch: Partial<BlueprintShot>) => {
    if (!blueprint) return;
    const nextBp: EpisodeBlueprint = {
      ...blueprint,
      shots: blueprint.shots.map((s, i) => (i === shotIdx ? { ...s, ...patch } : s)),
    };
    setBlueprint(nextBp);
    setBlueprintDirty(true);
    const jid = activeJob?.id || studioJobId;
    if (!jid) return;
    try {
      const res = await api.saveBlueprint(jid, nextBp);
      setBlueprint(res.blueprint || nextBp);
      setBlueprintDirty(false);
      onRefreshJobs?.();
    } catch (e) {
      notify(`Shot text kept locally; server save failed: ${String(e)}`, "err");
    }
  };

  const commitShotTiming = async (shotIdx: number, startRaw: string, endRaw: string) => {
    if (!blueprint) return;
    const shot = blueprint.shots[shotIdx];
    if (!shot) return;
    const fps = blueprint.fps || 30;
    const totalFrames = blueprint.total_frames || 0;
    const startSecIn = Number(startRaw);
    const endSecIn = Number(endRaw);
    if (!Number.isFinite(startSecIn) || !Number.isFinite(endSecIn)) {
      notify("Enter valid start and end times in seconds.", "err");
      return;
    }
    let startFrame = Math.max(0, Math.round(startSecIn * fps));
    let endFrame = Math.round(endSecIn * fps);
    if (totalFrames > 0) {
      startFrame = Math.min(startFrame, totalFrames - 1);
      endFrame = Math.min(endFrame, totalFrames);
    }
    if (endFrame <= startFrame) endFrame = startFrame + 1;
    if (totalFrames > 0 && endFrame > totalFrames) endFrame = totalFrames;
    let startSec = Number((startFrame / fps).toFixed(3));
    let endSec = Number((endFrame / fps).toFixed(3));
    setTimingDraft(null);
    if (startFrame === shot.a && endFrame === shot.b && shot.start_sec === startSec && shot.end_sec === endSec) {
      return;
    }
    const curStartSec = shot.start_sec ?? Number((shot.a / fps).toFixed(3));
    const curEndSec = shot.end_sec ?? Number((shot.b / fps).toFixed(3));
    const startChanged = startSec !== curStartSec;
    const prevShot = shotIdx > 0 ? blueprint.shots[shotIdx - 1] : undefined;
    const nextShot = shotIdx + 1 < blueprint.shots.length ? blueprint.shots[shotIdx + 1] : undefined;
    let prevPatch: Partial<BlueprintShot> | null = null;
    let nextPatch: Partial<BlueprintShot> | null = null;
    if (startChanged && prevShot) {
      const prevStartSec = prevShot.start_sec ?? Number((prevShot.a / fps).toFixed(3));
      const minStartFrame = Math.round((prevStartSec + 0.2) * fps);
      if (startFrame < minStartFrame) {
        startFrame = minStartFrame;
        if (totalFrames > 0) startFrame = Math.min(startFrame, totalFrames - 1);
        if (endFrame <= startFrame) {
          endFrame = startFrame + 1;
          if (totalFrames > 0 && endFrame > totalFrames) endFrame = totalFrames;
        }
        startSec = Number((startFrame / fps).toFixed(3));
        endSec = Number((endFrame / fps).toFixed(3));
      }
      const newStart = startSec;
      prevPatch = {
        b: Math.round(newStart * fps),
        end_sec: newStart,
        end_frame: Math.round(newStart * fps),
      };
    }
    const endChanged = endSec !== curEndSec;
    if (endChanged && nextShot) {
      const newEnd = endSec;
      const nextEndSec = nextShot.end_sec ?? Number((nextShot.b / fps).toFixed(3));
      let pushedNextEndSec: number | null = null;
      if (nextEndSec <= newEnd) {
        const pushedEndSec = +(newEnd + 0.5).toFixed(2);
        const pushedEndFrame = Math.round(pushedEndSec * fps);
        if (totalFrames <= 0 || pushedEndFrame <= totalFrames) {
          pushedNextEndSec = pushedEndSec;
        } else {
          const clampedEndFrame = Math.round((nextEndSec - 0.2) * fps);
          if (clampedEndFrame > startFrame) {
            endFrame = Math.min(clampedEndFrame, totalFrames);
            endSec = Number((endFrame / fps).toFixed(3));
          } else {
            pushedNextEndSec = Number((totalFrames / fps).toFixed(3));
          }
        }
      }
      nextPatch = {
        a: Math.round(endSec * fps),
        start_sec: endSec,
        start_frame: Math.round(endSec * fps),
        ...(pushedNextEndSec !== null
          ? {
              b: Math.round(pushedNextEndSec * fps),
              end_sec: pushedNextEndSec,
              end_frame: Math.round(pushedNextEndSec * fps),
            }
          : {}),
      };
    }
    const commitKey = `${shot.id}:${startFrame}:${endFrame}`;
    if (timingCommitKeyRef.current === commitKey) return;
    timingCommitKeyRef.current = commitKey;
    const patch: Partial<BlueprintShot> = {
      a: startFrame,
      b: endFrame,
      start_sec: startSec,
      end_sec: endSec,
      start_frame: startFrame,
      end_frame: endFrame,
    };
    const nextBp: EpisodeBlueprint = {
      ...blueprint,
      shots: blueprint.shots.map((s, i) => {
        if (i === shotIdx) return { ...s, ...patch };
        if (prevPatch && i === shotIdx - 1) return { ...s, ...prevPatch };
        if (nextPatch && i === shotIdx + 1) return { ...s, ...nextPatch };
        return s;
      }),
    };
    setBlueprint(nextBp);
    setBlueprintDirty(true);
    const jid = activeJob?.id || studioJobId;
    if (!jid) {
      notify(`Shot timing set to ${startSec.toFixed(1)}s–${endSec.toFixed(1)}s locally.`, "ok");
      return;
    }
    try {
      const res = await api.saveBlueprint(jid, nextBp);
      setBlueprint(res.blueprint || nextBp);
      setBlueprintDirty(false);
      notify(`Shot timing saved (${startSec.toFixed(1)}s–${endSec.toFixed(1)}s).`, "ok");
      onRefreshJobs?.();
    } catch (e) {
      notify(`Shot timing kept locally; server save failed: ${String(e)}`, "err");
    }
  };

  const updateShotSet = (shotIdx: number, newSetId: string) => {
    const anchors = catalog.sets[newSetId]?.anchors || [];
    setBlueprint((prev) => {
      if (!prev) return prev;
      const shots = prev.shots.map((s, i) => {
        if (i !== shotIdx) return s;
        const nextActors = (s.actors || []).map((a, ai) => ({
          ...a,
          anchor: anchors.includes(a.anchor) ? a.anchor : anchors[ai % Math.max(1, anchors.length)] || a.anchor,
        }));
        return { ...s, set_id: newSetId, actors: nextActors };
      });
      return { ...prev, shots };
    });
    setBlueprintDirty(true);
  };

  const updateShotActor = (shotIdx: number, actorIdx: number, patch: Partial<BlueprintActor>) => {
    const castProfile = patch.cast_id ? findCastProfile(patch.cast_id) : null;
    setBlueprint((prev) => {
      if (!prev) return prev;
      const shots = prev.shots.map((s, i) => {
        if (i !== shotIdx) return s;
        const actors = (s.actors || []).map((a, ai) => (ai === actorIdx ? { ...a, ...patch } : a));
        return { ...s, actors };
      });
      let cast = prev.cast;
      if (
        patch.cast_id &&
        castProfile &&
        !(prev.cast || []).some((c) => normKey(c.id) === normKey(patch.cast_id || ""))
      ) {
        cast = [...(prev.cast || []), { ...castProfile, id: patch.cast_id }];
      }
      return { ...prev, shots, cast };
    });
    setBlueprintDirty(true);
  };

  const addShotActor = (shotIdx: number) => {
    const fallbackCastId = mergedCharacterOptions[0]?.id || "bunty";
    const fallbackProfile = findCastProfile(fallbackCastId);
    setBlueprint((prev) => {
      if (!prev) return prev;
      const castId = prev.cast?.[0]?.id || fallbackCastId;
      const shots = prev.shots.map((s, i) => {
        if (i !== shotIdx) return s;
        const sid = s.set_id || prev.set_id;
        const anchors = catalog.sets[sid]?.anchors || ["bunty_desk"];
        const used = new Set((s.actors || []).map((a) => a.anchor));
        const freeAnchor = anchors.find((anc) => !used.has(anc)) || anchors[0];
        return {
          ...s,
          actors: [
            ...(s.actors || []),
            { cast_id: castId, anchor: freeAnchor, expression: "neutral", action: "talk", facing: "camera" },
          ],
        };
      });
      let cast = prev.cast;
      if (fallbackProfile && !(prev.cast || []).some((c) => normKey(c.id) === normKey(castId))) {
        cast = [...(prev.cast || []), { ...fallbackProfile, id: castId }];
      }
      return { ...prev, shots, cast };
    });
    setBlueprintDirty(true);
  };

  const removeShotActor = (shotIdx: number, actorIdx: number) => {
    setBlueprint((prev) => {
      if (!prev) return prev;
      const shots = prev.shots.map((s, i) => {
        if (i !== shotIdx || (s.actors || []).length <= 1) return s;
        return { ...s, actors: s.actors.filter((_, ai) => ai !== actorIdx) };
      });
      return { ...prev, shots };
    });
    setBlueprintDirty(true);
  };

  const handleRenderVideo = async () => {
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    const t0 = performance.now();
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid);
      const res = await api.layer3Render(jid, {
        episode: blueprint || undefined,
        quality,
        aspect: aspectRatio,
        aspect_ratio: aspectRatio,
        render_mode: showRemoteGpu ? renderMode : "auto",
        visual_render_mode: visualRenderMode,
        strict_gpu: showRemoteGpu ? strictGpu : undefined,
        caption_config: caption,
      });
      if (res.blueprint) setBlueprint(res.blueprint);
      setBlueprintDirty(false);
      setVideoBust(Date.now());
      markJobAlerted(`${jid}:done`);
      onRefreshJobs?.();
      showJobPopup({
        dedupeKey: `${jid}:done`,
        title: scriptTitle || topic || "3D Render Complete",
        msg: `Finished ${res.quality.toUpperCase()} Remotion render (${res.render_mode}). Ready to preview & publish.`,
        kind: "ok",
        layerTag: "Final Render · MP4",
        elapsedSec: Number(((performance.now() - t0) / 1000).toFixed(1)),
        sticky: true,
        jobId: jid,
        videoUrl: res.video_url || `/api/jobs/${jid}/video`,
        actionLabel: "Jump to Preview / Download",
        actionTo: `/editor/${jid}`,
      });
    } catch (e) {
      showJobPopup({ title: "3D Render Failed", msg: String(e), kind: "err", layerTag: "Layer 03 · Render" });
    }
  };

  // Non-blocking farm render: enqueue and return immediately — never locks the
  // sidebar/editor, so the user can keep switching/creating jobs while VMs render.
  const handleQueueRenderOnFarm = async (workerId = "auto") => {
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid);
      const res = await api.enqueueFarm({
        worker_id: workerId,
        job_id: jid,
        scale: quality === "draft" ? 0.5 : 1.0,
        quality,
        episode_title: scriptTitle || topic || "Untitled Short",
        episode: blueprint || undefined,
        aspect: aspectRatio,
        aspect_ratio: aspectRatio,
        visual_render_mode: visualRenderMode,
        caption_config: caption,
      });
      void refreshFarm();
      notify(`Queued on ${res.item.worker_id} — keep working, watch it in the Render Farm.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    }
  };

  // Non-blocking two-lane render: enqueue on the colab/local lane and return immediately,
  // so the user can switch jobs and queue more renders while this one runs in the background.
  const handleQueueRender = async () => {
    if (scenes.length === 0) {
      notify("Write a storyboard in Layer 01 first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    setQueueRenderBusy(true);
    try {
      const jid = await ensureDraftJob();
      await persistScriptIfNeeded(jid);
      const effectiveMode = showRemoteGpu ? renderMode : "auto";
      const useRemote = effectiveMode === "colab" || effectiveMode === "kaggle" ? true : effectiveMode === "local" ? false : undefined;
      const res = await api.enqueueRenderQueue({
        job_id: jid,
        episode: blueprint || undefined,
        quality,
        aspect: aspectRatio,
        aspect_ratio: aspectRatio,
        render_mode: effectiveMode,
        visual_render_mode: visualRenderMode,
        strict_gpu: showRemoteGpu ? strictGpu : undefined,
        caption_config: caption,
        use_remote: useRemote,
        lane: useRemote === true ? "colab" : useRemote === false ? "local" : undefined,
        episode_title: scriptTitle || topic || undefined,
      });
      const item = res.item;
      if (item) {
        setRenderQueueItems((prev) => [...prev.filter((i) => i.queue_id !== item.queue_id), item]);
      }
      setBlueprintDirty(false);
      onRefreshJobs?.();
      notify(
        `Queued ${is2dMode ? "2D" : "3D"} render (${item?.lane === "colab" ? "T4" : "LOCAL"}) — switch jobs freely, it renders in the background.`,
        "ok",
      );
      void refreshRenderQueue();
    } catch (e) {
      showJobPopup({ title: "Render Queue Failed", msg: String(e), kind: "err", layerTag: "Layer 03 · Render" });
    } finally {
      setQueueRenderBusy(false);
    }
  };

  // --- Layer 03: External Clips Stitcher + Direct Custom Video Upload
  const handleUploadExternalClips = async (files: FileList | File[]) => {
    const list = Array.from(files).filter((f) => /\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(f.name));
    if (list.length === 0) {
      setStitchError("Choose at least one video clip (.mp4, .mov, .mkv, .webm, .avi, or .m4v).");
      notify("Choose at least one video clip (.mp4, .mov, .mkv, or .webm).", "err");
      return;
    }
    setStitchBusy(true);
    setStitchError("");
    try {
      const jid = await ensureUploadJob("External Clips Stitch");
      for (let i = 0; i < list.length; i += 1) {
        const file = list[i];
        setStitchUploadProgress(`Uploading clip ${i + 1}/${list.length}: ${file.name}`);
        const res = await api.uploadJobClip(jid, file);
        const entry = {
          filename: res.filename,
          size_bytes: res.size_bytes,
          duration: res.duration,
          width: res.width,
          height: res.height,
          has_audio: res.has_audio,
          localId: `${res.filename}-${Date.now()}-${i}`,
        };
        setExternalClips((prev) => {
          const existingIdx = prev.findIndex((c) => c.filename === res.filename);
          if (existingIdx >= 0) {
            return prev.map((c, idx) => (idx === existingIdx ? entry : c));
          }
          return [...prev, entry];
        });
      }
      notify(`Uploaded ${list.length} external clip${list.length === 1 ? "" : "s"} to this job.`, "ok");
    } catch (e) {
      setStitchError(String(e));
      notify(String(e), "err");
    } finally {
      setStitchBusy(false);
      setStitchUploadProgress("");
    }
  };

  const moveExternalClip = (idx: number, dir: -1 | 1) => {
    setExternalClips((prev) => {
      const next = [...prev];
      const target = idx + dir;
      if (target < 0 || target >= next.length) return prev;
      const tmp = next[idx];
      next[idx] = next[target];
      next[target] = tmp;
      return next;
    });
  };

  const removeExternalClip = (localId: string) => {
    setExternalClips((prev) => prev.filter((c) => c.localId !== localId));
  };

  const handleStitchClips = async () => {
    if (externalClips.length === 0) {
      setStitchError("Upload at least one clip before stitching.");
      notify("Upload at least one clip before stitching.", "err");
      return;
    }
    setStitchBusy(true);
    setStitchError("");
    setStitchResultUrl("");
    try {
      const jid = await ensureUploadJob("External Clips Stitch");
      const clipVol = Number.parseFloat(stitchClipVolume);
      const bgmVol = Number.parseFloat(stitchBgmVolume);
      const res = await api.layer3Stitch(jid, {
        output_name: "stitched_clips.mp4",
        filenames: externalClips.map((c) => c.filename),
        watermark_crop: stitchWatermarkCrop,
        watermark_crop_pct: 8,
        burn_subtitles: stitchBurnSubtitles,
        clip_audio_volume: Number.isFinite(clipVol) ? clipVol : 0.15,
        bgm_volume: Number.isFinite(bgmVol) ? bgmVol : 0.12,
      });
      const url = res.final_video_url || res.video_url || "";
      setStitchResultUrl(url);
      setVideoBust(Date.now());
      onRefreshJobs?.();
      notify(
        res.failed_clips?.length
          ? `Final Short stitched (${res.normalized_count} clip${res.normalized_count === 1 ? "" : "s"}, ${res.failed_clips.length} skipped).`
          : "Final Short stitched — preview ready and Publish unlocked.",
        "ok",
      );
    } catch (e) {
      setStitchError(String(e));
      notify(String(e), "err");
    } finally {
      setStitchBusy(false);
    }
  };

  const handleUploadCustomVideoFile = async (file: File) => {
    if (!/\.(mp4|mov|mkv|webm)$/i.test(file.name)) {
      setCustomVideoError("Upload a video file (.mp4, .mov, .mkv, or .webm).");
      notify("Upload a video file (.mp4, .mov, .mkv, or .webm).", "err");
      return;
    }
    setBusyAction("custom_video");
    setCustomVideoError("");
    try {
      const jid = await ensureUploadJob("Custom Video Upload");
      const res = await api.uploadCustomVideo(jid, file, true);
      setCustomVideoUrl(res.video_url);
      setVideoBust(Date.now());
      onRefreshJobs?.();
      notify("Custom video attached as the final video — SEO & Publish unlocked.", "ok");
    } catch (e) {
      setCustomVideoError(String(e));
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleCustomVideoInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) void handleUploadCustomVideoFile(file);
  };

  // --- Layer 04 handlers
  const handleGenerateThumbnail = async () => {
    const jid = studioJobId || activeJob?.id || "";
    if (!jid || !hasFinalVideo) {
      notify("Render the 3D video in Layer 03 first.", "err");
      return;
    }
    setBusyAction("thumbnail");
    try {
      const parsedSec = thumbAtSec.trim() === "" ? -1 : Number(thumbAtSec);
      const res = await api.layer4Thumbnail(jid, {
        text: thumbnailText,
        at_sec: Number.isFinite(parsedSec) ? parsedSec : -1,
      });
      setThumbUrl(res.thumbnail_url);
      setThumbnailText(res.thumbnail_text || thumbnailText);
      setThumbDirty(false);
      setThumbBust(Date.now());
      onRefreshJobs?.();
      notify(`Thumbnail updated at ${res.at_sec}s.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  // --- Layer 05 handlers
  const handleGenerateSeo = async () => {
    if (scenes.length === 0 && !hasFinalVideo) {
      notify("Write a storyboard in Layer 01 first, or upload a custom video in Layer 03.", "err");
      return;
    }
    setBusyAction("seo");
    try {
      const jid = scenes.length > 0 ? await ensureDraftJob() : await ensureUploadJob("Custom Video Upload");
      if (scenes.length > 0) await persistScriptIfNeeded(jid);
      const res = await api.layer5Publish(jid, { skill_ids: activeSkills });
      const pack = res.pack || {};
      setYtTitle(pack.youtube?.title || "");
      setYtDesc(pack.youtube?.description || "");
      setYtTags((pack.youtube?.tags || []).join(", "));
      // YouTube Shorts
      setYtShortsTitle(pack.youtube_shorts?.title || pack.youtube?.title || "");
      setYtShortsDesc(pack.youtube_shorts?.description || pack.youtube?.description || "");
      setYtShortsTags((pack.youtube_shorts?.tags || pack.youtube?.tags || []).join(", "));
      setYtShortsHashtags((pack.youtube_shorts?.hashtags || []).map((h: string) => h.replace(/^#/, "")).join(", "));
      setIgFirstLine(pack.instagram?.first_line || "");
      setIgCaption(pack.instagram?.caption || "");
      setIgHashtags((pack.instagram?.hashtags || []).map((h: string) => h.replace(/^#/, "")).join(", "));
      // Instagram Reels
      setIgReelsFirstLine(pack.instagram_reels?.first_line || pack.instagram?.first_line || "");
      setIgReelsCaption(pack.instagram_reels?.caption || pack.instagram?.caption || "");
      setIgReelsHashtags((pack.instagram_reels?.hashtags || pack.instagram?.hashtags || []).map((h: string) => h.replace(/^#/, "")).join(", "));
      setIgReelsAudioName(pack.instagram_reels?.audio_name || "");
      setIgReelsCoverText(pack.instagram_reels?.cover_text || "");
      setIgPublishCaption(null);
      setPinnedComment(pack.pinned_comment || "");
      setSeoDirty(false);
      onRefreshJobs?.();
      notify(`Publish pack generated via ${res.provider}/${res.model}.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const currentPack = (): PublishPack => ({
    youtube: {
      title: ytTitle,
      description: ytDesc,
      tags: ytTags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
    },
    youtube_shorts: {
      title: ytShortsTitle,
      description: ytShortsDesc,
      tags: ytShortsTags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
      hashtags: ytShortsHashtags
        .split(/[\s,]+/)
        .map((h) => h.replace(/^#/, "").trim())
        .filter(Boolean)
        .slice(0, 3),
    },
    instagram: {
      first_line: igFirstLine,
      caption: igCaption,
      hashtags: igHashtags
        .split(/[\s,]+/)
        .map((h) => h.replace(/^#/, "").trim())
        .filter(Boolean)
        .slice(0, 5),
    },
    instagram_reels: {
      first_line: igReelsFirstLine,
      caption: igReelsCaption,
      hashtags: igReelsHashtags
        .split(/[\s,]+/)
        .map((h) => h.replace(/^#/, "").trim())
        .filter(Boolean)
        .slice(0, 5),
      audio_name: igReelsAudioName,
      cover_text: igReelsCoverText,
    },
    pinned_comment: pinnedComment,
  });

  const handleSaveSeo = async () => {
    if (!studioJobId) return;
    setBusyAction("save_seo");
    try {
      await api.saveSeo(studioJobId, currentPack());
      setSeoDirty(false);
      onRefreshJobs?.();
      notify("Publish pack edits saved.", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleAssignJobChannel = async (next: ChannelId) => {
    if (!activeJob) return;
    if (next === (activeJob.channel_id || channelId)) return;
    if (activeJob.published || activeJob.status === "published") {
      notify("Published jobs cannot be reassigned to another channel.", "err");
      return;
    }
    setBusyAction("channel");
    try {
      const res = await api.updateJobChannel(activeJob.id, next, true);
      setChannelId(next);
      const moved = res.upload_schedule_updated + res.instagram_schedule_updated;
      onRefreshJobs?.();
      try {
        const queue = await api.instagramQueue(next);
        setInstagramQueue(queue.items);
        setInstagramQueueError("");
      } catch {
        /* queue refresh is best-effort */
      }
      notify(
        `Moved "${activeJob.title}" to ${channelPresets[next]?.label || next}${moved ? ` · ${moved} pending upload${moved === 1 ? "" : "s"} re-routed` : ""}.`,
        "ok",
      );
    } catch (error) {
      notify(String(error), "err");
    } finally {
      setBusyAction("");
    }
  };

  const jobChannelSelect = (
    <select
      aria-label="Job channel"
      value={activeJob?.channel_id || channelId}
      onChange={(e) => void handleAssignJobChannel(e.target.value as ChannelId)}
      disabled={
        !activeJob || Boolean(activeJob.published) || activeJob.status === "published" || busyAction !== ""
      }
      style={{ width: "auto", minWidth: 150 }}
      title="Move this job and its pending uploads to another channel"
    >
      {(["chupchaap", "deadlock", "clipper"] as ChannelId[]).map((cid) => (
        <option key={cid} value={cid}>
          {channelPresets[cid]?.label || cid}
        </option>
      ))}
    </select>
  );

  const handleInstagramPublish = async () => {
    const jobId = activeJob?.id || studioJobId;
    if (!jobId || !hasFinalVideo) {
      notify("Render the video in Layer 03 before publishing an Instagram Reel.", "err");
      return;
    }
    if (igPublishMode === "schedule" && !igScheduledAt) {
      notify("Choose an IST date and time for the scheduled Reel.", "err");
      return;
    }
    setBusyAction("instagram_publish");
    try {
      const caption = igPublishCaption ?? buildInstagramCaption(igFirstLine, igCaption, igHashtags, igReelsFirstLine, igReelsCaption, igReelsHashtags);
      const result =
        igPublishMode === "now"
          ? await api.instagramPublishNow({ job_id: jobId, caption, channel_id: channelId })
          : await api.instagramSchedule({
              job_id: jobId,
              caption,
              channel_id: channelId,
              scheduled_at: igScheduledAt,
            });
      setInstagramQueue((items) => [result.item, ...items.filter((item) => item.id !== result.item.id)]);
      setInstagramQueueError("");
      notify(
        igPublishMode === "now" ? "Instagram Reel queued for publishing." : "Instagram Reel scheduled.",
        "ok",
      );
    } catch (error) {
      notify(String(error), "err");
    } finally {
      setBusyAction("");
    }
  };

  const handleCancelInstagramPost = async (postId: string) => {
    try {
      await api.instagramCancel(postId);
      setInstagramQueue((items) => items.filter((item) => item.id !== postId));
      notify("Scheduled Instagram Reel cancelled.", "ok");
    } catch (error) {
      notify(String(error), "err");
    }
  };

  const copyText = async (key: string, value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      notify(`Copied ${label} to clipboard.`, "ok");
      setTimeout(() => setCopiedKey((prev) => (prev === key ? "" : prev)), 1800);
    } catch {
      notify("Clipboard copy failed — select and copy manually.", "err");
    }
  };

  // --- Run All 5 Layers (Auto)
  const handleRunAll = async () => {
    if (!topic.trim() && scenes.length === 0) {
      notify("Write an episode topic first.", "err");
      return;
    }
    requestDesktopNotificationPermission();
    setBusyAction("run_all");
    try {
      const payloadScript =
        scenes.length > 0
          ? { title: scriptTitle || topic || "Untitled Short", thumbnail_text: thumbnailText, scenes }
          : undefined;
      if (studioJobId && activeJob && activeJob.status !== "running" && activeJob.status !== "queued") {
        const { job } = await api.runJob(studioJobId, {
          channel_id: channelId,
          topic: topic.trim() || scriptTitle || activeJob.title,
          duration,
          scenes: Math.max(4, scenes.length || sceneCount),
          lang,
          aspect: aspectRatio,
          aspect_ratio: aspectRatio,
          chosen_hook: chosenHook, script_style: scriptStyle, cta_template: ctaTemplate,
          skill_ids: activeSkills,
          render_mode: showRemoteGpu ? renderMode : "auto",
          visual_render_mode: visualRenderMode,
          strict_gpu: showRemoteGpu ? strictGpu : undefined,
          quality,
          tts_engine: ttsEngine,
          script: payloadScript,
          notes,
          caption_config: caption,
        });
        onLaunched(job);
        notify(`Running all 5 layers for "${job.title}" (${quality.toUpperCase()}).`, "ok");
      } else {
        const { job } = await api.createJob({
          channel_id: channelId,
          topic: topic.trim() || scriptTitle || "Untitled Short",
          duration,
          scenes: Math.max(4, scenes.length || sceneCount),
          lang,
          aspect: aspectRatio, aspect_ratio: aspectRatio,
          chosen_hook: chosenHook, script_style: scriptStyle, cta_template: ctaTemplate,
          skill_ids: activeSkills,
          render_mode: showRemoteGpu ? renderMode : "auto",
          visual_render_mode: visualRenderMode,
          strict_gpu: showRemoteGpu ? strictGpu : undefined,
          quality,
          tts_engine: ttsEngine,
          script: payloadScript,
          notes,
          caption_config: caption,
          run: true,
        });
        setStudioJobId(job.id);
        onLaunched(job);
        notify(`Queued all 5 layers for "${job.title}" (${quality.toUpperCase()}).`, "ok");
      }
      setScenesDirty(false);
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setBusyAction("");
    }
  };

  const isRunning = activeJob?.status === "running" || activeJob?.status === "queued";
  const fullIgCaption = buildInstagramCaption(igFirstLine, igCaption, igHashtags, igReelsFirstLine, igReelsCaption, igReelsHashtags);

  const resolvedThumbUrl = thumbUrl || activeJob?.thumbnail_url || "";
  const outputVideoUrl = customVideoUrl || stitchResultUrl || (activeJob?.has_video ? activeJob.video_url || "" : "");

  return (
    <div>
      {/* Studio Topbar */}
      <div className="studio-topbar">
        <div className="row" style={{ flexWrap: "wrap", gap: 10 }}>
          {activeChannel === "all" ? (
            <select
              aria-label="Creation Channel"
              style={{ width: "auto", minWidth: 155 }}
              value={channelId}
              onChange={(e) => {
                const next = e.target.value as ChannelId;
                setChannelId(next);
                if (!studioJobId) applyChannelDefaults(next);
              }}
            >
              {(["chupchaap", "deadlock", "clipper"] as ChannelId[]).map((cid) => (
                <option key={cid} value={cid}>
                  Channel: {channelPresets[cid]?.label || cid}
                </option>
              ))}
            </select>
          ) : (
            <Pill tone="accent">{channelPresets[channelId]?.label || channelId}</Pill>
          )}
          <select
            style={{ width: "auto", minWidth: 220, maxWidth: 320 }}
            value={studioJobId}
            onChange={(e) => {
              const id = e.target.value;
              if (!id) {
                resetDraft();
                return;
              }
              const found = jobs.find((j) => j.id === id);
              if (found) loadJobIntoStudio(found);
            }}
          >
            <option value="">+ New Episode Draft</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                [{j.status.toUpperCase()}] {j.title.slice(0, 44)}
              </option>
            ))}
          </select>
          <Btn variant="ghost" sm onClick={resetDraft} disabled={isRunning}>
            New Draft
          </Btn>
          {activeJob && (
            <Pill tone={statusClass(activeJob.status)}>
              <Dot state={statusClass(activeJob.status)} />
              {activeJob.status.toUpperCase()} · {activeJob.stage}
            </Pill>
          )}
          <button
            type="button"
            className="pill accent"
            onClick={() => {
              setFarmOpen(true);
              void refreshFarm();
            }}
            title="Open the multi-VM render farm board"
            style={{ cursor: "pointer" }}
          >
            {farmSummary(farmSnapshot).label}
          </button>
          <button
            type="button"
            className="pill accent"
            onClick={() => {
              setRenderQueueOpen((o) => !o);
              void refreshRenderQueue();
            }}
            title="Background render queue (colab/local lanes) — visible from every job"
            style={{ cursor: "pointer" }}
          >
            {renderQueueRunningCount > 0 || renderQueueQueuedCount > 0
              ? `Queue: ${renderQueueRunningCount} running · ${renderQueueQueuedCount} queued`
              : "Render Queue"}
          </button>
        </div>

        <div className="row" style={{ flexWrap: "wrap", gap: 10 }}>
          <div className="toggle" role="tablist" aria-label="Render Engine">
            <button type="button" className={engineMode === "remotion3d" ? "active" : ""} onClick={() => setEngineMode("remotion3d")}>
              3D Cartoon (Remotion)
            </button>
            <button type="button" className={engineMode === "celanime" ? "active" : ""} onClick={() => setEngineMode("celanime")}>
              Cel-Anime (Valmiki Ramayan)
            </button>
          </div>
          <div className="toggle" role="tablist" aria-label="Studio Mode">
            <button
              type="button"
              className={studioMode === "stepper" ? "active" : ""}
              onClick={() => setStudioMode("stepper")}
            >
              Interactive 5-Layer Stepper
            </button>
            <button
              type="button"
              className={studioMode === "auto" ? "active" : ""}
              onClick={() => setStudioMode("auto")}
            >
              1-Click Auto Pipeline
            </button>
          </div>
          <div className="toggle">
            <button className={quality === "draft" ? "active" : ""} onClick={() => setQuality("draft")}>
              Draft · 0.5x
            </button>
            <button className={quality === "hd" ? "active" : ""} onClick={() => setQuality("hd")}>
              HD · 1.0x
            </button>
          </div>
          {studioMode === "stepper" && (
            <Btn variant="primary" onClick={handleRunAll} disabled={busyAction !== "" || isRunning}>
              {busyAction === "run_all" || isRunning ? <Spinner /> : "Run All 5 Layers (Auto)"}
            </Btn>
          )}
        </div>
      </div>

      {engineMode === "celanime" ? (
        <div className="focus-container" style={{ display: "grid", gap: "var(--sp-4)" }}>
          <Card title="Cel-Anime (Valmiki Ramayan)" sub="Kaand & Episode preset">
            <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
              <select value={celEpisodeId} onChange={(e) => setCelEpisodeId(e.target.value)} style={{ minWidth: 260 }}>
                {celKaands.flatMap((k) => k.episodes.map((ep) => (
                  <option key={ep.id} value={ep.id}>{k.kaand} Kaand — {ep.title}</option>
                )))}
              </select>
              <select value={aspectRatio} onChange={(e) => handleSetAspectRatio(e.target.value as AspectRatio)} style={{ minWidth: 140 }}>
                {ASPECT_OPTIONS.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
              </select>
            </div>
          </Card>
          <Card title="Shot Strip">
            <div style={{ display: "grid", gap: 8 }}>
              {celShots.map((sh, i) => (
                <div key={sh.id} className="row" style={{ gap: 8, alignItems: "center" }}>
                  <span style={{ width: 28 }}>{i + 1}</span>
                  <span style={{ flex: 1, fontSize: 13 }}>{sh.prompt}</span>
                  {sh.preview_url && <img src={sh.preview_url} alt="" style={{ width: 48, height: 48, objectFit: "cover" }} />}
                  <input type="file" accept="image/*" onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    const jid = ensureCelJobId();
                    try {
                      const uploaded = await api.celAnimeUploadShotFrame(jid, i + 1, f);
                      const next = celShots.map((s, idx) => idx === i ? { ...s, frame_path: uploaded.path, preview_url: URL.createObjectURL(f) } : s);
                      setCelShots(next);
                      await api.celAnimeUploadShots(jid, next.map(({ id, prompt, frame_path }) => ({ id, prompt, frame_path })));
                    } catch (err) {
                      notify(String(err), "err");
                    }
                  }} />
                </div>
              ))}
            </div>
          </Card>
          <Card title="Render">
            <div className="row" style={{ gap: 10 }}>
              <Btn variant="primary" disabled={celBusy} onClick={async () => {
                setCelBusy(true);
                setCelStatus("Queued");
                setCelResult(null);
                const jid = ensureCelJobId();
                try {
                  const shotsPayload = celShots.map(({ id, prompt, frame_path }) => ({ id, prompt, frame_path }));
                  await api.celAnimeUploadShots(jid, shotsPayload);
                  await api.celAnimeRender(jid, { shots: shotsPayload, aspect: aspectRatio });
                  let done = false;
                  while (!done) {
                    await new Promise((r) => setTimeout(r, 400));
                    const st = await api.celAnimeStatus(jid);
                    setCelStatus(st.stage || st.status);
                    if (st.status === "done" || st.status === "error" || st.status === "unknown") { 
                      done = true; 
                      if (st.video_url && st.thumbnail_url) {
                        setCelResult({ final: st.video_url, thumbnail: st.thumbnail_url });
                      } else if (st.result) {
                        setCelResult(st.result);
                      }
                    }
                  }
                } catch (e) {
                  setCelStatus(String(e));
                } finally {
                  setCelBusy(false);
                }
              }}>
                {celBusy ? <Spinner /> : "Render Cel-Anime"}
              </Btn>
              <Pill>{celStatus}</Pill>
            </div>
            {celResult && (
              <div style={{ marginTop: 12, aspectRatio: aspectRatio === "16:9" ? "16/9" : aspectRatio === "1:1" ? "1/1" : "9/16", width: "100%", maxWidth: 360 }}>
                <video src={celResult.final} controls style={{ width: "100%" }} />
                <img src={celResult.thumbnail} alt="thumbnail" style={{ width: "100%", marginTop: 8 }} />
              </div>
            )}
          </Card>
        </div>
      ) : studioMode === "auto" ? (

        <div className="focus-container" style={{ display: "grid", gap: "var(--sp-4)" }}>
          <Card
            title="1-Click Automated Shorts Pipeline"
            sub={`Active Channel: ${channelPresets[channelId]?.label || channelId} · Lang: ${lang.toUpperCase()} · Sequential CPU Queue (8GB-safe)`}
            right={
              <div className="row" style={{ gap: 8 }}>
                <Pill tone="accent">{channelPresets[channelId]?.label || channelId}</Pill>
                <Pill tone="ok">{"<= 7s Scenes · Zero Slop"}</Pill>
              </div>
            }
          >
            <div className="grid-2" style={{ gap: 16, alignItems: "start" }}>
              <div>
                <Field
                  label={`Topics / Prompts (${parsedBatchTopics.length}/10 queued · 1 per line)`}
                >
                  <textarea
                    rows={6}
                    value={batchTopicsText}
                    onChange={(e) => setBatchTopicsText(e.target.value)}
                    placeholder={
                      "Why Indian office managers schedule 5pm Friday meetings\nBunty ne client call pe mic mute karna bhool gaya\n3 hidden CSS tricks nobody uses in 2026"
                    }
                  />
                </Field>
                <div className="row" style={{ gap: 12, marginTop: 10, flexWrap: "wrap" }}>
                  <label className="row" style={{ gap: 6, fontSize: 13, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={autoSnapToBeat}
                      onChange={(e) => setAutoSnapToBeat(e.target.checked)}
                      style={{ width: "auto" }}
                    />
                    Snap Cuts to Music Beats
                  </label>
                  <label className="row" style={{ gap: 6, fontSize: 13, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={autoProceduralSfx}
                      onChange={(e) => setAutoProceduralSfx(e.target.checked)}
                      style={{ width: "auto" }}
                    />
                    Procedural SFX
                  </label>
                  <label className="row" style={{ gap: 6, fontSize: 13, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={autoSeoPack}
                      onChange={(e) => setAutoSeoPack(e.target.checked)}
                      style={{ width: "auto" }}
                    />
                    Generate IG + YT SEO Pack
                  </label>
                </div>
              </div>

              <div style={{ display: "grid", gap: 12 }}>
                <div className="grid-2" style={{ gap: 10 }}>
                  <Field label="Voice Engine (Channel Voices)">
                    <select
                      value={autoVoiceEngine}
                      onChange={(e) => setAutoVoiceEngine(e.target.value as "edge_tts" | "elevenlabs" | "sarvam" | "google_ai_studio")}
                    >
                      <option value="google_ai_studio">Google AI Studio (Gemini TTS)</option>
                      <option value="elevenlabs">ElevenLabs (Expressive Cast)</option>
                      <option value="sarvam">Sarvam AI (Bulbul)</option>
                      <option value="edge_tts">Edge TTS (Fast, Free)</option>
                    </select>
                  </Field>
                  <Field label="Caption Animation Preset">
                    <select
                      value={autoCaptionAnim}
                      onChange={(e) => setAutoCaptionAnim(e.target.value as "pop" | "box" | "fill" | "none")}
                    >
                      <option value="pop">Pop (Bold Bounce)</option>
                      <option value="box">Box (Dark Pill)</option>
                      <option value="fill">Fill (Karaoke Word Highlight)</option>
                      <option value="none">None (Clean Minimal)</option>
                    </select>
                  </Field>
                </div>

                  <Field label="PeakCut Burned-in Caption Font (11 Built-in Fonts)">
                    <select
                      value={autoCaptionFont}
                      onChange={(e) => setAutoCaptionFont(e.target.value)}
                      style={{ fontFamily: captionFontStack(autoCaptionFont) }}
                    >
                      {FONT_FAMILIES.map((f) => (
                        <option key={f} value={f} style={{ fontFamily: captionFontStack(f) }}>
                          {f}
                        </option>
                      ))}
                    </select>
                  </Field>

                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: 10,
                    background: "var(--muted)",
                    border: "1px solid var(--line)",
                    fontSize: 12,
                    color: "var(--dim)",
                  }}
                >
                    Channel Voice Roster:{" "}
                    {Object.entries(channelPresets[channelId]?.default_voices || {})
                      .map(([role, v]) => `${role}=${String(v).slice(0, 12)}`)
                      .join(" · ") || "Default channel voices"}{" "}
                    · Runs <strong>≤7s</strong> guard, Whisper word sync,{" "}
                    <code>animation-director</code> SFX/QA, and 30fps Remotion render sequentially.
                  </div>

                <div className="row" style={{ justifyContent: "flex-end", gap: 10 }}>
                  <Btn
                    variant="primary"
                    onClick={handleLaunchAutoBatch}
                    disabled={busyAction === "auto_batch" || parsedBatchTopics.length === 0}
                  >
                    {busyAction === "auto_batch" ? (
                      <Spinner />
                    ) : (
                      `Launch 1-Click Pipeline (${parsedBatchTopics.length || 1} Short${parsedBatchTopics.length === 1 ? "" : "s"})`
                    )}
                  </Btn>
                </div>
              </div>
            </div>
          </Card>

          {batchStatus && (
            <Card
              title={`Batch Queue · ${batchStatus.done}/${batchStatus.total} Ready`}
              sub={`Batch ID: ${batchStatus.batch_id} · Running/Queued: ${batchStatus.running} · Failed: ${batchStatus.failed}`}
              right={
                <Btn
                  variant="ghost"
                  sm
                  onClick={() => api.batchStatus(batchStatus.batch_id).then(setBatchStatus).catch(() => {})}
                >
                  Refresh Queue
                </Btn>
              }
            >
              <div style={{ display: "grid", gap: 10 }}>
                {batchStatus.jobs.map((bj, idx) => (
                  <div
                    key={bj.id}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "1fr auto",
                      gap: 12,
                      padding: 12,
                      borderRadius: 10,
                      border: "1px solid var(--line)",
                      background: "var(--muted)",
                      alignItems: "center",
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div className="row" style={{ gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
                        <strong style={{ fontSize: 13.5 }}>
                          #{idx + 1} · {bj.title}
                        </strong>
                        <Pill tone={statusClass(bj.status)}>{bj.status.toUpperCase()}</Pill>
                        {bj.qa && (
                          <Pill tone={bj.qa.ok ? "ok" : "warn"}>
                            {bj.qa.ok ? "QA Pass" : `QA ${bj.qa.warnings.length + bj.qa.shot_warnings.length} warn`}
                          </Pill>
                        )}
                      </div>
                      <Bar
                        value={bj.progress || 0}
                        label={`${Math.round((bj.progress || 0) * 100)}% · ${bj.stage}`}
                      />
                      {bj.error && (
                        <div style={{ marginTop: 4, fontSize: 11.5, color: "var(--bad)" }}>{bj.error}</div>
                      )}
                    </div>
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                      {bj.has_video && (
                        <>
                          <Btn variant="ghost" sm onClick={() => onOpenEditor(bj.id)}>
                            Open in Frame Editor
                          </Btn>
                          <Btn variant="primary" sm onClick={() => setPublishModalJob(bj)}>
                            Publish
                          </Btn>
                          <a
                            className="btn ghost sm"
                            href={`/api/jobs/${bj.id}/video?download=1`}
                            download
                          >
                            Download
                          </a>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      ) : (
        <>

      {/* Live pipeline progress banner when Auto run or Layer 3 render is active */}
      {activeJob && (isRunning || activeJob.status === "error") && (
        <Card
          title={activeJob.title}
          sub={activeJob.stage}
          right={<Pill tone={statusClass(activeJob.status)}>{activeJob.status.toUpperCase()}</Pill>}
          style={{ marginBottom: 14 }}
        >
          <Bar
            value={activeJob.progress || 0}
            label={activeJob.stage && activeJob.stage.includes("Rendered")
              ? `${Math.round((activeJob.progress || 0) * 100)}% · ${activeJob.stage}`
              : `${Math.round((activeJob.progress || 0) * 100)}% · ${(activeJob.options?.quality || quality).toUpperCase()} · ${
                  activeJob.options?.render_mode || renderMode
                }`}
          />
          <div style={{ marginTop: 12 }}>
            <LayerRail layers={activeJob.layers || {}} />
          </div>
          {activeJob.error && (
            <pre style={{ marginTop: 10, color: "var(--bad)", fontSize: 11.5, whiteSpace: "pre-wrap" }}>
              {activeJob.error}
            </pre>
          )}
        </Card>
      )}

      {/* 5-Layer Interactive Stepper Rail */}
      <div className="stepper-rail" role="tablist" aria-label="5-Layer Production Stepper">
        {STEPS.map((st) => {
          const layerStatus = activeJob?.layers?.[st.layerKey]?.status || "pending";
          const localDone =
            (st.num === 1 && scenes.length > 0) ||
            (st.num === 2 && (voiceovers.length > 0 || isCustomVo)) ||
            (st.num === 3 && Boolean(hasFinalVideo || blueprint?.shots?.length)) ||
            (st.num === 4 && Boolean(resolvedThumbUrl || activeJob?.has_video)) ||
            (st.num === 5 && Boolean(ytTitle || igFirstLine));
          const effectiveStatus = layerStatus !== "pending" ? layerStatus : localDone ? "done" : "pending";
          const isActive = step === st.num;
          const summary =
            st.num === 1
              ? scenes.length > 0
                ? `${scenes.length} scenes${effectiveStatus === "done" ? " ✓" : ""}`
                : "Draft topic"
              : st.num === 2
                ? isCustomVo
                  ? "Custom VO ✓"
                  : voiceovers.length > 0
                    ? `${voiceEngine || ttsEngine} · ${fmtTime(voiceDuration)}`
                    : "Not voiced"
                : st.num === 3
                  ? blueprint?.shots?.length
                    ? `${blueprint.shots.length} shots`
                    : "Pending"
                  : st.num === 4
                    ? activeJob?.has_video
                      ? `${quality.toUpperCase()} ✓`
                      : quality.toUpperCase()
                    : ytTitle || igFirstLine
                      ? "SEO Ready ✓"
                      : "SEO";
          return (
            <button
              key={st.num}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`stepper-btn ${isActive ? "active" : ""} ${effectiveStatus === "done" ? "done" : ""} ${
                effectiveStatus === "error" ? "error" : ""
              }`}
              onClick={() => setStep(st.num)}
            >
              <span className="stepper-badge">
                {effectiveStatus === "done" && !isActive ? "✓" : effectiveStatus === "running" ? "…" : st.code}
              </span>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="stepper-code">Layer {st.code}</div>
                <div className="stepper-label">{st.title}</div>
                <div className="stepper-summary">{summary}</div>
              </div>
            </button>
          );
        })}
      </div>

      {/* ============================================================ LAYER 01 */}
      {step === 1 && (
        <div>
          <Card
            className="hero"
            title="Layer 01 · Story & Viral Hooks"
            sub={
              storyMode === "topic"
                ? "Brainstorm 8 scroll-stopping hooks, generate the storyboard with active skills, and edit every scene inline before voicing."
                : "Paste your own refined script (with optional verbal & on-screen text hooks) to split it verbatim into storyboard beats."
            }
            right={
              <div className="toggle" role="tablist" aria-label="Layer 01 Script Mode">
                <button
                  type="button"
                  className={storyMode === "topic" ? "active" : ""}
                  onClick={() => setStoryMode("topic")}
                >
                  AI Write from Topic
                </button>
                <button
                  type="button"
                  className={storyMode === "paste" ? "active" : ""}
                  onClick={() => setStoryMode("paste")}
                >
                  Paste My Script
                </button>
              </div>
            }
          >
            {/* 👇 PASTE PLAYLIST PRESET BAR HERE 👇 */}
            <div
              style={{
                marginBottom: 14,
                padding: "10px 12px",
                borderRadius: 10,
                background: "var(--muted)",
                border: "1px solid var(--line)",
              }}
            >
              <div className="row-between" style={{ marginBottom: 8 }}>
                <span className="tiny" style={{ fontWeight: 700, letterSpacing: 0.8 }}>
                  PLAYLIST PRESETS
                </span>
                <span className="tiny">Auto-selects engine, default 3D set & pacing</span>
              </div>
              <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
                {PLAYLIST_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`chip ${activePlaylist === preset.id ? "selected active" : ""}`}
                    onClick={() => applyPlaylistPreset(preset.id)}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
            {storyMode === "topic" ? (
              <>
                <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                  <Btn variant="ghost" sm onClick={handleScoredHooks} disabled={busyAction !== "" || isRunning}>
                    {busyAction === "scored_hooks" ? <Spinner /> : "5 Hooks"}
                  </Btn>
                  <Btn variant="ghost" sm onClick={handleHumanizeScore} disabled={busyAction !== "" || isRunning}>
                    {busyAction === "humanize" ? <Spinner /> : "Humanize Score"}
                  </Btn>
                  {humanizeResult && <Pill tone={humanizeResult.score >= 80 ? "ok" : "warn"}>{humanizeResult.score}/100</Pill>}
                  {scoredHooks.length > 0 && <Pill tone="accent">{scoredHooks.length} scored hooks</Pill>}
                </div>
                <Field label="Episode topic / story idea">
                  <textarea
                    rows={3}
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder="Bunty corrects his boss in front of the whole office — Law 1: Never Outshine the Master"
                  />
                </Field>

                <div className="grid-3">
                  <Field label="Language">
                    <select value={lang} onChange={(e) => setLang(e.target.value)}>
                      <option value="hinglish">Hinglish</option>
                      <option value="en">English</option>
                      <option value="hi">Hindi (Devanagari)</option>
                    </select>
                  </Field>
                  <Field label={`Target duration · ${duration}s`}>
                    <input
                      type="range"
                      min={15}
                      max={90}
                      step={5}
                      value={duration}
                      onChange={(e) => setDuration(Number(e.target.value))}
                    />
                  </Field>
                  <Field label={`Target scenes · ${sceneCount}`}>
                    <input
                      type="range"
                      min={4}
                      max={14}
                      value={sceneCount}
                      onChange={(e) => setSceneCount(Number(e.target.value))}
                    />
                  </Field>
                </div>

                <Field label="Creator notes (optional)">
                  <input
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Keep comedy sharp, twist ending in the boss cabin"
                  />
                </Field>
              </>
            ) : (
              <>
                <div className="grid-3">
                  <Field label="Verbal Hook (optional)" hint="Opening spoken line if not already first">
                    <input
                      value={verbalHook}
                      onChange={(e) => setVerbalHook(e.target.value)}
                      placeholder="Monday subah Bunty ne galat Excel sheet khol di..."
                    />
                  </Field>
                  <Field label="On-Screen Text Hook / Banner (optional)" hint="2–5 punchy words for thumbnail & banner">
                    <input
                      value={textHook}
                      onChange={(e) => setTextHook(e.target.value)}
                      placeholder="BUNTY KA EXCEL TRAP"
                    />
                  </Field>
                  <Field label="Script Language">
                    <select value={lang} onChange={(e) => setLang(e.target.value)}>
                      <option value="hinglish">Hinglish</option>
                      <option value="en">English</option>
                      <option value="hi">Hindi (Devanagari)</option>
                    </select>
                  </Field>
                </div>

                <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                  <Btn variant="ghost" sm onClick={handleScoredHooks} disabled={busyAction !== "" || isRunning}>
                    {busyAction === "scored_hooks" ? <Spinner /> : "5 Hooks"}
                  </Btn>
                  <Btn variant="ghost" sm onClick={handleHumanizeScore} disabled={busyAction !== "" || isRunning}>
                    {busyAction === "humanize" ? <Spinner /> : "Humanize Score"}
                  </Btn>
                  {humanizeResult && <Pill tone={humanizeResult.score >= 80 ? "ok" : "warn"}>{humanizeResult.score}/100</Pill>}
                  {scoredHooks.length > 0 && <Pill tone="accent">{scoredHooks.length} scored hooks</Pill>}
                </div>

                <Field
                  label="Paste Your Refined Script"
                  hint="Supports plain paragraphs or Narrator: / Boss: / Bunty: / Coworker: lines — kept 100% verbatim."
                >
                  <textarea
                    rows={7}
                    value={rawScript}
                    onChange={(e) => setRawScript(e.target.value)}
                    placeholder={
                      "Narrator: Monday subah Bunty ne galat Excel sheet screen-share kar di.\nBoss: Bunty! Pure client call pe meri beizzati karwa raha hai kya?!\nBunty: Sorry sir, lagta hai Rahul wali file khul gayi.\nNarrator: Boss ko laga Bunty phans gaya... par trap Rahul ke liye tha."
                    }
                  />
                </Field>
              </>
            )}

            <div className="grid-3" style={{ marginBottom: 12 }}>
              <Field label="Script Style" hint="Structural rules injected into Layer 01 generation">
                <select
                  value={scriptStyle}
                  onChange={(e) => setScriptStyle(normalizeScriptStyle(e.target.value, channelId))}
                  aria-label="Script Style"
                >
                  {SCRIPT_STYLE_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Custom CTA" hint="{next_num} resolves to episode number + 1 (e.g. Law 8 → Law 9)">
                <input
                  value={ctaTemplate}
                  onChange={(e) => setCtaTemplate(e.target.value)}
                  placeholder="Law {next_num} ke liye follow karo... chupchaap!"
                  aria-label="Custom CTA Template"
                />
              </Field>
              <Field label="Spoken Script" hint="Layer 01 stays Romanized Hinglish; Devanagari only in Layer 02 TTS card">
                <div className="row" style={{ alignItems: "center", minHeight: 34 }}>
                  <Pill tone="ok">Romanized Hinglish · ON</Pill>
                </div>
              </Field>
            </div>

            <div style={{ marginBottom: 16 }}>
              <div className="row-between" style={{ marginBottom: 10, flexWrap: "wrap", gap: 8 }}>
                <div className="row" style={{ gap: 8, alignItems: "center" }}>
                  <span className="field" style={{ margin: 0 }}>
                    Active composable skills · {activeSkills.length}
                  </span>
                  <Pill tone="ok">Core: Animation Director Active</Pill>
                </div>
                <span className="tiny">Applies to Story, 3D Director & Publish Pack</span>
              </div>

              {/* 1. Visual 9:16 Animation Engine Cards */}
              <div style={{ marginBottom: 14 }}>
                <div className="tiny" style={{ marginBottom: 8, letterSpacing: 0.8 }}>
                  ANIMATION ENGINES
                </div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))",
                    gap: 10,
                  }}
                >
                  {ENGINE_CARDS.map((eng) => (
                    <EnginePreviewCard
                      key={eng.id}
                      engine={eng}
                      selected={
                        normKey(activeEngineId) === normKey(eng.id) ||
                        eng.aliases.some((a) => normKey(a) === normKey(activeEngineId))
                      }
                      onSelect={() => selectEngine(eng.id)}
                    />
                  ))}
                </div>
              </div>

              {/* 2. Core Publishing Agents (Default ON) */}
              {(() => {
                const publishingSkills = skills.filter(
                  (sk) =>
                    (sk.category === "instagram" || sk.category === "youtube") &&
                    !EXCLUDED_ENGINE_KEYS.has(normKey(sk.id)) &&
                    !EXCLUDED_ENGINE_KEYS.has(normKey(sk.name)),
                );
                const isSecondary = (sk: SkillItem) =>
                  SECONDARY_AGENT_NAMES.includes(sk.name.toLowerCase()) ||
                  SECONDARY_AGENT_IDS.includes(normKey(sk.id));

                const coreAgents = publishingSkills.filter((sk) => !isSecondary(sk));
                const secondaryAgents = publishingSkills.filter(isSecondary);

                return (
                  <div style={{ display: "grid", gap: 10 }}>
                    <div>
                      <div className="tiny" style={{ marginBottom: 6, letterSpacing: 0.8 }}>
                        INSTAGRAM & YOUTUBE AGENTS (CORE)
                      </div>
                      <div className="row" style={{ flexWrap: "wrap", gap: 7 }}>
                        {coreAgents.map((sk) => (
                          <button
                            key={sk.id}
                            type="button"
                            className={`chip ${activeSkills.includes(sk.id) ? "selected" : ""}`}
                            onClick={() => toggleSkill(sk.id)}
                            title={sk.desc}
                          >
                            {sk.name}
                          </button>
                        ))}
                      </div>
                    </div>

                    {secondaryAgents.length > 0 && (
                      <div>
                        <button
                          type="button"
                          className="btn btn-sm btn-ghost"
                          onClick={() => setShowMoreAgents((v) => !v)}
                          style={{ paddingLeft: 0 }}
                        >
                          {showMoreAgents ? "More Publishing Agents ▴" : "More Publishing Agents ▾"} (
                          {secondaryAgents.filter((sk) => activeSkills.includes(sk.id)).length}/{secondaryAgents.length})
                        </button>
                        {showMoreAgents && (
                          <div className="row" style={{ flexWrap: "wrap", gap: 7, marginTop: 6 }}>
                            {secondaryAgents.map((sk) => (
                              <button
                                key={sk.id}
                                type="button"
                                className={`chip ${activeSkills.includes(sk.id) ? "selected" : ""}`}
                                onClick={() => toggleSkill(sk.id)}
                                title={sk.desc}
                              >
                                {sk.name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>

            {storyMode === "topic" ? (
              <div className="row" style={{ flexWrap: "wrap", gap: 10 }}>
                <Btn variant="ghost" onClick={handleGenerateHooks} disabled={busyAction !== "" || isRunning}>
                  {busyAction === "hooks" ? <Spinner /> : "Generate 8 Hooks"}
                </Btn>
                <Btn variant="primary" onClick={handleWriteStoryboard} disabled={busyAction !== "" || isRunning}>
                  {busyAction === "script" ? <Spinner /> : "Write Storyboard"}
                </Btn>
                {chosenHook && (
                  <Pill tone="accent">Hook locked: {chosenHook.slice(0, 48)}{chosenHook.length > 48 ? "…" : ""}</Pill>
                )}
              </div>
            ) : (
              <div className="row" style={{ flexWrap: "wrap", gap: 10 }}>
                <Btn variant="primary" onClick={handleParseRawScript} disabled={busyAction !== "" || isRunning}>
                  {busyAction === "parse_raw" ? <Spinner /> : "Break Into Storyboard →"}
                </Btn>
                <span className="tiny">Splits your script verbatim into scenes without rewriting dialogue.</span>
              </div>
            )}
          </Card>

          {storyMode === "topic" && hooks.length > 0 && (
            <Card
              title={`8 Viral Hooks · Click one to lock for Scene 1`}
              right={
                chosenHook && (
                  <Btn variant="ghost" sm onClick={() => setChosenHook("")}>
                    Clear Selection
                  </Btn>
                )
              }
            >
              <div className="hook-grid">
                {hooks.map((h, i) => {
                  const selected = chosenHook === h.hook;
                  return (
                    <button
                      key={i}
                      type="button"
                      className={`hook-card ${selected ? "selected" : ""}`}
                      onClick={() => setChosenHook(selected ? "" : h.hook)}
                    >
                      <div className="row-between">
                        <Pill tone={selected ? "accent" : undefined}>{h.angle || `Hook ${i + 1}`}</Pill>
                        <Pill tone={h.score >= 88 ? "ok" : "warn"}>{h.score || 85}/100</Pill>
                      </div>
                      <div style={{ fontWeight: 700, fontSize: 13.5, color: "var(--text)" }}>{h.hook}</div>
                      {h.visual_hook && <div className="tiny">Visual: {h.visual_hook}</div>}
                      {h.why_it_works && <div className="tiny">{h.why_it_works}</div>}
                    </button>
                  );
                })}
              </div>
            </Card>
          )}

          {showScoredHooks && scoredHooks.length > 0 && (
            <Card title="5 Scored Hooks · Click one to lock as Beat #1">
              <div className="hook-grid">
                {scoredHooks.map((h, i) => {
                  const text = h.hook || h.text || "";
                  const selected = chosenHook === text;
                  const ss = h.scores?.scroll_stop ?? h.scroll_stop ?? 0;
                  const clarity = h.scores?.three_second_clarity ?? h.three_second_clarity ?? 0;
                  const punch = h.scores?.spoken_punch ?? h.spoken_punch ?? 0;
                  return (
                    <button
                      key={`${h.formula_id || h.formula || i}`}
                      type="button"
                      className={`hook-card ${selected ? "selected" : ""}`}
                      onClick={() => lockScoredHook(h)}
                    >
                      <div className="row-between">
                        <Pill tone={selected ? "accent" : undefined}>{h.formula || h.angle || `Hook ${i + 1}`}</Pill>
                        <Pill tone={h.score >= 8 ? "ok" : h.score >= 6 ? "warn" : undefined}>{h.score}/10</Pill>
                      </div>
                      <div style={{ fontWeight: 700, fontSize: 13.5, color: "var(--text)" }}>{text}</div>
                      <div className="tiny">
                        Scroll-Stop {ss}/4 · 3-Second Clarity {clarity}/3 · Spoken Punch {punch}/3
                      </div>
                      {h.why_it_works && <div className="tiny">{h.why_it_works}</div>}
                    </button>
                  );
                })}
              </div>
            </Card>
          )}

          {showHumanize && humanizeResult && (
            <Card
              title="Humanize Score"
              right={<Pill tone={humanizeResult.score >= 80 ? "ok" : "warn"}>{humanizeResult.score}/100</Pill>}
            >
              <div className="grid-2" style={{ marginBottom: 12 }}>
                {(humanizeResult.checks || []).map((c) => (
                  <div key={c.id || c.key || c.label || c.name} className="row-between" style={{ gap: 8 }}>
                    <span className="tiny">{c.label || c.name || c.id || c.key}</span>
                    <Pill tone={c.score >= 16 ? "ok" : c.score >= 10 ? "warn" : "err"}>
                      {c.score}/{c.max_score || 20}
                    </Pill>
                    {(c.findings || []).length > 0 && <span className="tiny">{(c.findings || []).join(" ")}</span>}
                  </div>
                ))}
              </div>
              {(humanizeResult.flagged_details?.length ? humanizeResult.flagged_details.map((f) => f.text) : humanizeResult.flagged_lines || []).length > 0 && (
                <div style={{ marginBottom: 12 }}>
                  <div className="tiny" style={{ fontWeight: 700, marginBottom: 6 }}>Flagged lines</div>
                  {(humanizeResult.flagged_details?.length ? humanizeResult.flagged_details.map((f) => f.text) : humanizeResult.flagged_lines || []).map((line, i) => (
                    <div key={i} className="tiny" style={{ marginBottom: 4 }}>⚠ {line}</div>
                  ))}
                </div>
              )}
              {humanizeResult.humanized_script && (
                <div>
                  <div className="tiny" style={{ fontWeight: 700, marginBottom: 6 }}>Humanized script</div>
                  <textarea rows={6} readOnly value={humanizeResult.humanized_script} style={{ width: "100%", marginBottom: 10 }} />
                  <Btn variant="ok" sm onClick={applyHumanizedScript}>
                    Apply Humanized Script
                  </Btn>
                </div>
              )}
            </Card>
          )}

          <Card
            title={`Inline Storyboard Editor · ${scenes.length} scenes`}
            sub="Edit dialogue, speaker, expression, action, or duration inline. Add or delete scenes anytime."
            right={
              <div className="row" style={{ gap: 8 }}>
                {scenesDirty && <Pill tone="warn">Unsaved edits</Pill>}
                <Btn variant="ghost" sm onClick={addScene}>
                  + Add Scene
                </Btn>
                <Btn variant="ok" sm onClick={handleSaveStoryboard} disabled={busyAction !== "" || scenes.length === 0}>
                  {busyAction === "save_script" ? <Spinner /> : "Save Storyboard"}
                </Btn>
              </div>
            }
          >
            {scenes.length === 0 ? (
              <Empty>
                Click <strong>Write Storyboard</strong> above (or <strong>+ Add Scene</strong>) to populate the editable scene table.
              </Empty>
            ) : (
              <>
                <div className="grid-2" style={{ marginBottom: 12 }}>
                  <Field label="Episode Title">
                    <input
                      value={scriptTitle}
                      onChange={(e) => {
                        setScriptTitle(e.target.value);
                        setScenesDirty(true);
                      }}
                    />
                  </Field>
                  <Field label="Thumbnail Headline">
                    <input
                      value={thumbnailText}
                      onChange={(e) => {
                        setThumbnailText(e.target.value);
                        setThumbDirty(true);
                        setScenesDirty(true);
                      }}
                      placeholder="BUNTY NE BOSS KO SUDHAARA?!"
                    />
                  </Field>
                </div>

                <div className="scene-table-wrap">
                  <table className="scene-table">
                    <thead>
                      <tr>
                        <th style={{ width: 34 }}>#</th>
                        <th style={{ width: 140 }}>Chapter / Beat</th>
                        <th style={{ width: 70 }}>Light</th>
                        {isCartoon3DActive && <th style={{ width: 135 }}>3D Set</th>}
                        <th style={{ width: 115 }}>Speaker</th>
                        <th>Voiceover Line</th>
                        <th>Visual / Stage Direction</th>
                        <th style={{ width: 115 }}>Expression</th>
                        <th style={{ width: 100 }}>Action</th>
                        <th style={{ width: 100 }}>Dur (s)</th>
                        {isCartoon3DActive && (
                          <>
                            <th style={{ width: 200 }}>Visual Insert</th>
                            <th style={{ width: 200 }}>3D Scene Dir</th>
                          </>
                        )}
                        <th style={{ width: 120 }}></th>
                      </tr>
                    </thead>
                    <tbody>
                      {scenes.map((sc, idx) => (
                        <tr key={idx}>
                          <td className="tiny" style={{ paddingTop: 14, fontWeight: 700 }}>
                            {idx + 1}
                          </td>
                          <td>
                            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                              <select
                                value={CHAPTER_PRESETS.includes(sc.chapter as any) ? sc.chapter : "CUSTOM"}
                                onChange={(e) => {
                                  if (e.target.value === "CUSTOM") return;
                                  updateScene(idx, { chapter: e.target.value });
                                }}
                                style={{ fontSize: 12 }}
                              >
                                {CHAPTER_PRESETS.map((preset) => (
                                  <option key={preset} value={preset}>
                                    {preset}
                                  </option>
                                ))}
                                <option value="CUSTOM">Custom…</option>
                              </select>
                              <input
                                value={CHAPTER_PRESETS.includes(sc.chapter as any) ? "" : sc.chapter || ""}
                                onChange={(e) => updateScene(idx, { chapter: e.target.value })}
                                placeholder="Custom beat label…"
                                style={{ fontSize: 12, padding: "4px 6px" }}
                              />
                            </div>
                          </td>
                          <td>
                            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                              <button
                                type="button"
                                onClick={() => {
                                  const current = LIGHTING_OPTIONS.indexOf(sc.light as any);
                                  const next = LIGHTING_OPTIONS[(current + 1) % LIGHTING_OPTIONS.length];
                                  updateScene(idx, { light: next });
                                }}
                                style={{
                                  padding: "4px 8px",
                                  fontSize: 11,
                                  borderRadius: 6,
                                  border: "1px solid var(--line)",
                                  background: "var(--muted)",
                                  cursor: "pointer",
                                  minWidth: 70,
                                  textTransform: "capitalize",
                                }}
                                title="Click to cycle: day → golden → night"
                              >
                                {sc.light || "day"}
                              </button>
                              <select
                                value={sc.light || "day"}
                                onChange={(e) => updateScene(idx, { light: e.target.value })}
                                style={{ fontSize: 11, padding: "2px 6px", width: "auto" }}
                              >
                                {catalog.lighting_presets.map((l) => (
                                  <option key={l} value={l}>
                                    {l}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </td>
                          {isCartoon3DActive && (
                            <td>
                              <select
                                value={(sc as StoryboardScene & { setId?: string }).setId || defaultSet || "train-coach"}
                                onChange={(e) =>
                                  updateScene(idx, { setId: e.target.value } as Partial<StoryboardScene>)
                                }
                              >
                                {CARTOON_3D_SET_OPTIONS.map((opt) => (
                                  <option key={opt.id} value={opt.id}>
                                    {opt.label}
                                  </option>
                                ))}
                                {Object.keys(catalog.sets).map((sid) => (
                                  <option key={sid} value={sid}>
                                    {sid}
                                  </option>
                                ))}
                              </select>
                            </td>
                          )}
                          <td>
                            <select
                              value={sc.speaker || "narrator"}
                              onChange={(e) => updateScene(idx, { speaker: e.target.value })}
                            >
                              {sceneSpeakers.map((sp) => (
                                <option key={sp} value={sp}>
                                  {sp}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td>
                            <textarea
                              rows={2}
                              value={sc.voiceover || ""}
                              onChange={(e) => updateScene(idx, { voiceover: e.target.value })}
                              placeholder="Spoken dialogue line…"
                              data-scene-idx={idx}
                            />
                            <input
                              style={{ marginTop: 5, fontSize: 11.5 }}
                              value={sc.prompt || ""}
                              onChange={(e) => updateScene(idx, { prompt: e.target.value })}
                              placeholder="Visual action prompt…"
                            />
                          </td>
                          <td>
                            <textarea
                              rows={2}
                              value={sc.visual_description || ""}
                              onChange={(e) => updateScene(idx, { visual_description: e.target.value } as any)}
                              placeholder="Visual / camera direction (e.g., Boss slams desk, Bunty stays calm)..."
                              style={{ fontSize: 12 }}
                            />
                          </td>
                          <td>
                            <select
                              value={sc.expr || "neutral"}
                              onChange={(e) => updateScene(idx, { expr: e.target.value })}
                            >
                              {catalog.expressions.map((ex) => (
                                <option key={ex} value={ex}>
                                  {ex}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td>
                            <select
                              value={sc.action || "talk"}
                              onChange={(e) => updateScene(idx, { action: e.target.value })}
                            >
                              {catalog.actions.map((ac) => (
                                <option key={ac} value={ac}>
                                  {ac}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td>
                            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                              <input
                                type="number"
                                min={1}
                                max={30}
                                step={0.5}
                                value={sc.duration ?? 3}
                                onChange={(e) => updateScene(idx, { duration: Number(e.target.value) || 3 })}
                                style={{ width: 56, padding: "4px 6px", fontSize: 12 }}
                              />
                              {manualDurationOverrides.has(idx) && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setManualDurationOverrides((prev) => {
                                      const next = new Set(prev);
                                      next.delete(idx);
                                      return next;
                                    });
                                    // Trigger auto-recalc
                                    setScenes((prev) => {
                                      const current = prev[idx];
                                      const wordCount = (current.voiceover || "").trim().split(/\s+/).filter(Boolean).length;
                                      const autoDuration = Math.min(10.0, Math.max(1.8, Number((wordCount / 2.6).toFixed(2))));
                                      const next = [...prev];
                                      next[idx] = { ...current, duration: autoDuration || 3.0 };
                                      return next;
                                    });
                                  }}
                                  style={{
                                    padding: "2px 6px",
                                    fontSize: 10,
                                    borderRadius: 4,
                                    border: "1px solid var(--line)",
                                    background: "var(--muted)",
                                    cursor: "pointer",
                                    lineHeight: 1,
                                  }}
                                  title="Reset to auto-duration"
                                >
                                  auto
                                </button>
                              )}
                            </div>
                          </td>
                          {isCartoon3DActive && (
                            <>
                              <td>
                                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                                  <select
                                    style={{ fontSize: 11 }}
                                    value={(sc as StoryboardScene & { visual_insert?: { type: string } }).visual_insert?.type || ""}
                                    onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, type: e.target.value } } as any)}
                                  >
                                    <option value="">— None —</option>
                                    <option value="whatsapp_chat">WhatsApp Chat</option>
                                    <option value="notification">Notification</option>
                                    <option value="checklist_card">Checklist Card</option>
                                    <option value="law_card">Law Card</option>
                                  </select>
                                  <input
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    placeholder="Title (e.g., Management Group)"
                                    value={(sc as any).visual_insert?.title || ""}
                                    onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, title: e.target.value } } as any)}
                                  />
                                  <input
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    placeholder="Sender (optional)"
                                    value={(sc as any).visual_insert?.sender || ""}
                                    onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, sender: e.target.value } } as any)}
                                  />
                                  <textarea
                                    style={{ fontSize: 11, marginTop: 2, minHeight: 40 }}
                                    placeholder="Lines (one per line)"
                                    value={(sc as any).visual_insert?.lines?.join("\n") || ""}
                                    onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, lines: e.target.value.split("\n").filter(Boolean) } } as any)}
                                  />
                                  <div style={{ display: "flex", gap: 4, marginTop: 2, fontSize: 11 }}>
                                    <input type="number" step={0.5} min={0} max={30} placeholder="Start (s)" style={{ width: 60 }} value={(sc as any).visual_insert?.start_offset_s || 0} onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, start_offset_s: Number(e.target.value) || 0 } } as any)} />
                                    <input type="number" step={0.5} min={0.5} max={30} placeholder="Dur (s)" style={{ width: 60 }} value={(sc as any).visual_insert?.duration_s || 4} onChange={(e) => updateScene(idx, { visual_insert: { ...(sc as any).visual_insert, duration_s: Number(e.target.value) || 4 } } as any)} />
                                  </div>
                                </div>
                              </td>
                              <td>
                                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                                  <input
                                    style={{ fontSize: 11 }}
                                    placeholder="Set override (e.g., boardroom)"
                                    value={(sc as any).scene_direction?.set || ""}
                                    onChange={(e) => updateScene(idx, { scene_direction: { ...(sc as any).scene_direction, set: e.target.value } } as any)}
                                  />
                                  <input
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    placeholder="Props (comma-separated)"
                                    value={(sc as any).scene_direction?.props?.join(", ") || ""}
                                    onChange={(e) => updateScene(idx, { scene_direction: { ...(sc as any).scene_direction, props: e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean) } } as any)}
                                  />
                                  <select
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    value={(sc as any).scene_direction?.lighting || "normal"}
                                    onChange={(e) => updateScene(idx, { scene_direction: { ...(sc as any).scene_direction, lighting: e.target.value } } as any)}
                                  >
                                    <option value="normal">Lighting: Normal</option>
                                    <option value="spotlight">Lighting: Spotlight</option>
                                    <option value="dramatic_dim">Lighting: Dramatic Dim</option>
                                  </select>
                                  <select
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    value={(sc as any).scene_direction?.blocking || "two_shot"}
                                    onChange={(e) => updateScene(idx, { scene_direction: { ...(sc as any).scene_direction, blocking: e.target.value } } as any)}
                                  >
                                    <option value="two_shot">Blocking: Two Shot</option>
                                    <option value="solo_focus">Blocking: Solo Focus</option>
                                    <option value="foreground_bg_blur">Blocking: FG/BG Blur</option>
                                  </select>
                                  <input
                                    style={{ fontSize: 11, marginTop: 2 }}
                                    placeholder="Poses: cast_id=pose,expr;..."
                                    value={(sc as any).scene_direction?.character_poses ? Object.entries((sc as any).scene_direction.character_poses).map(([k, v]: [string, any]) => `${k}=${v.pose || ""},${v.expression || ""}`).join("; ") : ""}
                                    onChange={(e) => {
                                      const poses: Record<string, { pose?: string; expression?: string }> = {};
                                      e.target.value.split(";").forEach((part) => {
                                        const [id, rest] = part.split("=");
                                        if (id && rest) {
                                          const [pose, expr] = rest.split(",");
                                          poses[id.trim()] = { pose: pose?.trim() || undefined, expression: expr?.trim() || undefined };
                                        }
                                      });
                                      updateScene(idx, { scene_direction: { ...(sc as any).scene_direction, character_poses: poses } } as any);
                                    }}
                                  />
                                </div>
                              </td>
                            </>
                          )}
                          <td>
                            <div style={{ display: "flex", gap: 2, alignItems: "center" }}>
                              <Btn
                                variant="ghost"
                                sm
                                onClick={() => insertSceneBelow(idx)}
                                title="Insert scene below"
                                disabled={idx === scenes.length - 1 && false}
                                style={{ padding: "4px 8px", fontSize: 12, lineHeight: 1 }}
                              >
                                +
                              </Btn>
                              <Btn
                                variant="ghost"
                                sm
                                onClick={() => moveSceneUp(idx)}
                                title="Move scene up"
                                disabled={idx === 0}
                                style={{ padding: "4px 8px", fontSize: 12, lineHeight: 1 }}
                              >
                                ↑
                              </Btn>
                              <Btn
                                variant="ghost"
                                sm
                                onClick={() => moveSceneDown(idx)}
                                title="Move scene down"
                                disabled={idx === scenes.length - 1}
                                style={{ padding: "4px 8px", fontSize: 12, lineHeight: 1 }}
                              >
                                ↓
                              </Btn>
                              <Btn variant="danger" sm onClick={() => deleteScene(idx)} title="Delete scene" style={{ padding: "4px 8px", fontSize: 12, lineHeight: 1 }}>
                                ✕
                              </Btn>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="row-between" style={{ marginTop: 14 }}>
                  <span className="tiny">
                    Total storyboard runtime:{" "}
                    <strong>{fmtTime(scenes.reduce((acc, s) => acc + Number(s.duration || 3), 0))}</strong>
                  </span>
                  <Btn
                    variant="primary"
                    onClick={async () => {
                      if (scenesDirty) {
                        try {
                          const jid = await ensureDraftJob();
                          await persistScriptIfNeeded(jid, true);
                        } catch (e) {
                          notify(String(e), "err");
                          return;
                        }
                      }
                      setStep(2);
                    }}
                  >
                    Next: Layer 02 Voice →
                  </Btn>
                </div>
              </>
            )}
          </Card>
        </div>
      )}

      {/* ============================================================ LAYER 02 */}
      {step === 2 && (
        <div>
          <Card
            className="hero"
            title="Layer 02 · Voiceover & Cast Timing"
            sub="Choose Google AI Studio (Gemini TTS), ElevenLabs API, Sarvam AI (Bulbul), Edge-TTS, or upload a custom voiceover (.mp3/.wav) aligned with Groq whisper-large-v3-turbo."
            right={
              <Btn variant="ghost" sm onClick={refreshGlobalCast} disabled={busyAction !== "" || isRunning} title="Reload Cast Studio roster (voice profiles) into Voice Lab speaker dropdowns">
                {busyAction === "sync_cast" ? <Spinner /> : "Sync Cast Studio"}
              </Btn>
            }
          >
            <div className="row" style={{ flexWrap: "wrap", gap: 12 }}>
              <div>
                <label className="field">Voice Engine</label>
                {isCustomVo ? (
                  <div className="row" style={{ gap: 8, alignItems: "center", minHeight: 34 }}>
                    <Pill tone="ok">Custom VO Active (Groq Whisper Synced)</Pill>
                  </div>
                ) : (
                  <div className="row" style={{ flexWrap: "wrap", gap: 7 }}>
                    {(
                      [
                        { id: "google_ai_studio", label: "Google AI Studio (Gemini TTS)" },
                        { id: "elevenlabs", label: "ElevenLabs API" },
                        { id: "sarvam", label: "Sarvam AI (Bulbul)" },
                        { id: "edge", label: "Edge-TTS (Fast Draft)" },
                      ] as const
                    ).map((eng) => (
                      <button
                        key={eng.id}
                        type="button"
                        className={`chip ${ttsEngine === eng.id ? "active" : ""}`}
                        onClick={() => setTtsEngine(eng.id)}
                      >
                        {eng.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <div className="row" style={{ alignSelf: "flex-end", gap: 8, flexWrap: "wrap" }}>
                <input
                  ref={customVoInputRef}
                  type="file"
                  accept=".mp3,.wav,.m4a,audio/*"
                  style={{ display: "none" }}
                  onChange={handleUploadCustomVo}
                />
                {!isCustomVo ? (
                  <>
                    <Btn
                      variant="primary"
                      onClick={handleSynthesizeAll}
                      disabled={busyAction !== "" || isRunning || scenes.length === 0}
                    >
                      {busyAction === "voice_all" ? <Spinner /> : "Synthesize All Scenes"}
                    </Btn>
                    <Btn
                      variant="ghost"
                      onClick={() => customVoInputRef.current?.click()}
                      disabled={busyAction !== "" || isRunning || scenes.length === 0}
                      title="Upload your own ElevenLabs / mic recording and auto-align words with Groq Whisper"
                    >
                      {busyAction === "upload_vo" ? <Spinner /> : "Upload Custom VO (.mp3/.wav)"}
                    </Btn>
                  </>
                ) : (
                  <Btn
                    variant="primary"
                    onClick={() => customVoInputRef.current?.click()}
                    disabled={busyAction !== "" || isRunning || scenes.length === 0}
                    title="Upload a replacement .mp3/.wav recording without overwriting with Edge-TTS"
                  >
                    {busyAction === "upload_vo" ? <Spinner /> : "Replace Custom VO"}
                  </Btn>
                )}
              </div>
              {masterAudioUrl && (
                <div className="row" style={{ marginLeft: "auto", gap: 10 }}>
                  <Pill tone="ok">
                    {voiceEngine || "TTS"} · {fmtTime(voiceDuration)}
                    {wordsCount > 0 ? ` · ${wordsCount} words` : ""}
                  </Pill>
                  <audio controls src={`${masterAudioUrl}?v=${audioBust}`} style={{ height: 36 }} />
                </div>
              )}
            </div>
          </Card>

          <Card
            title="TTS Script (Devanagari)"
            sub="On-demand conversion of the saved Romanized Hinglish storyboard into Devanagari Hindi + English for Google AI Studio / ElevenLabs. Cached in the job folder — reconverts only when Layer 01 changes or you force Refresh. The saved storyboard and on-screen subtitles stay Romanized Hinglish."
            right={
              <Btn
                variant="ghost"
                sm
                disabled={busyAction !== "" || isRunning || !studioJobId}
                onClick={() => {
                  void (async () => {
                    if (studioJobId && scenesDirty) await persistScriptIfNeeded(studioJobId, true);
                    await refreshTtsScript();
                  })();
                }}
              >
                {busyAction === "tts_script" ? <Spinner /> : "Refresh"}
              </Btn>
            }
          >
            <div className="row" style={{ flexWrap: "wrap", gap: 10, alignItems: "center", marginBottom: 10 }}>
              <div className="toggle" role="tablist" aria-label="TTS Script Mode">
                <button type="button" className={ttsMode === "single" ? "active" : ""} onClick={() => setTtsMode("single")}>
                  Single-Speaker
                </button>
                <button type="button" className={ttsMode === "multi" ? "active" : ""} onClick={() => setTtsMode("multi")}>
                  Multi-Speaker
                </button>
              </div>
              <Btn
                variant="ghost"
                sm
                disabled={busyAction !== "" || isRunning || !studioJobId}
                onClick={() => {
                  void (async () => {
                    if (studioJobId && scenesDirty) await persistScriptIfNeeded(studioJobId, true);
                    await refreshTtsScript(undefined, true);
                  })();
                }}
              >
                Convert / Refresh Devanagari
              </Btn>
              <Btn
                variant="primary"
                sm
                disabled={!ttsScript}
                onClick={() =>
                  void copyTextToClipboard(
                    ttsMode === "single" ? ttsScript?.single_speaker_text || "" : ttsScript?.multi_speaker_text || "",
                    "TTS script",
                  )
                }
              >
                Copy TTS Script
              </Btn>
              <Btn
                variant="ghost"
                sm
                disabled={!ttsScript}
                onClick={() => void copyTextToClipboard(ttsScript?.style_prompt || "", "AI Studio style prompt")}
              >
                Copy Style Prompt
              </Btn>
              {ttsScript?.cached && <Pill tone="ok">Cached</Pill>}
              {ttsScript && (
                <span className="tiny">
                  Style: {ttsScript.script_style} · {ttsScript.scene_count ?? scenes.length} scenes
                  {ttsScript.speakers?.length ? ` · ${ttsScript.speakers.map((s) => s.name).join(", ")}` : ""}
                  {ttsScript.resolved_cta ? ` · CTA: ${ttsScript.resolved_cta}` : ""}
                </span>
              )}
            </div>
            {ttsScript ? (
              <>
                <textarea
                  readOnly
                  rows={9}
                  value={ttsMode === "single" ? ttsScript.single_speaker_text : ttsScript.multi_speaker_text}
                  placeholder="Devanagari TTS script…"
                  style={{ width: "100%", fontFamily: "inherit" }}
                  aria-label="TTS Script (Devanagari)"
                />
              </>
            ) : (
              <Empty>
                {studioJobId
                  ? "No TTS export yet — save the Layer 01 storyboard, then Refresh."
                  : "Write a storyboard in Layer 01 first; the Devanagari TTS export builds from the saved storyboard."}
              </Empty>
            )}
          </Card>

          <Card
            title={`Per-Scene Audio & Retakes · ${scenes.length} scenes`}
            sub="Edit any line's text, speaker, or emotion and click Retake to re-synthesize just that scene and re-stitch voice_master.wav."
            right={
              <Btn variant="primary" sm onClick={() => setStep(3)}>
                Next: Layer 03 Visuals & 3D →
              </Btn>
            }
          >
            {scenes.length === 0 ? (
              <Empty>Go to Layer 01 to write or add storyboard scenes first.</Empty>
            ) : (
              scenes.map((sc, idx) => {
                const vo = voiceovers.find((v) => v.scene === idx + 1) || voiceovers[idx];
                const sceneAudio = vo?.audio_url
                  ? `${vo.audio_url}?v=${audioBust}`
                  : studioJobId && activeJob?.has_master
                    ? `/api/jobs/${studioJobId}/assets/scene_${String(idx + 1).padStart(2, "0")}_norm.wav?v=${audioBust}`
                    : "";
                return (
                  <div key={idx} className="voice-scene-row">
                    <div>
                      <Pill tone="accent">#{idx + 1}</Pill>
                      {vo?.duration && (
                        <div className="tiny" style={{ marginTop: 4, textAlign: "center" }}>
                          {vo.duration.toFixed(1)}s
                        </div>
                      )}
                    </div>
                    <div>
                      <div className="tiny" style={{ marginBottom: 4 }}>
                        {sc.chapter || `Scene ${idx + 1}`}
                      </div>
                      <input
                        value={sc.voiceover || ""}
                        onChange={(e) => updateScene(idx, { voiceover: e.target.value })}
                        placeholder="Spoken line…"
                      />
                    </div>
                    <div>
                      <label className="tiny">Speaker</label>
                      <select
                        value={sc.speaker || "narrator"}
                        onChange={(e) => updateScene(idx, { speaker: e.target.value })}
                      >
                        {sceneSpeakers.map((sp) => (
                          <option key={sp} value={sp}>
                            {sp}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="tiny">Emotion</label>
                      <select
                        value={sc.expr || "neutral"}
                        onChange={(e) => updateScene(idx, { expr: e.target.value })}
                      >
                        {catalog.expressions.map((ex) => (
                          <option key={ex} value={ex}>
                            {ex}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      {sceneAudio ? (
                        <audio controls src={sceneAudio} />
                      ) : (
                        <span className="tiny">Not synthesized yet</span>
                      )}
                      <div style={{ marginTop: 4 }}>
                        <Btn
                          variant="ghost"
                          sm
                          onClick={() => sceneAudioInputsRef.current[idx]?.click()}
                          disabled={busyAction !== "" || isRunning || sceneUploadingIdx !== null}
                          title="Upload a .wav/.mp3/.m4a audio file for this scene (normalized to 48kHz stereo PCM and re-stitched into voice_master.wav)"
                        >
                          {sceneUploadingIdx === idx ? <Spinner /> : "Upload Audio"}
                        </Btn>
                      </div>
                    </div>
                    <input
                      ref={(el) => {
                        sceneAudioInputsRef.current[idx] = el;
                      }}
                      type="file"
                      accept=".wav,.mp3,.m4a"
                      style={{ display: "none" }}
                      onChange={(e) => {
                        void handleUploadSceneAudio(idx);
                      }}
                    />
                    <div>
                      <Btn
                        variant="ghost"
                        sm
                        onClick={() => handleRetakeScene(idx)}
                        disabled={retakingIdx !== null || busyAction !== "" || isRunning}
                      >
                        {retakingIdx === idx ? <Spinner /> : "Retake"}
                      </Btn>
                    </div>
                  </div>
                );
              })
            )}
          </Card>
        </div>
      )}

      {/* ============================================================ LAYER 03 */}
      {step === 3 && (
        <>
        <Card
          className="hero"
          title="Layer 03 · Render Mode"
          sub="Standard 3D render, the External Clips Stitcher, or upload a finished custom MP4 as this job's final video."
          style={{ marginBottom: 14 }}
        >
          <div className="row-between" style={{ flexWrap: "wrap", gap: 12 }}>
            <div className="toggle" role="tablist" aria-label="Layer 3 Render Mode">
              <button
                type="button"
                role="tab"
                aria-selected={layer3Mode === "standard"}
                className={layer3Mode === "standard" ? "active" : ""}
                onClick={() => setLayer3Mode("standard")}
              >
                Standard Render
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={layer3Mode === "stitcher"}
                className={layer3Mode === "stitcher" ? "active" : ""}
                onClick={() => setLayer3Mode("stitcher")}
              >
                External Clips Stitcher
              </button>
            </div>
            <div
              className={`dropzone${customVideoDragOver ? " drag" : ""}`}
              style={{ padding: "10px 16px", flex: "1 1 280px", maxWidth: 460 }}
              onClick={() => customVideoInputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setCustomVideoDragOver(true); }}
              onDragLeave={() => setCustomVideoDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setCustomVideoDragOver(false);
                const file = e.dataTransfer.files?.[0];
                if (file) void handleUploadCustomVideoFile(file);
              }}
              title="Upload a finished .mp4 to use as the final video"
            >
              {busyAction === "custom_video" ? <Spinner /> : "Upload Custom Video (.mp4)"}
              <div className="tiny">Drop a finished video here or click to choose — it becomes the final video and unlocks Publish.</div>
            </div>
            <input
              ref={customVideoInputRef}
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/mp4"
              style={{ display: "none" }}
              onChange={handleCustomVideoInput}
            />
          </div>
          {customVideoError && (
            <div className="tiny" role="alert" style={{ color: "var(--bad)", marginTop: 8 }}>{customVideoError}</div>
          )}
          {customVideoUrl && (
            <div style={{ marginTop: 12 }}>
              <Pill tone="ok">Custom video attached ✓ SEO & Publish unlocked</Pill>
              <div className="preview-frame" style={{ aspectRatio: "9 / 16", width: "100%", maxWidth: 320, margin: "10px auto 0", maxHeight: "none" }}>
                <video src={`${customVideoUrl}?v=${videoBust}`} controls playsInline style={{ width: "100%", height: "100%", objectFit: "contain" }} />
              </div>
            </div>
          )}

          {layer3Mode === "stitcher" && (
            <div style={{ marginTop: 14, display: "grid", gap: 12 }}>
              <div
                className={`dropzone${stitchDragOver ? " drag" : ""}`}
                onClick={() => stitchClipInputRef.current?.click()}
                onDragOver={(e) => { e.preventDefault(); setStitchDragOver(true); }}
                onDragLeave={() => setStitchDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setStitchDragOver(false);
                  if (e.dataTransfer.files.length) void handleUploadExternalClips(e.dataTransfer.files);
                }}
              >
                <strong>Drag &amp; drop .mp4 clips here</strong>
                <div className="tiny" style={{ marginTop: 4 }}>
                  or click to choose multiple clips for the active job. Clips are normalized to 1080×1920 @ 30fps and stitched in list order.
                </div>
                {stitchUploadProgress && <div className="tiny" style={{ marginTop: 8 }}>{stitchUploadProgress}</div>}
              </div>
              <input
                ref={stitchClipInputRef}
                type="file"
                accept=".mp4,.mov,.mkv,.webm,.avi,.m4v,video/*"
                multiple
                style={{ display: "none" }}
                onChange={(e) => {
                  if (e.target.files?.length) void handleUploadExternalClips(e.target.files);
                  e.target.value = "";
                }}
              />

              {externalClips.length === 0 ? (
                <Empty>No external clips uploaded yet for this job.</Empty>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {externalClips.map((clip, idx) => (
                    <div key={clip.localId} className="row-between" style={{ gap: 8, padding: "8px 10px", border: "1px solid var(--line)", borderRadius: 10, flexWrap: "wrap" }}>
                      <div className="row" style={{ gap: 8, minWidth: 0, flexWrap: "wrap" }}>
                        <strong style={{ minWidth: 28 }}>#{idx + 1}</strong>
                        <span style={{ fontSize: 13, fontWeight: 600, wordBreak: "break-all" }}>{clip.filename}</span>
                        <span className="tiny">
                          {clip.duration ? `${fmtTime(clip.duration)} · ` : ""}
                          {clip.width && clip.height ? `${clip.width}×${clip.height} · ` : ""}
                          {clip.size_bytes ? `${(clip.size_bytes / 1024 / 1024).toFixed(1)} MB · ` : ""}
                          {clip.has_audio ? "audio" : "no audio"}
                        </span>
                      </div>
                      <div className="row" style={{ gap: 6 }}>
                        <Btn variant="ghost" sm disabled={stitchBusy || idx === 0} onClick={() => moveExternalClip(idx, -1)} title="Move clip up" aria-label={`Move ${clip.filename} up`}>↑</Btn>
                        <Btn variant="ghost" sm disabled={stitchBusy || idx === externalClips.length - 1} onClick={() => moveExternalClip(idx, 1)} title="Move clip down" aria-label={`Move ${clip.filename} down`}>↓</Btn>
                        <Btn variant="danger" sm disabled={stitchBusy} onClick={() => removeExternalClip(clip.localId)} title="Remove clip from stitch order" aria-label={`Remove ${clip.filename}`}>✕</Btn>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="row" style={{ flexWrap: "wrap", gap: 16, alignItems: "flex-end" }}>
                <label className="row" style={{ gap: 6, fontSize: 13, cursor: "pointer" }}>
                  <input type="checkbox" checked={stitchWatermarkCrop} onChange={(e) => setStitchWatermarkCrop(e.target.checked)} style={{ width: "auto" }} />
                  Watermark Crop (8%)
                </label>
                <label className="row" style={{ gap: 6, fontSize: 13, cursor: "pointer" }}>
                  <input type="checkbox" checked={stitchBurnSubtitles} onChange={(e) => setStitchBurnSubtitles(e.target.checked)} style={{ width: "auto" }} />
                  Burn Whisper Subtitles
                </label>
                <Field label="Clip Audio Volume">
                  <input type="number" min={0} max={1} step={0.01} value={stitchClipVolume} onChange={(e) => setStitchClipVolume(e.target.value)} style={{ width: 110 }} />
                </Field>
                <Field label="BGM Volume">
                  <input type="number" min={0} max={1} step={0.01} value={stitchBgmVolume} onChange={(e) => setStitchBgmVolume(e.target.value)} style={{ width: 110 }} />
                </Field>
              </div>

              <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <Btn
                  variant="primary"
                  onClick={handleStitchClips}
                  disabled={stitchBusy || externalClips.length === 0 || isRunning}
                >
                  {stitchBusy ? <Spinner /> : "Stitch & Render Final Short"}
                </Btn>
                <Pill>{externalClips.length} clip{externalClips.length === 1 ? "" : "s"} queued</Pill>
                {stitchResultUrl && <Pill tone="ok">Final Short ready ✓</Pill>}
              </div>

              {stitchError && (
                <div className="tiny" role="alert" style={{ color: "var(--bad)" }}>{stitchError}</div>
              )}

              {stitchResultUrl && (
                <div>
                  <div className="preview-frame" style={{ aspectRatio: "9 / 16", width: "100%", maxWidth: 360, margin: "0 auto", maxHeight: "none" }}>
                    <video src={`${stitchResultUrl}?v=${videoBust}`} controls playsInline style={{ width: "100%", height: "100%", objectFit: "contain" }} />
                  </div>
                  <div className="row" style={{ justifyContent: "center", marginTop: 10 }}>
                    <Btn variant="primary" sm onClick={() => setStep(5)}>Next: Publish / SEO →</Btn>
                  </div>
                </div>
              )}
            </div>
          )}
        </Card>
        {layer3Mode === "standard" && (
        <div className="split-inspector">
          {/* Left Main Column: Compact Director Bar, Shot Strip + Selected Shot Editor, Visual Assets */}
          <div style={{ display: "grid", gap: "var(--sp-4)", minWidth: 0 }}>
            <Card
              className="hero"
              title={is2dMode ? "Layer 03 · 2D Frames & Blueprint" : "Layer 03 · 3D Director & Blueprint"}
              sub={is2dMode ? "Upload still frames per shot (or in bulk), add optional bed music, and render the Deadlock 2D short." : "Direct your storyboard into 3D shots, refine the selected cut on the right stage, and render when ready."}
              right={
                <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
                  <div style={{ display: is2dMode ? "none" : undefined }}>
                    <label className="tiny">3D Set</label>
                    <select
                      value={defaultSet}
                      onChange={(e) => setDefaultSet(e.target.value)}
                      style={{ minWidth: 135 }}
                    >
                      <option value="">Auto</option>
                      {Object.keys(catalog.sets).map((sid) => (
                        <option key={sid} value={sid}>
                          {sid}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div style={{ display: is2dMode ? "none" : undefined }}>
                    <label className="tiny">Lighting</label>
                    <select
                      value={defaultLight}
                      onChange={(e) => setDefaultLight(e.target.value)}
                      style={{ minWidth: 86 }}
                    >
                      <option value="">Auto</option>
                      {catalog.lighting_presets.map((lp) => (
                        <option key={lp} value={lp}>
                          {lp}
                        </option>
                      ))}
                    </select>
                  </div>
                  <Btn
                    variant="primary"
                    onClick={handleDirectBlueprint}
                    disabled={busyAction !== "" || isRunning || scenes.length === 0}
                  >
                    {busyAction === "direct" ? <Spinner /> : is2dMode ? "Direct 2D Blueprint" : "Direct 3D Blueprint"}
                  </Btn>
                </div>
              }
            >
              <div className="row-between" style={{ flexWrap: "wrap", gap: 8 }}>
                <div className="row" style={{ flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                  <div className="toggle" role="group" aria-label="Visual mode">
                    <button type="button" className={!is2dMode ? "active" : ""} onClick={() => setVisualRenderMode("3d_cartoon")} aria-pressed={!is2dMode}>
                      3D Cartoon
                    </button>
                    <button type="button" className={is2dMode ? "active" : ""} onClick={() => setVisualRenderMode("2d_frames")} aria-pressed={is2dMode}>
                      2D Frames
                    </button>
                  </div>
                  {blueprint ? (
                    <>
                      <Pill tone="accent">Set: {blueprint.set_id}</Pill>
                      <Pill>{blueprint.shots.length} shots</Pill>
                      <Pill>{fmtTime(blueprint.total_frames / Math.max(1, blueprint.fps || 30))}</Pill>
                      {blueprintDirty && <Pill tone="warn">Edited</Pill>}
                    </>
                  ) : (
                    <span className="tiny">Click <strong>Direct 3D Blueprint</strong> to generate editable shots.</span>
                  )}
                </div>

                <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => setDirectorScoreOpen((o) => !o)}
                  >
                    {directorScoreOpen ? "Hide 6-Cue Score ▴" : "6-Cue Director's Score ▾"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => setShowAssetPicker((o) => !o)}
                  >
                    {showAssetPicker ? "Hide Asset Picker ▴" : "Asset & Style Picker ▾"}
                  </button>
                  <Link className="btn btn-sm btn-ghost" to="/cast">
                    Manage All Cast →
                  </Link>
                </div>
              </div>

              {is2dMode && (
                <div className="grid-2" style={{ marginTop: 10, gap: 12 }}>
                  <div>
                    <label className="tiny">Bulk Upload Frames (10–15 images)</label>
                    <div className="tiny" style={{ margin: "4px 0 8px" }}>
                      Name files 01.png, 02.png, … — they map in filename order onto shots 1…N. Frames already saved: {jobFrames.length}.
                    </div>
                    <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                      {frameUploadBusy === "bulk" ? "Uploading…" : "Bulk Upload Frames"}
                      <input
                        ref={bulkFramesInputRef}
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        multiple
                        hidden
                        onChange={(e) => void handleUploadBulkFrames(e.target.files)}
                      />
                    </label>
                  </div>
                  <div>
                    <label className="tiny">Bed Audio (optional)</label>
                    <div className="tiny" style={{ margin: "4px 0 8px" }}>
                      {bedName ? `Loaded: ${bedName}` : "bed.wav / bed.mp3 — mixed under the voice at −18 dB."}
                    </div>
                    <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                      {frameUploadBusy === "bed" ? "Uploading…" : "Upload Bed Audio"}
                      <input
                        ref={bedInputRef}
                        type="file"
                        accept="audio/*,.wav,.mp3,.m4a,.ogg,.flac"
                        hidden
                        onChange={(e) => void handleUploadBed(e.target.files)}
                      />
                    </label>
                  </div>
                </div>
              )}

              {directorScoreOpen && (
                <div style={{ marginTop: "var(--sp-3)" }}>
                  <DirectorScoreCard
                    compact
                    score={directorScore}
                    dirty={scoreDirty}
                    saving={busyAction === "save_score"}
                    onChange={(next) => {
                      setDirectorScore(next);
                      setScoreDirty(true);
                    }}
                    onSave={handleSaveDirectorScore}
                  />
                </div>
              )}

              {showAssetPicker && (
                <div style={{ marginTop: "var(--sp-4)", paddingTop: "var(--sp-4)", borderTop: "1px solid var(--line)" }}>
                  <AssetPreviewPicker
                    value={stageComposition}
                    onChange={handleCompositionChange}
                    castNames={castNames}
                    onRenameCast={handleRenameCast}
                  />
                </div>
              )}
            </Card>

            {/* Compact Clickable Shot Strip + Selected Shot Editor */}
            <Card
              title={blueprint ? `Shot Timeline Strip · ${blueprint.shots.length} cuts` : "Shot Timeline Strip"}
              sub={
                blueprint
                  ? "Select any cut below to inspect on the 9:16 preview stage and edit its Set, Cast, Camera, Lighting, or HUD."
                  : "Generate a blueprint above to inspect and customize individual shots."
              }
              right={
                blueprint ? (
                  <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                    <select
                      value={bulkSet}
                      onChange={(e) => setBulkSet(e.target.value)}
                      style={{ width: "auto", minWidth: 135 }}
                      aria-label="Bulk 3D Set"
                    >
                      {Object.keys(catalog.sets).map((sid) => (
                        <option key={sid} value={sid}>
                          {sid}
                        </option>
                      ))}
                    </select>
                    <select
                      value={bulkLight}
                      onChange={(e) => setBulkLight(e.target.value)}
                      style={{ width: "auto", minWidth: 82 }}
                      aria-label="Bulk Lighting"
                    >
                      {catalog.lighting_presets.map((lp) => (
                        <option key={lp} value={lp}>
                          {lp}
                        </option>
                      ))}
                    </select>
                    <Btn variant="ghost" sm onClick={applyBulkSetAndLight}>
                      Apply All
                    </Btn>
                  </div>
                ) : undefined
              }
            >
              {!blueprint || !blueprint.shots?.length ? (
                <Empty>No blueprint shots generated yet.</Empty>
              ) : (
                <>
                  <div className="shot-strip-list" style={{ marginBottom: "var(--sp-4)" }}>
                    {blueprint.shots.map((shot, sIdx) => {
                      const fps = blueprint.fps || 30;
                      const shotSet = shot.set_id || blueprint.set_id;
                      const leadCast = shot.actors?.[0]?.cast_id || "narrator";
                      const active = sIdx === selectedShotIdx;
                      return (
                        <button
                          key={shot.id || sIdx}
                          type="button"
                          className={`shot-strip-row${active ? " active" : ""}`}
                          onClick={() => setSelectedShotIdx(sIdx)}
                        >
                          <div className="row" style={{ gap: 8, minWidth: 0, flexWrap: "wrap" }}>
                            <strong style={{ minWidth: 42 }}>#{String(sIdx + 1).padStart(2, "0")}</strong>
                            <span className="tiny">
                              {(shot.a / fps).toFixed(1)}–{(shot.b / fps).toFixed(1)}s
                            </span>
                            <Pill>{shotSet}</Pill>
                            <Pill tone="accent">{leadCast}</Pill>
                            {shot.camera_preset && <span className="tiny">{shot.camera_preset}</span>}
                          </div>
                          <div className="row" style={{ gap: 6, flexShrink: 0 }}>
                            {shot.hud_badge && <Pill tone="warn">HUD</Pill>}
                            {shot.on_screen_text && <Pill tone="accent">TXT</Pill>}
                            {shot.impact_kick && <Pill tone="accent">Impact</Pill>}
                            {shot.flash_at_start && <Pill>Flash</Pill>}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {/* Expanded Single Selected Shot Editor */}
                  {(() => {
                    const sIdx = Math.min(selectedShotIdx, blueprint.shots.length - 1);
                    const shot = blueprint.shots[sIdx];
                    if (!shot) return null;
                    const shotSet = shot.set_id || blueprint.set_id;
                    const anchors = catalog.sets[shotSet]?.anchors || catalog.sets[blueprint.set_id]?.anchors || [];
                    const fps = blueprint.fps || 30;
                    const shotStart = shot.a / fps;
                    const shotEnd = shot.b / fps;
                    // Render the shot's own dialogue/speaker (backend stamps
                    // scene_index, speaker and dialogue on scene-bound shots).
                    // Never derive the quote by time-overlapping scene or word
                    // ranges, which duplicated dialogue across consecutive
                    // shots and concatenated multiple speakers into one shot.
                    const sceneIdx = typeof shot.scene_index === "number" ? shot.scene_index : (blueprint.shots.length === sceneWindows.length ? sIdx : -1);
                    const sceneFallback = sceneIdx >= 0 ? sceneWindows[sceneIdx] : undefined;
                    const scriptSpeaker =
                      shot.speaker ||
                      sceneFallback?.speaker ||
                      shot.actors?.[0]?.cast_id ||
                      "narrator";
                    const scriptLine = shot.dialogue || shot.text || (sceneFallback?.voiceover || "");
                    const hudBadge = shot.hud_badge;
                    const hudText = hudBadge
                      ? typeof hudBadge.to === "number"
                        ? `${hudBadge.prefix || ""}${hudBadge.from ?? 0}→${hudBadge.to}${hudBadge.suffix || ""}`
                        : hudBadge.value_text || ""
                      : "";

                    return (
                      <div className="shot-card" style={{ borderColor: "var(--brand)", margin: 0 }}>
                        <div className="row-between" style={{ marginBottom: 10 }}>
                          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                            <Pill tone="accent">Selected · {shot.id}</Pill>
                            {(() => {
                              const draft = timingDraft && timingDraft.shotIdx === sIdx ? timingDraft : null;
                              const startVal = draft ? draft.start : shotStart.toFixed(1);
                              const endVal = draft ? draft.end : shotEnd.toFixed(1);
                              const liveStartF = Number.isFinite(Number(startVal)) ? Math.round(Number(startVal) * fps) : shot.a;
                              const liveEndF = Number.isFinite(Number(endVal)) ? Math.round(Number(endVal) * fps) : shot.b;
                              const setDraft = (start: string, end: string) =>
                                setTimingDraft({ shotIdx: sIdx, start, end });
                              const commit = () => void commitShotTiming(sIdx, startVal, endVal);
                              const onBlurCommit =
                                (other: React.RefObject<HTMLInputElement | null>) =>
                                (e: React.FocusEvent<HTMLInputElement>) => {
                                  if (other.current && e.relatedTarget === other.current) return;
                                  commit();
                                };
                              return (
                                <div className="row" style={{ gap: 4, alignItems: "center", flexWrap: "wrap" }}>
                                  <input
                                    ref={timingStartRef}
                                    type="number"
                                    step="0.1"
                                    min="0"
                                    style={{ width: 76, padding: "2px 6px", fontSize: 12 }}
                                    value={startVal}
                                    aria-label="Shot start seconds"
                                    title="Shot start (seconds)"
                                    onChange={(e) => setDraft(e.target.value, endVal)}
                                    onBlur={onBlurCommit(timingEndRef)}
                                    onKeyDown={(e) => {
                                      if (e.key === "Enter") commit();
                                    }}
                                  />
                                  <span className="tiny">s –</span>
                                  <input
                                    ref={timingEndRef}
                                    type="number"
                                    step="0.1"
                                    min="0"
                                    style={{ width: 76, padding: "2px 6px", fontSize: 12 }}
                                    value={endVal}
                                    aria-label="Shot end seconds"
                                    title="Shot end (seconds)"
                                    onChange={(e) => setDraft(startVal, e.target.value)}
                                    onBlur={onBlurCommit(timingStartRef)}
                                    onKeyDown={(e) => {
                                      if (e.key === "Enter") commit();
                                    }}
                                  />
                                  <span className="tiny">s</span>
                                  <Pill>{`(f${liveStartF}–f${liveEndF})`}</Pill>
                                  <Btn variant="ghost" sm onClick={commit} title="Save manual shot timing to the blueprint">
                                    Save
                                  </Btn>
                                </div>
                              );
                            })()}
                            {hudBadge && (
                              <Pill tone={hudBadge.tone === "bad" ? "err" : hudBadge.tone === "good" ? "ok" : "warn"}>
                                HUD: {hudBadge.label}{hudText ? ` · ${hudText}` : ""}
                              </Pill>
                            )}
                          </div>
                          <div className="row" style={{ gap: 10 }}>
                            <label className="tiny row" style={{ gap: 4, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                style={{ width: "auto" }}
                                checked={Boolean(shot.flash_at_start)}
                                onChange={(e) => updateShot(sIdx, { flash_at_start: e.target.checked })}
                              />
                              Flash
                            </label>
                            <label className="tiny row" style={{ gap: 4, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                style={{ width: "auto" }}
                                checked={Boolean(shot.impact_kick)}
                                onChange={(e) => updateShot(sIdx, { impact_kick: e.target.checked })}
                              />
                              Impact
                            </label>
                          </div>
                        </div>

                        {scriptLine && (
                          <div
                            style={{
                              display: "flex",
                              alignItems: "flex-start",
                              gap: 8,
                              padding: "8px 10px",
                              marginBottom: 10,
                              borderRadius: 8,
                              background: "var(--muted)",
                              borderLeft: "3px solid var(--brand)",
                            }}
                          >
                            <span style={{ flexShrink: 0 }}>
                              <Pill tone="accent">{scriptSpeaker}</Pill>
                            </span>
                            <span style={{ fontSize: 12.5, lineHeight: 1.4, fontStyle: "italic" }}>
                              “{scriptLine}”
                            </span>
                          </div>
                        )}

                        {/* Per-shot kinetic on-screen text: headline card overlay, works even on silent shots. */}
                        <div
                          style={{
                            marginBottom: 10,
                            padding: "10px 12px",
                            borderRadius: 8,
                            border: "1px solid var(--line)",
                            background: "var(--muted)",
                          }}
                        >
                          <label className="tiny">On-Screen Text</label>
                          <input
                            type="text"
                            style={{ width: "100%", marginTop: 4 }}
                            value={shot.on_screen_text || ""}
                            placeholder="SECOND 1 -> INTERNET: READ"
                            maxLength={120}
                            aria-label="On-Screen Text"
                            onChange={(e) => updateShot(sIdx, { on_screen_text: e.target.value })}
                            onBlur={(e) => void persistShotPatch(sIdx, { on_screen_text: e.currentTarget.value })}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") e.currentTarget.blur();
                            }}
                          />
                          <div className="row" style={{ gap: 10, flexWrap: "wrap", marginTop: 8, alignItems: "flex-end" }}>
                            <div style={{ flex: "1 1 180px" }}>
                              <label className="tiny">Text Animation</label>
                              <select
                                value={shot.text_animation || "bold_bounce"}
                                aria-label="Text Animation"
                                onChange={(e) => void persistShotPatch(sIdx, { text_animation: e.target.value })}
                              >
                                {TEXT_ANIMATION_OPTIONS.map((opt) => (
                                  <option key={opt.id} value={opt.id}>
                                    {opt.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                            <div>
                              <label className="tiny">Position</label>
                              <div className="row" style={{ gap: 6, marginTop: 4 }} role="group" aria-label="Text Position">
                                {TEXT_POSITION_OPTIONS.map((opt) => (
                                  <button
                                    key={opt.id}
                                    type="button"
                                    className={`chip${(shot.text_position || "top") === opt.id ? " active" : ""}`}
                                    style={{ fontSize: 11, padding: "4px 9px" }}
                                    aria-pressed={(shot.text_position || "top") === opt.id}
                                    onClick={() => void persistShotPatch(sIdx, { text_position: opt.id })}
                                  >
                                    {opt.label}
                                  </button>
                                ))}
                              </div>
                            </div>
                            {shot.on_screen_text && (
                              <Pill tone="warn">
                                {TEXT_ANIMATION_OPTIONS.find((o) => o.id === (shot.text_animation || "bold_bounce"))?.label ||
                                  shot.text_animation ||
                                  "Bold Bounce"}
                                {" · "}
                                {(shot.text_position || "top") === "center" ? "Center" : "Top"}
                              </Pill>
                            )}
                          </div>
                          <div className="tiny" style={{ marginTop: 6 }}>
                            Bold status/headline card burned into this shot at render (2D Frames / Deadlock2DShort). Empty = hidden.
                          </div>
                        </div>

                        {is2dMode && (() => {
                          const frameInfo = jobFrames.find((f) => f.shot_index === sIdx) || jobFrames[sIdx];
                          const previewUrl = frameInfo?.url;
                          return (
                            <div style={{ marginBottom: 10 }}>
                              <label className="tiny">Frame Preview · Shot {sIdx + 1}</label>
                              <div className="row" style={{ gap: 10, alignItems: "flex-start", flexWrap: "wrap", marginTop: 6 }}>
                                {previewUrl ? (
                                  <img
                                    src={`${previewUrl}?v=${frameBust}`}
                                    alt={`Shot ${sIdx + 1} frame`}
                                    style={{ width: 120, height: 150, objectFit: "cover", borderRadius: 8, border: "1px solid var(--line, #888)" }}
                                  />
                                ) : (
                                  <div
                                    style={{
                                      width: 120,
                                      height: 150,
                                      borderRadius: 8,
                                      border: "1px dashed var(--line, #888)",
                                      display: "flex",
                                      alignItems: "center",
                                      justifyContent: "center",
                                      padding: 8,
                                      textAlign: "center",
                                    }}
                                  >
                                    <span className="tiny">No frame uploaded yet</span>
                                  </div>
                                )}
                                <div style={{ display: "grid", gap: 6 }}>
                                  <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                                    {frameUploadBusy === `shot_${sIdx}` ? "Uploading…" : previewUrl ? "Replace Image" : "Upload Image"}
                                    <input
                                      type="file"
                                      accept="image/png,image/jpeg,image/webp"
                                      hidden
                                      onChange={(e) => void handleUploadShotFrame(e.target.files, sIdx)}
                                    />
                                  </label>
                                  {frameInfo && <Pill>{frameInfo.filename}</Pill>}
                                  <span className="tiny">Still fills the frame (Ken Burns move + vignette at render).</span>
                                </div>
                              </div>
                            </div>
                          );
                        })()}

                        {!is2dMode && (<div className="grid-3" style={{ marginBottom: 10 }}>
                          <div>
                            <label className="tiny">3D Set</label>
                            <select value={shotSet} onChange={(e) => updateShotSet(sIdx, e.target.value)}>
                              {Object.keys(catalog.sets).map((sid) => (
                                <option key={sid} value={sid}>
                                  {sid}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="tiny">Camera Preset</label>
                            <select
                              value={shot.camera_preset}
                              onChange={(e) => updateShot(sIdx, { camera_preset: e.target.value })}
                            >
                              {catalog.camera_presets.map((cp) => (
                                <option key={cp} value={cp}>
                                  {cp}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="tiny">Lighting</label>
                            <select
                              value={shot.light || "day"}
                              onChange={(e) => updateShot(sIdx, { light: e.target.value })}
                            >
                              {catalog.lighting_presets.map((lp) => (
                                <option key={lp} value={lp}>
                                  {lp}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>)}

                        {!is2dMode && (<div style={{ marginBottom: 10 }}>
                          <div className="row-between" style={{ marginBottom: 4 }}>
                            <label className="tiny" style={{ margin: 0 }}>
                              3D Props ({(shot.props || []).length}/3 max)
                            </label>
                          </div>
                          <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
                            {(catalog.props || DEFAULT_CATALOG.props || []).map((pk) => {
                              const selectedProps = shot.props || [];
                              const isOn = selectedProps.includes(pk);
                              return (
                                <button
                                  key={pk}
                                  type="button"
                                  className={`chip${isOn ? " active" : ""}`}
                                  style={{ fontSize: 11, padding: "4px 9px" }}
                                  onClick={() => {
                                    const next = isOn
                                      ? selectedProps.filter((x) => x !== pk)
                                      : [...selectedProps, pk].slice(0, 3);
                                    updateShot(sIdx, { props: next });
                                  }}
                                >
                                  {pk.replace(/_/g, " ")}
                                </button>
                              );
                            })}
                          </div>
                        </div>)}

                        {!is2dMode && (<>
                        <div className="row-between" style={{ marginTop: 6 }}>
                          <span className="tiny">{shot.beat_note || "Actors staged in this shot:"}</span>
                          <Btn variant="ghost" sm onClick={() => addShotActor(sIdx)}>
                            + Actor
                          </Btn>
                        </div>

                        {(shot.actors || []).length > 0 && (
                          <div className="shot-actor-head">
                            <span>Character</span>
                            <span>Anchor Spot</span>
                            <span>Expression</span>
                            <span>Action</span>
                            <span />
                          </div>
                        )}

                        {(shot.actors || []).map((act, aIdx) => (
                          <div key={aIdx} className="shot-actor-row">
                            <select
                              value={act.cast_id}
                              onChange={(e) => updateShotActor(sIdx, aIdx, { cast_id: e.target.value })}
                            >
                              {mergedCharacterOptions.map((c) => (
                                <option key={c.id} value={c.id}>
                                  {c.name || c.id}
                                </option>
                              ))}
                              {!mergedCharacterOptions.some((c) => c.id === act.cast_id) && (
                                <option value={act.cast_id}>{act.cast_id}</option>
                              )}
                            </select>
                            <select
                              value={act.anchor}
                              onChange={(e) => updateShotActor(sIdx, aIdx, { anchor: e.target.value })}
                            >
                              {anchors.map((anc) => (
                                <option key={anc} value={anc}>
                                  {anc}
                                </option>
                              ))}
                            </select>
                            <select
                              value={act.expression}
                              onChange={(e) => updateShotActor(sIdx, aIdx, { expression: e.target.value })}
                            >
                              {catalog.expressions.map((ex) => (
                                <option key={ex} value={ex}>
                                  {ex}
                                </option>
                              ))}
                            </select>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: 4, minWidth: 140 }}>
                              {catalog.actions.map((ac) => {
                                const isSelected = (act.actions || [act.action]).includes(ac);
                                return (
                                  <Btn
                                    key={ac}
                                    variant={isSelected ? "primary" : "ghost"}
                                    sm
                                    onClick={() => {
                                      const currentActions = act.actions || [act.action];
                                      const newActions = isSelected
                                        ? currentActions.filter((a: string) => a !== ac)
                                        : [...currentActions, ac];
                                      updateShotActor(sIdx, aIdx, { actions: newActions, action: newActions[0] });
                                    }}
                                    style={{ padding: "2px 8px", fontSize: 11, lineHeight: 1.2 }}
                                  >
                                    {ac}
                                  </Btn>
                                );
                              })}
                            </div>
                            <Btn
                              variant="danger"
                              sm
                              onClick={() => removeShotActor(sIdx, aIdx)}
                              disabled={(shot.actors || []).length <= 1}
                              title="Remove actor"
                            >
                              ✕
                            </Btn>
                          </div>
                        ))}</>)}
                      </div>
                    );
                  })()}
                </>
              )}
            </Card>

            {/* Rendered MP4 Output Card (shown compactly once rendered) */}
            {(outputVideoUrl) || isRunning ? (
              <Card
                title="Rendered 3D Video Output"
                right={
                  outputVideoUrl ? (
                    <div className="row" style={{ gap: 6 }}>
                      <a className="btn btn-ghost btn-sm" href={outputVideoUrl} download>
                        Download MP4
                      </a>
                      {activeJob && (
                        <Btn variant="ghost" sm onClick={() => onOpenEditor(activeJob.id)}>
                          Frame Editor
                        </Btn>
                      )}
                      <Btn variant="primary" sm onClick={() => setStep(4)}>
                        Next: Thumbnail →
                      </Btn>
                    </div>
                  ) : undefined
                }
              >
                <div
                  className="preview-frame"
                  style={
                    aspectRatio === "16:9"
                      ? { aspectRatio: "16 / 9", width: "100%", maxWidth: "none", maxHeight: "none" }
                      : aspectRatio === "1:1"
                        ? { aspectRatio: "1 / 1", width: "100%", maxWidth: 480, margin: "0 auto", maxHeight: "none" }
                        : { aspectRatio: "9 / 16", width: "100%", maxWidth: 360, margin: "0 auto", maxHeight: "none" }
                  }
                >
                  {outputVideoUrl ? (
                    <video
                      src={`${outputVideoUrl}?v=${videoBust}`}
                      controls
                      playsInline
                      style={{ width: "100%", height: "100%", objectFit: "contain" }}
                    />
                  ) : (
                    <Empty>
                      <Spinner /> Rendering 3D shots… the MP4 preview will appear here.
                    </Empty>
                  )}
                </div>
              </Card>
            ) : null}
          </div>

          {/* Right Sticky Inspector (360px): Live 9:16 Stage + Compact Captions + Render CTA */}
          <div className="sticky-pane" style={{ display: "grid", gap: "var(--sp-4)" }}>
            <Card title="9:16 Live Preview" sub={blueprint ? `Shot #${selectedShotIdx + 1}` : "Ad-Hoc Stage"}>
              <ShotPreviewStage
                set_id={stageComposition.set_id}
                character_id={stageComposition.character_id}
                characterLabel={
                  castNames[stageComposition.character_id] ||
                  (stageComposition.character_id === "viraj" ? castNames.narrator : undefined)
                }
                action={stageComposition.action}
                camera_preset={stageComposition.camera_preset}
                light={stageLight}
                style={stageComposition.style}
                dialogue={(() => {
                  const shot = blueprint?.shots?.[selectedShotIdx];
                  if (shot?.dialogue) return shot.dialogue;
                  if (shot?.text) return shot.text;
                  if (typeof shot?.scene_index === "number") {
                    const sc = scenes[shot.scene_index];
                    if (sc?.voiceover) return sc.voiceover;
                  }
                  return scenes[selectedShotIdx]?.voiceover || scenes[0]?.voiceover || topic || "Bunty ne office hila diya!";
                })()}
                captionFont={caption.fontFamily}
                highlightColor={caption.highlightColor}
                props={stageComposition.props}
                director_score={directorScore}
                jobId={activeJob?.blueprint?.shots?.length ? studioJobId : undefined}
                shotIndex={selectedShotIdx}
                onToggleLight={(next) => {
                  setPreviewLight(next);
                  if (blueprint?.shots?.[selectedShotIdx]) {
                    updateShot(selectedShotIdx, { light: next });
                  }
                }}
                notify={notify}
              />
            </Card>

            <Card title="Captions & Render" sub="PeakCut font, style & quality">
              <div className="row" style={{ flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
                {CAPTION_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`chip${presetIsActive(caption, preset) ? " active" : ""}`}
                    onClick={() => setCaption((c) => applyCaptionPreset(c, preset.id))}
                    title={preset.hint}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              <Field label="Font Family · PeakCut">
                <select
                  value={caption.fontFamily}
                  onChange={(e) => setCaption((c) => ({ ...c, fontFamily: e.target.value }))}
                  style={{ fontFamily: captionFontStack(caption.fontFamily) }}
                >
                  {FONT_FAMILIES.map((family) => (
                    <option key={family} value={family} style={{ fontFamily: captionFontStack(family) }}>
                      {family}
                    </option>
                  ))}
                </select>
              </Field>

              <div className="row" style={{ gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                {CAPTION_STYLES.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    className={`chip${caption.style === st.id ? " active" : ""}`}
                    onClick={() => setCaption((c) => ({ ...c, style: st.id }))}
                  >
                    {st.name}
                  </button>
                ))}
              </div>

              <div className="row-between" style={{ gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
                <div className="row" style={{ gap: 6 }}>
                  {CAPTION_COLORS.map((col) => (
                    <button
                      key={col.hex}
                      type="button"
                      className={`caption-swatch${caption.highlightColor.toUpperCase() === col.hex ? " active" : ""}`}
                      style={{ background: col.hex, width: 22, height: 22 }}
                      onClick={() => setCaption((c) => ({ ...c, highlightColor: col.hex }))}
                      title={col.label}
                    />
                  ))}
                </div>
                <div className="toggle">
                  <button className={caption.enabled ? "active" : ""} onClick={() => setCaption((c) => ({ ...c, enabled: !c.enabled }))}>
                    {caption.enabled ? "Captions On" : "Off"}
                  </button>
                </div>
              </div>

              <Field label="Format · Aspect Ratio">
                <div className="toggle" role="group" aria-label="Aspect Ratio" style={{ flexWrap: "wrap" }}>
                  {ASPECT_OPTIONS.map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      className={aspectRatio === opt.id ? "active" : ""}
                      onClick={() => handleSetAspectRatio(opt.id)}
                      aria-pressed={aspectRatio === opt.id}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </Field>

              <div className="row-between" style={{ gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
                <div className="toggle">
                  <button className={quality === "draft" ? "active" : ""} onClick={() => setQuality("draft")}>
                    Draft · 0.5x
                  </button>
                  <button className={quality === "hd" ? "active" : ""} onClick={() => setQuality("hd")}>
                    HD · 1.0x
                  </button>
                </div>
                {showRemoteGpu && (
                  <select
                    value={renderMode}
                    onChange={(e) => setRenderMode(e.target.value as typeof renderMode)}
                    style={{ width: "auto" }}
                  >
                    <option value="auto">Auto</option>
                    <option value="kaggle">Kaggle T4</option>
                    <option value="colab">Colab T4</option>
                    <option value="local">Local CPU</option>
                  </select>
                )}
                {showRemoteGpu && (
                  <label className="tiny row" style={{ gap: 6 }} title="Fail fast with the exact GPU error instead of silently rendering on CPU">
                    <input
                      type="checkbox"
                      checked={strictGpu}
                      onChange={(e) => setStrictGpu(e.target.checked)}
                    />
                    Strict GPU
                  </label>
                )}
              </div>

              <Btn
                variant="primary"
                style={{ width: "100%" }}
                onClick={() => void handleQueueRender()}
                disabled={queueRenderBusy || scenes.length === 0}
                title="Queue this render in the background — the Studio stays unlocked, switch jobs freely"
              >
                {queueRenderBusy ? <Spinner /> : `Queue Render ${is2dMode ? "2D" : "3D"} Video · ${quality.toUpperCase()}`}
              </Btn>
              <Btn
                variant="ghost"
                style={{ width: "100%", marginTop: 8 }}
                onClick={() => void handleQueueRenderOnFarm("auto")}
                disabled={scenes.length === 0}
                title="Queue this render on the shortest VM queue — returns instantly, never blocks the Studio"
              >
                Queue Render · Farm {farmSummary(farmSnapshot).label.replace("Farm: ", "")}
              </Btn>
            </Card>
          </div>
        </div>
        )}
        </>
      )}

      {/* ============================================================ LAYER 04 */}
      {step === 4 && (
        <div className="grid-2">
          <Card
            className="hero"
            title="Layer 04 · Thumbnail & Frame Polish"
            sub="Extract a frame from the rendered MP4, burn a bold high-CTR headline onto clips/final.jpg, or jump to the Frame Editor to tweak captions, FX, and AI edit pins."
          >
            <Field label="Thumbnail headline (thumbnail_text)">
              <input
                value={thumbnailText}
                onChange={(e) => {
                  setThumbnailText(e.target.value);
                  setThumbDirty(true);
                }}
                placeholder="BUNTY NE BOSS KO SUDHAARA?!"
              />
            </Field>

            <Field
              label="Frame timestamp (seconds)"
              hint="Leave blank or -1 to auto-pick a strong frame from final.mp4."
            >
              <input
                type="number"
                step={0.2}
                min={-1}
                value={thumbAtSec}
                onChange={(e) => setThumbAtSec(e.target.value)}
                placeholder="1.0"
              />
            </Field>

            <div className="row" style={{ flexWrap: "wrap", gap: 10 }}>
              <Btn
                variant="primary"
                onClick={handleGenerateThumbnail}
                disabled={busyAction !== "" || isRunning || !hasFinalVideo}
              >
                {busyAction === "thumbnail" ? <Spinner /> : resolvedThumbUrl ? "Re-generate Thumbnail" : "Generate Thumbnail"}
              </Btn>
              {activeJob?.has_video && (
                <Btn variant="ok" onClick={() => onOpenEditor(activeJob.id)}>
                  Open in Frame Editor
                </Btn>
              )}
              <Btn variant="ghost" onClick={() => setStep(5)} style={{ marginLeft: "auto" }}>
                Next: Layer 05 Publish →
              </Btn>
            </div>

            {!hasFinalVideo && (
              <div className="tiny" style={{ marginTop: 12 }}>
                Render Layer 03 first so Layer 04 can extract a frame from <code>final.mp4</code>.
              </div>
            )}
          </Card>

          <Card title="Thumbnail Preview (9:16)">
            <div className="thumb-preview-stage">
              {resolvedThumbUrl ? (
                <img src={`${resolvedThumbUrl}?v=${thumbBust}`} alt="Generated episode thumbnail" />
              ) : (
                <Empty>No thumbnail generated yet.</Empty>
              )}
            </div>
            {resolvedThumbUrl && (
              <div className="row-between" style={{ marginTop: 12 }}>
                <a className="btn btn-ghost btn-sm" href={resolvedThumbUrl} download={`thumbnail-${studioJobId}.jpg`}>
                  Download JPG
                </a>
                {activeJob?.has_video && (
                  <Btn variant="primary" sm onClick={() => onOpenEditor(activeJob.id)}>
                    Tweak Captions & FX →
                  </Btn>
                )}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* ============================================================ LAYER 05 */}
      {step === 5 && (
        <div>
          <Card
            className="hero"
            title="Layer 05 · YouTube & Instagram Publish Pack"
            sub="Generate platform-native titles, SEO tags, ...more-safe Instagram hooks, 3 focused hashtags, and a pinned comment using your active skills."
            right={
              <div className="row" style={{ gap: 8 }}>
                {seoDirty && (
                  <Btn variant="ok" sm onClick={handleSaveSeo} disabled={busyAction !== ""}>
                    {busyAction === "save_seo" ? <Spinner /> : "Save Edits"}
                  </Btn>
                )}
                <Btn
                  variant="ghost"
                  sm
                  onClick={handleGenerateSeo}
                  disabled={busyAction !== "" || isRunning || (scenes.length === 0 && !hasFinalVideo)}
                >
                  {busyAction === "seo" ? <Spinner /> : "Regenerate SEO"}
                </Btn>
                <Btn
                  variant="primary"
                  onClick={handleGenerateSeo}
                  disabled={busyAction !== "" || isRunning || (scenes.length === 0 && !hasFinalVideo)}
                >
                  {busyAction === "seo" ? <Spinner /> : "Generate SEO & Captions"}
                </Btn>
                {hasFinalVideo && (
                  <Btn
                    variant="ok"
                    onClick={() => setShowPublishModal(true)}
                    disabled={busyAction !== "" || isRunning}
                  >
                    Publish to YouTube / IG
                  </Btn>
                )}
              </div>
            }
          >
            <div className="row" style={{ gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
              <span className="tiny">Job channel</span>
              {jobChannelSelect}
              <span className="tiny">
                {activeJob?.published || activeJob?.status === "published"
                  ? "Published · channel locked"
                  : "Re-routes pending YouTube/Instagram schedule rows"}
              </span>
            </div>
            <div
              className={`dropzone${customVideoDragOverPublish ? " drag" : ""}`}
              style={{ padding: "12px 16px", marginBottom: 14 }}
              onClick={() => customVideoPublishInputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setCustomVideoDragOverPublish(true); }}
              onDragLeave={() => setCustomVideoDragOverPublish(false)}
              onDrop={(e) => {
                e.preventDefault();
                setCustomVideoDragOverPublish(false);
                const file = e.dataTransfer.files?.[0];
                if (file) void handleUploadCustomVideoFile(file);
              }}
              title="Upload a finished .mp4 to use as the final video"
            >
              {busyAction === "custom_video" ? <Spinner /> : "Upload Custom Video (.mp4)"}
              <div className="tiny" style={{ marginTop: 2 }}>
                Drop a finished video here or click to choose — it attaches as the final video and unlocks Publish / Regenerate SEO, no Layer 1–3 render needed.
              </div>
            </div>
            <input
              ref={customVideoPublishInputRef}
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/mp4"
              style={{ display: "none" }}
              onChange={handleCustomVideoInput}
            />
            {customVideoError && (
              <div className="tiny" role="alert" style={{ color: "var(--bad)", marginBottom: 12 }}>{customVideoError}</div>
            )}
            {outputVideoUrl && (
              <div style={{ marginBottom: 14 }}>
                <Pill tone="ok">Final video ready ✓</Pill>
                <div className="preview-frame" style={{ aspectRatio: "9 / 16", width: "100%", maxWidth: 300, margin: "10px auto 0", maxHeight: "none" }}>
                  <video src={`${outputVideoUrl}?v=${videoBust}`} controls playsInline style={{ width: "100%", height: "100%", objectFit: "contain" }} />
                </div>
              </div>
            )}
            <div className="grid-3">
              <div>
                <div className="copy-card-head">
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Shorts Title ({ytTitle.length}/70)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_title", ytTitle, "YouTube title")} disabled={!ytTitle}>
                    {copiedKey === "yt_title" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={ytTitle}
                  onChange={(e) => {
                    setYtTitle(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Bunty Never Outshines the Boss Again! #Shorts"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Description
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_desc", ytDesc, "YouTube description")} disabled={!ytDesc}>
                    {copiedKey === "yt_desc" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <textarea
                  rows={4}
                  value={ytDesc}
                  onChange={(e) => {
                    setYtDesc(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="2-3 punchy SEO lines + CTA…"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Tags (comma-separated)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_tags", ytTags, "YouTube tags")} disabled={!ytTags}>
                    {copiedKey === "yt_tags" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={ytTags}
                  onChange={(e) => {
                    setYtTags(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="office comedy, 3d animation, hinglish shorts, bunty"
                />
              </div>

              <div>
                <div className="copy-card-head">
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Shorts Title ({ytShortsTitle.length}/70)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_shorts_title", ytShortsTitle, "YouTube Shorts title")} disabled={!ytShortsTitle}>
                    {copiedKey === "yt_shorts_title" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={ytShortsTitle}
                  onChange={(e) => {
                    setYtShortsTitle(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Bunty NEVER Outshines Boss! #Shorts #Office"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Shorts Description
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_shorts_desc", ytShortsDesc, "YouTube Shorts description")} disabled={!ytShortsDesc}>
                    {copiedKey === "yt_shorts_desc" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <textarea
                  rows={3}
                  value={ytShortsDesc}
                  onChange={(e) => {
                    setYtShortsDesc(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="2-3 lines + CTA + 3 hashtags"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Shorts Tags (comma-separated)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_shorts_tags", ytShortsTags, "YouTube Shorts tags")} disabled={!ytShortsTags}>
                    {copiedKey === "yt_shorts_tags" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={ytShortsTags}
                  onChange={(e) => {
                    setYtShortsTags(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="office comedy, 3d animation, hinglish shorts"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    YouTube Shorts Hashtags (3 focused)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("yt_shorts_hashtags", ytShortsHashtags, "YouTube Shorts hashtags")} disabled={!ytShortsHashtags}>
                    {copiedKey === "yt_shorts_hashtags" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={ytShortsHashtags}
                  onChange={(e) => {
                    setYtShortsHashtags(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="shorts, officecomedy, hinglish"
                />
              </div>

              <div>
                <div className="copy-card-head">
                  <label className="field" style={{ margin: 0 }}>
                    Instagram First Line (...more-safe hook)
                  </label>
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => copyText("ig_all", fullIgCaption, "full Instagram caption")}
                    disabled={!fullIgCaption}
                  >
                    {copiedKey === "ig_all" ? "Copied!" : "Copy Full IG Caption"}
                  </Btn>
                </div>
                <input
                  value={igFirstLine}
                  onChange={(e) => {
                    setIgFirstLine(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Boss ke saamne smart banna Bunty ko mehenga pad gaya..."
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Caption Body
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_cap", igCaption, "Instagram caption")} disabled={!igCaption}>
                    {copiedKey === "ig_cap" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <textarea
                  rows={4}
                  value={igCaption}
                  onChange={(e) => {
                    setIgCaption(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Natural human body + single question to spark comments…"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Hashtags (3 focused)
                  </label>
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => copyText("ig_tags", igHashtags, "Instagram hashtags")}
                    disabled={!igHashtags}
                  >
                    {copiedKey === "ig_tags" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={igHashtags}
                  onChange={(e) => {
                    setIgHashtags(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="officehumor, 3danimation, hinglishreels"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Pinned Comment
                  </label>
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => copyText("pinned", pinnedComment, "pinned comment")}
                    disabled={!pinnedComment}
                  >
                    {copiedKey === "pinned" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={pinnedComment}
                  onChange={(e) => {
                    setPinnedComment(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Aapke office mein bhi aisa boss hai kya? 👇"
                />
              </div>
            </div>

            <div className="grid-2" style={{ marginTop: 16 }}>
              <div>
                <div className="copy-card-head">
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels First Line (hook ≤125 chars)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_reels_first", igReelsFirstLine, "Instagram Reels first line")} disabled={!igReelsFirstLine}>
                    {copiedKey === "ig_reels_first" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={igReelsFirstLine}
                  onChange={(e) => {
                    setIgReelsFirstLine(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Boss ke saamne smart banna mehenga pad gaya..."
                  maxLength={125}
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels Caption
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_reels_cap", igReelsCaption, "Instagram Reels caption")} disabled={!igReelsCaption}>
                    {copiedKey === "ig_reels_cap" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <textarea
                  rows={3}
                  value={igReelsCaption}
                  onChange={(e) => {
                    setIgReelsCaption(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Engaging body + CTA question"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels Hashtags (5 focused)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_reels_tags", igReelsHashtags, "Instagram Reels hashtags")} disabled={!igReelsHashtags}>
                    {copiedKey === "ig_reels_tags" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={igReelsHashtags}
                  onChange={(e) => {
                    setIgReelsHashtags(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="officehumor, 3danimation, hinglishreels, viralshorts, comedy"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels Audio Name
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_reels_audio", igReelsAudioName, "Instagram Reels audio")} disabled={!igReelsAudioName}>
                    {copiedKey === "ig_reels_audio" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={igReelsAudioName}
                  onChange={(e) => {
                    setIgReelsAudioName(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="Trending audio name (optional)"
                />

                <div className="copy-card-head" style={{ marginTop: 14 }}>
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels Cover Text (≤50 chars)
                  </label>
                  <Btn variant="ghost" sm onClick={() => copyText("ig_reels_cover", igReelsCoverText, "Instagram Reels cover")} disabled={!igReelsCoverText}>
                    {copiedKey === "ig_reels_cover" ? "Copied!" : "Copy"}
                  </Btn>
                </div>
                <input
                  value={igReelsCoverText}
                  onChange={(e) => {
                    setIgReelsCoverText(e.target.value);
                    setSeoDirty(true);
                  }}
                  placeholder="BUNTY VS BOSS"
                  maxLength={50}
                />
              </div>

              <div>
                <div className="copy-card-head">
                  <label className="field" style={{ margin: 0 }}>
                    Instagram Reels
                  </label>
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => copyText("ig_publish_all", igPublishCaption || fullIgCaption, "full Instagram publish caption")}
                    disabled={!(igPublishCaption || fullIgCaption)}
                  >
                    {copiedKey === "ig_publish_all" ? "Copied!" : "Copy Full Caption"}
                  </Btn>
                </div>
              <Btn
                variant={igPublishMode === "schedule" ? "primary" : "ghost"}
                sm
                onClick={() => setIgPublishMode("schedule")}
              >
                Schedule
              </Btn>
              {igPublishMode === "schedule" && (
                <label className="row" style={{ gap: 8 }}>
                  <span className="tiny">IST date + time</span>
                  <input
                    type="datetime-local"
                    value={igScheduledAt}
                    onChange={(event) => setIgScheduledAt(event.target.value)}
                    aria-label="Schedule Instagram Reel in IST"
                  />
                </label>
              )}
              <Btn
                variant="ok"
                onClick={handleInstagramPublish}
                disabled={!hasFinalVideo || busyAction !== "" || (igPublishMode === "schedule" && !igScheduledAt)}
              >
                {busyAction === "instagram_publish" ? <Spinner /> : igPublishMode === "now" ? "Publish Reel" : "Schedule Reel"}
              </Btn>
            </div>
          </div>
          {!hasFinalVideo && (
              <div className="tiny" style={{ marginTop: 8 }}>Render Layer 03 or upload a custom video above before publishing.</div>
            )}
            <div style={{ marginTop: 20 }}>
              <div className="row-between" style={{ marginBottom: 8 }}>
                <strong>Instagram queue</strong>
                <span className="tiny">{instagramQueue.length} item{instagramQueue.length === 1 ? "" : "s"}</span>
              </div>
              {instagramQueueError && (
                <div className="tiny" role="alert" style={{ color: "var(--danger, #ef4444)", marginBottom: 8 }}>
                  Queue refresh failed: {instagramQueueError}
                </div>
              )}
              {instagramQueue.length === 0 ? (
                <Empty>No Instagram Reels in the queue.</Empty>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {instagramQueue.map((item) => {
                    const tone = item.status === "PUBLISHED" ? "ok" : item.status === "FAILED" ? "err" : item.status === "UPLOADING" ? "warn" : "accent";
                    const label = item.status === "UPLOADING" ? "Uploading..." : item.status[0] + item.status.slice(1).toLowerCase();
                    const scheduledLabel = new Intl.DateTimeFormat("en-IN", {
                      dateStyle: "medium",
                      timeStyle: "short",
                      timeZone: "Asia/Kolkata",
                    }).format(new Date(item.scheduled_at));
                    return (
                      <div key={item.id} className="row-between" style={{ gap: 12, padding: "8px 0", borderTop: "1px solid var(--border, rgba(255,255,255,.1))" }}>
                        <div style={{ minWidth: 0 }}>
                          <div className="row" style={{ gap: 8 }}>
                            <span title={item.error_message || undefined}><Pill tone={tone}>{label}</Pill></span>
                            <span className="tiny">{scheduledLabel} IST</span>
                          </div>
                          {item.error_message && (
                            <div className="tiny" style={{ color: "var(--danger, #ef4444)", marginTop: 4 }}>{item.error_message}</div>
                          )}
                        </div>
                        {item.status === "SCHEDULED" && (
                          <Btn variant="danger" sm onClick={() => void handleCancelInstagramPost(item.id)}>
                            Cancel
                          </Btn>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </Card>
        </div>
      )}
        </>
      )}

      {(showPublishModal && activeJob) || publishModalJob ? (
        <PublishModal
          job={(publishModalJob || activeJob)!}
          seoOverride={publishModalJob ? undefined : currentPack()}
          onClose={() => {
            setShowPublishModal(false);
            setPublishModalJob(null);
          }}
          onPublished={() => onRefreshJobs?.()}
          notify={notify}
        />
      ) : null}

      {renderQueueOpen && (
        <div
          style={{
            position: "fixed",
            top: 76,
            right: 16,
            zIndex: 80,
            width: 380,
            maxWidth: "calc(100vw - 32px)",
            maxHeight: "70vh",
            overflowY: "auto",
            padding: 14,
            borderRadius: 12,
            border: "1px solid var(--line)",
            background: "var(--panel)",
            boxShadow: "0 16px 40px rgba(0,0,0,0.45)",
          }}
        >
          <div className="row-between" style={{ marginBottom: 10 }}>
            <strong>Render Queue</strong>
            <Btn variant="ghost" sm onClick={() => setRenderQueueOpen(false)}>
              Close
            </Btn>
          </div>
          {renderQueueItems.length === 0 ? (
            <Empty>No renders queued yet. Queue a render from Layer 03 and keep working — jobs render in the background.</Empty>
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              {renderQueueItems.map((item) => {
                const frac =
                  item.progress ??
                  (item.frames_total > 0 ? item.frames_rendered / item.frames_total : item.status === "done" ? 1 : 0);
                const etaText =
                  item.status === "running" && item.eta_sec != null ? ` · ETA ${fmtTime(item.eta_sec)}` : "";
                return (
                  <div
                    key={item.queue_id}
                    style={{ border: "1px solid var(--line)", borderRadius: 10, padding: 10, background: "var(--muted)" }}
                  >
                    <div className="row" style={{ gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      <strong style={{ fontSize: 13, flex: 1, minWidth: 120 }}>{item.episode_title || item.job_id}</strong>
                      <Pill tone={item.lane === "colab" ? "accent" : undefined}>{item.lane === "colab" ? "T4" : "LOCAL"}</Pill>
                      <Pill tone={statusClass(item.status)}>{item.status.toUpperCase()}</Pill>
                    </div>
                    <div className="tiny" style={{ marginTop: 4 }}>
                      {item.stage}
                      {etaText}
                      {item.frames_total > 0 ? ` · ${item.frames_rendered}/${item.frames_total} frames` : ""}
                      {item.composition_id ? ` · ${item.composition_id}` : ""}
                    </div>
                    {(item.status === "running" || item.status === "queued") && (
                      <div style={{ marginTop: 6 }}>
                        <Bar value={frac} label={`${Math.round(frac * 100)}%`} />
                      </div>
                    )}
                    {item.error && (
                      <div style={{ marginTop: 6, fontSize: 11.5, color: "var(--bad)" }}>{item.error}</div>
                    )}
                    <div className="row" style={{ gap: 6, marginTop: 8, flexWrap: "wrap" }}>
                      {item.status === "queued" && (
                        <Btn
                          variant="ghost"
                          sm
                          disabled={renderQueueBusyId === item.queue_id}
                          onClick={() => void handleRenderQueueItemAction(item)}
                        >
                          Cancel
                        </Btn>
                      )}
                      {item.status === "done" && item.output_url && (
                        <a className="btn btn-primary btn-sm" href={item.output_url} download="final.mp4" target="_blank" rel="noreferrer">
                          Open / Download MP4
                        </a>
                      )}
                      {(item.status === "done" || item.status === "error" || item.status === "cancelled") && (
                        <Btn
                          variant="ghost"
                          sm
                          disabled={renderQueueBusyId === item.queue_id}
                          onClick={() => void handleRenderQueueItemAction(item)}
                        >
                          Remove
                        </Btn>
                      )}
                      <Btn variant="ghost" sm onClick={() => openRenderQueueJob(item)}>
                        Open Job
                      </Btn>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      <RenderFarmDrawer
        open={farmOpen}
        onClose={() => setFarmOpen(false)}
        snapshot={farmSnapshot}
        onRefresh={refreshFarm}
        currentJobId={studioJobId || activeJob?.id || ""}
        currentJobTitle={scriptTitle || topic || activeJob?.title || ""}
        canQueueCurrent={scenes.length > 0}
        onQueueCurrent={(workerId) => handleQueueRenderOnFarm(workerId)}
        notify={notify}
      />
    </div>
  );
};
