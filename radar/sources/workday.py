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
MAX_DETAILS = 40  # full JD for every recent India job: the experience check needs it
MAX_DAYS = 7
EVERY_HOURS = 3  # each company at most every 3 hours: Workday blocks (HTTP 403) callers that ask too often
PAUSE_HOURS = 12  # after a 403, leave that company alone this long
_SLOW: dict[int, asyncio.Semaphore] = {}  # at most 2 Workday companies at a time (per event loop)


def _slow() -> asyncio.Semaphore:
    loop = id(asyncio.get_running_loop())
    if loop not in _SLOW:
        _SLOW.clear()
        _SLOW[loop] = asyncio.Semaphore(2)
    return _SLOW[loop]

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


# Common Workday career-site names, tried when the configured one is refused (HTTP 422/404).
SITE_GUESSES = ("External", "Careers", "External_Careers", "{T}Careers", "{T}_Careers",
                "ExternalCareerSite")


def _sites_file():  # noqa: ANN202
    from radar.home import home

    return home() / "workday_sites.json"


def _load_sites() -> dict[str, str]:
    import json

    try:
        return json.loads(_sites_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember_site(host: str, tenant: str, site: str) -> None:
    """Save the working site name for host/tenant (also learnt from links in blogs etc.)."""
    import json

    data = _load_sites()
    key = f"{host}/{tenant}"
    if data.get(key) == site:
        return
    data[key] = site
    data.pop(f"bad:{key}", None)
    try:
        _sites_file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


_LINK = re.compile(r"https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?"
                   r"([A-Za-z0-9_-]+)/job/", re.I)


def learn_from_links(urls: list[str]) -> int:
    """Workday job links seen anywhere (blogs, Telegram, alerts) name the right site."""
    n = 0
    for u in urls:
        m = _LINK.match(u or "")
        if m:
            tenant, wd, site = m.groups()
            remember_site(f"{tenant}.{wd}", tenant, site)
            n += 1
    return n


def _headers(host: str, site: str) -> dict[str, str]:
    """What Workday's own career page sends with this call."""
    origin = f"https://{host}.myworkdayjobs.com"
    return {"Accept-Language": "en-US", "Accept": "application/json",
            "Content-Type": "application/json", "Origin": origin, "Referer": f"{origin}/{site}"}


def _stamp(key: str) -> datetime | None:
    v = _load_sites().get(key)
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def _set(key: str, value: str | None) -> None:
    import json

    data = _load_sites()
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    try:
        _sites_file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


class Paused(SourceError):
    """Workday asked us to slow down for this company; not a real failure."""


async def _first_page(client: httpx.AsyncClient, host: str, tenant: str, site: str,
                      retries: int) -> tuple[str, dict[str, Any]]:
    """Find a site name Workday accepts: the saved one, the configured one, then guesses."""
    from radar.sources.base import NotFound

    import json

    body = {"appliedFacets": {}, "limit": PAGE, "offset": 0, "searchText": "India"}
    sites = _load_sites()
    saved = sites.get(f"{host}/{tenant}")
    bad = sites.get(f"bad:{host}/{tenant}")
    if not saved and bad and (datetime.now(UTC) - datetime.fromisoformat(bad)).days < 7:
        raise SourceError("career site name not found (checked again in a week)")
    # The board's own site first: one company can have two (jobs and campus), and the saved name
    # is only a stand-in for a site that Workday refused.
    refused = sites.get(f"refused:{host}/{tenant}/{site}")
    tries = [x for x in dict.fromkeys([*([saved, site] if refused else [site, saved]), *(g.replace("{T}", tenant.capitalize())
                                                     for g in SITE_GUESSES)]) if x]
    last: Exception | None = None
    for i, s in enumerate(tries):
        try:
            data = await post_json(client, f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{s}/jobs",
                                   body, retries=retries if i < 2 else 0,
                                   headers=_headers(host, s))
        except NotFound as exc:
            last = exc
            if s == site:
                _set(f"refused:{host}/{tenant}/{site}", datetime.now(UTC).isoformat())
            continue
        except SourceError as exc:
            if "403" in str(exc) or "429" in str(exc):
                _set(f"pause:{host}/{tenant}", datetime.now(UTC).isoformat())
                raise Paused(f"Workday asked to slow down (HTTP {str(exc)[-3:]}): "
                             f"paused {PAUSE_HOURS} h") from exc
            if "422" not in str(exc) and "400" not in str(exc):
                raise
            last = exc
            if s == site:
                _set(f"refused:{host}/{tenant}/{site}", datetime.now(UTC).isoformat())
            continue
        if s != site:
            remember_site(host, tenant, s)
        return s, data
    sites = _load_sites()
    sites[f"bad:{host}/{tenant}"] = datetime.now(UTC).isoformat()
    try:
        _sites_file().write_text(json.dumps(sites, indent=1), encoding="utf-8")
    except OSError:
        pass
    raise SourceError(f"career site name not found (tried {len(tries)}): {last}")


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    host, tenant, site = split_slug(slug)
    now = datetime.now(UTC)
    paused = _stamp(f"pause:{host}/{tenant}")
    if paused and now - paused < timedelta(hours=PAUSE_HOURS):
        return []  # resting after a 403: quietly skipped, not a failure
    last = _stamp(f"last:{host}/{tenant}/{site}")
    if last and now - last < timedelta(hours=EVERY_HOURS):
        return []  # read less than 3 hours ago; its jobs are already saved
    async with _slow():
        jobs = await _fetch(client, host, tenant, site, retries, company)
    _set(f"last:{host}/{tenant}/{site}", now.isoformat())
    _set(f"pause:{host}/{tenant}", None)
    return jobs


async def _fetch(client: httpx.AsyncClient, host: str, tenant: str, site: str, retries: int,
                 company: str | None) -> list[Job]:
    site, first = await _first_page(client, host, tenant, site, retries)
    base = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
    slug = f"{host}/{tenant}/{site}"
    posts: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        if page == 0:
            data = first
            batch = data.get("jobPostings") or []
            posts.extend(batch)
            days = [posted_days(p.get("postedOn")) for p in batch]
            if len(batch) < PAGE or (days and all(d is not None and d > MAX_DAYS for d in days)):
                break
            continue
        data = await post_json(client, f"{base}/jobs", {
            "appliedFacets": {}, "limit": PAGE, "offset": page * PAGE, "searchText": "India"},
            retries=retries, headers=_headers(host, site))
        await asyncio.sleep(0.4)
        batch = data.get("jobPostings") or []
        posts.extend(batch)
        days = [posted_days(p.get("postedOn")) for p in batch]
        if len(batch) < PAGE or (days and all(d is not None and d > MAX_DAYS for d in days)):
            break
    keep = [p for p in posts if mentions_india(p.get("locationsText") or "")
            and (posted_days(p.get("postedOn")) or 0) <= MAX_DAYS]
    # Full JD for the last 2 days only (the Today list); older ones were read on earlier runs.
    fresh = [p for p in keep if (posted_days(p.get("postedOn")) or 0) <= 2]
    keep = fresh + [p for p in keep if p not in fresh]
    # Newest first, so today's jobs always get their full description.
    keep.sort(key=lambda p: posted_days(p.get("postedOn")) or 0)
    sem = asyncio.Semaphore(2)

    async def detail(p: dict[str, Any]) -> dict[str, Any] | None:
        async with sem:
            for _ in range(2):
                try:
                    d = await get_json(client, base + p["externalPath"], retries=1,
                                       headers=_headers(host, site))
                    await asyncio.sleep(0.3)
                    return d
                except SourceError as exc:
                    if "403" in str(exc) or "429" in str(exc):
                        return None  # slow down: keep what we have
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
