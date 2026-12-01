"""Generates the video or image assets for each scene.

Supports free built-in cloud/local providers (Pollinations.ai free Flux images,
Google Gemini image generation reusing your Gemini AI key, Hugging Face
Inference, OpenHiggsfield, ComfyUI) as well as paid video providers (Runway,
Luma, Pika, Kling, HeyGen, Sora, Stable Video Diffusion) and styled offline
motion cards as a guaranteed fallback.
"""
import base64
import random
import threading
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from . import ai

ASPECT_SIZES = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}


def aspect_size(aspect: str) -> tuple:
    return ASPECT_SIZES.get(aspect, (1080, 1920))


def _headers(key):
    return {"Authorization": f"Bearer {key}"} if key else {}


def video_ready() -> bool:
    """True when a video generation provider is configured and usable."""
    m = ai.media_current()
    vp = m["video_provider"]
    if not vp or vp == "none":
        return False
    needs_key = ai.VIDEO_PROVIDERS.get(vp, ("", "", True))[2]
    return bool(m["video_key"] or not needs_key)


def image_ready() -> bool:
    """True when an image generation provider (or built-in fallback) is ready."""
    m = ai.media_current()
    ip = m["image_provider"]
    if not ip:
        return True
    needs_key = ai.IMAGE_PROVIDERS.get(ip, ("", "", True))[2]
    return bool(m["image_key"] or not needs_key)


def generate_scene_asset(scene, idx, out_dir: Path, aspect: str = "9:16") -> dict:
    """Make one scene's asset (video clip or image) at the requested aspect ratio.
    Returns {"kind": "video"|"image", "path": <file>, "duration": seconds}.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = (scene.get("prompt") or scene.get("image_prompt") or "").strip()
    img_prompt = (scene.get("image_prompt") or prompt).strip()
    dur = float(scene.get("duration") or 5)
    stem = f"scene-{idx:02d}"
    w, h = aspect_size(aspect)
    m = ai.media_current()

    # 1. Try configured video provider if active
    vp = m["video_provider"]
    if vp and vp != "none":
        try:
            return _call_video_provider(m, prompt, dur, out_dir, stem, aspect, w, h)
        except Exception as e:  # noqa: BLE001 - fall back to image so the video never stalls
            print(f"[videogen] scene {idx} video ({vp}) failed ({e}), trying image", flush=True)

    # 2. Try configured image provider
    ip = m["image_provider"] or "pollinations"
    if ip != "motion":
        try:
            return _call_image_provider(m, img_prompt, out_dir, stem, dur, aspect, w, h, idx)
        except Exception as e:  # noqa: BLE001
            print(f"[videogen] scene {idx} image ({ip}) failed ({e})", flush=True)
            # If user configured a Gemini chat key and Pollinations failed, try Gemini image gen automatically
            if ip != "gemini" and ai.provider() == "gemini" and ai.key():
                try:
                    gm = dict(m, image_provider="gemini", image_key=ai.key(), image_model="")
                    return _call_image_provider(gm, img_prompt, out_dir, stem, dur, aspect, w, h, idx)
                except Exception as e2:  # noqa: BLE001
                    print(f"[videogen] scene {idx} Gemini fallback failed ({e2})", flush=True)

    # 3. Guaranteed offline fallback: styled gradient motion card
    return _styled_card(out_dir, stem, dur, (w, h), scene, idx)


def _call_video_provider(m, prompt, dur, out_dir: Path, stem: str, aspect: str, w: int, h: int) -> dict:
    vp = m["video_provider"]
    base = (m["video_base_url"] or ai.VIDEO_PROVIDERS[vp][1]).rstrip("/")
    key = m["video_key"]
    model = m["video_model"] or ai.VIDEO_PROVIDERS[vp][4]

    if vp == "pollinations":
        if not key:
            raise RuntimeError("Pollinations video requires a free API key from enter.pollinations.ai")
        r = httpx.get(
            f"{base}/video/{quote(prompt)}",
            params={"model": model, "duration": min(10, max(2, int(round(dur)))), "aspectRatio": aspect},
            headers=_headers(key),
            timeout=httpx.Timeout(180, connect=15),
            follow_redirects=True,
        )
        if r.status_code != 200 or len(r.content) < 4096:
            raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
        path = out_dir / f"{stem}.mp4"
        path.write_bytes(r.content)
        return {"kind": "video", "path": str(path), "duration": dur}

    if vp == "huggingface":
        if not key:
            raise RuntimeError("Hugging Face token required")
        r = httpx.post(
            f"{base}/{model}",
            headers={**_headers(key), "Content-Type": "application/json"},
            json={"inputs": prompt},
            timeout=httpx.Timeout(240, connect=15),
        )
        if r.status_code != 200 or len(r.content) < 4096:
            raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
        path = out_dir / f"{stem}.mp4"
        path.write_bytes(r.content)
        return {"kind": "video", "path": str(path), "duration": dur}

    if vp == "comfyui":
        raise RuntimeError("ComfyUI video requires a custom workflow endpoint; falling back to ComfyUI/image")

    # OpenHiggsfield or standard REST video providers (Runway, Luma, Pika, Kling, HeyGen, Sora, SVD, custom)
    endpoints = [f"{base}/api/generate", f"{base}/generate"] if vp == "openhiggsfield" else [f"{base}/generate"]
    last_err = ""
    for ep in endpoints:
        r = httpx.post(
            ep,
            headers={**_headers(key), "Content-Type": "application/json"},
            json={"prompt": prompt, "duration": dur, "model": model, "aspect_ratio": aspect, "width": w, "height": h},
            timeout=httpx.Timeout(90, connect=10),
        )
        if r.status_code in (200, 201, 202):
            data = r.json()
            asset_url = data.get("url") or data.get("asset_url") or data.get("video_url")
            if not asset_url:
                job_id = data.get("id") or data.get("job_id")
                if job_id:
                    asset_url = _poll_video(base, key, job_id)
            if asset_url:
                return _download(asset_url, out_dir, f"{stem}.mp4", "video", dur)
        last_err = f"HTTP {r.status_code} {r.text[:200]}"
    raise RuntimeError(last_err or "The video provider did not return a video.")


def _poll_video(base: str, key: str, job_id: str, tries: int = 30, wait: float = 5.0) -> str:
    for _ in range(tries):
        for suffix in (f"/jobs/{job_id}", f"/api/jobs/{job_id}"):
            r = httpx.get(f"{base}{suffix}", headers=_headers(key), timeout=httpx.Timeout(30, connect=10))
            if r.status_code == 200:
                data = r.json()
                status = str(data.get("status") or "").lower()
                if status in ("succeeded", "completed", "done", "ready"):
                    return data.get("url") or data.get("video_url") or data.get("asset_url") or ""
                if status in ("failed", "error", "cancelled"):
                    raise RuntimeError(f"video job {job_id} {status}")
                break
        time.sleep(wait)
    raise RuntimeError("video job did not finish in time")


def _call_image_provider(m, prompt, out_dir: Path, stem: str, dur: float, aspect: str, w: int, h: int, idx: int) -> dict:
    ip = m["image_provider"]
    base = (m["image_base_url"] or ai.IMAGE_PROVIDERS[ip][1]).rstrip("/")
    key = m["image_key"]
    model = m["image_model"] or ai.IMAGE_PROVIDERS[ip][4]

    if ip == "pollinations":
        gw = 1280 if w > h else (768 if w < h else 1024)
        gh = 720 if w > h else (1344 if w < h else 1024)
        seed = random.randint(1, 999999) + idx
        if key:
            url = f"{base}/image/{quote(prompt)}"
            r = httpx.get(url, params={"width": gw, "height": gh, "model": model, "seed": seed, "nologo": "true"},
                          headers=_headers(key), timeout=httpx.Timeout(90, connect=15), follow_redirects=True)
        else:
            # Anonymous free endpoint (image.pollinations.ai) requires no key
            url = f"https://image.pollinations.ai/prompt/{quote(prompt)}"
            r = httpx.get(url, params={"width": gw, "height": gh, "model": model, "seed": seed, "nologo": "true"},
                          timeout=httpx.Timeout(90, connect=15), follow_redirects=True)
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/") or len(r.content) < 1024:
            raise RuntimeError(f"Pollinations HTTP {r.status_code}")
        path = out_dir / f"{stem}.jpg"
        path.write_bytes(r.content)
        return {"kind": "image", "path": str(path), "duration": dur}

    if ip == "gemini":
        gkey = key or (ai.key() if ai.provider() == "gemini" else "")
        if not gkey:
            raise RuntimeError("Gemini API key missing")
        gbase = base or "https://generativelanguage.googleapis.com/v1beta"
        # Try Gemini native image generation (works on standard Gemini API keys)
        gmodel = model or "gemini-2.0-flash-exp-image-generation"
        r = httpx.post(
            f"{gbase}/models/{gmodel}:generateContent",
            headers={"x-goog-api-key": gkey, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": f"Create a clean, cinematic {aspect} illustration/photo with no text: {prompt}"}]}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            },
            timeout=httpx.Timeout(90, connect=15),
        )
        if r.status_code != 200:
            raise RuntimeError(f"Gemini image HTTP {r.status_code} {r.text[:200]}")
        data = r.json()
        for cand in data.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    raw = base64.b64decode(inline["data"])
                    ext = ".jpg" if "jpeg" in inline.get("mimeType", "") else ".png"
                    path = out_dir / f"{stem}{ext}"
                    path.write_bytes(raw)
                    return {"kind": "image", "path": str(path), "duration": dur}
        raise RuntimeError("Gemini did not return image bytes")

    if ip == "huggingface":
        if not key:
            raise RuntimeError("Hugging Face token missing")
        r = httpx.post(
            f"{base}/{model}",
            headers={**_headers(key), "Content-Type": "application/json"},
            json={"inputs": prompt},
            timeout=httpx.Timeout(120, connect=15),
        )
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/"):
            raise RuntimeError(f"HF HTTP {r.status_code} {r.text[:200]}")
        path = out_dir / f"{stem}.png"
        path.write_bytes(r.content)
        return {"kind": "image", "path": str(path), "duration": dur}

    if ip == "comfyui":
        return _comfyui_image(base or "http://127.0.0.1:8188", prompt, out_dir, stem, dur, w, h)

    # Custom / OpenAI-compatible /images/generations
    if not base:
        raise RuntimeError("Custom image provider address missing")
    r = httpx.post(
        f"{base}/images/generations",
        headers={**_headers(key), "Content-Type": "application/json"},
        json={"prompt": prompt, "model": model or "dall-e-3", "n": 1},
        timeout=httpx.Timeout(90, connect=10),
    )
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    data = r.json()
    item = (data.get("data") or [data])[0] if isinstance(data, dict) else {}
    if item.get("b64_json"):
        path = out_dir / f"{stem}.png"
        path.write_bytes(base64.b64decode(item["b64_json"]))
        return {"kind": "image", "path": str(path), "duration": dur}
    url = item.get("url") or data.get("url") or data.get("image_url")
    if not url:
        raise RuntimeError("The image provider did not return an image.")
    if url.startswith("data:"):
        _, b64 = url.split(",", 1)
        path = out_dir / f"{stem}.png"
        path.write_bytes(base64.b64decode(b64))
        return {"kind": "image", "path": str(path), "duration": dur}
    return _download(url, out_dir, f"{stem}.png", "image", dur)


def _comfyui_image(base: str, prompt: str, out_dir: Path, stem: str, dur: float, w: int, h: int) -> dict:
    """Minimal ComfyUI text-to-image workflow call against a local ComfyUI server."""
    cw, ch = (1280, 720) if w > h else (768, 1280) if w < h else (1024, 1024)
    graph = {
        "3": {"class_type": "KSampler", "inputs": {"seed": random.randint(1, 2**31), "steps": 20, "cfg": 7.0,
              "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0, "model": ["4", 0],
              "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "v1-5-pruned-emaonly.safetensors"}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": cw, "height": ch, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "text, watermark, blurry", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "peakcut", "images": ["8", 0]}},
    }
    r = httpx.post(f"{base}/prompt", json={"prompt": graph}, timeout=15)
    if r.status_code != 200:
        raise RuntimeError(f"ComfyUI HTTP {r.status_code}")
    pid = r.json()["prompt_id"]
    for _ in range(60):
        hres = httpx.get(f"{base}/history/{pid}", timeout=10)
        if hres.status_code == 200 and pid in hres.json():
            outs = hres.json()[pid].get("outputs") or {}
            for node in outs.values():
                imgs = node.get("images") or []
                if imgs:
                    im = imgs[0]
                    vr = httpx.get(f"{base}/view", params={"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                                          "type": im.get("type", "output")}, timeout=30)
                    if vr.status_code == 200:
                        path = out_dir / f"{stem}.png"
                        path.write_bytes(vr.content)
                        return {"kind": "image", "path": str(path), "duration": dur}
        time.sleep(2)
    raise RuntimeError("ComfyUI timed out")


def _download(url: str, out_dir: Path, name: str, kind: str, dur: float) -> dict:
    r = httpx.get(url, timeout=httpx.Timeout(120, connect=10), follow_redirects=True)
    if r.status_code != 200 or len(r.content) < 512:
        raise RuntimeError(f"download HTTP {r.status_code}")
    path = out_dir / name
    path.write_bytes(r.content)
    return {"kind": kind, "path": str(path), "duration": dur}


def _styled_card(out_dir: Path, stem: str, dur: float, size: tuple, scene=None, idx: int = 0) -> dict:
    """A clean gradient motion card when no external image/video generator responds."""
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = size
    palettes = [
        ((24, 18, 16), (92, 46, 22), (255, 139, 51)),
        ((18, 22, 34), (38, 64, 108), (107, 215, 255)),
        ((20, 26, 24), (26, 86, 68), (52, 211, 153)),
        ((28, 18, 28), (94, 34, 72), (244, 114, 182)),
    ]
    c1, c2, acc = palettes[idx % len(palettes)]
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (w, h), c1)
        draw = ImageDraw.Draw(im)
        for y in range(0, h, 4):
            t = y / max(1, h - 1)
            col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
            draw.rectangle([(0, y), (w, min(h, y + 4))], fill=col)
        # Subtle geometric glow rings so Ken Burns zoom looks alive
        cx, cy = w // 2, int(h * 0.44)
        for rad in (int(min(w, h) * 0.38), int(min(w, h) * 0.25)):
            draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=acc, width=3)
        path = out_dir / f"{stem}.png"
        im.save(path)
        return {"kind": "image", "path": str(path), "duration": dur}
    except Exception:
        return {"kind": "image", "path": "", "duration": dur}


def generate_all(scenes, job_dir: Path, on_progress=None, aspect: str = "9:16") -> list:
    """Generate one asset per scene. Returns a list of asset dicts in scene order."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    assets = [None] * len(scenes)
    done = [0]
    lock = threading.Lock()

    def one(i, scene):
        d = Path(job_dir) / "assets"
        a = generate_scene_asset(scene, i, d, aspect=aspect)
        with lock:
            done[0] += 1
            if on_progress:
                on_progress(done[0] / max(1, len(scenes)))
        return i, a

    workers = max(1, min(4, len(scenes)))
    with ThreadPoolExecutor(workers, thread_name_prefix="videogen") as ex:
        futs = [ex.submit(one, i, s) for i, s in enumerate(scenes)]
        for f in as_completed(futs):
            i, a = f.result()
            assets[i] = a
    return assets
