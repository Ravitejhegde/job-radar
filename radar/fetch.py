"""Fetch every configured source concurrently. One failing source never stops the run."""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time

import httpx

from radar import follow, hiring, quota
from radar.config import Board, Config
from radar.models import Job
from radar.prefilter import is_senior, location_ok, role_ok
from radar.sources import (
    ATS_ADAPTERS,
    adzuna,
    blogs,
    brave,
    jsearch,
    livelist,
    smartrecruiters,
    telegram,
    workday,
)
from radar.sources.base import SourceError, SourceResult


def found_boards_file():  # noqa: ANN201
    from radar.home import home

    return home() / "found_boards.json"


MAX_LEARNED = 40  # boards per ATS learnt from posts, so the hourly search stays short
# Refuses programs (JPMorgan, HTTP 403), or hires almost only for non-IT work.
_NEVER_LEARN = re.compile(r"^(jpmc\.|fa-ewjt-|iaceiz\.)")


def learn_boards(seen: list[tuple[str, str, str]]) -> int:
    """A job announced on a company's board means the company hires freshers in India: from the
    next search on, read that whole board. Returns how many are new."""
    try:
        have = json.loads(found_boards_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        have = {}
    room = {ats: MAX_LEARNED - len(v) for ats, v in have.items()}
    new = []
    for ats, slug, company in seen:
        old = {s.lower() for s in have.get(ats, {})}
        if slug.lower() in old or _NEVER_LEARN.match(slug) or room.get(ats, MAX_LEARNED) <= 0:
            continue
        room[ats] = room.get(ats, MAX_LEARNED) - 1
        new.append((ats, slug, company if company != "Unknown" else slug.split("/")[0]))
    if new:
        brave.remember_boards(found_boards_file(), new)
    return len(new)


def _has_key(mod) -> bool:  # noqa: ANN001
    import os

    if mod is adzuna:
        return bool(os.environ.get("ADZUNA_APP_ID", "").strip()
                    and os.environ.get("ADZUNA_APP_KEY", "").strip())
    return bool(mod.api_key())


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
        # Blogs and Telegram first: their Workday links teach the right career-site names.
        early: list[SourceResult] = []
        if cfg.blogs.enabled and cfg.blogs.feeds:
            try:
                early.extend(await blogs.fetch_all(client, cfg.blogs.feeds))
            except Exception as exc:  # noqa: BLE001
                early.append(SourceResult(blogs.NAME, "all", error=f"unexpected {exc}"))
        if cfg.telegram.enabled and cfg.telegram.channels:
            try:
                early.extend(await telegram.fetch_all(client, cfg.telegram.channels))
            except Exception as exc:  # noqa: BLE001
                early.append(SourceResult(telegram.NAME, "all", error=f"unexpected {exc}"))
        if cfg.blogs.enabled and cfg.blogs.lists:
            try:
                early.extend(await livelist.fetch_all(client, cfg.blogs.lists))
            except Exception as exc:  # noqa: BLE001
                early.append(SourceResult(livelist.NAME, "all", error=f"unexpected {exc}"))
        posts = [j for r in early for j in r.jobs]
        # Open each announced job once: the company's apply link, its own job text, still open?
        if cfg.blogs.follow_per_run > 0 and any(r.jobs for r in early):
            try:
                seen = await follow.enrich(client, early, found_boards_file().parent,
                                           cfg.blogs.follow_per_run)
                learn_boards(seen)
            except Exception as exc:  # noqa: BLE001 - the posts themselves are still useful
                early.append(SourceResult("follow", "all", error=f"unexpected {exc}"))
        try:  # mass hiring and walk-ins, with their last dates, for Top picks > Hiring drives
            home_dir = found_boards_file().parent
            hiring.update(home_dir, follow.announced(posts, home_dir))
        except Exception as exc:  # noqa: BLE001 - never stop the job search for this
            early.append(SourceResult("hiring", "all", error=f"unexpected {exc}"))
        with contextlib.suppress(Exception):
            workday.learn_from_links([j.apply_url or j.url for r in early for j in r.jobs])
        results = list(await asyncio.gather(*tasks)) + early
        for mod, sub in ((adzuna, cfg.adzuna), (jsearch, cfg.jsearch)):
            if not sub.enabled or not _has_key(mod):
                continue  # optional source that needs a sign-up: off without its key
            left = quota.remaining(mod.NAME, sub.max_calls_per_day)
            if left <= 0:
                results.append(SourceResult(mod.NAME, "all", error="daily free-plan budget used"))
                continue
            capped = sub.model_copy(update={"max_calls_per_run": min(sub.max_calls_per_run, left)})
            try:
                got = await mod.fetch_all(client, capped, cfg.limits.retries)
            except Exception as exc:  # noqa: BLE001
                got = [SourceResult(mod.NAME, "all", error=f"unexpected {exc}")]
            quota.spend(mod.NAME, sum(r.calls for r in got))
            results.extend(got)
        if cfg.brave.enabled and brave.api_key():
            left = quota.remaining(brave.NAME, cfg.brave.max_calls_per_day)
            if left <= 0:
                results.append(SourceResult(brave.NAME, "all", error="daily budget used"))
            else:
                capped = cfg.brave.model_copy(
                    update={"max_calls_per_run": min(cfg.brave.max_calls_per_run, left)})
                try:
                    got = await brave.fetch_all(client, capped, boards_file=found_boards_file())
                except Exception as exc:  # noqa: BLE001
                    got = [SourceResult(brave.NAME, "all", error=f"unexpected {exc}")]
                quota.spend(brave.NAME, sum(r.calls for r in got))
                results.extend(got)
        return results
    finally:
        if own_client:
            await client.aclose()


async def enrich_smartrecruiters(jobs: list[Job], cfg: Config) -> list[Job]:
    """SmartRecruiters lists have no JD; fetch details only for shortlisted jobs."""
    targets = [
        j
        for j in jobs
        if j.source == smartrecruiters.NAME
        and location_ok(j, cfg)
        and role_ok(j, cfg)
        and not is_senior(j.title)
    ]
    if not targets:
        return jobs
    sem = asyncio.Semaphore(cfg.limits.concurrency)
    async with make_client(cfg) as client:

        async def one(job: Job) -> Job:
            slug = job.url.split("/")[3]
            async with sem:
                try:
                    return await smartrecruiters.fetch_details(client, slug, job)
                except SourceError:
                    return job

        enriched = {j.key: j for j in await asyncio.gather(*(one(j) for j in targets))}
    return [enriched.get(j.key, j) for j in jobs]
