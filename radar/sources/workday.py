"""Workday career sites (myworkdayjobs.com), through the JSON the site itself uses.

A board is written "host/tenant/site", for example "nvidia.wd5/nvidia/NVIDIAExternalCareerSite"
(from the career site address https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite).
Only India jobs posted in the last few days are kept, and only those get a details call.
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote, mentions_india
from radar.sources.base import SourceError, get_json, post_json
from radar.text import clean_ws, html_to_text

NAME = "workday"
PAGE = 20  # Workday's maximum
MAX_PAGES = 6
MAX_DETAILS = 80  # full JD for every recent India job: the experience check needs it
MAX_DAYS = 7

_POSTED = re.compile(r"posted\s+(today|yesterday|(\d+)\+?\s+days?\s+ago)", re.I)


def split_slug(slug: str) -> tuple[str, str, str]:
    parts = [p for p in slug.strip().strip("/").split("/") if p]
    if len(parts) != 3:
        raise SourceError(f"workday board must look like host/tenant/site, got {slug!r}")
    host = parts[0].replace(".myworkdayjobs.com", "")
    return host, parts[1], parts[2]


def posted_days(text: str | None) -> int | None:
    m = _POSTED.search(text or "")
    if not m:
        return None
    if m.group(1).lower() == "today":
        return 0
    if m.group(1).lower() == "yesterday":
        return 1
    return int(m.group(2))


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    host, tenant, site = split_slug(slug)
    base = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
    posts: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        data = await post_json(client, f"{base}/jobs", {
            "appliedFacets": {}, "limit": PAGE, "offset": page * PAGE, "searchText": "India"},
            retries=retries, headers={"Accept-Language": "en-US"})
        batch = data.get("jobPostings") or []
        posts.extend(batch)
        days = [posted_days(p.get("postedOn")) for p in batch]
        if len(batch) < PAGE or (days and all(d is not None and d > MAX_DAYS for d in days)):
            break
    keep = [p for p in posts if mentions_india(p.get("locationsText") or "")
            and (posted_days(p.get("postedOn")) or 0) <= MAX_DAYS]
    # Newest first, so today's jobs always get their full description.
    keep.sort(key=lambda p: posted_days(p.get("postedOn")) or 0)
    sem = asyncio.Semaphore(4)

    async def detail(p: dict[str, Any]) -> dict[str, Any] | None:
        async with sem:
            for _ in range(2):
                try:
                    return await get_json(client, base + p["externalPath"], retries=1)
                except SourceError:
                    await asyncio.sleep(0.5)
            return None

    details: list[dict[str, Any] | None] = list(
        await asyncio.gather(*(detail(p) for p in keep[:MAX_DETAILS])))
    details += [None] * (len(keep) - len(details))
    return parse(slug, keep, details, company)


def parse(slug: str, posts: list[dict[str, Any]], details: list[dict[str, Any] | None],
          company: str | None = None, now: datetime | None = None) -> list[Job]:
    host, tenant, site = split_slug(slug)
    now = now or datetime.now(UTC)
    jobs: list[Job] = []
    for p, d in zip(posts, details, strict=False):
        info = (d or {}).get("jobPostingInfo") or {}
        path = p.get("externalPath") or ""
        loc = info.get("location") or p.get("locationsText") or ""
        extra = ", ".join(info.get("additionalLocations") or [])
        loc_all = ", ".join(x for x in (loc, extra) if x)
        days = posted_days(info.get("postedOn") or p.get("postedOn"))
        posted = None
        if info.get("startDate"):
            try:
                posted = datetime.fromisoformat(info["startDate"][:10]).replace(tzinfo=UTC)
            except ValueError:
                posted = None
        if posted is None and days is not None:
            posted = now - timedelta(days=days)
        req = info.get("jobReqId") or next(iter(p.get("bulletFields") or []), "") or path
        desc = html_to_text(info.get("jobDescription") or "")
        jobs.append(Job(
            source=NAME, source_job_id=f"{tenant}:{req}", company=company or tenant,
            title=(info.get("title") or p.get("title") or "").strip(),
            location_raw=loc_all, cities=find_cities(loc_all), remote=is_remote(loc_all),
            url=info.get("externalUrl") or f"https://{host}.myworkdayjobs.com/en-US/{site}{path}",
            description=clean_ws(desc), jd_complete=bool(desc), posted_at=posted,
            employment_type=info.get("timeType"),
        ))
    return jobs
