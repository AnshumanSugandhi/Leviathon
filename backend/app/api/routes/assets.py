"""Visual Asset Catalog & Preview Stills API routes."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ...core.config import get_channel_voices, settings
from ...engines.remotion_3d.schema import (
    ASSET_CATALOG,
    BUILTIN_PROPS,
    DEFAULT_DIRECTOR_SCORE,
    get_available_props,
)
from ...skills import registry

router = APIRouter(prefix="/api/assets", tags=["assets"])


def _preview_url(category: str, item_id: str) -> str | None:
    """Return cached PNG URL if a preview still exists in data/previews/, else None."""
    base = settings.previews_dir
    for rel in (f"{category}/{item_id}.png", f"{item_id}.png"):
        if (base / rel).is_file():
            return f"/api/assets/previews/{rel}"
    return None


SET_META: dict[str, dict[str, Any]] = {
    "office_interior": {
        "label": "Office Interior",
        "palette": ["#1E293B", "#3B82F6", "#F8FAFC", "#E05A36"],
    },
    "indian_street_view": {
        "label": "Indian Street View",
        "palette": ["#451A03", "#F59E0B", "#FEF3C7", "#EA580C"],
    },
    "deserted_classroom": {
        "label": "Deserted Classroom",
        "desc": "Moody abandoned schoolroom with dusty sunbeams, wooden desks, cracked chalkboard, and chalk dust haze.",
        "anchors": ["desk_front", "chalkboard", "aisle_center", "window_sill"],
        "default_light": "golden",
        "palette": ["#1F1A17", "#A16207", "#FDE68A", "#991B1B"],
    },
    "town_river": {
        "label": "Town River Bridge",
        "palette": ["#1E3A8A", "#38BDF8", "#F1F5F9", "#D97706"],
    },
    "city_street": {
        "label": "City Street",
        "palette": ["#334155", "#64748B", "#FEF08A", "#EF4444"],
    },
    "lab_interior": {
        "label": "Lab / Workshop",
        "palette": ["#292524", "#D97706", "#FDE68A", "#10B981"],
    },
    "stage_plaza": {
        "label": "Stage Plaza",
        "palette": ["#312E81", "#F59E0B", "#FEF3C7", "#EC4899"],
    },
}

CAST_PRESETS: list[dict[str, Any]] = [
    {
        "id": "bunty",
        "name": "Bunty",
        "role": "Protagonist · loud orange",
        "outfit_style": "tshirt",
        "outfit_color": "#E05A36",
        "accent_color": "#F8FAFC",
        "hair_style": "curly",
        "hair_color": "#2b2229",
        "accessories": [],
        "accessory": "curly hair",
        "hat": "curly",
        "scale": 1.0,
        "provider": "google_ai_studio",
        "voice_name": "Puck",
        "style_prompt": "Speak in natural Indian Hindi-English (Hinglish) accent, energetic, frustrated young Indian office worker, NOT American accent.",
    },
    {
        "id": "viraj",
        "name": "Rahul",
        "role": "Storyteller / lead voice",
        "outfit_style": "coat",
        "outfit_color": "#D97706",
        "accent_color": "#F8FAFC",
        "hair_style": "short",
        "hair_color": "#1c1917",
        "accessories": ["glasses"],
        "accessory": "glasses & blazer",
        "hat": "short",
        "scale": 1.0,
        "provider": "google_ai_studio",
        "voice_name": "Fenrir",
        "style_prompt": "Speak in crisp, dry, observational Indian Hindi-English (Hinglish) accent with natural Mumbai corporate satire pacing.",
    },
    {
        "id": "boss",
        "name": "Boss",
        "role": "Authority · navy suit",
        "outfit_style": "coat",
        "outfit_color": "#2B4C7E",
        "accent_color": "#C83E3B",
        "hair_style": "none",
        "hair_color": "#2c303a",
        "accessories": ["tie"],
        "accessory": "suit / tie",
        "hat": "bald",
        "scale": 1.06,
        "provider": "google_ai_studio",
        "voice_name": "Orus",
        "style_prompt": "Speak in calm, deep, authoritative Indian corporate boss Hindi-English (Hinglish) voice.",
    },
    {
        "id": "coworker",
        "name": "Coworker",
        "role": "Side character · emerald",
        "outfit_style": "shirt",
        "outfit_color": "#2E8B57",
        "accent_color": "#F8FAFC",
        "hair_style": "bun",
        "hair_color": "#4a3228",
        "accessories": ["lanyard"],
        "accessory": "bun / badge",
        "hat": "bun",
        "scale": 0.96,
        "provider": "google_ai_studio",
        "voice_name": "Charon",
        "style_prompt": "Speak in smooth, confident, matter-of-fact Indian Hindi-English (Hinglish) male voice.",
    },
]

_VALID_OUTFITS = {"tshirt", "shirt", "coat", "hoodie"}
_VALID_VOICE_PROVIDERS = {"elevenlabs", "sarvam", "edge", "google_ai_studio"}
_VALID_HAIRS = {"none", "short", "messy", "slick", "bun", "long", "curly", "bald"}
_VALID_ACCESSORIES = {"glasses", "sunglasses", "tie", "lanyard", "headphones", "cap", "beard"}


def _cast_store_path() -> Path:
    return settings.data_dir / "cast" / "characters.json"


def _normalize_cast_record(raw: dict[str, Any], default_id: str | None = None) -> dict[str, Any]:
    cid = re.sub(r"[^a-z0-9_]+", "_", str(raw.get("id") or default_id or "character").strip().lower()).strip("_") or "character"
    name = str(raw.get("name") or cid.title()).strip()[:40] or cid.title()
    role = str(raw.get("role") or "Custom character").strip()[:80]
    outfit_style = str(raw.get("outfit_style") or "tshirt").strip().lower()
    if outfit_style not in _VALID_OUTFITS:
        outfit_style = "tshirt"
    outfit_color = str(raw.get("outfit_color") or "#E05A36").strip()
    accent_color = str(raw.get("accent_color") or "#F8FAFC").strip()
    hair_style = str(raw.get("hair_style") or raw.get("hat") or "short").strip().lower()
    if hair_style not in _VALID_HAIRS:
        hair_style = "short"
    hair_color = str(raw.get("hair_color") or "#1c1917").strip()
    raw_acc = raw.get("accessories")
    accessories: list[str] = []
    if isinstance(raw_acc, list):
        for a in raw_acc:
            sa = str(a or "").strip().lower()
            if sa in _VALID_ACCESSORIES and sa not in accessories:
                accessories.append(sa)
    scale_raw = raw.get("scale", 1.0)
    try:
        scale = round(max(0.85, min(1.15, float(scale_raw))), 2)
    except (TypeError, ValueError):
        scale = 1.0
    voice_id = str(raw.get("voice_id") or "").strip()
    provider_raw = str(raw.get("provider") or raw.get("voice_provider") or raw.get("tts_provider") or "").strip().lower()
    if provider_raw in ("edge-tts", "edge_tts"):
        provider_raw = "edge"
    if provider_raw in ("google-ai-studio", "googleai", "google_gemini_tts", "gemini_tts"):
        provider_raw = "google_ai_studio"
    provider = provider_raw if provider_raw in _VALID_VOICE_PROVIDERS else "elevenlabs"
    voice_name = str(raw.get("voice_name") or "").strip()
    style_prompt = str(raw.get("style_prompt") or "").strip()
    acc_summary = ", ".join(accessories) if accessories else hair_style
    return {
        "id": cid,
        "name": name,
        "role": role,
        "outfit_style": outfit_style,
        "outfit_color": outfit_color,
        "accent_color": accent_color,
        "hair_style": hair_style,
        "hair_color": hair_color,
        "accessories": accessories,
        "accessory": str(raw.get("accessory") or acc_summary),
        "hat": hair_style,
        "voice_id": voice_id,
        "provider": provider,
        "voice_name": voice_name,
        "style_prompt": style_prompt,
        "scale": scale,
    }


def _save_cast_list(items: list[dict[str, Any]]) -> None:
    path = _cast_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")


def get_persisted_cast() -> list[dict[str, Any]]:
    path = _cast_store_path()
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list) and loaded:
                return [_normalize_cast_record(dict(c)) for c in loaded if isinstance(c, dict)]
        except Exception:
            pass
    seeded = [_normalize_cast_record(dict(c)) for c in CAST_PRESETS]
    _save_cast_list(seeded)
    return seeded


def get_persisted_cast_map() -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in get_persisted_cast()}


PROP_EXTENSIONS = {".glb": "glb", ".png": "sprite", ".svg": "sprite"}
MAX_PROP_UPLOAD_BYTES = 25 * 1024 * 1024


def _props_root() -> Path:
    return settings.remotion_dir / "public" / "props"


def _props_sprites_dir() -> Path:
    return _props_root() / "sprites"


def _props_previews_dir() -> Path:
    return _props_root() / "previews"


def _prop_preview_path(prop_id: str) -> Path | None:
    """Resolve a generated procedural thumbnail; blocks traversal."""
    key = str(prop_id or "").strip().lower()
    if key.endswith(".png"):
        key = key[:-4]
    if not key or Path(key).name != key or ".." in key or "/" in key or "\\" in key:
        return None
    candidate = _props_previews_dir() / f"{key}.png"
    return candidate if candidate.is_file() else None


def _prop_preview_url(prop_id: str) -> str:
    return f"/api/assets/props/preview/{prop_id}" if _prop_preview_path(prop_id) else ""


def _prop_item(path: Path, prop_type: str | None = None) -> dict[str, Any]:
    kind = prop_type or PROP_EXTENSIONS.get(path.suffix.lower(), "glb")
    if kind == "sprite":
        prop_id = path.name.lower()
        name = path.stem.replace("_", " ").replace("-", " ").title()
        default_scale = 0.9
    else:
        prop_id = path.stem.lower()
        name = path.stem.replace("_", " ").replace("-", " ").title()
        default_scale = 1.0
    return {
        "id": prop_id,
        "name": name,
        "type": kind,
        "url": f"/api/assets/props/file/{prop_id}",
        "defaultScale": default_scale,
        "builtIn": False,
    }


def _procedural_item(key: str) -> dict[str, Any]:
    """Built-in prop rendered as engine geometry when no GLB exists. Not deletable."""
    prop_id = str(key or "").strip().lower()
    return {
        "id": prop_id,
        "name": prop_id.replace("_", " ").replace("-", " ").title(),
        "type": "procedural",
        "url": _prop_preview_url(prop_id),
        "defaultScale": 1.0,
        "builtIn": True,
    }


def _list_props() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    root = _props_root()
    if root.is_dir():
        for p in sorted(root.glob("*.glb")):
            if p.is_file():
                items.append(_prop_item(p, "glb"))
    sprites = _props_sprites_dir()
    if sprites.is_dir():
        for pattern in ("*.png", "*.svg"):
            for p in sorted(sprites.glob(pattern)):
                if p.is_file():
                    items.append(_prop_item(p, "sprite"))
    # Real files win over a same-named built-in: an uploaded road.glb replaces the
    # procedural road, and only the uploaded file stays deletable.
    seen_ids = {item["id"] for item in items}
    for key in BUILTIN_PROPS:
        if key not in seen_ids:
            items.append(_procedural_item(key))
            seen_ids.add(key)
    return items


def _find_prop_file(prop_id: str) -> tuple[Path, str] | None:
    raw = str(prop_id or "").strip()
    if not raw or Path(raw).name != raw or ".." in raw:
        return None
    ext = Path(raw).suffix.lower()
    if ext in (".png", ".svg"):
        candidate = _props_sprites_dir() / raw
        if candidate.is_file():
            return candidate, "sprite"
        return None
    candidate = _props_root() / f"{Path(raw).stem}.glb"
    if candidate.is_file():
        return candidate, "glb"
    return None


def _prop_in_use(prop_id: str) -> bool:
    """Block deleting a prop that any saved episode still references."""
    jobs_root = settings.data_dir / "jobs"
    if not jobs_root.is_dir():
        return False
    for ep in jobs_root.glob("*/*.json"):
        if ep.name not in ("episode.json", "remotion_props.json"):
            continue
        try:
            data = json.loads(ep.read_text(encoding="utf-8"))
        except Exception:
            continue
        blueprint = data.get("blueprint") if isinstance(data, dict) else None
        candidates = [blueprint] if isinstance(blueprint, dict) else []
        candidates.append(data if isinstance(data, dict) else {})
        for bp in candidates:
            for shot in (bp.get("shots") or []):
                if not isinstance(shot, dict):
                    continue
                if str(shot.get("foreground_prop") or "").strip().lower() == prop_id:
                    return True
                if prop_id in {str(p).strip().lower() for p in (shot.get("props") or [])}:
                    return True
    return False


class CastMemberPayload(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=1, max_length=40)
    role: str = "Custom character"
    outfit_style: str = "tshirt"
    outfit_color: str = "#E05A36"
    accent_color: str = "#F8FAFC"
    hair_style: str = "short"
    hair_color: str = "#1c1917"
    accessories: list[str] = Field(default_factory=list)
    voice_id: str = ""
    provider: str | None = None
    voice_name: str = ""
    style_prompt: str = ""
    scale: float = 1.0

ACTION_CATALOG: list[dict[str, Any]] = [
    {"id": "walk", "label": "Walking", "desc": "Brisk stride with arm swing & body bob", "engine_action": "walk", "engine_expr": "determined"},
    {"id": "talk", "label": "Talking", "desc": "Animated dialogue gestures & lip bounce", "engine_action": "talk", "engine_expr": "neutral"},
    {"id": "type", "label": "Typing", "desc": "Focused desk typing posture", "engine_action": "sit", "engine_expr": "curious"},
    {"id": "point", "label": "Pointing", "desc": "Sharp directional callout gesture", "engine_action": "point", "engine_expr": "proud"},
    {"id": "panic", "label": "Panicking", "desc": "Sweat drops, wide eyes & frantic shake", "engine_action": "shock", "engine_expr": "panicked"},
    {"id": "celebrate", "label": "Celebrating", "desc": "Victory bounce & cheerful arms up", "engine_action": "jump", "engine_expr": "happy"},
    {"id": "idle", "label": "Idle", "desc": "Relaxed breathing & subtle blink", "engine_action": "idle", "engine_expr": "neutral"},
    {"id": "think", "label": "Thinking", "desc": "Side-glance & puzzled pause", "engine_action": "idle", "engine_expr": "confused"},
]

STYLE_CATALOG: list[dict[str, Any]] = [
    {"id": "roundfolk_3d", "label": "Roundfolk 3D", "desc": "Sculpted 3D characters, ink outlines & two-tone cel shade", "badge": "ChupChaap"},
    {"id": "card_3d", "label": "Card 3D", "desc": "Layered 3D story cards with the classic actor-card presentation", "badge": "Story"},
    {"id": "pov_toon_3d", "label": "POV Toon 3D", "desc": "First-person toon suspense with handheld actions and HUD overlays", "badge": "POV"},
    {"id": "deadlock_2d", "label": "Deadlock 2D", "desc": "High-contrast 2D suspense frames & bold Anton typography", "badge": "Deadlock.2D"},
    {"id": "chat_story", "label": "Chat Story", "desc": "Stylized message bubbles over atmospheric motion backdrop", "badge": "Social"},
    {"id": "versus_split", "label": "Versus Split", "desc": "Dual-panel comparison with dramatic divider & score HUD", "badge": "Split"},
    {"id": "evidence_board", "label": "Evidence Board", "desc": "Pinned clues, red string highlights & crime-board zoom", "badge": "Mystery"},
    {"id": "stream_clips", "label": "Stream Clips", "desc": "PeakCut facecam-top vertical framing with bold captions", "badge": "Clipper"},
]

CAMERA_META: dict[str, dict[str, str]] = {
    "tracking_side": {"label": "Tracking Side", "desc": "Lateral dolly keeping pace with walking subjects"},
    "dramatic_push": {"label": "Dramatic Push", "desc": "Slow eased push-in locking tension on key beat"},
    "establishing_wide": {"label": "Establishing Wide", "desc": "Full room/street geography in one crisp frame"},
    "low_hero": {"label": "Low Hero", "desc": "Upward angle adding weight and authority"},
    "over_shoulder": {"label": "Over Shoulder", "desc": "Dialogue framing anchored behind listener"},
    "closeup_eyes": {"label": "Closeup Eyes", "desc": "Tight reaction framing for emotional punch"},
    "aerial_drop": {"label": "Aerial Drop", "desc": "High overhead sweep settling down to eye-level"},
    "medium_two_shot": {"label": "Medium Two-Shot", "desc": "Classic balanced left-right two-character banter"},
}


@router.get("/catalog")
def api_asset_catalog():
    voices = get_channel_voices("chupchaap")

    sets_list: list[dict[str, Any]] = []
    for sid, spec in ASSET_CATALOG["sets"].items():
        meta = SET_META.get(sid, {})
        sets_list.append({
            "id": sid,
            "label": meta.get("label") or sid.replace("_", " ").title(),
            "desc": spec.get("desc") or "",
            "anchors": spec.get("anchors") or [],
            "default_light": spec.get("default_light") or "day",
            "palette": meta.get("palette") or ["#1E293B", "#F59E0B", "#F8FAFC", "#E05A36"],
            "source": "builtin",
            "preview_url": _preview_url("sets", sid),
        })

    # Include deserted_classroom and any replicated custom skills from data/skills/
    if "deserted_classroom" not in ASSET_CATALOG["sets"]:
        dc = SET_META["deserted_classroom"]
        sets_list.append({
            "id": "deserted_classroom",
            "label": dc["label"],
            "desc": dc["desc"],
            "anchors": dc["anchors"],
            "default_light": dc["default_light"],
            "palette": dc["palette"],
            "source": "replicated",
            "preview_url": _preview_url("sets", "deserted_classroom"),
        })

    for sk in registry.list_skills():
        if sk.get("source") == "uploaded" and sk.get("id") not in {s["id"] for s in sets_list}:
            sets_list.append({
                "id": sk["id"],
                "label": sk.get("name") or sk["id"],
                "desc": sk.get("desc") or "Replicated custom style set",
                "anchors": ["bunty_desk", "cubicle_aisle", "boss_cabin"],
                "default_light": "golden",
                "palette": ["#1E293B", "#818CF8", "#F8FAFC", "#FACC15"],
                "source": "replicated",
                "preview_url": _preview_url("sets", sk["id"]),
            })

    cast_items = get_persisted_cast()
    characters = [
        {
            **c,
            "default_voice_id": c.get("voice_id") or voices.get(c["id"], voices.get("narrator", "")),
            "preview_url": _preview_url("characters", c["id"]),
        }
        for c in cast_items
    ]

    actions = [
        {**a, "preview_url": _preview_url("actions", a["id"])}
        for a in ACTION_CATALOG
    ]

    styles = [
        {**s, "preview_url": _preview_url("styles", s["id"])}
        for s in STYLE_CATALOG
    ]

    cameras = [
        {
            "id": cid,
            "label": (CAMERA_META.get(cid) or {}).get("label") or cid.replace("_", " ").title(),
            "desc": (CAMERA_META.get(cid) or {}).get("desc") or "",
            "preview_url": _preview_url("cameras", cid),
        }
        for cid in ASSET_CATALOG["camera_presets"]
    ]

    return {
        "sets": sets_list,
        "characters": characters,
        "actions": actions,
        "styles": styles,
        "cameras": cameras,
        "lighting_presets": ASSET_CATALOG["lighting_presets"],
        "expressions": ASSET_CATALOG["expressions"],
        "props": get_available_props(),
        "default_director_score": DEFAULT_DIRECTOR_SCORE,
    }


@router.get("/previews/{filename:path}")
def api_preview_image(filename: str):
    base = settings.previews_dir.resolve()
    target = (base / filename).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise HTTPException(400, "Invalid preview path.")
    if not target.is_file():
        raise HTTPException(404, "Preview not found.")
    return FileResponse(target, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


def _enrich_cast_response(c: dict[str, Any]) -> dict[str, Any]:
    voices = get_channel_voices("chupchaap")
    return {
        **c,
        "default_voice_id": c.get("voice_id") or voices.get(c["id"], voices.get("narrator", "")),
        "preview_url": _preview_url("characters", c["id"]),
    }


@router.get("/cast")
def api_list_cast():
    return {"characters": [_enrich_cast_response(c) for c in get_persisted_cast()]}


@router.post("/cast")
def api_create_cast_member(req: CastMemberPayload):
    cast_items = get_persisted_cast()
    existing_ids = {c["id"] for c in cast_items}
    base_slug = re.sub(r"[^a-z0-9]+", "_", req.id or req.name.lower()).strip("_") or "character"
    cid = base_slug
    idx = 2
    while cid in existing_ids:
        cid = f"{base_slug}_{idx}"
        idx += 1
    record = _normalize_cast_record(req.model_dump(), default_id=cid)
    record["id"] = cid
    cast_items.append(record)
    _save_cast_list(cast_items)
    return {"character": _enrich_cast_response(record)}


@router.put("/cast/{char_id}")
def api_update_cast_member(char_id: str, req: CastMemberPayload):
    target_id = str(char_id or "").strip().lower()
    cast_items = get_persisted_cast()
    for i, item in enumerate(cast_items):
        if item["id"] == target_id:
            payload = req.model_dump()
            if not payload.get("provider"):
                payload["provider"] = item.get("provider") or "elevenlabs"
            updated = _normalize_cast_record({**payload, "id": target_id}, default_id=target_id)
            cast_items[i] = updated
            _save_cast_list(cast_items)
            return {"character": _enrich_cast_response(updated)}
    raise HTTPException(404, f"Character '{char_id}' not found.")


@router.delete("/cast/{char_id}")
def api_delete_cast_member(char_id: str):
    target_id = str(char_id or "").strip().lower()
    cast_items = get_persisted_cast()
    if len(cast_items) <= 1:
        raise HTTPException(400, "Cannot delete the last remaining character in the cast.")
    remaining = [c for c in cast_items if c["id"] != target_id]
    if len(remaining) == len(cast_items):
        raise HTTPException(404, f"Character '{char_id}' not found.")
    _save_cast_list(remaining)
    return {"deleted": True, "id": target_id}


@router.get("/props")
def api_list_props():
    """List built-in procedural props plus custom 3D GLB models and 2D PNG/SVG cutouts."""
    items = _list_props()
    return {"props": items, "count": len(items)}


@router.get("/props/preview/{prop_id}")
def api_get_prop_preview(prop_id: str):
    """Serve the cached 320x200 thumbnail for a built-in procedural prop."""
    path = _prop_preview_path(prop_id)
    if not path:
        raise HTTPException(404, "No preview rendered for this prop yet.")
    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.post("/props/render-previews")
def api_render_prop_previews(force: bool = False, ids: str = ""):
    """Render 320x200 thumbnails for built-in procedural props (one-time / refresh)."""
    from ...engines.remotion_3d import renderer

    keys = [k.strip().lower() for k in str(ids or "").split(",") if k.strip()]
    return renderer.render_prop_previews(keys=keys or None, force=force)


@router.post("/props/upload")
async def api_upload_prop(file: UploadFile = File(...)):
    """Upload a .glb model or a .png/.svg cutout into the Remotion public props folders."""
    original = Path(file.filename or "").name
    ext = Path(original).suffix.lower()
    if ext not in PROP_EXTENSIONS:
        raise HTTPException(400, "Only .png, .svg, or .glb prop files are supported.")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Uploaded prop file is empty.")
    if len(data) > MAX_PROP_UPLOAD_BYTES:
        raise HTTPException(413, "Prop file exceeds the 25 MB limit.")

    is_sprite = PROP_EXTENSIONS[ext] == "sprite"
    dest_dir = _props_sprites_dir() if is_sprite else _props_root()
    dest_dir.mkdir(parents=True, exist_ok=True)

    stem = re.sub(r"[^a-z0-9_-]+", "_", Path(original).stem.lower()).strip("_") or "prop"
    candidate = dest_dir / f"{stem}{ext}"
    idx = 2
    while candidate.exists():
        candidate = dest_dir / f"{stem}_{idx}{ext}"
        idx += 1
    candidate.write_bytes(data)
    return {"ok": True, "prop": _prop_item(candidate, "sprite" if is_sprite else "glb")}


@router.get("/props/file/{prop_id}")
def api_get_prop_file(prop_id: str):
    found = _find_prop_file(prop_id)
    if not found:
        raise HTTPException(404, "Prop not found.")
    path, kind = found
    media = {
        ".glb": "model/gltf-binary",
        ".png": "image/png",
        ".svg": "image/svg+xml",
    }.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=3600"})


@router.delete("/props/{prop_id}")
def api_delete_prop(prop_id: str):
    target_id = str(prop_id or "").strip().lower()
    found = _find_prop_file(target_id)
    if not found:
        if target_id in BUILTIN_PROPS:
            raise HTTPException(400, "Built-in procedural props cannot be deleted.")
        raise HTTPException(404, f"Prop '{prop_id}' not found.")
    path, kind = found
    normalized_id = path.name.lower() if kind == "sprite" else path.stem.lower()
    if normalized_id in BUILTIN_PROPS:
        raise HTTPException(400, "Built-in procedural props cannot be deleted.")
    if _prop_in_use(normalized_id):
        raise HTTPException(409, "Prop is still used by a saved episode. Remove it from those shots first.")
    path.unlink()
    return {"deleted": True, "id": normalized_id}
