"""Studio & Jobs API routes: hooks, storyboards, 5-layer jobs, per-layer stepper endpoints, video + thumbnail streaming."""
from __future__ import annotations

import json
import re
import shutil
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ...core.config import (
    ACTIVE_CHANNEL_CTX,
    get_channel_presets,
    get_channel_voices,
    settings,
    update_channel_config,
)
from ...core import upload_scheduler
from ...core.jobs import (
    CHUPCHAAP_2D_MODE,
    job_store,
    job_visual_render_mode,
    normalize_channel_id,
    normalize_visual_render_mode,
)
from ...core.media import probe, run_ffmpeg
from ...engines import worker_client
from ...engines.chupchaap_2d import blueprint as chupchaap_blueprint
from ...engines.chupchaap_2d import renderer as chupchaap_renderer
from ...engines.remotion_3d import director
from ...engines.remotion_3d import renderer as remotion_renderer
from ...engines.remotion_3d.schema import (
    ASSET_CATALOG,
    DEFAULT_OFFICE_MOOD,
    normalize_director_score,
    normalize_episode_aspect_ratio,
    normalize_office_mood,
    normalize_shot_props,
    validate_blueprint,
)
from ...layers import publish, script_quality, story, thumbnail as thumbnail_layer, tts_export, voice, clip_stitcher
from ...pipeline import LAYER3_START, LAYER3_SPAN, _job_dir, _stage_writer, create_and_queue_job, run_pipeline
from ...services import instagram_scheduler
from ...services.render_queue import RenderQueueManager, WorkerBusyError, farm_manager, render_queue

router = APIRouter(prefix="/api", tags=["studio"])

DEFAULT_SKILLS = ["cartoon_3d_short", "ig_reel", "youtube_publishing"]

CAST_ROLES = ["narrator", "viraj", "bunty", "boss", "coworker"]

ChannelId = Literal["chupchaap", "deadlock", "chitraverse", "clipper"]
TtsEngine = Literal["auto", "edge", "edge-tts", "elevenlabs", "sarvam", "google_ai_studio"]
AspectRatio = Literal["9:16", "16:9", "1:1"]

# Opt-in pause trimming for uploaded voiceovers. Deliberately conservative: only near-silence
# below -55dB lasting longer than 0.80s is collapsed (to 0.55s), so soft/whispered speech and
# dramatic beats survive. Never applied unless the caller explicitly asks for it.
CUSTOM_VO_TRIM_FILTER = (
    "silenceremove=start_periods=1:start_duration=0.20:start_silence=0.20:start_threshold=-55dB:"
    "stop_periods=-1:stop_duration=0.80:stop_threshold=-55dB:stop_silence=0.55,"
    "areverse,"
    "silenceremove=start_periods=1:start_duration=0.20:start_silence=0.20:start_threshold=-55dB,"
    "areverse"
)


def _aspect_from(req: Any, fallback: str = "9:16") -> str:
    """Resolve aspect_ratio (new) over legacy aspect, defaulting to 9:16 Shorts."""
    return normalize_episode_aspect_ratio(
        getattr(req, "aspect_ratio", None) or getattr(req, "aspect", None) or fallback
    )


def _job_aspect(job: dict[str, Any]) -> str:
    options = job.get("options") or {}
    return normalize_episode_aspect_ratio(options.get("aspect_ratio") or options.get("aspect"))


def _store_aspect(options: dict[str, Any], value: str) -> str:
    resolved = normalize_episode_aspect_ratio(value)
    options["aspect"] = resolved
    options["aspect_ratio"] = resolved
    return resolved


class HooksRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    topic: str
    lang: str = "hinglish"
    aspect: str = "9:16"
    aspect_ratio: str | None = None  # new name; wins over legacy `aspect` when set
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    count: int = 8
    notes: str = ""
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None


class ScoredHooksRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    topic: str | None = None
    draft: str | None = None
    script: str | None = None
    raw_script: str | None = None
    text: str | None = None
    lang: str = "hinglish"
    aspect: str = "9:16"
    aspect_ratio: str | None = None
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    notes: str = ""
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None


class HumanizeScriptRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    script: str | None = None
    draft: str | None = None
    raw_script: str | None = None
    text: str | None = None
    topic: str | None = None
    lang: str = "hinglish"


class StoryboardRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    topic: str
    duration: int = 60
    scenes: int = 8
    lang: str = "hinglish"
    aspect: str = "9:16"
    aspect_ratio: str | None = None  # new name; wins over legacy `aspect` when set
    chosen_hook: str = ""
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    cast: list[dict[str, Any]] | None = None
    notes: str = ""
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None
    job_id: str | None = None  # when passed, the generated storyboard is saved to this draft job


class RawScriptRequest(BaseModel):
    job_id: str | None = None
    channel_id: ChannelId = "chupchaap"
    raw_script: str
    verbal_hook: str = ""
    text_hook: str = ""
    lang: str = "hinglish"
    aspect: str = "9:16"
    aspect_ratio: str | None = None  # new name; wins over legacy `aspect` when set
    target_scenes: int = 0
    cast: list[dict[str, Any]] | None = None
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None


class Layer2Request(BaseModel):
    tts_engine: TtsEngine = "auto"  # auto | edge | elevenlabs | sarvam
    cast_voices: dict[str, str] | None = None
    scenes: list[dict[str, Any]] | None = None
    script: dict[str, Any] | None = None
    force: bool = False
    force_refresh: bool = False  # bypass the per-line TTS cache and regenerate every line
    bgm_path: str | None = None  # when set (or present in job options), duck this BGM under the voice master


class Layer2SceneRequest(BaseModel):
    text: str | None = None
    speaker: str | None = None
    emotion: str | None = None
    duration: float | None = None
    tts_engine: TtsEngine = "auto"  # auto | edge | elevenlabs | sarvam
    cast_voices: dict[str, str] | None = None
    bgm_path: str | None = None  # when set (or present in job options), duck this BGM under the voice master


class SaveScriptRequest(BaseModel):
    title: str | None = None
    thumbnail_text: str | None = None
    scenes: list[dict[str, Any]] | None = None
    script: dict[str, Any] | None = None
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None


class SaveSeoRequest(BaseModel):
    pack: dict[str, Any]


class JobMetricsRequest(BaseModel):
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    youtube_url: str = ""
    instagram_url: str = ""


class RunJobRequest(BaseModel):
    channel_id: ChannelId | None = None
    topic: str | None = None
    duration: int | None = None
    scenes: int | None = None
    lang: str | None = None
    aspect: str | None = None
    aspect_ratio: str | None = None
    chosen_hook: str | None = None
    skill_ids: list[str] | None = None
    render_mode: str | None = None
    visual_render_mode: str | None = None  # 3d_cartoon | 2d_frames (visual mode; distinct from worker render_mode)
    quality: str | None = None
    tts_engine: TtsEngine | None = None
    script: dict[str, Any] | None = None
    notes: str | None = None
    caption_config: dict[str, Any] | None = None  # Layer 03 caption style/position, burned at render time
    caption_style: str | None = None  # ChupChaap 2D bottom captions: punch_pills | karaoke_gold | comic_minimal | none
    strict_gpu: bool | None = None  # fail fast on GPU errors instead of silently rendering on CPU
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None


class Layer3DirectRequest(BaseModel):
    quality: str = "hd"
    aspect: str | None = None
    aspect_ratio: str | None = None
    visual_render_mode: str | None = None  # 3d_cartoon | 2d_frames | chupchaap-2d
    default_set: str = ""
    default_light: str = ""
    director_score: dict[str, str] | None = None
    # MP3: office Day/Evening dressing chosen in Layer 03. Persisted on the job so a re-direct
    # (which regenerates the blueprint) keeps the lamp-lit / sunlit look the user picked.
    office_mood: str | None = None
    # ChupChaap 2D only: bottom caption style (persisted on the job options).
    caption_style: str | None = None


class SaveDirectorScoreRequest(BaseModel):
    director_score: dict[str, str]


class RenderStillRequest(BaseModel):
    job_id: str | None = None
    shot_index: int = 0
    frame: int | None = None
    set_id: str = "office_interior"
    cast: list[dict[str, Any]] | str | None = None
    character_id: str | None = None
    action: str = "walk"
    camera_preset: str = "tracking_side"
    light: str = "day"
    style: str = "roundfolk_3d"
    visual_style: str | None = None
    caption_text: str = ""
    font: str = "Poppins ExtraBold"
    scale: float = 0.6
    props: list[str] = []
    director_score: dict[str, str] | None = None


class Layer3RenderRequest(BaseModel):
    episode: dict[str, Any] | None = None  # optionally hand-edited blueprint
    aspect: str | None = None
    aspect_ratio: str | None = None  # wins over legacy `aspect`; falls back to job options
    visual_render_mode: str | None = None  # 3d_cartoon | 2d_frames | chupchaap-2d; falls back to the job's stored visual mode
    quality: str = "hd"
    render_mode: str = "auto"  # auto | local | colab | kaggle
    caption_config: dict[str, Any] | None = None  # Layer 03 caption style/position, burned at render time
    caption_style: str | None = None  # ChupChaap 2D only: punch_pills | karaoke_gold | comic_minimal | none
    force: bool = False
    strict_gpu: bool | None = None  # fail fast on GPU errors instead of falling back to local CPU


class Layer4Request(BaseModel):
    text: str | None = None
    at_sec: float | None = None


class Layer5Request(BaseModel):
    skill_ids: list[str] | None = None


class ClipUploadRequest(BaseModel):
    job_id: str


class ClipStitchRequest(BaseModel):
    job_id: str
    output_name: str = "stitched_clips.mp4"
    filenames: list[str] | None = None
    clip_filenames: list[str] | None = None
    watermark_crop: bool = False
    watermark_crop_pct: float = 8.0
    burn_subtitles: bool = False
    clip_audio_volume: float | None = None
    bgm_volume: float | None = None
    bgm_path: str | None = None


class VideoUploadRequest(BaseModel):
    job_id: str
    use_as_final: bool = True  # when true, replace clips/final.mp4


class AutoBatchRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    topics: list[str] = Field(default_factory=list)
    voice_engine: str = "google_ai_studio"  # elevenlabs | edge_tts | auto | edge | sarvam | google_ai_studio
    caption_font: str = "Poppins ExtraBold"
    caption_anim: str = "pop"  # pop | box | fill | none | bold | pill | karaoke | minimal
    caption_position: str = "bottom"
    words_per_line: int = 3
    highlight_color: str = "#FACC15"
    snap_to_beat: bool = True
    procedural_sfx: bool = True
    auto_seo: bool = True
    quality: str = "hd"
    render_mode: str = "auto"
    visual_render_mode: str | None = None  # 3d_cartoon | 2d_frames
    aspect: str = "9:16"
    aspect_ratio: str | None = None  # new name; wins over legacy `aspect` when set
    lang: str = ""
    duration: int = 45
    scenes: int = 8


class SaveBlueprintRequest(BaseModel):
    blueprint: dict[str, Any]


_BATCHES: dict[str, dict[str, Any]] = {}


class CreateJobRequest(BaseModel):
    channel_id: ChannelId = "chupchaap"
    topic: str
    duration: int = 60
    scenes: int = 8
    lang: str = "hinglish"
    aspect: str = "9:16"
    aspect_ratio: str | None = None  # new name; wins over legacy `aspect` when set
    chosen_hook: str = ""
    skill_ids: list[str] = Field(default_factory=lambda: list(DEFAULT_SKILLS))
    render_mode: str = "auto"  # auto | local | colab | kaggle (worker mode)
    visual_render_mode: str | None = None  # 3d_cartoon | 2d_frames; defaults per-channel in jobs.create
    quality: str = "hd"  # draft (0.5x review) | hd (1.0x final)
    cast: list[dict[str, Any]] | None = None
    cast_voices: dict[str, str] | None = None
    tts_engine: TtsEngine = "auto"  # auto | edge | elevenlabs
    script: dict[str, Any] | None = None
    notes: str = ""
    caption_config: dict[str, Any] | None = None  # Layer 03 caption style/position, burned at render time
    caption_style: str | None = None  # ChupChaap 2D bottom captions: punch_pills | karaoke_gold | comic_minimal | none
    strict_gpu: bool | None = None  # fail fast on GPU errors instead of silently rendering on CPU
    script_style: str | None = None  # witty | closed_loop | open_loop | dark_thriller
    cta_template: str | None = None
    run: bool = True  # when false, create a draft job record without running the pipeline


def _normalize_scenes(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sc in scenes or []:
        if not isinstance(sc, dict):
            continue
        item = dict(sc)
        item.setdefault("chapter", "")
        item.setdefault("speaker", "narrator")
        item.setdefault("voiceover", "")
        item.setdefault("expr", "neutral")
        item.setdefault("action", "talk")
        item.setdefault("light", "day")
        item.setdefault("prompt", "")
        item.setdefault("visual_description", "")
        item.setdefault("setId", "")
        # Sanitize all free-text fields: strip {..} placeholders, speaker/markup prefixes,
        # and stray Devanagari so Layer 01 Romanized Hinglish never leaks into downstream renders.
        item["voiceover"] = story.sanitize_romanized_line(item.get("voiceover") or "")
        item["chapter"] = story.sanitize_romanized_line(item.get("chapter") or "")
        item["prompt"] = story.sanitize_romanized_line(item.get("prompt") or "")
        try:
            item["duration"] = max(1.0, float(item.get("duration") or 6.0))
        except (TypeError, ValueError):
            item["duration"] = 6.0
        # Preserve complex nested objects if present
        if "visual_insert" in sc and isinstance(sc["visual_insert"], dict):
            item["visual_insert"] = dict(sc["visual_insert"])
        if "scene_direction" in sc and isinstance(sc["scene_direction"], dict):
            item["scene_direction"] = dict(sc["scene_direction"])
        out.append(item)
    return out


def _enrich_voiceovers(job_id: str, voiceovers: list[dict[str, Any]], scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for idx, v in enumerate(voiceovers or []):
        item = dict(v)
        fname = Path(str(item.get("path") or f"scene_{idx + 1:02d}_norm.wav")).name
        item["filename"] = fname
        item["audio_url"] = f"/api/jobs/{job_id}/assets/{fname}"
        if idx < len(scenes) and "text" not in item:
            item["text"] = str(scenes[idx].get("voiceover") or "")
        enriched.append(item)
    return enriched


def _is_published(job: dict[str, Any]) -> bool:
    """True once any platform has actually accepted an upload for this job.

    The pipeline status field only tracks local rendering (queued/running/done/error/draft), so
    real publish state lives in `publish_history` and the Layer 5 publish layer.
    """
    if str(job.get("status") or "").lower() == "published":
        return True
    layers = job.get("layers")
    publish_layer = layers.get("publish") if isinstance(layers, dict) else None
    if isinstance(publish_layer, dict) and str(publish_layer.get("status") or "").lower() == "published":
        return True
    history = job.get("publish_history")
    return any(str(h.get("status") or "").lower() == "posted" for h in history or [] if isinstance(h, dict))


def _decorate(job: dict[str, Any]) -> dict[str, Any]:
    """Add the URLs/flags the UI needs without mutating the stored job."""
    jdir = Path(job.get("dir") or "")
    has_video = (jdir / "clips" / "final.mp4").is_file()
    thumb = jdir / "clips" / "thumbnail.jpg"
    final_thumb = jdir / "clips" / "final.jpg"
    fallback_thumb = jdir / "thumbnail.jpg"
    has_thumb = thumb.is_file() or final_thumb.is_file() or fallback_thumb.is_file()
    return {
        **job,
        "channel_id": normalize_channel_id(job.get("channel_id")),
        "published": _is_published(job),
        "has_video": has_video,
        "has_episode": (jdir / "episode.json").is_file(),
        "has_script": (jdir / "script.json").is_file(),
        "has_master": (jdir / "assets" / "voice_master.wav").is_file(),
        "has_words": (jdir / "words.json").is_file(),
        "has_thumbnail": has_thumb,
        "video_url": f"/api/jobs/{job['id']}/video" if has_video else "",
        "thumbnail_url": f"/api/jobs/{job['id']}/thumbnail" if has_thumb else "",
    }


def _guard_idle(job: dict[str, Any]) -> None:
    if job.get("status") in ("queued", "running"):
        raise HTTPException(409, "This job is already working. Wait for it to finish before editing a layer.")


def _read_script(job: dict[str, Any]) -> dict[str, Any]:
    jdir = Path(job["dir"])
    p = jdir / "script.json"
    if not p.is_file():
        raise HTTPException(409, "No storyboard for this job yet. Run Layer 1 first.")
    try:
        script = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(400, f"Storyboard is unreadable: {e}") from e
    if not isinstance(script, dict) or not script.get("scenes"):
        raise HTTPException(400, "Storyboard has no scenes.")
    return script


def _read_script_or_video_fallback(job: dict[str, Any]) -> dict[str, Any]:
    try:
        return _read_script(job)
    except HTTPException:
        if not (Path(job["dir"]) / "clips" / "final.mp4").is_file():
            raise
        title = str(job.get("title") or (job.get("options") or {}).get("topic") or "")
        return {"title": title, "description": "", "scenes": []}


def _read_blueprint(job: dict[str, Any]) -> dict[str, Any]:
    jdir = Path(job["dir"])
    p = jdir / "episode.json"
    if not p.is_file():
        raise HTTPException(409, "No 3D blueprint for this job yet. Run Layer 3 first.")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(400, f"Blueprint is unreadable: {e}") from e


class ChannelUpdateRequest(BaseModel):
    label: str | None = None
    default_set: str | None = None
    default_layout: str | None = None
    default_font: str | None = None
    default_script_style: str | None = None
    default_cta_template: str | None = None
    default_voices: dict[str, str] | None = None
    api_keys: dict[str, str] | None = None


class JobChannelUpdateRequest(BaseModel):
    channel_id: str
    update_schedule: bool = True


@router.get("/channels")
def api_list_channels():
    return get_channel_presets()


@router.put("/channels/{channel_id}")
def api_update_channel(channel_id: ChannelId, req: ChannelUpdateRequest):
    try:
        updated = update_channel_config(channel_id, req.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True, "channel_id": channel_id, "channel": updated, "channels": get_channel_presets()}


@router.get("/jobs")
def api_list_jobs(
    channel_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
):
    return {"jobs": [_decorate(j) for j in job_store.list_all(channel_id=channel_id, status=status, search=search)]}


@router.get("/insights")
def api_insights(channel_id: str | None = None):
    """Aggregate per-channel, per-layer, engine, diagnostic, and post-publish metrics."""
    all_jobs = [_decorate(j) for j in job_store.list_all()]
    cid_filter = str(channel_id or "").strip().lower()
    scoped = (
        all_jobs
        if not cid_filter or cid_filter == "all"
        else [j for j in all_jobs if j.get("channel_id") == cid_filter]
    )

    def _inc(bucket: dict[str, int], key: str) -> None:
        k = str(key or "").strip()
        if k:
            bucket[k] = bucket.get(k, 0) + 1

    ready = sum(1 for j in scoped if j.get("status") == "done" or j.get("has_video"))
    running = sum(1 for j in scoped if j.get("status") in ("running", "queued"))
    failed = sum(1 for j in scoped if j.get("status") == "error")
    draft = sum(1 for j in scoped if j.get("status") == "draft")
    denom = ready + failed
    success_rate = round((ready / denom) * 100) if denom > 0 else 0

    hd_count = sum(1 for j in scoped if str((j.get("options") or {}).get("quality") or "hd").lower() == "hd")
    draft_quality_count = len(scoped) - hd_count

    total_voice_sec = round(sum(float(((j.get("layers") or {}).get("voice") or {}).get("duration") or 0.0) for j in scoped), 2)
    voiced_jobs = sum(1 for j in scoped if float(((j.get("layers") or {}).get("voice") or {}).get("duration") or 0.0) > 0)
    avg_voice_sec = round(total_voice_sec / voiced_jobs, 1) if voiced_jobs > 0 else 0.0
    total_scenes = sum(len(((j.get("script") or {}).get("scenes") or [])) for j in scoped)
    seo_ready = sum(
        1
        for j in scoped
        if bool(((j.get("seo") or {}).get("youtube") or {}).get("title") or ((j.get("seo") or {}).get("instagram") or {}).get("first_line"))
    )
    thumbnail_ready = sum(1 for j in scoped if j.get("has_thumbnail"))

    total_views = 0
    total_likes = 0
    total_comments = 0
    total_shares = 0

    layer_keys = ("story", "voice", "visuals", "thumbnail", "publish")
    layer_stats: dict[str, dict[str, Any]] = {
        k: {"done": 0, "running": 0, "error": 0, "pending": 0, "engines": {}}
        for k in layer_keys
    }
    story_models: dict[str, int] = {}
    voice_engines: dict[str, int] = {}
    visual_engines: dict[str, int] = {}
    seo_models: dict[str, int] = {}

    for j in scoped:
        layers = j.get("layers") or {}
        for lk in layer_keys:
            ld = layers.get(lk) if isinstance(layers.get(lk), dict) else {}
            st = str(ld.get("status") or "pending").lower()
            if st not in ("done", "running", "error", "pending"):
                st = "pending"
            layer_stats[lk][st] += 1
            eng = str(ld.get("engine") or ld.get("model") or "").strip()
            if eng:
                _inc(layer_stats[lk]["engines"], eng)
                if lk == "story":
                    _inc(story_models, eng)
                elif lk == "voice":
                    _inc(voice_engines, eng)
                elif lk == "visuals":
                    _inc(visual_engines, eng)
                elif lk == "publish":
                    _inc(seo_models, eng)

        m = j.get("metrics") if isinstance(j.get("metrics"), dict) else {}
        total_views += int(m.get("views") or 0)
        total_likes += int(m.get("likes") or 0)
        total_comments += int(m.get("comments") or 0)
        total_shares += int(m.get("shares") or 0)

    presets = get_channel_presets()
    by_channel: list[dict[str, Any]] = []
    for cid, preset in presets.items():
        ch_jobs = [j for j in all_jobs if j.get("channel_id") == cid]
        ch_ready = sum(1 for j in ch_jobs if j.get("status") == "done" or j.get("has_video"))
        ch_failed = sum(1 for j in ch_jobs if j.get("status") == "error")
        ch_running = sum(1 for j in ch_jobs if j.get("status") in ("running", "queued"))
        ch_denom = ch_ready + ch_failed
        ch_views = sum(int(((j.get("metrics") or {}).get("views") or 0)) for j in ch_jobs if isinstance(j.get("metrics"), dict))
        ch_seo = sum(
            1
            for j in ch_jobs
            if bool(((j.get("seo") or {}).get("youtube") or {}).get("title") or ((j.get("seo") or {}).get("instagram") or {}).get("first_line"))
        )
        by_channel.append({
            "channel_id": cid,
            "label": preset.get("label") or cid,
            "engine": preset.get("engine") or "",
            "total": len(ch_jobs),
            "ready": ch_ready,
            "running": ch_running,
            "failed": ch_failed,
            "success_rate": round((ch_ready / ch_denom) * 100) if ch_denom > 0 else 0,
            "seo_ready": ch_seo,
            "views": ch_views,
        })

    recent_errors = [
        {
            "id": j["id"],
            "channel_id": j.get("channel_id"),
            "title": j.get("title"),
            "stage": j.get("stage"),
            "error": str(j.get("error") or "")[:240],
            "created": j.get("created"),
        }
        for j in scoped
        if j.get("status") == "error"
    ][:8]

    publish_ready = [
        {
            "id": j["id"],
            "channel_id": j.get("channel_id"),
            "title": j.get("title"),
            "created": j.get("created"),
            "quality": str((j.get("options") or {}).get("quality") or "hd").upper(),
            "has_thumbnail": bool(j.get("has_thumbnail")),
            "has_youtube_seo": bool(((j.get("seo") or {}).get("youtube") or {}).get("title")),
            "has_instagram_seo": bool(((j.get("seo") or {}).get("instagram") or {}).get("first_line")),
            "metrics": j.get("metrics") or {"views": 0, "likes": 0, "comments": 0, "shares": 0, "youtube_url": "", "instagram_url": ""},
            "video_url": j.get("video_url") or "",
        }
        for j in scoped
        if j.get("has_video")
    ]

    return {
        "channel_id": cid_filter or "all",
        "summary": {
            "total": len(scoped),
            "ready": ready,
            "running": running,
            "failed": failed,
            "draft": draft,
            "success_rate": success_rate,
            "hd_count": hd_count,
            "draft_quality_count": draft_quality_count,
            "total_voice_sec": total_voice_sec,
            "avg_voice_sec": avg_voice_sec,
            "total_scenes": total_scenes,
            "seo_ready": seo_ready,
            "thumbnail_ready": thumbnail_ready,
            "total_views": total_views,
            "total_likes": total_likes,
            "total_comments": total_comments,
            "total_shares": total_shares,
        },
        "by_channel": by_channel,
        "layers": layer_stats,
        "engines": {
            "story_models": story_models,
            "voice_engines": voice_engines,
            "visual_engines": visual_engines,
            "seo_models": seo_models,
        },
        "recent_errors": recent_errors,
        "publish_ready": publish_ready,
    }


@router.get("/insights/live")
def api_live_insights(channel_id: str = "chupchaap", days: int = 28, refresh: bool = False):
    """Fetch live YouTube Analytics + Instagram Reels Insights (cached 15m in data/social/insights_cache.json)."""
    from ...services.insights import get_live_insights

    return get_live_insights(channel_id=channel_id, days=days, refresh=refresh)


@router.get("/jobs/{job_id}")
def api_get_job(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return _decorate(job)


@router.delete("/jobs/{job_id}")
def api_delete_job(job_id: str):
    if not job_store.delete(job_id):
        raise HTTPException(404, "Job not found.")
    return {"deleted": True, "job_id": job_id}


@router.patch("/jobs/{job_id}/channel")
def api_update_job_channel(job_id: str, req: JobChannelUpdateRequest):
    """Reassign a rendered/draft job to another channel without moving its audio/video files.

    Pending YouTube/Instagram schedule rows are re-pointed at the new channel so the local
    schedulers (JSON queue + the SQLite `ig_scheduled_posts` table) publish through the new
    channel's bound social accounts.
    """
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    channel_id = str(req.channel_id or "").strip().lower()
    if channel_id not in get_channel_presets():
        raise HTTPException(400, f"Unknown channel '{req.channel_id}'.")
    if _is_published(job):
        raise HTTPException(400, "This job is already published and cannot be reassigned.")

    job["channel_id"] = channel_id
    options = job.get("options")
    if isinstance(options, dict):
        options["channel_id"] = channel_id
    job_store.save(job)

    upload_updated = 0
    instagram_updated = 0
    if req.update_schedule:
        try:
            upload_updated = int(upload_scheduler.reassign_channel(job_id, channel_id).get("updated", 0))
        except Exception:
            pass
        try:
            instagram_updated = int(instagram_scheduler.reassign_channel(job_id, channel_id))
        except Exception:
            pass

    return {
        "ok": True,
        "job_id": job_id,
        "channel_id": channel_id,
        "job": _decorate(job),
        "upload_schedule_updated": upload_updated,
        "instagram_schedule_updated": instagram_updated,
    }


@router.post("/hooks")
def api_hooks(req: HooksRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required.")
    tok = ACTIVE_CHANNEL_CTX.set(req.channel_id)
    try:
        return story.generate_hooks(
            topic=req.topic, lang=req.lang, aspect=_aspect_from(req),
            skill_ids=req.skill_ids, count=req.count, notes=req.notes,
            channel_id=req.channel_id,
            script_style=req.script_style, cta_template=req.cta_template,
        )
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)


@router.post("/studio/scripts/hooks")
@router.post("/scripts/hooks")
def api_scored_hooks(req: ScoredHooksRequest):
    source = str(req.topic or req.draft or req.script or req.raw_script or req.text or "").strip()
    if not source:
        raise HTTPException(400, "Provide a topic or draft script.")
    tok = ACTIVE_CHANNEL_CTX.set(req.channel_id)
    try:
        return script_quality.generate_scored_hooks(
            topic=source, draft=source, channel_id=req.channel_id,
            lang=req.lang, skill_ids=req.skill_ids, notes=req.notes,
            script_style=req.script_style, cta_template=req.cta_template,
        )
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)


@router.post("/studio/scripts/humanize")
@router.post("/scripts/humanize")
def api_humanize_script(req: HumanizeScriptRequest):
    source = str(req.script or req.draft or req.raw_script or req.text or req.topic or "").strip()
    if not source:
        raise HTTPException(400, "Provide a draft script to humanize.")
    tok = ACTIVE_CHANNEL_CTX.set(req.channel_id)
    try:
        return script_quality.humanize_script(source, channel_id=req.channel_id, lang=req.lang)
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)


@router.post("/script")
def api_script(req: StoryboardRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required.")
    tok = ACTIVE_CHANNEL_CTX.set(req.channel_id)
    try:
        sb, model, prov, tokens = story.generate_storyboard(
            topic=req.topic, duration=req.duration, scenes=req.scenes,
            lang=req.lang, aspect=_aspect_from(req), chosen_hook=req.chosen_hook,
            skill_ids=req.skill_ids, cast=req.cast, notes=req.notes,
            channel_id=req.channel_id,
            script_style=req.script_style, cta_template=req.cta_template,
        )
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)

    scenes = _normalize_scenes(sb.get("scenes") or [])
    sb["scenes"] = scenes

    result = {
        "script": sb,
        "model": model,
        "provider": prov,
        "tokens": tokens,
        "scenes": scenes,
    }

    if req.job_id:
        job = job_store.get(req.job_id)
        if not job:
            raise HTTPException(404, "Draft job not found.")
        _guard_idle(job)
        jdir = Path(job["dir"])
        sb["title"] = sb.get("title") or job["title"]
        if sb.get("script_style"):
            job["options"]["script_style"] = sb["script_style"]
        if sb.get("cta_template"):
            job["options"]["cta_template"] = sb["cta_template"]
        job["script"] = sb
        (jdir / "script.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
        job["layers"]["story"].update(status="done", model=f"{prov}/{model}")
        _stage_writer(job)(script=sb, title=sb.get("title") or job["title"], progress=0.22)
        result["saved_to_job"] = job["id"]

    return result


@router.post("/script/from-raw")
def api_script_from_raw(req: RawScriptRequest):
    if not req.raw_script.strip():
        raise HTTPException(400, "Paste your script first.")
    tok = ACTIVE_CHANNEL_CTX.set(req.channel_id)
    try:
        sb, model, prov, tokens = story.parse_raw_script_to_storyboard(
            raw_script=req.raw_script,
            verbal_hook=req.verbal_hook,
            text_hook=req.text_hook,
            lang=req.lang,
            aspect=_aspect_from(req),
            target_scenes=req.target_scenes,
            cast=req.cast,
            skill_ids=req.skill_ids,
            channel_id=req.channel_id,
            script_style=req.script_style,
            cta_template=req.cta_template,
        )
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)
    scenes = _normalize_scenes(sb.get("scenes") or [])
    if not scenes:
        raise HTTPException(400, "Could not parse any scenes from the pasted script.")
    sb["scenes"] = scenes

    total_dur = max(10, int(round(sum(float(s.get("duration") or 4.0) for s in scenes))))
    derived_title = str(sb.get("title") or req.text_hook or req.verbal_hook or req.raw_script.strip().splitlines()[0])[:120]
    sb["title"] = derived_title

    if req.job_id:
        job = job_store.get(req.job_id)
        if not job:
            raise HTTPException(404, "Draft job not found.")
        _guard_idle(job)
        job["options"]["lang"] = req.lang
        _store_aspect(job["options"], _aspect_from(req))
        job["options"]["skill_ids"] = req.skill_ids
        job["options"]["duration"] = total_dur
        if sb.get("script_style"):
            job["options"]["script_style"] = sb["script_style"]
        if sb.get("cta_template"):
            job["options"]["cta_template"] = sb["cta_template"]
        if not job["options"].get("topic"):
            job["options"]["topic"] = derived_title
    else:
        job = job_store.create(
            {
                "channel_id": req.channel_id,
                "topic": derived_title,
                "duration": total_dur,
                "scenes": len(scenes),
                "lang": req.lang,
                "aspect": _aspect_from(req),
                "aspect_ratio": _aspect_from(req),
                "chosen_hook": req.verbal_hook,
                "skill_ids": req.skill_ids,
                "script_style": sb.get("script_style"),
                "cta_template": sb.get("cta_template"),
                "quality": "draft",
                "render_mode": "auto",
                "run": False,
            },
            status="draft",
            stage="Draft",
            channel_id=req.channel_id,
        )

    jdir = Path(job["dir"])
    job["script"] = sb
    job["title"] = derived_title
    if req.text_hook.strip() or sb.get("thumbnail_text"):
        job["thumbnail_text"] = req.text_hook.strip() or str(sb.get("thumbnail_text") or "")
    (jdir / "script.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
    job["layers"]["story"].update(status="done", model=f"{prov}/{model}")
    _stage_writer(job)(script=sb, title=derived_title, progress=0.22)

    return {
        "ok": True,
        "job": _decorate(job),
        "script": sb,
        "scenes": scenes,
        "model": model,
        "provider": prov,
        "tokens": tokens,
    }


@router.put("/jobs/{job_id}/script")
def api_save_script(job_id: str, req: SaveScriptRequest):
    """Persist inline storyboard edits (scenes, title, thumbnail_text) onto a job."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    jdir = Path(job["dir"])

    existing: dict[str, Any] = {}
    if (jdir / "script.json").is_file():
        try:
            existing = json.loads((jdir / "script.json").read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    if not existing and isinstance(job.get("script"), dict):
        existing = dict(job["script"])

    sb = dict(req.script) if isinstance(req.script, dict) else dict(existing)
    if req.scenes is not None:
        sb["scenes"] = _normalize_scenes(req.scenes)
    else:
        sb["scenes"] = _normalize_scenes(sb.get("scenes") or [])
    if req.title is not None:
        sb["title"] = req.title
    if req.thumbnail_text is not None:
        sb["thumbnail_text"] = req.thumbnail_text
        job["thumbnail_text"] = req.thumbnail_text
    if req.script_style is not None:
        resolved_style = script_quality.normalize_script_style(req.script_style, channel_id=normalize_channel_id(job.get("channel_id")))
        sb["script_style"] = resolved_style
        job["options"]["script_style"] = resolved_style
    if req.cta_template is not None:
        sb["cta_template"] = req.cta_template
        job["options"]["cta_template"] = req.cta_template

    if not sb["scenes"]:
        raise HTTPException(400, "Storyboard must contain at least one scene.")

    sb["title"] = sb.get("title") or job["title"]
    job["script"] = sb
    job["title"] = sb["title"]
    (jdir / "script.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
    if job["layers"]["story"].get("status") == "pending":
        job["layers"]["story"].update(status="done", model="custom-script")
    job_store.save(job)
    return {"ok": True, "job_id": job_id, "script": sb, "scenes": sb["scenes"]}


@router.post("/jobs")
def api_create_job(req: CreateJobRequest):
    if not req.topic.strip() and not req.script:
        raise HTTPException(400, "Provide a topic or a pre-generated script.")
    quality = req.quality.lower()
    if quality not in ("draft", "hd"):
        raise HTTPException(400, "quality must be 'draft' or 'hd'.")
    if req.render_mode not in ("auto", "local", "colab", "kaggle"):
        raise HTTPException(400, "render_mode must be auto, local, colab or kaggle.")
    options = req.model_dump()
    options["quality"] = quality
    _store_aspect(options, _aspect_from(req))
    if req.visual_render_mode:
        options["visual_render_mode"] = normalize_visual_render_mode(req.visual_render_mode, channel_id=req.channel_id)
    options["caption_style"] = chupchaap_blueprint.normalize_caption_style(req.caption_style)
    if not req.run:
        # Draft-only: create the job record (storyboard can be saved via /api/script with job_id)
        # without submitting anything to the render pool.
        job = job_store.create(options, status="draft", stage="Draft", channel_id=req.channel_id)
        if req.script and isinstance(req.script, dict) and req.script.get("scenes"):
            sb = dict(req.script)
            sb["scenes"] = _normalize_scenes(sb["scenes"])
            job["script"] = sb
            (Path(job["dir"]) / "script.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
            job["layers"]["story"].update(status="done", model="custom-script")
        job_store.save(job)
        return {"ok": True, "job": _decorate(job), "draft": True}
    job = create_and_queue_job(options)
    return {"ok": True, "job": _decorate(job)}


@router.post("/jobs/{job_id}/run")
def api_run_job(job_id: str, req: RunJobRequest):
    """Run all 5 layers automatically on an existing draft/idle job (preserving edited storyboard)."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)

    o = job["options"]
    if req.channel_id is not None:
        o["channel_id"] = req.channel_id
        job["channel_id"] = req.channel_id
    if req.topic is not None:
        o["topic"] = req.topic
        job["title"] = str(req.topic or job["title"])[:120]
    if req.duration is not None:
        o["duration"] = req.duration
    if req.scenes is not None:
        o["scenes"] = req.scenes
    if req.lang is not None:
        o["lang"] = req.lang
    if req.aspect_ratio is not None or req.aspect is not None:
        _store_aspect(o, _aspect_from(req))
    if req.chosen_hook is not None:
        o["chosen_hook"] = req.chosen_hook
    if req.skill_ids is not None:
        o["skill_ids"] = req.skill_ids
    if req.notes is not None:
        o["notes"] = req.notes
    if req.quality is not None:
        q = req.quality.lower()
        if q not in ("draft", "hd"):
            raise HTTPException(400, "quality must be 'draft' or 'hd'.")
        o["quality"] = q
    if req.render_mode is not None:
        if req.render_mode not in ("auto", "local", "colab", "kaggle"):
            raise HTTPException(400, "render_mode must be auto, local, colab or kaggle.")
        o["render_mode"] = req.render_mode
    if req.visual_render_mode is not None:
        vrm = normalize_visual_render_mode(req.visual_render_mode, channel_id=job.get("channel_id"))
        o["visual_render_mode"] = vrm
        job["render_mode"] = vrm
    if req.tts_engine is not None:
        o["tts_engine"] = req.tts_engine
    if req.caption_config is not None:
        o["caption_config"] = req.caption_config
        job["options"]["caption_config"] = req.caption_config
    if req.caption_style is not None:
        o["caption_style"] = chupchaap_blueprint.normalize_caption_style(req.caption_style)
    if req.strict_gpu is not None:
        o["strict_gpu"] = req.strict_gpu
    if req.script_style is not None:
        o["script_style"] = req.script_style
    if req.cta_template is not None:
        o["cta_template"] = req.cta_template
    if req.script is not None and isinstance(req.script, dict) and req.script.get("scenes"):
        sb = dict(req.script)
        sb["scenes"] = _normalize_scenes(sb["scenes"])
        job["script"] = sb
        (Path(job["dir"]) / "script.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")

    job["status"] = "queued"
    job["stage"] = "Queued"
    job["progress"] = 0.0
    job["error"] = None
    job_store.save(job)
    job_store.submit(lambda: run_pipeline(job))
    return {"ok": True, "job": _decorate(job)}


# --------------------------------------------------------------------------------------------
# Per-layer stepper endpoints
# --------------------------------------------------------------------------------------------


@router.post("/jobs/{job_id}/layer1-script")
def api_layer1_script(job_id: str, req: StoryboardRequest):
    """Regenerate or replace the storyboard for a draft job (Layer 1, hand-editable afterwards)."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    req.job_id = job_id
    return api_script(req)


@router.post("/jobs/{job_id}/import-script")
def api_import_script(job_id: str, req: RawScriptRequest):
    """Import a custom script (raw text or pre-parsed scenes) into a draft job."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    
    # Validate job_id matches
    if req.job_id and req.job_id != job_id:
        raise HTTPException(400, "job_id in body must match path parameter.")
    
    jdir = Path(job["dir"])
    
    # If raw_script is provided, parse it into scenes
    if req.raw_script and req.raw_script.strip():
        lines = [line.strip() for line in req.raw_script.strip().split("\n") if line.strip()]
        scenes = []
        total = len(lines)
        for i, line in enumerate(lines):
            speaker = "narrator"
            voiceover = line
            # [Speaker] line format
            m = re.match(r"^\[([^\]]+)\]\s*(.*)$", line, flags=re.I)
            if m:
                sp_id, _disp = story._map_speaker_name(m.group(1))
                speaker = sp_id
                voiceover = (m.group(2) or "").strip() or line
            else:
                # Speaker: line format
                m = re.match(r"^([A-Za-z][A-Za-z0-9_ ]{0,24}):\s*(.*)$", line, flags=re.I)
                if m:
                    sp_id, _disp = story._map_speaker_name(m.group(1))
                    speaker = sp_id
                    voiceover = (m.group(2) or "").strip() or line
            # Sanitize: strip placeholders, markup prefixes, stray Devanagari
            voiceover = story.sanitize_romanized_line(voiceover)
            if not voiceover:
                voiceover = story.sanitize_romanized_line(line)
            # Sensible beat label (avoid generic "SCENE N" template)
            if i == 0:
                chapter = "Opening Hook"
            elif i == total - 1:
                chapter = "Final Payoff"
            else:
                chapter = f"Beat {i + 1}"
            # Smart default expr/action by speaker
            if speaker == "boss":
                expr, action = "angry", "point"
            elif speaker == "bunty":
                expr, action = "smug", "talk"
            elif speaker == "coworker":
                expr, action = "worried", "talk"
            else:
                expr, action = "deadpan", "talk"
            duration = story.estimate_shot_duration(voiceover)
            scenes.append({
                "chapter": chapter,
                "speaker": speaker,
                "voiceover": voiceover,
                "expr": expr,
                "action": action,
                "light": "day",
                "prompt": f"{speaker.title()} speaks expressively inside the office set.",
                "duration": duration,
            })
        scenes = _normalize_scenes(scenes)
        script = {
            "title": job.get("title") or "Imported Script",
            "description": "",
            "hashtags": [],
            "thumbnail_prompt": "",
            "thumbnail_text": "",
            "scenes": scenes,
            "script_style": req.script_style,
            "cta_template": req.cta_template,
        }
    elif req.scenes:
        # Use pre-parsed scenes directly
        script = {
            "title": job.get("title") or "Imported Script",
            "description": "",
            "hashtags": [],
            "thumbnail_prompt": "",
            "thumbnail_text": "",
            "scenes": _normalize_scenes(req.scenes),
            "script_style": req.script_style,
            "cta_template": req.cta_template,
        }
    else:
        raise HTTPException(400, "Either raw_script or scenes must be provided.")
    
    # Save script to job
    job["script"] = script
    (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    
    return {"ok": True, "job_id": job_id, "scenes": len(script["scenes"]), "script": script}


@router.get("/studio/jobs/{job_id}/tts-script")
@router.get("/jobs/{job_id}/tts-script")
def api_job_tts_script(job_id: str, refresh: bool = False, max_speakers: int | None = None):
    """Layer 02 on-demand Hinglish -> Devanagari+English TTS export (cached in the job folder)."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    try:
        script = _read_script(job)
    except HTTPException:
        if isinstance(job.get("script"), dict) and job["script"].get("scenes"):
            script = job["script"]
        else:
            raise
    if not isinstance(script, dict) or not script.get("scenes"):
        raise HTTPException(409, "No storyboard for this job yet. Run Layer 1 first.")
    options = job.get("options") if isinstance(job.get("options"), dict) else {}
    channel_id = normalize_channel_id(job.get("channel_id") or options.get("channel_id"))
    return tts_export.build_tts_export(
        script,
        script_style=options.get("script_style") or script.get("script_style"),
        channel_id=channel_id,
        cta_template=options.get("cta_template") or script.get("cta_template"),
        job_id=job_id,
        job_dir=Path(job["dir"]),
        refresh=refresh,
        max_speakers=max_speakers,
    )


@router.post("/jobs/{job_id}/layer2-voice")
def api_layer2_voice(job_id: str, req: Layer2Request):
    """Synthesize every scene of the stored storyboard and re-stitch voice_master.wav + words.json."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    if (
        not req.force
        and (job.get("options") or {}).get("tts_engine") == "custom_vo"
        and (Path(job["dir"]) / "assets" / "voice_master.wav").is_file()
    ):
        raise HTTPException(
            409,
            "Custom VO is active on this job. Use 'Replace Custom VO' to upload a new recording.",
        )
    jdir = Path(job["dir"])

    if req.script is not None and isinstance(req.script, dict) and req.script.get("scenes"):
        script = dict(req.script)
        script["scenes"] = _normalize_scenes(script["scenes"])
        job["script"] = script
        (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    elif req.scenes is not None:
        script = _read_script(job) if (jdir / "script.json").is_file() else {"title": job["title"], "scenes": []}
        script["scenes"] = _normalize_scenes(req.scenes)
        job["script"] = script
        (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        script = _read_script(job)

    scenes = script.get("scenes") or []
    lang = str(job["options"].get("lang") or "hinglish")

    channel_id = normalize_channel_id(job.get("channel_id"))
    tok = ACTIVE_CHANNEL_CTX.set(channel_id)
    job["layers"]["voice"]["status"] = "running"
    job_store.save(job)
    try:
        vo = voice.synthesize(
            scenes=scenes,
            job_dir=jdir,
            lang=lang,
            cast_voices=req.cast_voices,
            tts_engine=req.tts_engine,
            channel_id=channel_id,
            bgm_path=req.bgm_path or str((job.get("options") or {}).get("bgm_path") or "") or None,
            use_cache=not req.force_refresh,
        )
    except Exception as e:
        job["layers"]["voice"]["status"] = "error"
        job_store.save(job)
        raise HTTPException(500, str(e)) from e
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)

    voiceovers = _enrich_voiceovers(job_id, vo.get("voiceovers") or [], scenes)
    job["layers"]["voice"].update(status="done", engine=vo["engine"], duration=vo["duration"])
    job["options"]["tts_engine"] = req.tts_engine
    job["voiceovers"] = voiceovers
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "engine": vo["engine"],
        "provider_used": vo.get("provider_used"),
        "fallback_reason": vo.get("fallback_reason"),
        "duration": vo["duration"],
        "words": vo["words"],
        "voiceovers": voiceovers,
        "scene_audio_urls": [v["audio_url"] for v in voiceovers],
        "master_wav": vo["master_wav"],
        "bgm_mix_wav": vo.get("bgm_mix_wav") or "",
        "bgm_ducked": bool(vo.get("bgm_ducked")),
        "audio_url": f"/api/jobs/{job_id}/assets/voice_master.wav",
        "scenes": len(scenes),
    }


@router.post("/jobs/{job_id}/layer2-scene/{scene_idx}")
def api_layer2_scene(job_id: str, scene_idx: int, req: Layer2SceneRequest):
    """Re-record one scene (custom text/speaker/emotion/duration) and re-stitch voice_master.wav + words.json in seconds."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    if (
        not req.force
        and (job.get("options") or {}).get("tts_engine") == "custom_vo"
        and (Path(job["dir"]) / "assets" / "voice_master.wav").is_file()
    ):
        raise HTTPException(
            409,
            "Custom VO is active on this job. Use 'Replace Custom VO' to upload a new recording.",
        )
    jdir = Path(job["dir"])
    script = _read_script(job)
    scenes = script.get("scenes") or []
    if scene_idx < 0 or scene_idx >= len(scenes):
        raise HTTPException(400, f"Scene {scene_idx + 1} does not exist (storyboard has {len(scenes)} scenes).")

    if req.text is not None:
        scenes[scene_idx]["voiceover"] = req.text
    if req.speaker is not None:
        scenes[scene_idx]["speaker"] = req.speaker
    if req.emotion is not None:
        scenes[scene_idx]["expr"] = req.emotion
    if req.duration is not None:
        scenes[scene_idx]["duration"] = float(req.duration)

    # Persist the edited storyboard so a later "Run All" keeps the retake.
    job["script"] = script
    (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")

    channel_id = normalize_channel_id(job.get("channel_id"))
    tok = ACTIVE_CHANNEL_CTX.set(channel_id)
    lang = str(job["options"].get("lang") or "hinglish")
    job["layers"]["voice"]["status"] = "running"
    job_store.save(job)
    try:
        result = voice.retake_scene(
            scenes=scenes,
            scene_idx=scene_idx,
            job_dir=jdir,
            lang=lang,
            cast_voices=req.cast_voices,
            tts_engine=req.tts_engine,
            channel_id=channel_id,
            bgm_path=req.bgm_path or str((job.get("options") or {}).get("bgm_path") or "") or None,
        )
    except Exception as e:
        job["layers"]["voice"]["status"] = "error"
        job_store.save(job)
        raise HTTPException(500, str(e)) from e
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)

    voiceovers = _enrich_voiceovers(job_id, result.get("voiceovers") or [], scenes)
    job["layers"]["voice"].update(status="done", engine=result.get("engine"), duration=result.get("duration"))
    job["voiceovers"] = voiceovers
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "scene": scene_idx + 1,
        "retake_index": result.get("retake_index"),
        "engine": result.get("engine"),
        "duration": result.get("duration"),
        "words": result.get("words"),
        "voiceovers": voiceovers,
        "scene_audio_urls": [v["audio_url"] for v in voiceovers],
        "master_wav": result.get("master_wav"),
        "bgm_mix_wav": result.get("bgm_mix_wav") or "",
        "bgm_ducked": bool(result.get("bgm_ducked")),
        "audio_url": f"/api/jobs/{job_id}/assets/voice_master.wav",
    }


@router.post("/jobs/{job_id}/layer2-upload-vo")
async def api_layer2_upload_vo(
    job_id: str,
    request: Request,
    file: UploadFile = File(...),
    trim_pauses: bool = Form(False),
):
    """Upload a custom master VO (.mp3/.wav/.m4a), optionally trim pauses, transcode to 48kHz voice_master.wav, and align words.json.

    Pause trimming is OFF by default: a narrated master keeps its dramatic pauses and whispered
    outros verbatim. When explicitly requested it uses a conservative gate that only collapses
    near-silence (< -55dB for > 0.80s), so quiet speech is never stripped.
    """
    q_trim = request.query_params.get("trim_pauses")
    if q_trim is not None:
        trim_pauses = q_trim.strip().lower() not in ("0", "false", "no", "off")
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)

    suffix = Path(file.filename or "").suffix.lower() or ".mp3"
    if suffix not in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm", ".aac", ".opus"):
        raise HTTPException(400, f"Unsupported audio format '{suffix}'. Upload .mp3, .wav, or .m4a.")

    jdir = Path(job["dir"])
    assets_dir = jdir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    script = _read_script(job)
    scenes = script.get("scenes") or []

    tmp_raw = assets_dir / f"_custom_vo_raw{suffix}"
    master_wav = assets_dir / "voice_master.wav"
    job["layers"]["voice"]["status"] = "running"
    job_store.save(job)
    channel_id = normalize_channel_id(job.get("channel_id"))
    tok = ACTIVE_CHANNEL_CTX.set(channel_id)
    try:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(400, "Uploaded audio file is empty.")
        tmp_raw.write_bytes(raw_bytes)
        did_trim = False
        if trim_pauses:
            conv_trim = run_ffmpeg([
                "-i", str(tmp_raw),
                "-af", CUSTOM_VO_TRIM_FILTER,
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(master_wav),
            ])
            if conv_trim.returncode == 0 and master_wav.is_file() and float(probe(master_wav).get("duration") or 0.0) >= 0.4:
                did_trim = True

        if not did_trim:
            conv = run_ffmpeg([
                "-i", str(tmp_raw),
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(master_wav),
            ])
            if conv.returncode != 0 or not master_wav.is_file():
                raise RuntimeError(f"FFmpeg audio conversion failed: {conv.stderr[:250]}")

        total_dur = max(1.0, float(probe(master_wav).get("duration") or 0.0))
        vo_entries, words, align_engine = voice.align_custom_vo(master_wav, scenes, total_dur)
        (jdir / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    except HTTPException:
        job["layers"]["voice"]["status"] = "error"
        job_store.save(job)
        raise
    except Exception as e:
        job["layers"]["voice"]["status"] = "error"
        job_store.save(job)
        raise HTTPException(500, str(e)) from e
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)
        tmp_raw.unlink(missing_ok=True)

    voiceovers = _enrich_voiceovers(job_id, vo_entries, scenes)
    dur_rounded = round(total_dur, 2)
    job["layers"]["voice"].update(status="done", engine=align_engine, duration=dur_rounded)
    job["options"]["tts_engine"] = "custom_vo"
    job["voiceovers"] = voiceovers

    # Always re-snap an existing episode.json to the aligned voiceover boundaries (never keep the
    # old Edge-TTS timings after uploading a shorter/longer custom VO), preserving hand edits.
    ep_file = jdir / "episode.json"
    if ep_file.is_file() or (isinstance(job.get("blueprint"), dict) and job["blueprint"].get("shots")):
        try:
            ep = json.loads(ep_file.read_text(encoding="utf-8")) if ep_file.is_file() else dict(job["blueprint"])
            ep = remotion_renderer.sync_episode_to_voiceovers(
                ep, voiceovers, total_dur, aligner=align_engine, words=words,
            )
            remotion_renderer.save_episode_blueprint(
                ep, words, jdir, master_wav=str(master_wav),
            )
            job["blueprint"] = ep
        except Exception:
            traceback.print_exc()

    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "engine": align_engine,
        "duration": dur_rounded,
        "words": words,
        "voiceovers": voiceovers,
        "master_wav": str(master_wav),
        "audio_url": f"/api/jobs/{job_id}/assets/voice_master.wav",
        "scenes": len(scenes),
    }


@router.post("/jobs/{job_id}/scenes/{scene_index}/audio")
async def api_job_scene_audio_upload(
    job_id: str,
    scene_index: int,
    file: UploadFile = File(...),
):
    """Upload one scene's audio (.wav/.mp3/.m4a/.ogg), normalize it into the scene's
    line_{n:03d}.wav slot, update the scene's duration/provider metadata, and rebuild
    voice_master.wav from all available scene clips."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".wav", ".mp3", ".m4a", ".ogg"):
        raise HTTPException(400, f"Unsupported audio format '{suffix}'. Upload .wav, .mp3, .m4a, or .ogg.")
    jdir = Path(job["dir"])
    script = _read_script(job)
    scenes = script.get("scenes") or []
    if scene_index < 0 or scene_index >= len(scenes):
        raise HTTPException(400, f"Scene {scene_index + 1} does not exist (storyboard has {len(scenes)} scenes).")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(400, "Uploaded audio file is empty.")

    assets_dir = jdir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    raw_path = assets_dir / f"_scene_audio_upload{suffix}"
    job.setdefault("layers", {}).setdefault("voice", {})["status"] = "running"
    job_store.save(job)
    try:
        raw_path.write_bytes(raw_bytes)
        result = voice.upload_scene_audio(scenes, scene_index, jdir, raw_path)
        raw_path.unlink(missing_ok=True)
        result["voiceovers"] = _enrich_voiceovers(job_id, result["voiceovers"], scenes)
        job["script"] = script
        (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        job["voiceovers"] = result["voiceovers"]
        job["layers"]["voice"].update(status="done", duration=result["duration"])
        job_store.save(job)
        # Re-snap an existing episode.json to the rebuilt voiceover boundaries so
        # Layer 3 Remotion stays in exact sync with the scene timings.
        ep_file = jdir / "episode.json"
        if ep_file.is_file() or (isinstance(job.get("blueprint"), dict) and job["blueprint"].get("shots")):
            try:
                ep = json.loads(ep_file.read_text(encoding="utf-8")) if ep_file.is_file() else dict(job["blueprint"])
                ep = remotion_renderer.sync_episode_to_voiceovers(
                    ep, result["voiceovers"], float(result["duration"]), words=result["words"],
                )
                remotion_renderer.save_episode_blueprint(ep, result["words"], jdir, master_wav=str(Path(result["master_wav"])))
                job["blueprint"] = ep
            except Exception:
                traceback.print_exc()
    except HTTPException:
        raw_path.unlink(missing_ok=True)
        job.setdefault("layers", {}).setdefault("voice", {})["status"] = "error"
        job_store.save(job)
        raise
    except Exception as e:
        raw_path.unlink(missing_ok=True)
        job.setdefault("layers", {}).setdefault("voice", {})["status"] = "error"
        job_store.save(job)
        raise HTTPException(500, str(e)) from e

    scene_vo = next((v for v in result["voiceovers"] if v.get("scene") == scene_index + 1), None)
    scene_dur = float(scene_vo["duration"]) if scene_vo else float((scenes[scene_index] or {}).get("duration") or 0.0)
    return {
        "ok": True,
        "job_id": job_id,
        "scene": scene_index + 1,
        "scene_duration": scene_dur,
        "audio_url": f"/api/jobs/{job_id}/assets/line_{scene_index + 1:03d}.wav",
        "master_wav": f"/api/jobs/{job_id}/assets/voice_master.wav",
        "master_audio_url": f"/api/jobs/{job_id}/assets/voice_master.wav",
        "voiceovers": result["voiceovers"],
        "words": result["words"],
        "duration": result["duration"],
    }


@router.get("/jobs/{job_id}/video")
def api_job_video(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    mp4 = Path(job["dir"]) / "clips" / "final.mp4"
    if not mp4.is_file():
        raise HTTPException(404, "Video not rendered yet.")
    return FileResponse(
        mp4,
        media_type="video/mp4",
        filename=f"leviathon-{job_id}.mp4",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/jobs/{job_id}/thumbnail")
def api_job_thumbnail(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    jdir = Path(job["dir"])
    for cand in (jdir / "clips" / "thumbnail.jpg", jdir / "clips" / "final.jpg", jdir / "thumbnail.jpg"):
        if cand.is_file():
            return FileResponse(cand, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
    raise HTTPException(404, "No thumbnail for this job.")


@router.post("/jobs/{job_id}/layer3-direct")
def api_layer3_direct(job_id: str, req: Layer3DirectRequest):
    """Run the AI Shot Director on the stored storyboard and return the editable episode.json blueprint (no GPU time spent yet)."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    jdir = Path(job["dir"])
    script = _read_script(job)
    skill_ids = list(job["options"].get("skill_ids") or ["cartoon_3d_short"])
    aspect = _aspect_from(req, fallback=_job_aspect(job))
    vrm = normalize_visual_render_mode(req.visual_render_mode or job_visual_render_mode(job), channel_id=job.get("channel_id"))
    job["render_mode"] = vrm
    job["options"]["visual_render_mode"] = vrm

    words_file = jdir / "words.json"
    words: list[dict[str, Any]] = []
    if words_file.is_file():
        try:
            words = json.loads(words_file.read_text(encoding="utf-8"))
        except Exception:
            words = []

    voiceovers = job.get("voiceovers") or []
    master_wav = jdir / "assets" / "voice_master.wav"
    total_dur = remotion_renderer.resolve_episode_duration(
        jdir, script, voiceovers=voiceovers, master_wav=str(master_wav) if master_wav.is_file() else "",
    )

    # ChupChaap 2D: deterministic beat-blueprint builder instead of the 3D shot director.
    if vrm == CHUPCHAAP_2D_MODE:
        caption_style = chupchaap_blueprint.normalize_caption_style(
            req.caption_style if req.caption_style is not None else job["options"].get("caption_style")
        )
        job["options"]["caption_style"] = caption_style
        job["layers"]["visuals"]["status"] = "running"
        job_store.save(job)
        try:
            law_title = chupchaap_blueprint.derive_law_title(
                str(job["options"].get("topic") or script.get("title") or "")
            )
            blueprint = chupchaap_blueprint.build_chupchaap_blueprint(
                script=script,
                words=words,
                total_duration=total_dur,
                job_dir=jdir,
                aspect=aspect,
                fps=30,
                episode_id=job_id,
                channel=str(job.get("channel_id") or ""),
                law_title=law_title,
                title=str(script.get("title") or job.get("title") or ""),
                caption_style=caption_style,
            )
            bp_errors = chupchaap_blueprint.validate_chupchaap_blueprint(blueprint)
            if bp_errors:
                raise RuntimeError("Invalid chupchaap_2d/v1 blueprint:\n- " + "\n- ".join(bp_errors[:12]))
        except Exception as e:
            job["layers"]["visuals"]["status"] = "error"
            job_store.save(job)
            raise HTTPException(500, str(e)) from e
        (jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE).write_text(
            json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        job["layers"]["visuals"].update(status="done", model="chupchaap_2d_builder", visual_render_mode=vrm)
        job["blueprint"] = blueprint
        job_store.save(job)
        return {
            "ok": True,
            "job_id": job_id,
            "blueprint": blueprint,
            "visual_render_mode": vrm,
            "shots": [],
            "set_id": None,
            "total_frames": blueprint.get("total_frames"),
            "beats": blueprint.get("beats", []),
            "caption_style": caption_style,
            "meta": blueprint.get("meta", {}),
            "catalog": ASSET_CATALOG,
        }

    job["layers"]["visuals"]["status"] = "running"
    job_store.save(job)
    try:
        blueprint = director.direct_episode(
            script=script,
            words=words,
            total_duration=total_dur,
            job_dir=jdir,
            aspect=aspect,
            fps=30,
            skill_ids=skill_ids,
            voiceovers=voiceovers,
            default_set=req.default_set,
            default_light=req.default_light,
            director_score=req.director_score or job.get("director_score"),
        )
    except Exception as e:
        job["layers"]["visuals"]["status"] = "error"
        job_store.save(job)
        raise HTTPException(500, str(e)) from e

    blueprint["visual_render_mode"] = vrm
    # MP3: the director regenerates the blueprint, so re-stamp the Layer-03 office mood here.
    # An explicit request value wins; otherwise keep whatever the job already had.
    blueprint["office_mood"] = normalize_office_mood(
        req.office_mood if req.office_mood else job.get("blueprint", {}).get("office_mood")
    ) or DEFAULT_OFFICE_MOOD
    job["office_mood"] = blueprint["office_mood"]
    job["options"]["office_mood"] = blueprint["office_mood"]
    job["layers"]["visuals"].update(status="done", model=blueprint.get("_meta", {}).get("model"), visual_render_mode=vrm)
    job["blueprint"] = blueprint
    if blueprint.get("director_score"):
        job["director_score"] = blueprint["director_score"]
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "blueprint": blueprint,
        "visual_render_mode": vrm,
        "shots": blueprint.get("shots", []),
        "set_id": blueprint.get("set_id"),
        "total_frames": blueprint.get("total_frames"),
        "meta": blueprint.get("_meta", {}),
        "catalog": ASSET_CATALOG,
    }


def _prepare_edited_episode(raw_ep: dict[str, Any], total_dur: float) -> dict[str, Any]:
    """Convert frame-indexed shots (`a`/`b`) to seconds (`start_sec`/`end_sec`) so edits keep exact timing."""
    ep = dict(raw_ep)
    fps = int(ep.get("fps") or 30)
    shots = []
    for s in ep.get("shots") or []:
        if not isinstance(s, dict):
            continue
        sc = dict(s)
        if sc.get("start_sec") is None and sc.get("a") is not None:
            sc["start_sec"] = round(float(sc["a"]) / max(1, fps), 3)
            if sc.get("b") is not None:
                sc["end_sec"] = round(float(sc["b"]) / max(1, fps), 3)
            sc.pop("trigger_word_index", None)
        shots.append(sc)
    ep["shots"] = shots
    return ep


@router.post("/jobs/{job_id}/layer3-render")
def api_layer3_render(job_id: str, req: Layer3RenderRequest):
    """Render Layer 3 from the stored (optionally hand-edited) blueprint: draft 0.5x or HD 1.0x, local or GPU worker."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    jdir = Path(job["dir"])
    script = _read_script(job)

    quality = req.quality.lower()
    if quality not in ("draft", "hd"):
        quality = "hd"
    if req.render_mode not in ("auto", "local", "colab", "kaggle"):
        raise HTTPException(400, "render_mode must be auto, local, colab or kaggle.")

    render_mode = req.render_mode if req.render_mode != "auto" else "auto"
    aspect = _aspect_from(req, fallback=_job_aspect(job))
    _store_aspect(job["options"], aspect)
    if req.caption_config is not None:
        # Persist the Layer 03 caption choice so a later "Run All" / re-render keeps it.
        job["options"]["caption_config"] = req.caption_config
    if req.strict_gpu is not None:
        # Persist so a later pipeline-run / rerender keeps the same fail-fast behavior.
        job["options"]["strict_gpu"] = req.strict_gpu
    vrm = normalize_visual_render_mode(req.visual_render_mode or job_visual_render_mode(job), channel_id=job.get("channel_id"))
    job["render_mode"] = vrm
    job["options"]["visual_render_mode"] = vrm
    caption_config = job["options"].get("caption_config") or None

    words_file = jdir / "words.json"
    words: list[dict[str, Any]] = []
    if words_file.is_file():
        try:
            words = json.loads(words_file.read_text(encoding="utf-8"))
        except Exception:
            words = []

    voiceovers = job.get("voiceovers") or []
    master_wav = jdir / "assets" / "voice_master.wav"
    total_dur = remotion_renderer.resolve_episode_duration(
        jdir, script, voiceovers=voiceovers, master_wav=str(master_wav) if master_wav.is_file() else "",
    )

    # ChupChaap 2D: dedicated props/SFX/fast-CPU render path (engine embeds VO+SFX,
    # so there is no ffmpeg mux and no remotion-3d _write_props involvement).
    if vrm == CHUPCHAAP_2D_MODE:
        caption_style = chupchaap_blueprint.normalize_caption_style(
            req.caption_style if req.caption_style is not None else job["options"].get("caption_style")
        )
        job["options"]["caption_style"] = caption_style
        job["options"]["quality"] = quality
        job["options"]["render_mode"] = render_mode
        job["layers"]["visuals"]["status"] = "running"
        job["layers"]["visuals"]["quality"] = quality
        _update = _stage_writer(job)
        _update(
            status="running",
            stage=f"Layer 3 · Rendering ChupChaap 2D ({quality.upper()})",
            progress=LAYER3_START,
            error=None,
        )
        try:
            # Accept a hand-edited chupchaap blueprint; otherwise reuse the stored
            # episode or build fresh from the L1 script + L2 Whisper words.
            if req.episode is not None and req.episode.get("schema_version") == "chupchaap_2d/v1":
                blueprint = req.episode
            elif (jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE).is_file():
                blueprint = json.loads(
                    (jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE).read_text(encoding="utf-8")
                )
            else:
                law_title = chupchaap_blueprint.derive_law_title(
                    str(job["options"].get("topic") or script.get("title") or "")
                )
                blueprint = chupchaap_blueprint.build_chupchaap_blueprint(
                    script=script,
                    words=words,
                    total_duration=total_dur,
                    job_dir=jdir,
                    aspect=aspect,
                    fps=30,
                    episode_id=job_id,
                    channel=str(job.get("channel_id") or ""),
                    law_title=law_title,
                    title=str(script.get("title") or job.get("title") or ""),
                    caption_style=caption_style,
                )
            bp_errors = chupchaap_blueprint.validate_chupchaap_blueprint(blueprint)
            if bp_errors:
                raise RuntimeError("Invalid chupchaap_2d/v1 blueprint:\n- " + "\n- ".join(bp_errors[:12]))
            vis = chupchaap_renderer.render_chupchaap_episode(
                blueprint=blueprint,
                words=words,
                job_dir=jdir,
                master_wav=str(master_wav) if master_wav.is_file() else "",
                render_mode=render_mode,
                quality=quality,
                caption_style=caption_style,
                on_progress=lambda f: _update(progress=LAYER3_START + LAYER3_SPAN * f),
                on_stage=lambda s: _update(stage=f"Layer 3 - {s}"),
                strict_gpu=req.strict_gpu,
            )
            job["layers"]["visuals"].update(
                status="done",
                engine=vis["engine"],
                render_mode=vis["render_mode"],
                visual_render_mode=vis.get("visual_render_mode") or vrm,
                scale=vis.get("scale"),
            )
            job["blueprint"] = vis.get("blueprint") or blueprint
            _update(blueprint=job["blueprint"], progress=1.0, status="done", stage="Ready", error=None)
        except Exception as e:
            (jdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
            job["layers"]["visuals"]["status"] = "error"
            _update(status="error", stage="Failed", error=str(e))
            raise HTTPException(500, str(e)) from e

        return {
            "ok": True,
            "job_id": job_id,
            "quality": quality,
            "render_mode": vis["render_mode"],
            "visual_render_mode": vis.get("visual_render_mode") or vrm,
            "composition_id": vis.get("composition_id"),
            "scale": vis.get("scale"),
            "status": "done",
            "blueprint": vis.get("blueprint") or blueprint,
            "caption_style": caption_style,
            "video_url": f"/api/jobs/{job_id}/video",
        }

    # Accept a hand-edited blueprint; otherwise use existing episode.json or direct from storyboard.
    if req.episode is not None:
        prepared = _prepare_edited_episode(req.episode, total_dur)
        blueprint = validate_blueprint(
            prepared,
            total_duration=total_dur,
            words=words,
            aspect=aspect,
            fps=int(prepared.get("fps") or 30),
        )
        blueprint["_meta"] = {"model": "hand-edited", "provider": "user", "tokens": 0, "mode": "user_blueprint"}
        (jdir / "episode.json").write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
        job["blueprint"] = blueprint
    elif (jdir / "episode.json").is_file():
        blueprint = json.loads((jdir / "episode.json").read_text(encoding="utf-8"))
    else:
        blueprint = director.direct_episode(
            script=script,
            words=words,
            total_duration=total_dur,
            job_dir=jdir,
            aspect=aspect,
            fps=30,
            skill_ids=list(job["options"].get("skill_ids") or ["cartoon_3d_short"]),
            voiceovers=voiceovers,
        )

    job["options"]["quality"] = quality
    job["options"]["render_mode"] = render_mode
    job["layers"]["visuals"]["status"] = "running"
    job["layers"]["visuals"]["quality"] = quality

    _update = _stage_writer(job)
    _update(
        status="running",
        stage=f"Layer 3 · Rendering 3D ({quality.upper()})",
        progress=LAYER3_START,
        error=None,
    )
    try:
        blueprint["visual_render_mode"] = vrm
        vis = remotion_renderer.render_blueprint(
            blueprint=blueprint,
            words=words,
            job_dir=jdir,
            master_wav=str(master_wav) if master_wav.is_file() else "",
            render_mode=render_mode,
            quality=quality,
            on_progress=lambda f: _update(progress=LAYER3_START + LAYER3_SPAN * f),
            on_stage=lambda s: _update(stage=f"Layer 3 - {s}"),
            voiceovers=voiceovers,
            aligner=str(job["layers"]["voice"].get("engine") or "custom-vo"),
            caption_config=caption_config,
            strict_gpu=req.strict_gpu,
            aspect_ratio=aspect,
            visual_render_mode=vrm,
        )
        job["layers"]["visuals"].update(
            status="done",
            engine=vis["engine"],
            render_mode=vis["render_mode"],
            visual_render_mode=vis.get("visual_render_mode") or vrm,
            scale=vis.get("scale"),
        )
        _update(blueprint=vis["blueprint"], progress=1.0, status="done", stage="Ready", error=None)
    except Exception as e:
        (jdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        job["layers"]["visuals"]["status"] = "error"
        _update(status="error", stage="Failed", error=str(e))
        raise HTTPException(500, str(e)) from e

    return {
        "ok": True,
        "job_id": job_id,
        "quality": quality,
        "render_mode": vis["render_mode"],
        "visual_render_mode": vis.get("visual_render_mode") or vrm,
        "composition_id": vis.get("composition_id"),
        "scale": vis.get("scale"),
        "status": "done",
        "blueprint": vis["blueprint"],
        "video_url": f"/api/jobs/{job_id}/video",
    }


class FarmWorkerRequest(BaseModel):
    name: str | None = None  # e.g. "vm1"
    url: str = ""  # e.g. "https://...trycloudflare.com"
    worker_id: str | None = None  # explicit id; defaults to slug(name)
    gpu: str | None = None


class FarmEnqueueRequest(BaseModel):
    worker_id: str = "auto"  # specific VM id/name, or "auto" for shortest queue
    job_id: str
    scale: float | None = None
    concurrency: int | None = None
    quality: str | None = None  # draft | hd (when scale omitted)
    episode_title: str | None = None
    composition_id: str | None = None
    episode: dict[str, Any] | None = None  # hand-edited blueprint; persisted before enqueue
    aspect: str | None = None
    aspect_ratio: str | None = None
    visual_render_mode: str | None = None
    caption_config: dict[str, Any] | None = None


# --------------------------------------------------------------------------------------------
# Multi-VM parallel render farm (per-VM FIFO queues; see services/render_queue.py)
# --------------------------------------------------------------------------------------------


@router.get("/studio/farm")
def api_farm_snapshot():
    """Return every VM worker plus all queue items (each worker embeds its own queue)."""
    return farm_manager.snapshot()


@router.post("/studio/farm/workers")
def api_farm_add_worker(req: FarmWorkerRequest):
    """Add/update a VM (`name` like `vm1`, `url` like a trycloudflare tunnel) and ping `/health`."""
    worker = farm_manager.upsert_worker(name=req.name, url=req.url, worker_id=req.worker_id, gpu=req.gpu)
    snap = farm_manager.snapshot()
    return {"ok": True, "worker": worker, "workers": snap["workers"], "items": snap["items"]}


@router.delete("/studio/farm/workers/{worker_id}")
def api_farm_remove_worker(worker_id: str):
    """Remove a VM. Rejected (409) while that VM is currently running a render."""
    try:
        farm_manager.remove_worker(worker_id)
    except WorkerBusyError as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    snap = farm_manager.snapshot()
    return {"ok": True, "worker_id": worker_id, "workers": snap["workers"], "items": snap["items"]}


@router.post("/studio/farm/enqueue")
def api_farm_enqueue(req: FarmEnqueueRequest):
    """Enqueue a job render immediately (<100ms, no render/ping inline).

    `worker_id="auto"` picks the VM with the shortest queue. A hand-edited
    `episode` blueprint (Layer 03) is persisted to the job first so the VM
    renders exactly what is on screen — this is still just a fast file write.
    """
    if not str(req.job_id or "").strip():
        raise HTTPException(400, "job_id is required.")
    job = job_store.get(req.job_id)
    if job is not None and (req.episode is not None or req.caption_config is not None or req.aspect_ratio or req.aspect):
        try:
            jdir = Path(job["dir"])
            if req.caption_config is not None:
                job.setdefault("options", {})["caption_config"] = req.caption_config
            aspect = _aspect_from(req, fallback=_job_aspect(job))
            _store_aspect(job["options"], aspect)
            if req.episode is not None:
                script = _read_script(job)
                words: list[dict[str, Any]] = []
                words_file = jdir / "words.json"
                if words_file.is_file():
                    try:
                        words = json.loads(words_file.read_text(encoding="utf-8"))
                    except Exception:
                        words = []
                voiceovers = job.get("voiceovers") or []
                master_wav = jdir / "assets" / "voice_master.wav"
                total_dur = remotion_renderer.resolve_episode_duration(
                    jdir, script, voiceovers=voiceovers,
                    master_wav=str(master_wav) if master_wav.is_file() else "",
                )
                prepared = _prepare_edited_episode(req.episode, total_dur)
                blueprint = validate_blueprint(
                    prepared, total_duration=total_dur, words=words, aspect=aspect,
                    fps=int(prepared.get("fps") or 30),
                )
                blueprint["_meta"] = {"model": "hand-edited", "provider": "user", "tokens": 0, "mode": "farm_enqueue"}
                if req.visual_render_mode:
                    blueprint["visual_render_mode"] = normalize_visual_render_mode(
                        req.visual_render_mode, channel_id=job.get("channel_id")
                    )
                (jdir / "episode.json").write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
                job["blueprint"] = blueprint
            job_store.save(job)
        except HTTPException:
            raise
        except Exception:
            traceback.print_exc()
    try:
        item = farm_manager.enqueue(
            worker_id=req.worker_id or "auto",
            job_id=req.job_id,
            scale=req.scale,
            concurrency=req.concurrency,
            episode_title=req.episode_title,
            composition_id=req.composition_id,
            quality=req.quality,
        )
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return {"ok": True, "item": item}


@router.delete("/studio/farm/queue/{queue_id}")
def api_farm_delete_queue_item(queue_id: str):
    """Cancel a `queued` item, or delete a `done`/`error`/`cancelled` card. Running -> 409."""
    try:
        result = farm_manager.cancel_or_delete(queue_id)
    except WorkerBusyError as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return {"ok": True, "queue_id": queue_id, "status": result["status"], "item": result.get("item")}


# --------------------------------------------------------------------------------------------
# Two-lane background render queue (colab lane + local lane; see services/render_queue.py)
# --------------------------------------------------------------------------------------------

class RenderQueueEnqueueRequest(BaseModel):
    job_id: str = ""
    episode: dict[str, Any] | None = None  # same hand-edited blueprint payload as layer3-render
    aspect: str | None = None
    aspect_ratio: str | None = None
    visual_render_mode: str | None = None
    quality: str = "hd"
    render_mode: str = "auto"  # auto | local | colab | kaggle
    caption_config: dict[str, Any] | None = None
    force: bool = False
    strict_gpu: bool | None = None
    scale: float | None = None
    concurrency: int | None = None
    use_remote: bool | None = None
    remote_url: str | None = None
    worker_url: str | None = None
    lane: str | None = None  # colab | local (wins over render_mode/use_remote when set)
    composition_id: str | None = None
    episode_title: str | None = None


def _revert_job_after_queue_cancel(job_id: str) -> None:
    """Undo the enqueue-time ``queued`` job status after a queued item is cancelled."""
    job = job_store.get(job_id)
    if not job or job.get("status") != "queued":
        return
    still_active = any(
        i.get("job_id") == job_id and i.get("status") in ("queued", "running")
        for i in render_queue.list_items(limit=0)
    )
    if still_active:
        return
    try:
        has_video = (Path(job["dir"]) / "clips" / "final.mp4").is_file()
    except Exception:
        has_video = False
    job["status"] = "done" if has_video else "draft"
    job["stage"] = "Ready" if has_video else "Draft"
    if has_video:
        job["progress"] = 1.0
    job_store.save(job)


@router.post("/studio/render-queue")
def api_enqueue_render_queue(req: RenderQueueEnqueueRequest):
    """Enqueue a Layer 3 render onto the colab or local lane and return immediately (<100ms).

    Accepts the same payload as ``POST /api/jobs/{job_id}/layer3-render`` (with ``job_id`` in
    the body) plus ``scale``/``concurrency``/``use_remote``/``remote_url``/``lane``. A
    hand-edited ``episode`` blueprint is persisted first (fast file write, like the farm
    enqueue) so the background worker renders exactly what is on screen; the slow render
    itself runs in a lane worker thread and streams progress into the queue item.
    """
    job_id = str(req.job_id or "").strip()
    if not job_id:
        raise HTTPException(400, "job_id is required.")
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    if req.render_mode not in ("auto", "local", "colab", "kaggle"):
        raise HTTPException(400, "render_mode must be auto, local, colab or kaggle.")
    if req.lane is not None and str(req.lane).strip().lower() not in ("colab", "local"):
        raise HTTPException(400, "lane must be 'colab' or 'local'.")
    quality = str(req.quality or "hd").lower()
    if quality not in ("draft", "hd"):
        quality = "hd"
    if req.scale is not None:
        try:
            quality = "draft" if float(req.scale) < 1.0 else "hd"
        except (TypeError, ValueError):
            pass

    payload: dict[str, Any] = req.model_dump()
    payload["quality"] = quality
    lane = RenderQueueManager.resolve_lane(payload)
    payload["lane"] = lane
    lane_label = "T4" if lane == "colab" else "LOCAL"

    # Fast prep only (no rendering inline): persist caption/aspect/visual choices and any
    # hand-edited blueprint so the lane worker renders the on-screen state.
    try:
        jdir = Path(job["dir"])
        options = job.setdefault("options", {})
        if req.caption_config is not None:
            options["caption_config"] = req.caption_config
        if req.strict_gpu is not None:
            options["strict_gpu"] = req.strict_gpu
        aspect = _aspect_from(req, fallback=_job_aspect(job))
        _store_aspect(options, aspect)
        vrm = normalize_visual_render_mode(
            req.visual_render_mode or job_visual_render_mode(job), channel_id=job.get("channel_id")
        )
        job["render_mode"] = vrm
        options["visual_render_mode"] = vrm
        options["quality"] = quality
        options["render_mode"] = req.render_mode
        if req.episode is not None:
            script = _read_script(job)
            words: list[dict[str, Any]] = []
            words_file = jdir / "words.json"
            if words_file.is_file():
                try:
                    loaded = json.loads(words_file.read_text(encoding="utf-8"))
                    words = loaded if isinstance(loaded, list) else []
                except Exception:
                    words = []
            voiceovers = job.get("voiceovers") or []
            master_wav = jdir / "assets" / "voice_master.wav"
            total_dur = remotion_renderer.resolve_episode_duration(
                jdir, script, voiceovers=voiceovers,
                master_wav=str(master_wav) if master_wav.is_file() else "",
            )
            prepared = _prepare_edited_episode(req.episode, total_dur)
            blueprint = validate_blueprint(
                prepared, total_duration=total_dur, words=words, aspect=aspect,
                fps=int(prepared.get("fps") or 30),
            )
            blueprint["_meta"] = {"model": "hand-edited", "provider": "user", "tokens": 0, "mode": "render_queue"}
            blueprint["visual_render_mode"] = vrm
            (jdir / "episode.json").write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
            job["blueprint"] = blueprint
        job["status"] = "queued"
        job["stage"] = f"Layer 3 · Queued ({lane_label})"
        job["progress"] = 0.0
        job["error"] = None
        job_store.save(job)
    except HTTPException:
        raise
    except Exception:
        traceback.print_exc()

    item = render_queue.enqueue(
        job_id=job_id,
        payload=payload,
        episode_title=req.episode_title or str(job.get("title") or ""),
        composition_id=req.composition_id,
        lane=lane,
        quality=quality,
    )
    return {"ok": True, "item": item}


@router.get("/studio/render-queue")
def api_list_render_queue():
    """Return the most recent 30 render-queue items plus live lane counts."""
    snap = render_queue.snapshot(limit=30)
    return {"items": snap["items"], "active_count": snap["active_count"], "queued_count": snap["queued_count"]}


@router.delete("/studio/render-queue/{queue_id}")
def api_delete_render_queue_item(queue_id: str):
    """Cancel a `queued` item (skipped by its lane worker), or remove a finished/errored
    item from the list. Cancelling a running item -> 409."""
    try:
        result = render_queue.cancel_or_delete(queue_id)
    except WorkerBusyError as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if result.get("status") == "cancelled":
        cancelled_job_id = str((result.get("item") or {}).get("job_id") or "")
        if cancelled_job_id:
            _revert_job_after_queue_cancel(cancelled_job_id)
    return {"ok": True, "queue_id": queue_id, "status": result["status"], "item": result.get("item")}


_FRAME_MAX_BYTES = 25 * 1024 * 1024
_BED_MAX_BYTES = 60 * 1024 * 1024


def _job_shot_refs(job: dict[str, Any], jdir: Path) -> list[dict[str, Any]]:
    """Ordered [{shot_id, shot_index(0-based)}] in shot [a, b] order (the order frames map onto)."""
    blueprint: dict[str, Any] = {}
    ep_file = jdir / "episode.json"
    if ep_file.is_file():
        try:
            loaded = json.loads(ep_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                blueprint = loaded
        except Exception:
            blueprint = {}
    if not blueprint.get("shots") and isinstance(job.get("blueprint"), dict):
        blueprint = job["blueprint"]
    shots = [s for s in (blueprint.get("shots") or []) if isinstance(s, dict)]
    shots.sort(key=lambda s: (float(s.get("a") or 0), float(s.get("b") or 0)))
    return [
        {"shot_id": str(s.get("id") or f"shot_{i + 1:02d}"), "shot_index": i}
        for i, s in enumerate(shots)
    ]


def _frame_listing(job_id: str, job: dict[str, Any], jdir: Path) -> list[dict[str, Any]]:
    refs = _job_shot_refs(job, jdir)
    listing = []
    for pos, path in enumerate(remotion_renderer.sorted_frame_files(jdir)):
        ref = refs[pos] if pos < len(refs) else {}
        listing.append(
            {
                "filename": path.name,
                "url": f"/api/jobs/{job_id}/frames/{path.name}",
                "shot_id": ref.get("shot_id"),
                "shot_index": ref.get("shot_index"),
            }
        )
    return listing


def _mark_job_2d(job: dict[str, Any]) -> str:
    job["render_mode"] = "2d_frames"
    if isinstance(job.get("options"), dict):
        job["options"]["visual_render_mode"] = "2d_frames"
    if isinstance(job.get("layers"), dict) and isinstance(job["layers"].get("visuals"), dict):
        job["layers"]["visuals"]["visual_render_mode"] = "2d_frames"
    return "2d_frames"


@router.post("/jobs/{job_id}/frames")
async def api_upload_frames(
    job_id: str,
    files: list[UploadFile] = File(...),
    shot_id: str | None = Form(None),
    shot_index: int | None = Form(None),
):
    """Upload still frames for 2D mode.

    Single frame: pass `shot_id` (or 0-based `shot_index`) with one file; it is stored as
    `shot_{NN}{ext}` so it lands on that shot. Bulk: pass many files named 01.png, 02.png, ...
    and they map in natural-sorted order onto the job's shots (see renderer.stamp_frame_sources).
    """
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    if not files:
        raise HTTPException(400, "No frame files provided.")
    single = shot_id is not None or shot_index is not None
    if single and len(files) != 1:
        raise HTTPException(400, "Single-shot upload expects exactly one file; omit shot_id/shot_index for bulk upload.")

    jdir = Path(job["dir"])
    frames_dir = jdir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    refs = _job_shot_refs(job, jdir)

    def _slot_for_single() -> int | None:
        if shot_index is not None:
            if shot_index < 0:
                raise HTTPException(400, "shot_index must be >= 0.")
            return int(shot_index) + 1  # 0-based index -> 1-based slot in the filename
        for ref in refs:
            if ref["shot_id"] == shot_id:
                return int(ref["shot_index"]) + 1
        return None

    saved: list[str] = []
    for upload in files:
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in remotion_renderer.FRAME_EXTENSIONS:
            raise HTTPException(400, f"Unsupported frame format '{ext}'. Allowed: {', '.join(remotion_renderer.FRAME_EXTENSIONS)}")
        data = await upload.read()
        if not data:
            raise HTTPException(400, f"Uploaded frame '{upload.filename}' is empty.")
        if len(data) > _FRAME_MAX_BYTES:
            raise HTTPException(413, f"Frame '{upload.filename}' exceeds the 25 MB limit.")
        if single:
            slot = _slot_for_single()
            if slot is not None:
                for existing in frames_dir.glob(f"shot_{slot:02d}.*"):
                    existing.unlink(missing_ok=True)
                # A bulk-uploaded file (01.png, 02.png, ...) may currently occupy this slot by
                # sorted position; evict it so the single-shot still is the one that maps here.
                occupants = remotion_renderer.sorted_frame_files(jdir)
                if 0 <= slot - 1 < len(occupants):
                    occupants[slot - 1].unlink(missing_ok=True)
                dest = frames_dir / f"shot_{slot:02d}{ext}"
            else:
                safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(shot_id or "shot")).strip("_") or "shot"
                for existing in frames_dir.glob(f"shot_{safe_id}.*"):
                    existing.unlink(missing_ok=True)
                dest = frames_dir / f"shot_{safe_id}{ext}"
        else:
            stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(upload.filename or "frame").stem).strip("_") or "frame"
            dest = frames_dir / f"{stem}{ext}"
            suffix_n = 2
            while dest.exists():
                dest = frames_dir / f"{stem}_{suffix_n}{ext}"
                suffix_n += 1
        dest.write_bytes(data)
        saved.append(dest.name)

    vrm = _mark_job_2d(job)
    job_store.save(job)
    return {
        "ok": True,
        "job_id": job_id,
        "saved": saved,
        "frames": _frame_listing(job_id, job, jdir),
        "count": len(_frame_listing(job_id, job, jdir)),
        "visual_render_mode": vrm,
    }


@router.get("/jobs/{job_id}/frames/{filename}")
def api_job_frame(job_id: str, filename: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    safe = Path(filename).name
    path = Path(job["dir"]) / "frames" / safe
    if not path.is_file():
        raise HTTPException(404, "Frame not found.")
    return FileResponse(path)


@router.post("/jobs/{job_id}/bed")
async def api_upload_bed(job_id: str, file: UploadFile = File(...)):
    """Upload the optional 2D bed-music track (bed.wav/bed.mp3), mixed under the voice at ~-18 dB."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in remotion_renderer.BED_AUDIO_EXTENSIONS:
        raise HTTPException(400, f"Unsupported bed-audio format '{ext}'. Allowed: {', '.join(remotion_renderer.BED_AUDIO_EXTENSIONS)}")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Uploaded bed audio is empty.")
    if len(data) > _BED_MAX_BYTES:
        raise HTTPException(413, "Bed audio exceeds the 60 MB limit.")
    jdir = Path(job["dir"])
    jdir.mkdir(parents=True, exist_ok=True)
    for existing in jdir.glob("bed.*"):
        if existing.is_file() and existing.suffix.lower() in remotion_renderer.BED_AUDIO_EXTENSIONS:
            existing.unlink(missing_ok=True)
    dest = jdir / f"bed{ext}"
    dest.write_bytes(data)
    return {
        "ok": True,
        "job_id": job_id,
        "filename": dest.name,
        "url": f"/api/jobs/{job_id}/bed",
        "visual_render_mode": job_visual_render_mode(job),
    }


@router.get("/jobs/{job_id}/bed")
def api_job_bed(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    bed = remotion_renderer.detect_bed_audio(Path(job["dir"]))
    if bed is None:
        raise HTTPException(404, "No bed audio uploaded for this job.")
    return FileResponse(bed)


@router.post("/jobs/{job_id}/clips/upload")
async def api_clips_upload(job_id: str, file: UploadFile = File(...)):
    """Upload an external clip (mp4/mov/webm/etc.) to the job's external_clips/ folder."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)

    suffix = Path(file.filename or "").suffix.lower() or ".mp4"
    allowed = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
    if suffix not in allowed:
        raise HTTPException(400, f"Unsupported video format '{suffix}'. Allowed: {', '.join(sorted(allowed))}")

    jdir = Path(job["dir"])
    clip_dir = clip_stitcher._clip_dir(jdir)
    clip_dir.mkdir(parents=True, exist_ok=True)

    # Generate unique filename
    stem = re.sub(r"[^a-z0-9_-]+", "_", Path(file.filename or "clip").stem.lower()).strip("_") or "clip"
    candidate = clip_dir / f"{stem}{suffix}"
    idx = 2
    while candidate.exists():
        candidate = clip_dir / f"{stem}_{idx}{suffix}"
        idx += 1

    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty.")
    candidate.write_bytes(content)

    # Return clip info
    info = clip_stitcher.get_clip_info(candidate)
    return {
        "ok": True,
        "job_id": job_id,
        "filename": candidate.name,
        "path": str(candidate),
        "size_bytes": len(content),
        "duration": info.get("duration", 0),
        "width": info.get("width", 0),
        "height": info.get("height", 0),
        "has_audio": info.get("has_audio", False),
    }


@router.post("/jobs/{job_id}/layer3-stitch")
def api_layer3_stitch(job_id: str, req: ClipStitchRequest):
    """Normalize all uploaded clips to 1080x1920@30fps yuv420p 48kHz stereo and stitch them into one MP4."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)

    jdir = Path(job["dir"])
    uploaded_all = clip_stitcher._list_uploaded_clips(jdir)
    failed: list[str] = []
    ordered_names = req.filenames or req.clip_filenames
    if ordered_names:
        by_name = {p.name: p for p in uploaded_all}
        uploaded: list[Path] = []
        for name in ordered_names:
            base = Path(str(name)).name
            candidate = by_name.get(base)
            if candidate is not None and candidate not in uploaded:
                uploaded.append(candidate)
            elif base not in failed:
                failed.append(base)
    else:
        uploaded = uploaded_all
    if not uploaded:
        raise HTTPException(400, "No clips uploaded. Upload clips first via /api/jobs/{job_id}/clips/upload")

    normalized: list[Path] = []
    for src in uploaded:
        norm = clip_stitcher.normalize_clip(
            src,
            jdir,
            watermark_crop=req.watermark_crop,
            watermark_crop_pct=req.watermark_crop_pct,
            clip_audio_volume=req.clip_audio_volume,
        )
        if norm:
            normalized.append(norm)
        else:
            failed.append(src.name)

    if not normalized:
        raise HTTPException(500, f"All clips failed to normalize: {failed}")

    out_name = Path(req.output_name or clip_stitcher.STITCHED_OUTPUT).name
    stitched = clip_stitcher.stitch_clips(jdir, out_name, clips=normalized)
    if not stitched:
        raise HTTPException(500, "Stitching failed")

    clips_dir = jdir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(stitched, clips_dir / "final.mp4")
    job["layers"]["visuals"].update(status="done", engine="clip-stitcher", render_mode="upload")
    job["options"]["video_source"] = "external_clips"
    job["options"]["layer3_stitch"] = {
        "watermark_crop": req.watermark_crop,
        "watermark_crop_pct": req.watermark_crop_pct,
        "burn_subtitles": req.burn_subtitles,
        "clip_audio_volume": req.clip_audio_volume,
        "bgm_volume": req.bgm_volume,
        "bgm_path": req.bgm_path,
        "output_name": out_name,
    }
    job["has_video"] = True
    job["video_url"] = f"/api/jobs/{job_id}/video"
    job_store.save(job)

    info = clip_stitcher.get_clip_info(stitched)
    return {
        "ok": True,
        "job_id": job_id,
        "stitched_file": stitched.name,
        "stitched_path": str(stitched),
        "duration": info.get("duration", 0),
        "width": info.get("width", 0),
        "height": info.get("height", 0),
        "normalized_count": len(normalized),
        "failed_clips": failed,
        "video_url": f"/api/jobs/{job_id}/clips/{stitched.name}",
        "final_video_url": f"/api/jobs/{job_id}/video",
        "seo_unlocked": True,
        "publish_unlocked": True,
    }


@router.get("/jobs/{job_id}/clips")
def api_list_job_clips(job_id: str):
    """List all uploaded/normalized/stitched clips for a job."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    jdir = Path(job["dir"])
    clips = clip_stitcher.list_job_clips(jdir)
    return {"job_id": job_id, "clips": clips}


@router.get("/jobs/{job_id}/clips/{filename}")
def api_get_job_clip(job_id: str, filename: str):
    """Serve a clip file (uploaded, normalized, or stitched)."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    jdir = Path(job["dir"])

    # Check normalized first, then uploaded, then stitched
    for base in (clip_stitcher._normalized_dir(jdir), clip_stitcher._clip_dir(jdir)):
        f = base / filename
        if f.is_file():
            return FileResponse(f, media_type="video/mp4", headers={"Cache-Control": "no-store"})

    raise HTTPException(404, "Clip not found.")


@router.post("/jobs/{job_id}/video/upload")
async def api_video_upload(job_id: str, file: UploadFile = File(...), use_as_final: bool = Form(True)):
    """Upload a custom MP4 video to use as the final rendered output.
    When use_as_final=true, replaces clips/final.mp4 and unlocks SEO/Publish layers."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)

    suffix = Path(file.filename or "").suffix.lower() or ".mp4"
    if suffix not in {".mp4", ".mov", ".mkv", ".webm"}:
        raise HTTPException(400, f"Unsupported video format '{suffix}'. Use MP4, MOV, MKV, or WebM.")

    jdir = Path(job["dir"])
    clips_dir = jdir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    # Validate it's actually a video
    tmp_path = clips_dir / f"_tmp_upload{suffix}"
    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty.")
    tmp_path.write_bytes(content)

    # Probe to verify
    info = clip_stitcher.get_clip_info(tmp_path)
    if info.get("duration", 0) <= 0.1:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(400, "Uploaded file is not a valid video (no duration).")

    # Move to final.mp4 if requested
    if use_as_final:
        final_mp4 = clips_dir / "final.mp4"
        if final_mp4.exists():
            final_mp4.unlink()
        tmp_path.rename(final_mp4)
        out_path = final_mp4
        video_url = f"/api/jobs/{job_id}/video"
    else:
        # Keep with original name
        stem = re.sub(r"[^a-z0-9_-]+", "_", Path(file.filename or "custom_video").stem.lower()).strip("_")
        dst = clips_dir / f"{stem}{suffix}"
        idx = 2
        while dst.exists():
            dst = clips_dir / f"{stem}_{idx}{suffix}"
            idx += 1
        tmp_path.rename(dst)
        out_path = dst
        video_url = f"/api/jobs/{job_id}/clips/{dst.name}"

    # Update job to mark as having video (unlocks SEO/Publish)
    job["layers"]["visuals"].update(status="done", engine="custom-upload", render_mode="upload")
    job["options"]["video_source"] = "custom_upload"
    job["has_video"] = True
    job["video_url"] = video_url
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "filename": out_path.name,
        "path": str(out_path),
        "duration": info.get("duration", 0),
        "width": info.get("width", 0),
        "height": info.get("height", 0),
        "has_audio": info.get("has_audio", False),
        "video_url": video_url,
        "seo_unlocked": True,
        "publish_unlocked": True,
    }


@router.post("/jobs/{job_id}/layer4-thumbnail")
def api_layer4_thumbnail(job_id: str, req: Layer4Request):
    """Extract a frame from final.mp4 and burn a bold High-CTR headline onto clips/final.jpg & clips/thumbnail.jpg via Pillow."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    jdir = Path(job["dir"])
    final_mp4 = jdir / "clips" / "final.mp4"
    if not final_mp4.is_file():
        raise HTTPException(409, "No rendered MP4 yet — render Layer 3 first.")

    script = _read_script_or_video_fallback(job)
    text = req.text if req.text is not None else str(script.get("thumbnail_text") or job["options"].get("topic") or "")
    at_sec = req.at_sec
    if at_sec is None or at_sec < 0:
        dur = float(probe(final_mp4).get("duration") or 4.0)
        at_sec = round(min(max(0.5, dur * 0.25), max(0.5, dur - 0.5)), 2)

    thumb_path = jdir / "clips" / "thumbnail.jpg"
    final_jpg = jdir / "clips" / "final.jpg"
    try:
        tg = thumbnail_layer.render_thumbnail(
            video=final_mp4, out_jpg=thumb_path, text=text, at_sec=at_sec, width=1080,
        )
    except Exception:
        from ...core.media import extract_frame

        if not extract_frame(final_mp4, thumb_path, at_sec=max(0.0, float(at_sec)), width=1080):
            raise HTTPException(500, "Could not extract a frame for the thumbnail.")
        tg = {"width": 1080, "height": 1920, "text": text, "at_sec": round(float(at_sec), 3)}

    shutil.copy2(thumb_path, final_jpg)
    script["thumbnail_text"] = text
    (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    job["script"] = script
    job["layers"]["thumbnail"].update(status="done", engine="pillow-headline")
    job["thumbnail_text"] = text
    job["thumbnail_url"] = f"/api/jobs/{job_id}/thumbnail"
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "thumbnail_url": f"/api/jobs/{job_id}/thumbnail",
        "thumbnail_text": text,
        "at_sec": tg.get("at_sec"),
        "width": tg.get("width"),
        "height": tg.get("height"),
    }


@router.post("/jobs/{job_id}/layer5-publish")
def api_layer5_publish(job_id: str, req: Layer5Request):
    """Generate the YouTube + Instagram publish pack from the stored storyboard."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Draft job not found.")
    _guard_idle(job)
    script = _read_script_or_video_fallback(job)
    skill_ids = list(req.skill_ids or job["options"].get("skill_ids") or DEFAULT_SKILLS)
    lang = str(job["options"].get("lang") or "hinglish")

    channel_id = normalize_channel_id(job.get("channel_id"))
    tok = ACTIVE_CHANNEL_CTX.set(channel_id)
    job["layers"]["publish"]["status"] = "running"
    job_store.save(job)
    try:
        pub = publish.optimize_publish_pack(
            topic=str(job["options"].get("topic") or job.get("title") or ""),
            script=script,
            lang=lang,
            skill_ids=skill_ids,
        )
    finally:
        ACTIVE_CHANNEL_CTX.reset(tok)
    job["layers"]["publish"].update(status="done", model=pub["model"])
    job["seo"] = pub["pack"]
    job_store.save(job)

    return {
        "ok": True,
        "job_id": job_id,
        "pack": pub["pack"],
        "model": pub["model"],
        "provider": pub["provider"],
        "tokens": pub["tokens"],
    }


@router.put("/jobs/{job_id}/seo")
def api_save_seo(job_id: str, req: SaveSeoRequest):
    """Persist user edits to the YouTube + Instagram publish pack."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    job["seo"] = req.pack
    job_store.save(job)
    return {"ok": True, "job_id": job_id, "pack": req.pack}


@router.put("/jobs/{job_id}/metrics")
def api_save_job_metrics(job_id: str, req: JobMetricsRequest):
    """Persist post-publish YouTube/Instagram performance metrics on a job."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    metrics = {
        "views": max(0, int(req.views)),
        "likes": max(0, int(req.likes)),
        "comments": max(0, int(req.comments)),
        "shares": max(0, int(req.shares)),
        "youtube_url": str(req.youtube_url or "").strip(),
        "instagram_url": str(req.instagram_url or "").strip(),
    }
    job["metrics"] = metrics
    job_store.save(job)
    return {"ok": True, "job_id": job_id, "metrics": metrics}


@router.put("/jobs/{job_id}/director-score")
def api_save_director_score(job_id: str, req: SaveDirectorScoreRequest):
    """Persist edits to the 6-Cue Director's Score onto the job and episode.json."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    score = normalize_director_score(req.director_score)
    job["director_score"] = score
    jdir = Path(job["dir"])
    ep_file = jdir / "episode.json"
    if ep_file.is_file():
        try:
            ep = json.loads(ep_file.read_text(encoding="utf-8"))
            if isinstance(ep, dict):
                ep["director_score"] = score
                ep_file.write_text(json.dumps(ep, indent=2, ensure_ascii=False), encoding="utf-8")
                job["blueprint"] = ep
        except Exception:
            pass
    elif isinstance(job.get("blueprint"), dict):
        job["blueprint"]["director_score"] = score
    job_store.save(job)
    return {"ok": True, "job_id": job_id, "director_score": score}


_STILL_ACTION_MAP: dict[str, tuple[str, str]] = {
    "walk": ("walk", "determined"),
    "talk": ("talk", "neutral"),
    "type": ("sit", "curious"),
    "point": ("point", "proud"),
    "panic": ("shock", "panicked"),
    "celebrate": ("jump", "happy"),
    "idle": ("idle", "neutral"),
    "think": ("idle", "confused"),
}

_STILL_CAST_PRESETS: dict[str, dict[str, Any]] = {
    "bunty": {"id": "bunty", "role": "protagonist", "outfit_color": "#E05A36", "hat": "curly", "scale": 1.0},
    "viraj": {"id": "viraj", "role": "storyteller", "outfit_color": "#D97706", "hat": "short", "scale": 1.0},
    "boss": {"id": "boss", "role": "authority", "outfit_color": "#2B4C7E", "hat": "short", "scale": 1.06},
    "coworker": {"id": "coworker", "role": "coworker", "outfit_color": "#2E8B57", "hat": "short", "scale": 0.98},
}


def _map_still_set(set_id: str) -> str:
    if set_id in ASSET_CATALOG["sets"]:
        return set_id
    if set_id == "deserted_classroom":
        return "lab_interior"
    return "office_interior"


@router.post("/render/still")
def api_render_still(req: RenderStillRequest):
    """1-Frame Still Preview Gate: render a single Remotion 3D frame PNG for visual approval before full MP4."""
    t0 = time.time()
    words: list[dict[str, Any]] = []
    caption_config: dict[str, Any] | None = None
    fx_config: dict[str, Any] | None = None

    if req.job_id:
        job = job_store.get(req.job_id)
        if not job:
            raise HTTPException(404, "Job not found.")
        jdir = Path(job["dir"])
        props_file = jdir / "remotion_props.json"
        ep_file = jdir / "episode.json"

        blueprint: dict[str, Any] | None = None
        if props_file.is_file():
            try:
                props = json.loads(props_file.read_text(encoding="utf-8"))
                blueprint = props.get("blueprint")
                words = list(props.get("words") or [])
                caption_config = props.get("captionConfig")
                fx_config = props.get("fxConfig")
            except Exception:
                blueprint = None
        if blueprint is None and ep_file.is_file():
            try:
                blueprint = json.loads(ep_file.read_text(encoding="utf-8"))
            except Exception:
                blueprint = None
        if blueprint is None and isinstance(job.get("blueprint"), dict):
            blueprint = dict(job["blueprint"])
        if not blueprint or not blueprint.get("shots"):
            raise HTTPException(409, "No directed blueprint for this job yet. Direct Layer 3 or use ad-hoc shot preview.")

        if not words and (jdir / "words.json").is_file():
            try:
                words = json.loads((jdir / "words.json").read_text(encoding="utf-8"))
            except Exception:
                words = []
        if caption_config is None:
            caption_config = job.get("options", {}).get("caption_config")

        shots = blueprint["shots"]
        s_idx = max(0, min(len(shots) - 1, int(req.shot_index or 0)))
        sh = shots[s_idx]
        if req.frame is not None:
            frame_idx = max(0, min(int(blueprint.get("total_frames") or 90) - 1, int(req.frame)))
        else:
            a = int(sh.get("a") or 0)
            b = int(sh.get("b") or (a + 60))
            frame_idx = (a + b) // 2

        blueprint = dict(blueprint)
        from .assets import get_persisted_cast_map
        from ...engines.remotion_3d.schema import merge_cast_roster

        blueprint = merge_cast_roster(blueprint, get_persisted_cast_map())
        chosen_vs = str(req.visual_style or req.style or blueprint.get("visual_style") or blueprint.get("style") or "roundfolk_3d")
        blueprint["visual_style"] = chosen_vs
        blueprint["set_id"] = _map_still_set(str(blueprint.get("set_id") or "office_interior"))
        blueprint["shots"] = [
            {
                **s,
                "set_id": _map_still_set(str(s.get("set_id") or blueprint["set_id"])),
                "visual_style": str(req.visual_style or s.get("visual_style") or chosen_vs),
            }
            for s in shots
        ]

        fname = f"still_s{s_idx + 1:02d}_f{frame_idx}_{uuid.uuid4().hex[:6]}.png"
        out_path = jdir / "stills" / fname
        still_url = f"/api/jobs/{req.job_id}/stills/{fname}"
    else:
        mapped_set = _map_still_set(req.set_id)
        anchors = ASSET_CATALOG["sets"][mapped_set]["anchors"]
        eng_action, eng_expr = _STILL_ACTION_MAP.get(req.action.strip().lower(), (req.action.strip().lower(), "neutral"))
        if eng_action not in ASSET_CATALOG["actions"]:
            eng_action = "talk"

        # Choose an open anchor when walking so Remotion keeps the walk cycle enabled.
        chosen_anchor = anchors[0]
        if eng_action == "walk":
            for cand in ("cubicle_aisle", "sidewalk_left", "crosswalk_center", "street_start", "path_bend", "plaza_center"):
                if cand in anchors:
                    chosen_anchor = cand
                    break

        char_id = str(req.character_id or "").strip().lower()
        from .assets import get_persisted_cast_map
        persisted_cast = get_persisted_cast_map()
        merged_presets = {**_STILL_CAST_PRESETS, **persisted_cast}

        cast_list: list[dict[str, Any]] = []
        if isinstance(req.cast, list) and req.cast:
            for c in req.cast:
                if isinstance(c, dict) and (c.get("id") or c.get("name")):
                    cid = str(c.get("id") or "custom").strip().lower()
                    cast_list.append({**merged_presets.get(cid, {}), **c, "id": cid})
        elif isinstance(req.cast, str) and req.cast.strip().lower() in merged_presets:
            char_id = req.cast.strip().lower()

        if not cast_list:
            preset_char = merged_presets.get(char_id or "bunty") or merged_presets.get("bunty") or next(iter(merged_presets.values()))
            cast_list = [preset_char]

        lead_id = str(cast_list[0]["id"])
        cam = req.camera_preset if req.camera_preset in ASSET_CATALOG["camera_presets"] else "tracking_side"
        light = req.light if req.light in ASSET_CATALOG["lighting_presets"] else "day"

        chosen_vs = str(req.visual_style or req.style or "roundfolk_3d")
        blueprint = {
            "title": "Shot Still Preview",
            "set_id": mapped_set,
            "style": req.style or "roundfolk_3d",
            "visual_style": chosen_vs,
            "fps": 30,
            "total_frames": 90,
            "aspect": "9:16",
            "director_score": normalize_director_score(req.director_score),
            "cast": cast_list,
            "shots": [
                {
                    "id": "shot_01",
                    "a": 0,
                    "b": 90,
                    "set_id": mapped_set,
                    "visual_style": chosen_vs,
                    "light": light,
                    "camera_preset": cam,
                    "camera_roll_deg": 0.0,
                    "dof_blur_px": 0.0,
                    "xfade": False,
                    "flash_at_start": False,
                    "impact_kick": False,
                    "foreground_prop": "",
                    "props": normalize_shot_props(req.props, max_props=3) if hasattr(req, "props") else [],
                    "crowd_mode": "none",
                    "actors": [
                        {
                            "cast_id": lead_id,
                            "anchor": chosen_anchor,
                            "expression": eng_expr,
                            "action": eng_action,
                            "facing": "camera",
                        }
                    ],
                    "sfx": [],
                    "beat_note": f"{lead_id} {req.action} in {req.set_id}",
                    "hud_badge": None,
                }
            ],
        }
        frame_idx = max(0, min(89, int(req.frame if req.frame is not None else 36)))
        cap_words = [w for w in str(req.caption_text or "").strip().split() if w]
        if cap_words:
            step = 2.8 / len(cap_words)
            words = [
                {"w": w, "s": round(i * step, 3), "e": round((i + 1) * step, 3), "speaker": lead_id}
                for i, w in enumerate(cap_words)
            ]
        caption_config = {"enabled": bool(cap_words), "fontFamily": req.font or "Poppins ExtraBold"}
        fname = f"adhoc_{uuid.uuid4().hex[:10]}.png"
        out_path = settings.stills_dir / fname
        still_url = f"/api/render/stills/{fname}"

    try:
        remotion_renderer.render_still_frame(
            blueprint=blueprint,
            frame_index=frame_idx,
            output_path=out_path,
            words=words,
            caption_config=caption_config,
            fx_config=fx_config,
            scale=req.scale,
        )
    except Exception as e:
        raise HTTPException(500, str(e)) from e

    return {
        "ok": True,
        "still_url": still_url,
        "frame": frame_idx,
        "elapsed_s": round(time.time() - t0, 2),
    }


@router.get("/render/stills/{filename}")
def api_get_adhoc_still(filename: str):
    if Path(filename).name != filename or ".." in filename:
        raise HTTPException(400, "Invalid still filename.")
    p = (settings.stills_dir / filename).resolve()
    if p.parent != settings.stills_dir.resolve() or not p.is_file():
        raise HTTPException(404, "Still not found.")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/jobs/{job_id}/stills/{filename}")
def api_get_job_still(job_id: str, filename: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    if Path(filename).name != filename or ".." in filename:
        raise HTTPException(400, "Invalid still filename.")
    stills_dir = (Path(job["dir"]) / "stills").resolve()
    p = (stills_dir / filename).resolve()
    if p.parent != stills_dir or not p.is_file():
        raise HTTPException(404, "Still not found.")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/jobs/{job_id}/assets/{filename}")
def api_job_asset(job_id: str, filename: str):
    """Serve a job asset (e.g. voice_master.wav or scene_01_norm.wav) for inline playback."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    if Path(filename).name != filename or ".." in filename:
        raise HTTPException(400, "Invalid asset filename.")
    assets_dir = (Path(job["dir"]) / "assets").resolve()
    asset = (assets_dir / filename).resolve()
    if asset.parent != assets_dir or not asset.is_file():
        raise HTTPException(404, "Asset not found.")
    media = "audio/wav" if filename.lower().endswith(".wav") else "audio/mpeg"
    return FileResponse(asset, media_type=media, filename=filename, headers={"Cache-Control": "no-store"})


_CAPTION_ANIM_TO_STYLE: dict[str, str] = {
    "pop": "bold",
    "box": "pill",
    "fill": "karaoke",
    "none": "minimal",
    "bold": "bold",
    "pill": "pill",
    "karaoke": "karaoke",
    "minimal": "minimal",
}


@router.put("/jobs/{job_id}/blueprint")
def api_save_blueprint(job_id: str, req: SaveBlueprintRequest):
    """Persist direct timeline/shot edits (split <=7s, set/cast/action/camera/light) to episode.json & props."""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    _guard_idle(job)
    if not isinstance(req.blueprint, dict) or not req.blueprint.get("shots"):
        raise HTTPException(400, "Blueprint must include at least one shot.")
    jdir = Path(job["dir"])
    bp = dict(req.blueprint)
    if "director_score" in bp:
        bp["director_score"] = normalize_director_score(bp.get("director_score"))
        job["director_score"] = bp["director_score"]
    (jdir / "episode.json").write_text(json.dumps(bp, indent=2, ensure_ascii=False), encoding="utf-8")
    props_file = jdir / "remotion_props.json"
    if props_file.is_file():
        try:
            props = json.loads(props_file.read_text(encoding="utf-8"))
        except Exception:
            props = {}
        props["blueprint"] = bp
        props["aspectRatio"] = normalize_episode_aspect_ratio(
            bp.get("aspectRatio") or bp.get("aspect"), fallback=_job_aspect(job)
        )
        props_file.write_text(json.dumps(props, indent=2), encoding="utf-8")
    job["blueprint"] = bp
    job_store.save(job)
    return {"ok": True, "job": _decorate(job), "blueprint": bp}


@router.post("/studio/auto-batch")
def api_studio_auto_batch(req: AutoBatchRequest):
    """1-Click Automated Shorts Pipeline: queue 1 to 10 sequential CPU-safe Shorts jobs."""
    raw_topics = [str(t or "").strip() for t in req.topics if str(t or "").strip()]
    if not raw_topics:
        raise HTTPException(400, "Provide at least 1 topic.")
    if len(raw_topics) > 10:
        raise HTTPException(400, "Batch accepts at most 10 topics at a time.")

    preset = get_channel_presets().get(req.channel_id) or {}
    lang = str(req.lang or ("hinglish" if req.channel_id == "chupchaap" else "english"))
    skill_ids = list(preset.get("default_skills") or DEFAULT_SKILLS)
    tts_engine = "elevenlabs" if req.voice_engine == "elevenlabs" else (
        "edge" if req.voice_engine in ("edge_tts", "edge") else (
            "sarvam" if req.voice_engine == "sarvam" else (
                "google_ai_studio" if req.voice_engine == "google_ai_studio" else "auto"
            )
        )
    )
    style = _CAPTION_ANIM_TO_STYLE.get(str(req.caption_anim or "pop").lower(), "bold")
    quality = req.quality.lower() if req.quality.lower() in ("draft", "hd") else "hd"
    render_mode = req.render_mode if req.render_mode in ("auto", "local", "colab", "kaggle") else "auto"
    cast_voices = get_channel_voices(req.channel_id)

    caption_config = {
        "enabled": True,
        "fontFamily": req.caption_font or preset.get("default_font") or "Poppins ExtraBold",
        "style": style,
        "position": req.caption_position if req.caption_position in ("bottom", "middle", "top") else "bottom",
        "wordsPerLine": max(1, min(4, int(req.words_per_line or 3))),
        "highlightColor": req.highlight_color or "#FACC15",
        "uppercase": True,
    }

    batch_id = f"batch_{uuid.uuid4().hex[:8]}"
    created_jobs: list[dict[str, Any]] = []
    for topic in raw_topics:
        job = create_and_queue_job(
            {
                "channel_id": req.channel_id,
                "topic": topic,
                "duration": max(15, min(90, int(req.duration or 45))),
                "scenes": max(4, min(14, int(req.scenes or 8))),
                "lang": lang,
                "aspect": _aspect_from(req),
                "aspect_ratio": _aspect_from(req),
                "skill_ids": skill_ids,
                "render_mode": render_mode,
                "visual_render_mode": normalize_visual_render_mode(req.visual_render_mode, channel_id=req.channel_id) if req.visual_render_mode else None,
                "quality": quality,
                "cast_voices": cast_voices,
                "tts_engine": tts_engine,
                "caption_config": caption_config,
                "snap_to_beat": bool(req.snap_to_beat),
                "procedural_sfx": bool(req.procedural_sfx),
                "auto_seo": bool(req.auto_seo),
                "enforce_7s": True,
                "batch_id": batch_id,
            }
        )
        created_jobs.append(_decorate(job))

    _BATCHES[batch_id] = {
        "batch_id": batch_id,
        "channel_id": req.channel_id,
        "created_at": time.time(),
        "job_ids": [j["id"] for j in created_jobs],
        "options": {
            "voice_engine": tts_engine,
            "caption_font": caption_config["fontFamily"],
            "caption_anim": req.caption_anim,
            "snap_to_beat": bool(req.snap_to_beat),
            "procedural_sfx": bool(req.procedural_sfx),
            "auto_seo": bool(req.auto_seo),
        },
    }
    return {
        "ok": True,
        "batch_id": batch_id,
        "channel_id": req.channel_id,
        "job_ids": [j["id"] for j in created_jobs],
        "jobs": created_jobs,
    }


@router.get("/studio/batch/{batch_id}")
def api_studio_batch_status(batch_id: str):
    """Return live progress for every job in a queued Auto-Batch."""
    meta = _BATCHES.get(batch_id)
    if meta:
        jobs = [job_store.get(jid) for jid in meta["job_ids"]]
        decorated = [_decorate(j) for j in jobs if j]
        channel_id = meta["channel_id"]
        options = meta.get("options") or {}
    else:
        # Recover across backend restarts by scanning jobs tagged with batch_id
        matched = [j for j in job_store.list_jobs() if (j.get("options") or {}).get("batch_id") == batch_id]
        if not matched:
            raise HTTPException(404, "Batch not found.")
        matched.sort(key=lambda j: j.get("created_at") or 0)
        decorated = [_decorate(j) for j in matched]
        channel_id = decorated[0]["channel_id"]
        options = {}

    done = sum(1 for j in decorated if j.get("status") == "done")
    failed = sum(1 for j in decorated if j.get("status") == "error")
    running = sum(1 for j in decorated if j.get("status") in ("running", "queued"))
    return {
        "batch_id": batch_id,
        "channel_id": channel_id,
        "total": len(decorated),
        "done": done,
        "failed": failed,
        "running": running,
        "options": options,
        "jobs": decorated,
    }
