"""Scene visual generator for Leviathon (Video & Image engines + Motion Cards fallback)."""
import base64
import random
import threading
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from . import providers

ASPECT_SIZES = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}


def aspect_size(aspect: str) -> tuple:
    return ASPECT_SIZES.get(aspect, (1080, 1920))


def _headers(key: str, prefix: str = "Bearer") -> dict:
    return {"Authorization": f"{prefix} {key}"} if key else {}


def generate_scene_asset(scene: dict, idx: int, out_dir: Path, aspect: str = "9:16",
                         engine: str = "auto", model_override: str = "", prefer_image: bool = False) -> dict:
    """Generate a scene video clip or image at the requested aspect ratio."""
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = (scene.get("prompt") or scene.get("image_prompt") or "").strip()
    img_prompt = (scene.get("image_prompt") or prompt).strip()
    dur = float(scene.get("duration") or 5)
    stem = f"scene-{idx:02d}"
    w, h = aspect_size(aspect)
    m = dict(providers.current())

    # Resolve optional per-job engine override without leaking another provider's saved model ID
    if engine == "skill_2d":
        from . import skill_director
        return skill_director.render_skill_scene(
            scene,
            out_dir / f"{stem}.mp4",
            skill_id=str(scene.get("style_preset") or "horror_cutout_studio"),
            aspect=aspect,
            dur=dur,
            idx=idx,
            topic=prompt or img_prompt,
        )

    vp = "none" if prefer_image else m["video_provider"]
    ip = m["image_provider"]
    if engine and engine != "auto":
        norm_eng = "hyperframes" if engine == "motion" else engine
        if prefer_image and norm_eng in providers.IMAGE_PROVIDERS:
            vp = "none"
            if ip != norm_eng:
                m["image_model"] = ""
            ip = norm_eng
        elif norm_eng in providers.VIDEO_PROVIDERS:
            if vp != norm_eng:
                m["video_model"] = ""
            vp = norm_eng
        elif norm_eng in providers.IMAGE_PROVIDERS:
            vp = "none"
            if ip != norm_eng:
                m["image_model"] = ""
            ip = norm_eng

    if model_override:
        m["video_model"] = model_override
        m["image_model"] = model_override

    if vp and vp != "none":
        try:
            return _call_video_provider(m, vp, prompt, dur, out_dir, stem, aspect, w, h)
        except Exception as e:  # noqa: BLE001 - fall back to image so rendering never aborts
            print(f"[leviathon:videogen] scene {idx} video ({vp}) failed ({e}), trying image", flush=True)

    if ip and ip not in ("hyperframes", "motion"):
        try:
            return _call_image_provider(m, ip, img_prompt, out_dir, stem, dur, aspect, w, h, idx)
        except Exception as e:  # noqa: BLE001
            print(f"[leviathon:videogen] scene {idx} image ({ip}) failed ({e})", flush=True)
            gkey = providers.gemini_key()
            if ip != "gemini_banana" and gkey:
                try:
                    return _gemini_banana(gkey, img_prompt, out_dir, stem, dur, aspect)
                except Exception as e2:  # noqa: BLE001
                    print(f"[leviathon:videogen] scene {idx} Gemini Nano Banana fallback failed ({e2})", flush=True)
            elif ip == "gemini_banana":
                try:
                    m_pol = {**m, "image_model": "flux", "image_base_url": "", "image_key": ""}
                    return _call_image_provider(m_pol, "pollinations", img_prompt, out_dir, stem, dur, aspect, w, h, idx)
                except Exception as e3:  # noqa: BLE001
                    print(f"[leviathon:videogen] scene {idx} Pollinations fallback failed ({e3})", flush=True)

    if not prefer_image:
        try:
            from . import hyperframes_engine
            return hyperframes_engine.render_scene(
                prompt or img_prompt,
                out_dir / f"{stem}.mp4",
                dur=dur,
                aspect=aspect,
                idx=idx,
                chapter=str(scene.get("chapter") or ""),
                style_preset=str(scene.get("style_preset") or ""),
            )
        except Exception as me:  # noqa: BLE001
            print(f"[leviathon:videogen] scene {idx} hyperframes failed ({me}), trying still snapshot", flush=True)

    try:
        from . import hyperframes_engine
        still = hyperframes_engine.render_still(
            prompt or img_prompt,
            out_dir / f"{stem}.png",
            aspect=aspect,
            idx=idx,
            chapter=str(scene.get("chapter") or ""),
            style_preset=str(scene.get("style_preset") or ""),
        )
        still["duration"] = dur
        return still
    except Exception as se:  # noqa: BLE001
        print(f"[leviathon:videogen] scene {idx} hyperframes still failed ({se}), using flat fallback", flush=True)
        return _styled_card(out_dir, stem, dur, (w, h), idx)


def _gemini_omni_video(key: str, model: str, prompt: str, dur: float, out_dir: Path, stem: str, aspect: str) -> dict:
    """Generate a scene video clip with native audio using Gemini Omni 1.2 Flash."""
    from google import genai
    gkey = providers.gemini_key(key)
    if not gkey:
        raise RuntimeError("Gemini API key is required for Gemini Omni 1.2 Flash.")
    omni_ar = "9:16" if aspect == "9:16" else "16:9"
    omni_dur = max(3, min(15, int(round(dur))))
    mod = model if (model and ("omni" in model.lower() or "veo" in model.lower())) else "gemini-omni-1.2-flash"
    client = genai.Client(api_key=gkey, http_options={"timeout": 120_000, "retry_options": {"attempts": 1}})
    interaction = client.interactions.create(
        model=mod,
        input=prompt or "Cinematic motion scene",
        response_format={
            "type": "video",
            "aspect_ratio": omni_ar,
            "duration": f"{omni_dur}s",
            "resolution": "720p",
        },
    )
    out_vid = getattr(interaction, "output_video", None)
    if not out_vid or not getattr(out_vid, "data", None):
        raise RuntimeError("Gemini Omni Flash returned no video bytes.")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{stem}.mp4"
    path.write_bytes(base64.b64decode(out_vid.data))
    return {"kind": "video", "path": str(path), "duration": dur, "has_audio": True}


def _gemini_banana(key: str, prompt: str, out_dir: Path, stem: str, dur: float, aspect: str, model: str = "") -> dict:
    """Generate a scene image using Gemini Nano Banana 2.1 or Gemini 3 Pro Image (fast timeout, no hang)."""
    from google import genai
    gkey = providers.gemini_key(key)
    if not gkey:
        raise RuntimeError("Gemini API key is required for Nano Banana.")
    ar = aspect if aspect in ("9:16", "16:9", "1:1") else "1:1"
    mod = model if (model and ("banana" in model.lower() or "image" in model.lower() or "imagen" in model.lower())) else "gemini-nano-banana-2.1"
    client = genai.Client(api_key=gkey, http_options={"timeout": 30_000, "retry_options": {"attempts": 1}})
    candidates = [mod] + (["gemini-nano-banana-2.1"] if mod != "gemini-nano-banana-2.1" else [])
    last_err = None
    out_img = None
    for m_try in candidates:
        try:
            interaction = client.interactions.create(
                model=m_try,
                input=f"Create a clean, cinematic visual with no embedded text or watermarks: {prompt}",
                response_format={
                    "type": "image",
                    "aspect_ratio": ar,
                    "image_size": "1K",
                },
            )
            out_img = getattr(interaction, "output_image", None)
            if out_img and getattr(out_img, "data", None):
                break
        except Exception as e:  # noqa: BLE001
            last_err = e
    if not out_img or not getattr(out_img, "data", None):
        raise RuntimeError(str(last_err or "Gemini Nano Banana returned no image bytes."))
    out_dir.mkdir(parents=True, exist_ok=True)
    mime = getattr(out_img, "mime_type", "") or ""
    ext = ".jpg" if "jpeg" in mime else ".png"
    path = out_dir / f"{stem}{ext}"
    path.write_bytes(base64.b64decode(out_img.data))
    return {"kind": "image", "path": str(path), "duration": dur}


def _call_video_provider(m: dict, vp: str, prompt: str, dur: float, out_dir: Path, stem: str,
                         aspect: str, w: int, h: int) -> dict:
    base = (m["video_base_url"] or providers.VIDEO_PROVIDERS[vp][1]).rstrip("/")
    key = m["video_key"]
    model = m["video_model"] or providers.VIDEO_PROVIDERS[vp][4]

    if vp == "gemini_omni":
        return _gemini_omni_video(key, model, prompt, dur, out_dir, stem, aspect)

    if vp == "pollinations":
        if not key:
            raise RuntimeError("Pollinations video requires an API key from enter.pollinations.ai")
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
        raise RuntimeError("ComfyUI video requires a custom workflow endpoint; falling back to image")

    # OpenHiggsfield (supports local /api/generate or Fal/Higgsfield Key id:secret) & standard REST providers
    if vp == "openhiggsfield" and ":" in key and not m["video_base_url"]:
        # Hosted Fal / Higgsfield queue style when an id:secret key is provided without a custom local URL
        hdrs = {**_headers(key, prefix="Key"), "Content-Type": "application/json"}
        ep = f"https://queue.fal.run/fal-ai/{model}" if "/" not in model else f"https://queue.fal.run/{model}"
        r = httpx.post(ep, headers=hdrs, json={"prompt": prompt, "aspect_ratio": aspect}, timeout=90)
        if r.status_code in (200, 201, 202):
            data = r.json()
            vurl = (data.get("video") or {}).get("url") or data.get("url")
            if not vurl and data.get("status_url"):
                vurl = _poll_fal(data["status_url"], data.get("response_url", ""), hdrs)
            if vurl:
                return _download(vurl, out_dir, f"{stem}.mp4", "video", dur)
        raise RuntimeError(f"OpenHiggsfield/Fal HTTP {r.status_code} {r.text[:200]}")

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
            if not asset_url and (data.get("id") or data.get("job_id")):
                asset_url = _poll_video(base, key, data.get("id") or data.get("job_id"))
            if asset_url:
                return _download(asset_url, out_dir, f"{stem}.mp4", "video", dur)
        last_err = f"HTTP {r.status_code} {r.text[:200]}"
    raise RuntimeError(last_err or "Video provider returned no video.")


def _poll_fal(status_url: str, response_url: str, headers: dict, tries: int = 36, wait: float = 5.0) -> str:
    for _ in range(tries):
        r = httpx.get(status_url, headers=headers, timeout=30)
        if r.status_code == 200:
            st = str(r.json().get("status") or "").upper()
            if st == "COMPLETED" and response_url:
                res = httpx.get(response_url, headers=headers, timeout=30).json()
                return (res.get("video") or {}).get("url") or res.get("url") or ""
            if st in ("FAILED", "ERROR", "CANCELLED"):
                raise RuntimeError(f"Fal job {st}")
        time.sleep(wait)
    raise RuntimeError("Fal job timed out")


def _poll_video(base: str, key: str, job_id: str, tries: int = 30, wait: float = 5.0) -> str:
    for _ in range(tries):
        for suffix in (f"/jobs/{job_id}", f"/api/jobs/{job_id}"):
            r = httpx.get(f"{base}{suffix}", headers=_headers(key), timeout=30)
            if r.status_code == 200:
                data = r.json()
                status = str(data.get("status") or "").lower()
                if status in ("succeeded", "completed", "done", "ready"):
                    return data.get("url") or data.get("video_url") or data.get("asset_url") or ""
                if status in ("failed", "error", "cancelled"):
                    raise RuntimeError(f"video job {job_id} {status}")
                break
        time.sleep(wait)
    raise RuntimeError("video job timed out")


def _call_image_provider(m: dict, ip: str, prompt: str, out_dir: Path, stem: str, dur: float,
                         aspect: str, w: int, h: int, idx: int) -> dict:
    base = (m["image_base_url"] or providers.IMAGE_PROVIDERS[ip][1]).rstrip("/")
    key = m["image_key"]
    model = m["image_model"] or providers.IMAGE_PROVIDERS[ip][4]

    if ip == "gemini_banana":
        return _gemini_banana(key, prompt, out_dir, stem, dur, aspect, model=model)

    if ip == "pollinations":
        gw = 1280 if w > h else (768 if w < h else 1024)
        gh = 720 if w > h else (1344 if w < h else 1024)
        seed = random.randint(1, 999999) + idx
        if key:
            r = httpx.get(f"{base}/image/{quote(prompt)}",
                          params={"width": gw, "height": gh, "model": model, "seed": seed, "nologo": "true"},
                          headers=_headers(key), timeout=90, follow_redirects=True)
        else:
            r = httpx.get(f"https://image.pollinations.ai/prompt/{quote(prompt)}",
                          params={"width": gw, "height": gh, "model": model, "seed": seed, "nologo": "true"},
                          timeout=90, follow_redirects=True)
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/") or len(r.content) < 1024:
            raise RuntimeError(f"Pollinations HTTP {r.status_code}")
        path = out_dir / f"{stem}.jpg"
        path.write_bytes(r.content)
        return {"kind": "image", "path": str(path), "duration": dur}

    if ip == "huggingface":
        if not key:
            raise RuntimeError("Hugging Face token required")
        r = httpx.post(f"{base}/{model}", headers={**_headers(key), "Content-Type": "application/json"},
                       json={"inputs": prompt}, timeout=120)
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/"):
            raise RuntimeError(f"HF HTTP {r.status_code} {r.text[:200]}")
        path = out_dir / f"{stem}.png"
        path.write_bytes(r.content)
        return {"kind": "image", "path": str(path), "duration": dur}

    if ip == "comfyui":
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
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "leviathon", "images": ["8", 0]}},
        }
        r = httpx.post(f"{base or 'http://127.0.0.1:8188'}/prompt", json={"prompt": graph}, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"ComfyUI HTTP {r.status_code}")
        pid = r.json()["prompt_id"]
        for _ in range(60):
            hr = httpx.get(f"{base or 'http://127.0.0.1:8188'}/history/{pid}", timeout=10)
            if hr.status_code == 200 and pid in hr.json():
                for node in (hr.json()[pid].get("outputs") or {}).values():
                    for im in node.get("images") or []:
                        vr = httpx.get(f"{base or 'http://127.0.0.1:8188'}/view",
                                       params={"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                               "type": im.get("type", "output")}, timeout=30)
                        if vr.status_code == 200:
                            path = out_dir / f"{stem}.png"
                            path.write_bytes(vr.content)
                            return {"kind": "image", "path": str(path), "duration": dur}
            time.sleep(2)
        raise RuntimeError("ComfyUI timed out")

    # Custom OpenAI-compatible /images/generations
    if not base:
        raise RuntimeError("Custom image provider address missing")
    r = httpx.post(f"{base}/images/generations",
                   headers={**_headers(key), "Content-Type": "application/json"},
                   json={"prompt": prompt, "model": model or "dall-e-3", "n": 1}, timeout=90)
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
        raise RuntimeError("No image returned")
    return _download(url, out_dir, f"{stem}.png", "image", dur)


def _download(url: str, out_dir: Path, name: str, kind: str, dur: float) -> dict:
    r = httpx.get(url, timeout=120, follow_redirects=True)
    if r.status_code != 200 or len(r.content) < 512:
        raise RuntimeError(f"download HTTP {r.status_code}")
    path = out_dir / name
    path.write_bytes(r.content)
    return {"kind": kind, "path": str(path), "duration": dur}


def _styled_card(out_dir: Path, stem: str, dur: float, size: tuple, idx: int = 0) -> dict:
    """Minimal FFmpeg color fallback only used if HyperFrames CLI is unavailable."""
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = size
    colors = ("#0A0E1C", "#161028", "#1A0D16", "#0D1A22")
    c = colors[idx % len(colors)]
    path = out_dir / f"{stem}.png"
    try:
        from studio.media import run
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={c}:s={w}x{h}:d=1",
             "-frames:v", "1", str(path)])
        if path.is_file():
            return {"kind": "image", "path": str(path), "duration": dur}
    except Exception:
        pass
    return {"kind": "image", "path": "", "duration": dur}


def generate_all(scenes: list, job_dir: Path, on_progress=None, aspect: str = "9:16",
                 engine: str = "auto", model_override: str = "") -> list:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    assets = [None] * len(scenes)
    done = [0]
    lock = threading.Lock()

    def one(i, scene):
        a = generate_scene_asset(scene, i, Path(job_dir) / "assets", aspect=aspect, engine=engine,
                                 model_override=model_override)
        with lock:
            done[0] += 1
            if on_progress:
                on_progress(done[0] / max(1, len(scenes)))
        return i, a

    workers = max(1, min(3, len(scenes)))
    with ThreadPoolExecutor(workers, thread_name_prefix="lev-vgen") as ex:
        futs = [ex.submit(one, i, s) for i, s in enumerate(scenes)]
        for f in as_completed(futs):
            i, a = f.result()
            assets[i] = a
    return assets
