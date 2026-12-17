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
    raw = os.environ.get("OPENROUTER_MODELS", "").strip()
    return [m.strip() for m in raw.split(",") if m.strip()] or DEFAULT_MODELS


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
