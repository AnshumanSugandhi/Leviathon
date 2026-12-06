"""Stateless multi-provider LLM client (Groq, Gemini, OpenRouter) with strict JSON output."""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .config import settings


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
    if not settings.groq_api_key:
        raise LLMError("GROQ_API_KEY not configured.")
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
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
        raise LLMError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
    body = r.json()
    content = body["choices"][0]["message"]["content"]
    tokens = int((body.get("usage") or {}).get("total_tokens") or 0)
    return parse_json_payload(content), tokens


def _call_gemini(prompt: str, model: str, temperature: float, max_tokens: int) -> tuple[dict[str, Any], int]:
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY not configured.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    r = httpx.post(
        url,
        headers={"x-goog-api-key": settings.gemini_api_key},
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
    if not settings.openrouter_api_key:
        raise LLMError("OPENROUTER_API_KEY not configured.")
    r = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.openrouter_api_key}",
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
    if layer in ("story", "hooks"):
        candidates.append((settings.default_story_provider, settings.default_story_model))
    elif layer == "director":
        candidates.append((settings.default_director_provider, settings.default_director_model))
    else:
        candidates.append((settings.default_seo_provider, settings.default_seo_model))

    # Fallback chain
    candidates.extend([
        ("groq", "openai/gpt-oss-120b"),
        ("groq", "openai/gpt-oss-20b"),
        ("gemini", "gemini-2.5-flash"),
        ("openrouter", "google/gemini-2.5-flash"),
    ])

    errors: list[str] = []
    seen = set()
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
            else:
                continue
            return data, mod, prov, tok
        except Exception as e:
            errors.append(f"{prov}/{mod}: {e}")
            continue
    raise LLMError("All LLM providers failed: " + " | ".join(errors[:3]))
