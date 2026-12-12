"""Fetch every configured source concurrently. One failing source never stops the run."""

from __future__ import annotations

import asyncio
import time

import httpx

from radar.config import Board, Config
from radar.sources import ATS_ADAPTERS, adzuna
from radar.sources.base import SourceError, SourceResult


def make_client(cfg: Config) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=cfg.limits.timeout_seconds,
        headers={"User-Agent": cfg.limits.user_agent, "Accept": "application/json"},
        follow_redirects=True,
    )


async def _fetch_one(
    client: httpx.AsyncClient, sem: asyncio.Semaphore, source: str, board: Board, retries: int
) -> SourceResult:
    adapter = ATS_ADAPTERS[source]
    res = SourceResult(source, board.slug, calls=1)
    start = time.monotonic()
    async with sem:
        try:
            res.jobs = await adapter.fetch(client, board.slug, retries=retries, company=board.name)
        except SourceError as exc:
            res.error = str(exc)
        except Exception as exc:  # noqa: BLE001 - a parser bug must not kill the run
            res.error = f"unexpected {exc.__class__.__name__}: {exc}"
    res.duration_ms = int((time.monotonic() - start) * 1000)
    return res


async def fetch_all(cfg: Config, client: httpx.AsyncClient | None = None) -> list[SourceResult]:
    own_client = client is None
    client = client or make_client(cfg)
    sem = asyncio.Semaphore(cfg.limits.concurrency)
    try:
        tasks = [
            _fetch_one(client, sem, source, board, cfg.limits.retries)
            for source in ATS_ADAPTERS
            for board in getattr(cfg.companies, source)
        ]
        results = list(await asyncio.gather(*tasks))
        if cfg.adzuna.enabled:
            try:
                results.extend(await adzuna.fetch_all(client, cfg.adzuna, cfg.limits.retries))
            except Exception as exc:  # noqa: BLE001
                results.append(SourceResult(adzuna.NAME, "all", error=f"unexpected {exc}"))
        return results
    finally:
        if own_client:
            await client.aclose()
