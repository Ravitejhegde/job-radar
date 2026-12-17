"""Brave Search API: find job pages on company ATS sites posted in the last 24 hours.

Queries like `site:jobs.lever.co India fresher` with freshness=pd (past day) return role pages
on Lever, Greenhouse, Workday, Ashby and others. Each page found is read through that ATS's own
public JSON (full job text), so the experience check sees the whole JD, and Apply opens the role
page that the autofill extension can fill.

Needs BRAVE_API_KEY (free monthly credit, about 1,000 searches). The app runs hourly; a daily
budget (brave.max_calls_per_day) keeps you inside the free credit. Boards found this way are
remembered (found_boards.json) so later runs read the whole board for free.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from radar.applylink import is_generic
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources import greenhouse, lever, workday
from radar.sources.base import SourceError, SourceResult, get_json
from radar.text import clean_ws, html_to_text
from radar.tracking import canonical_url

NAME = "brave"
URL = "https://api.search.brave.com/res/v1/web/search"

_LEVER = re.compile(r"^https?://jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})", re.I)
_GH = re.compile(r"^https?://(?:job-)?boards(?:\.eu)?\.greenhouse\.io/([^/]+)/jobs/(\d+)", re.I)
_WD = re.compile(r"^https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?"
                 r"([^/]+)(/job/.+)$", re.I)
_ASHBY = re.compile(r"^https?://jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", re.I)


def api_key() -> str | None:
    return os.environ.get("BRAVE_API_KEY", "").strip() or None


def queries_for_run(queries: list[str], per_run: int, hour: int) -> list[str]:
    """A different slice of the queries each hour, so the day's budget covers all of them."""
    if not queries:
        return []
    n = min(per_run, len(queries))
    start = (hour * n) % len(queries)
    return [queries[(start + i) % len(queries)] for i in range(n)]


def _age(item: dict[str, Any], now: datetime) -> datetime:
    v = item.get("page_age")
    if v:
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    m = re.match(r"(\d+)\s+(minute|hour|day)", item.get("age") or "")
    if m:
        unit = {"minute": "minutes", "hour": "hours", "day": "days"}[m.group(2)]
        return now - timedelta(**{unit: int(m.group(1))})
    return now


def _snippet_job(item: dict[str, Any], now: datetime) -> Job:
    url = item["url"]
    host = urlsplit(url).netloc.lower()
    title = re.split(r"\s+[|–-]\s+", html_to_text(item.get("title") or ""))[0].strip()
    desc = clean_ws(html_to_text(item.get("description") or ""))
    company = (item.get("profile") or {}).get("name") or host.split(".")[0]
    return Job(
        source=NAME, source_job_id=hashlib.sha1(canonical_url(url).encode()).hexdigest()[:16],
        company=company, title=title or "Job", location_raw=", ".join(find_cities(desc)) or "India",
        cities=find_cities(f"{title} {desc}"), remote=is_remote(desc), url=url, apply_url=url,
        description=desc, jd_complete=False, posted_at=_age(item, now),
    )


async def read_role(client: httpx.AsyncClient, url: str, retries: int = 1) -> tuple[list[Job], tuple[str, str] | None]:
    """Full job from the ATS's own JSON. Returns (jobs, (ats, board slug) or None)."""
    if m := _LEVER.match(url):
        slug, pid = m.groups()
        data = await get_json(client, f"https://api.lever.co/v0/postings/{slug}/{pid}", retries=retries)
        return lever.parse(slug, [data]), ("lever", slug)
    if m := _GH.match(url):
        slug, jid = m.groups()
        data = await get_json(client, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}",
                              retries=retries)
        return greenhouse.parse(slug, {"jobs": [data]}), ("greenhouse", slug)
    if m := _WD.match(url):
        tenant, wd, site, path = m.groups()
        detail = await get_json(
            client, f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{path}",
            retries=retries)
        slug = f"{tenant}.{wd}/{tenant}/{site}"
        info = (detail or {}).get("jobPostingInfo") or {}
        post = {"externalPath": path, "title": info.get("title"), "postedOn": info.get("postedOn")}
        return workday.parse(slug, [post], [detail]), ("workday", slug)
    if m := _ASHBY.match(url):
        return [], ("ashby", m.group(1))
    return [], None


def remember_boards(path: Path, found: list[tuple[str, str, str]]) -> None:
    """found_boards.json: {ats: {slug: company}}; later runs watch these whole boards."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    for ats, slug, company in found:
        data.setdefault(ats, {}).setdefault(slug, company)
    try:
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


async def fetch_all(client: httpx.AsyncClient, cfg: Any, retries: int = 1,
                    now: datetime | None = None, boards_file: Path | None = None) -> list[SourceResult]:
    key = api_key()
    if key is None:
        return [SourceResult(NAME, "all", error="BRAVE_API_KEY not set")]
    now = now or datetime.now(UTC)
    headers = {"X-Subscription-Token": key, "Accept": "application/json"}
    out: list[SourceResult] = []
    seen: set[str] = set()
    found_boards: list[tuple[str, str, str]] = []
    for q in queries_for_run(cfg.queries, cfg.max_calls_per_run, now.hour):
        res = SourceResult(NAME, q[:60], calls=1)
        try:
            data = await get_json(client, URL, params={"q": q, "freshness": cfg.freshness,
                                                        "count": 20, "country": "IN"},
                                  retries=retries, headers=headers)
        except SourceError as exc:
            res.error = str(exc)
            out.append(res)
            continue
        for item in ((data or {}).get("web") or {}).get("results") or []:
            url = item.get("url") or ""
            c = canonical_url(url)
            if not url or c in seen or is_generic(url):
                continue
            seen.add(c)
            try:
                jobs, board = await read_role(client, url)
            except SourceError:
                jobs, board = [], None
            if board:
                found_boards.append((*board, (jobs[0].company if jobs else board[1])))
            if jobs:
                for j in jobs:
                    if j.posted_at is None:
                        j.posted_at = _age(item, now)
                res.jobs.extend(jobs)
            else:
                res.jobs.append(_snippet_job(item, now))
        out.append(res)
    if boards_file and found_boards:
        remember_boards(boards_file, found_boards)
    return out
