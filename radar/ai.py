"""Optional OpenRouter client. Every caller must handle AIUnavailable and fall back to rules.

The key comes from the OPENROUTER_API_KEY environment variable (or your local .env).
It is never printed or logged. Models are tried in order; free ones are the default.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODELS = [
    "openai/gpt-oss-120b:free",
    "meta-llama/llama-3.3-70b-instruct:free",
]


class AIUnavailable(Exception):
    """No key, no network, limit reached, or no model gave valid JSON."""


def api_key() -> str:
    return os.environ.get("OPENROUTER_API_KEY", "").strip()


def models() -> list[str]:
    """Your models from .env first (OPENROUTER_MODELS, comma separated), then the free defaults
    as a fallback, so a mistyped or paid-only model never switches the AI off."""
    raw = os.environ.get("OPENROUTER_MODELS", "").strip()
    mine = [m.strip().strip('"').strip("'") for m in raw.split(",") if m.strip()]
    return mine + [m for m in DEFAULT_MODELS if m not in mine]


def is_configured() -> bool:
    return bool(api_key())


def _extract_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("\n") + 1 :] if "\n" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in reply")
    return json.loads(text[start : end + 1])


def chat_json(
    system: str,
    user: str,
    schema: dict[str, Any],
    *,
    name: str = "result",
    timeout: float = 90.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Ask each model in turn for a JSON object matching `schema`; return the first that parses.

    Structured output is requested; models that ignore it still work because the reply is
    parsed leniently and the caller validates it with Pydantic.
    """
    key = api_key()
    if not key:
        raise AIUnavailable("OPENROUTER_API_KEY is not set")
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "X-Title": "Job Radar (personal)",
    }
    own = client is None
    client = client or httpx.Client(timeout=timeout)
    errors: list[str] = []
    try:
        for model in models():
            body = {
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": name, "strict": False, "schema": schema},
                },
            }
            try:
                resp = client.post(URL, headers=headers, json=body)
            except httpx.HTTPError as exc:
                errors.append(f"{model}: network {exc.__class__.__name__}")
                continue
            if resp.status_code != 200:
                errors.append(f"{model}: HTTP {resp.status_code}")
                continue
            try:
                content = resp.json()["choices"][0]["message"]["content"] or ""
                return _extract_json(content)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                errors.append(f"{model}: bad reply ({exc.__class__.__name__})")
    finally:
        if own:
            client.close()
    raise AIUnavailable("; ".join(errors) or "no models configured")


KEY_URL = "https://openrouter.ai/api/v1/key"


def self_test(client: httpx.Client | None = None) -> dict[str, Any]:
    """Is the key valid, how many free requests are left, and does a model answer?"""
    own = client is None
    client = client or httpx.Client(timeout=40)
    out: dict[str, Any] = {"ok": False}
    try:
        try:
            r = client.get(KEY_URL, headers={"Authorization": f"Bearer {api_key()}"})
        except httpx.HTTPError as exc:
            return {**out, "step": "network",
                    "message": f"Cannot reach openrouter.ai ({type(exc).__name__}). Check the "
                               "internet, VPN or firewall."}
        if r.status_code == 401:
            return {**out, "step": "key", "message": "OpenRouter says this key is wrong or was "
                    "deleted. Create a new key at openrouter.ai → Keys and paste it in .env."}
        if r.status_code >= 400:
            return {**out, "step": "key", "message": f"OpenRouter key check failed: HTTP "
                    f"{r.status_code}"}
        info = (r.json() or {}).get("data", {}) or {}
        free = info.get("free_model_daily_requests") or {}
        out["key"] = {"label": info.get("label", ""), "free_tier": info.get("is_free_tier"),
                      "limit_remaining": info.get("limit_remaining"),
                      "free_left_today": free.get("remaining"), "free_limit": free.get("limit")}
        try:
            data = chat_json("Reply with JSON only.", 'Return {"ok": true}.',
                             {"type": "object", "properties": {"ok": {"type": "boolean"}}},
                             name="ping", client=client)
        except AIUnavailable as exc:
            return {**out, "step": "model", "message": "The key works, but no model answered: "
                    f"{str(exc)[:300]}. Free models can be busy; try again in a minute or set "
                    "OPENROUTER_MODELS in .env."}
        out.update(ok=bool(data.get("ok", True)), step="done",
                   message="AI works. Key accepted and a model answered.")
        return out
    finally:
        if own:
            client.close()
