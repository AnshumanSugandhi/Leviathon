"""Stateless multi-provider LLM client (Groq, Gemini, OpenRouter, NVIDIA NIM, Ollama) with strict JSON output."""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

from .config import get_channel_api_key, settings

log = logging.getLogger(__name__)


# Transient gateway errors that warrant exactly one cross-provider retry pass.
_TRANSIENT_STATUS_RE = re.compile(r"\b(?:429|503)\b")
_RETRY_WINDOW_RE = re.compile(
    r"try again in\s+(\d+(?:\.\d+)?)\s*s|retry-after\s*[:=]\s*(\d+(?:\.\d+)?)",
    flags=re.I,
)
_MAX_RETRY_SLEEP = 15.0


def _retry_sleep_seconds(err_text: str) -> float | None:
    """Capped retry window (s) for a transient 429/503 provider error, else None.

    Returns 0.0 when the status is transient but no advertised window is found
    (retry immediately). Parses ``try again in X.Xs`` (Groq style) and
    ``retry-after: N`` headers, capped at ``_MAX_RETRY_SLEEP``.
    """
    if not _TRANSIENT_STATUS_RE.search(err_text):
        return None
    m = _RETRY_WINDOW_RE.search(err_text)
    if not m:
        return 0.0
    window = float(m.group(1) or m.group(2))
    return min(window, _MAX_RETRY_SLEEP)


class LLMError(RuntimeError):
    pass


def parse_json_payload(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    m = re.search(r"\{.*\}", raw, flags=re.S)
    if m:
        data = json.loads(m.group(0))
        if isinstance(data, dict):
            return data
    raise LLMError("Model response did not contain valid JSON.")


def _call_groq(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    api_key = get_channel_api_key(None, "groq")
    if not api_key:
        raise LLMError("GROQ_API_KEY not configured.")
    # Groq free tier: 8,000 TPM ceiling and prompt_tokens + max_tokens are
    # reserved upfront. Estimate input tokens as len(prompt) // 3 and cap
    # max_tokens so est_input + max_tokens <= 7200, floored at 1024, instead of
    # always requesting 4096 and blowing the 8K bucket on back-to-back calls.
    est_input_tokens = max(0, len(prompt) // 3)
    budget = 7200 - est_input_tokens
    effective_max_tokens = max(1024, min(max_tokens, budget))

    use_json_mode = True
    retried_429 = False
    while True:
        payload: dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "max_tokens": effective_max_tokens,
            "messages": [
                {"role": "system", "content": "Respond with a single valid JSON object only."},
                {"role": "user", "content": prompt},
            ],
        }
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}

        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=120,
        )
        if r.status_code == 200:
            body = r.json()
            content = body["choices"][0]["message"]["content"]
            tokens = int((body.get("usage") or {}).get("total_tokens") or 0)
            return parse_json_payload(content), tokens

        if r.status_code == 429 and not retried_429:
            m = re.search(r"please try again in\s+(\d+(?:\.\d+)?)\s*s", r.text, flags=re.I)
            if m:
                wait_s = min(6.0, float(m.group(1)) + 0.5)
                time.sleep(wait_s)
                retried_429 = True
                continue

        if r.status_code == 400 and use_json_mode and "json_validate_failed" in r.text:
            use_json_mode = False
            continue

        raise LLMError(f"Groq HTTP {r.status_code}: {r.text[:300]}")


def _call_gemini(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    api_key = get_channel_api_key(None, "gemini")
    if not api_key:
        raise LLMError("GEMINI_API_KEY not configured.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    r = httpx.post(
        url,
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        },
        timeout=120,
    )
    if r.status_code != 200:
        raise LLMError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    text = "".join(p.get("text", "") for p in body["candidates"][0]["content"]["parts"])
    tokens = int((body.get("usageMetadata") or {}).get("totalTokenCount") or 0)
    return parse_json_payload(text), tokens


def _call_openrouter(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    api_key = get_channel_api_key(None, "openrouter")
    if not api_key:
        raise LLMError("OPENROUTER_API_KEY not configured.")
    r = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/AnshumanSugandhi/Leviathon",
            "X-Title": "Leviathon Studio",
        },
        json={
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Respond with a single valid JSON object only."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=150,
    )
    if r.status_code != 200:
        raise LLMError(f"OpenRouter HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    content = body["choices"][0]["message"]["content"]
    tokens = int((body.get("usage") or {}).get("total_tokens") or 0)
    return parse_json_payload(content), tokens


def _call_nvidia(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    """NVIDIA NIM (integrate.api.nvidia.com), OpenAI-compatible chat completions."""
    api_key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not api_key:
        raise LLMError("NVIDIA_API_KEY not configured.")
    r = httpx.post(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Respond with a single valid JSON object only."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=120,
    )
    if r.status_code != 200:
        raise LLMError(f"NVIDIA HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    content = body["choices"][0]["message"]["content"]
    tokens = int((body.get("usage") or {}).get("total_tokens") or 0)
    return parse_json_payload(content), tokens


def _call_ollama(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    """Local Ollama /api/chat (JSON mode)."""
    base_url = os.environ.get("OLLAMA_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        raise LLMError("OLLAMA_BASE_URL not configured.")
    r = httpx.post(
        f"{base_url}/api/chat",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": "Respond with a single valid JSON object only."},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature, "num_predict": max_tokens},
        },
        timeout=120,
    )
    if r.status_code != 200:
        raise LLMError(f"Ollama HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    content = str((body.get("message") or {}).get("content") or "")
    return parse_json_payload(content), 0


def call_vision_direct(
    prompt: str,
    image_path: Path,
    model_override: str = "",
) -> dict[str, Any]:
    """Multimodal JSON call: prioritizes Direct Gemini 3.5 Flash Lite -> Groq Vision -> OpenRouter."""
    image_path = Path(image_path)
    if not image_path.is_file():
        raise LLMError(f"Image not found: {image_path}")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    mime = "image/jpeg" if image_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    errors: list[str] = []

    # 1. Direct Gemini API (gemini-3.5-flash-lite)
    gemini_key = get_channel_api_key(None, "gemini")
    if gemini_key:
        try:
            gemini_model = model_override if model_override.startswith("gemini") else "gemini-3.5-flash-lite"
            r = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent",
                headers={"x-goog-api-key": gemini_key},
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": prompt},
                                {"inline_data": {"mime_type": mime, "data": b64}},
                            ],
                        }
                    ],
                    "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
                },
                timeout=150,
            )
            if r.status_code != 200:
                raise LLMError(f"Gemini vision HTTP {r.status_code}: {r.text[:300]}")
            body = r.json()
            text = "".join(p.get("text", "") for p in body["candidates"][0]["content"]["parts"])
            return parse_json_payload(text)
        except Exception as exc:
            errors.append(f"gemini: {exc}")

    # 2. Groq Vision (meta-llama/llama-4-scout-17b-16e-instruct)
    groq_key = get_channel_api_key(None, "groq")
    if groq_key:
        try:
            groq_model = model_override if model_override.startswith("meta-llama/") else "meta-llama/llama-4-scout-17b-16e-instruct"
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": groq_model,
                    "temperature": 0.2,
                    "max_tokens": 1024,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                                },
                            ],
                        }
                    ],
                },
                timeout=150,
            )
            if r.status_code != 200:
                raise LLMError(f"Groq vision HTTP {r.status_code}: {r.text[:300]}")
            content = r.json()["choices"][0]["message"]["content"]
            return parse_json_payload(content)
        except Exception as exc:
            errors.append(f"groq: {exc}")

    # 3. OpenRouter Vision (qwen/qwen2.5-vl-72b-instruct)
    or_key = get_channel_api_key(None, "openrouter")
    if or_key:
        try:
            or_model = model_override or "qwen/qwen2.5-vl-72b-instruct"
            r = httpx.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {or_key}",
                    "HTTP-Referer": "https://github.com/AnshumanSugandhi/Leviathon",
                    "X-Title": "Leviathon Studio",
                },
                json={
                    "model": or_model,
                    "temperature": 0.2,
                    "max_tokens": 1024,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                                },
                            ],
                        }
                    ],
                },
                timeout=150,
            )
            if r.status_code != 200:
                raise LLMError(f"OpenRouter vision HTTP {r.status_code}: {r.text[:300]}")
            content = r.json()["choices"][0]["message"]["content"]
            return parse_json_payload(content)
        except Exception as exc:
            errors.append(f"openrouter: {exc}")

    if errors:
        raise LLMError(" | ".join(errors))
    raise LLMError("No vision-capable provider configured (set GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY).")


def call_json_llm(
    layer: str,
    prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 4096,
    provider_override: str = "",
    model_override: str = "",
) -> tuple[dict[str, Any], str, str, int]:
    """Route a structured JSON LLM call across configured providers with automatic fallback."""
    candidates: list[tuple[str, str]] = []
    if provider_override and model_override:
        candidates.append((provider_override, model_override))
    if get_channel_api_key(None, "gemini"):
        candidates.append(("gemini", "gemini-3.5-flash-lite"))
    if layer in ("story", "hooks"):
        candidates.append((settings.default_story_provider, settings.default_story_model))
    elif layer == "director":
        candidates.append((settings.default_director_provider, settings.default_director_model))
    else:
        candidates.append((settings.default_seo_provider, settings.default_seo_model))

    # Core fallback chain: a secondary Gemini model sits right after
    # gemini-3.5-flash-lite so a single-model 503 doesn't kill Gemini entirely,
    # and qwen/qwen3.8-27b gives Groq a separate 8K TPM bucket.
    candidates.extend([
        ("gemini", "gemini-3.5-flash-lite"),
        ("gemini", "gemini-2.5-flash-lite"),
        ("groq", "openai/gpt-oss-120b"),
        ("groq", "openai/gpt-oss-20b"),
        ("groq", "qwen/qwen3.8-27b"),
    ])

    # Tail: env-configured providers only, always last in the chain.
    if get_channel_api_key(None, "openrouter") or os.environ.get("OPENROUTER_API_KEY"):
        candidates.append(("openrouter", "google/gemini-3.5-flash-lite"))
    if os.environ.get("NVIDIA_API_KEY"):
        candidates.append(("nvidia", os.environ.get("NVIDIA_MODEL", "meta/llama-3.1-8b-instruct")))
    if os.environ.get("OLLAMA_BASE_URL"):
        candidates.append(("ollama", os.environ.get("OLLAMA_MODEL", "llama3.1")))

    errors: list[str] = []

    def _run_once() -> tuple[tuple[dict[str, Any], str, str, int] | None, list[str]]:
        pass_errors: list[str] = []
        seen: set[tuple[str, str]] = set()
        for prov, mod in candidates:
            key = (prov, mod)
            if key in seen:
                continue
            seen.add(key)
            try:
                if prov == "groq":
                    data, tok = _call_groq(prompt, mod, temperature, max_tokens)
                elif prov == "gemini":
                    data, tok = _call_gemini(prompt, mod, temperature, max_tokens)
                elif prov == "openrouter":
                    data, tok = _call_openrouter(prompt, mod, temperature, max_tokens)
                elif prov == "nvidia":
                    data, tok = _call_nvidia(prompt, mod, temperature, max_tokens)
                elif prov == "ollama":
                    data, tok = _call_ollama(prompt, mod, temperature, max_tokens)
                else:
                    continue
                return (data, mod, prov, tok), pass_errors
            except Exception as e:
                pass_errors.append(f"{prov}/{mod}: {e}")
                continue
        return None, pass_errors

    result, errors = _run_once()
    if result is not None:
        return result

    # One transient-retry pass: only when every first-pass failure is a
    # transient 503/429 with an advertised short retry window. Sleep
    # min(retry_after + 0.5, 15.0), retry all providers once, then raise.
    retry_windows: list[float] = []
    for err in errors:
        window = _retry_sleep_seconds(err)
        if window is None:
            retry_windows = []
            break
        retry_windows.append(window)

    if retry_windows:
        sleep_s = min(max(retry_windows) + 0.5, _MAX_RETRY_SLEEP)
        log.warning("All LLM providers failed with transient errors; retrying once after %.2fs", sleep_s)
        time.sleep(sleep_s)
        result, retry_errors = _run_once()
        if result is not None:
            return result
        errors.extend(retry_errors)

    raise LLMError("All LLM providers failed: " + " | ".join(errors[:3]))
