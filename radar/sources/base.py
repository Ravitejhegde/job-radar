"""Shared HTTP helper and the result type every adapter returns."""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from radar.models import Job

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class SourceError(Exception):
    """A source could not be fetched. The run continues without it."""


class NotFound(SourceError):
    """The board slug does not exist on this ATS (HTTP 404)."""


@dataclass
class SourceResult:
    source: str
    target: str  # board slug or query label
    jobs: list[Job] = field(default_factory=list)
    error: str | None = None
    calls: int = 0
    duration_ms: int = 0
    closed: list[str] = field(default_factory=list)  # source_job_ids the company has closed

    @property
    def ok(self) -> bool:
        return self.error is None


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    retries: int = 2,
    headers: dict[str, str] | None = None,
) -> Any:
    """GET a URL and return parsed JSON, retrying transient failures with backoff."""
    attempt = 0
    while True:
        try:
            resp = await client.get(url, params=params, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt >= retries:
                raise SourceError(f"network error: {exc.__class__.__name__}") from exc
        else:
            if resp.status_code == 404:
                raise NotFound(f"404 for {resp.request.url.copy_with(query=None)}")
            if resp.status_code in RETRY_STATUSES and attempt < retries:
                pass  # fall through to backoff
            elif resp.status_code >= 400:
                raise SourceError(f"HTTP {resp.status_code}")
            else:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise SourceError("response was not JSON") from exc
        attempt += 1
        await asyncio.sleep(min(8.0, 0.5 * 2**attempt) + random.random() / 4)


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse_epoch_ms(value: int | float | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value) / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


async def post_json(
    client: httpx.AsyncClient,
    url: str,
    body: dict[str, Any],
    *,
    retries: int = 2,
    headers: dict[str, str] | None = None,
) -> Any:
    """POST JSON and return parsed JSON, with the same retry rules as get_json."""
    attempt = 0
    while True:
        try:
            resp = await client.post(url, json=body, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt >= retries:
                raise SourceError(f"network error: {exc.__class__.__name__}") from exc
        else:
            if resp.status_code == 404:
                raise NotFound(f"404 for {resp.request.url.copy_with(query=None)}")
            if resp.status_code in RETRY_STATUSES and attempt < retries:
                pass
            elif resp.status_code >= 400:
                raise SourceError(f"HTTP {resp.status_code}")
            else:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise SourceError("response was not JSON") from exc
        attempt += 1
        await asyncio.sleep(min(8.0, 0.5 * 2**attempt) + random.random() / 4)
