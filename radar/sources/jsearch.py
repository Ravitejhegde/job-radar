"""JSearch on RapidAPI (Google for Jobs data). Free plan: 200 requests a month.

The run makes at most `jsearch.max_calls_per_run` calls (6 by default), one page per query, so
one run a day stays inside the free plan. Needs RAPIDAPI_KEY.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit

import httpx

from radar.applylink import ATS_HOSTS, is_generic, pick
from radar.config import JSearchConfig
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceError, SourceResult, get_json, parse_iso
from radar.text import clean_ws
from radar.tracking import manual_only

NAME = "jsearch"
URL = "https://jsearch.p.rapidapi.com/search"
HOST = "jsearch.p.rapidapi.com"

_PERIOD_TO_YEAR = {"YEAR": 1, "MONTH": 12, "WEEK": 52, "DAY": 260, "HOUR": 2080}


def api_key() -> str | None:
    return os.environ.get("RAPIDAPI_KEY", "").strip() or None


def best_apply_link(item: dict[str, Any]) -> str:
    """The link that shows this one role and its Apply button, never a careers home page:
    an ATS role page first, then the company's own job page, then a job board's job page."""
    opts = item.get("apply_options") or []
    default = item.get("job_apply_link") or ""
    direct = [o.get("apply_link") or "" for o in opts if o.get("is_direct")]
    if item.get("job_apply_is_direct") and default:
        direct.insert(0, default)
    every = [*(o.get("apply_link") or "" for o in opts), default]
    ats = [u for u in every if any(h in urlsplit(u).netloc.lower() for h in ATS_HOSTS)
           and not is_generic(u)]
    if ats:
        return ats[0]
    own = [u for u in direct if u and not manual_only(u) and not is_generic(u)]
    if own:
        return own[0]
    boards = [u for u in every if u and not is_generic(u)]
    if boards:
        # a job board's page for the role beats a careers home page
        boards.sort(key=lambda u: manual_only(u))
        return boards[0]
    return pick([default, *every])


def _salary(item: dict[str, Any]) -> tuple[float | None, float | None]:
    lo, hi = item.get("job_min_salary"), item.get("job_max_salary")
    if lo is None and hi is None:
        return None, None
    # Only trust INR figures; JSearch rarely states the currency, so require an Indian job.
    if (item.get("job_country") or "").upper() not in {"IN", "INDIA"}:
        return None, None
    mult = _PERIOD_TO_YEAR.get((item.get("job_salary_period") or "YEAR").upper(), 1)
    return (float(lo) * mult if lo else None, float(hi) * mult if hi else None)


def parse(data: dict[str, Any]) -> list[Job]:
    jobs: list[Job] = []
    for item in data.get("data") or []:
        loc_parts = [
            item.get("job_location") or "",
            item.get("job_city") or "",
            item.get("job_state") or "",
            item.get("job_country") or "",
        ]
        loc_text = ", ".join(dict.fromkeys(p for p in loc_parts if p))
        desc = clean_ws(item.get("job_description") or "")
        apply = best_apply_link(item)
        posted = parse_iso(item.get("job_posted_at_datetime_utc"))
        lo, hi = _salary(item)
        jobs.append(
            Job(
                source=NAME,
                source_job_id=str(item.get("job_id")),
                company=(item.get("employer_name") or "Unknown").strip(),
                title=(item.get("job_title") or "").strip(),
                location_raw=loc_text,
                cities=find_cities(loc_text),
                remote=bool(item.get("job_is_remote")) or is_remote(loc_text),
                url=apply or item.get("job_google_link") or "",
                apply_url=apply or None,
                description=desc,
                jd_complete=len(desc) >= 600,
                posted_at=posted,
                employment_type=item.get("job_employment_type"),
                salary_min=lo,
                salary_max=hi,
            )
        )
    return jobs


async def fetch_all(
    client: httpx.AsyncClient, cfg: JSearchConfig, retries: int = 2
) -> list[SourceResult]:
    key = api_key()
    if key is None:
        return [SourceResult(NAME, "all", error="RAPIDAPI_KEY not set")]
    headers = {"x-rapidapi-key": key, "x-rapidapi-host": HOST}
    results: list[SourceResult] = []
    for i, query in enumerate(cfg.queries):
        res = SourceResult(NAME, query)
        if i >= cfg.max_calls_per_run:
            res.error = "call cap reached"
            results.append(res)
            continue
        params = {
            "query": query,
            "page": 1,
            "num_pages": 1,  # more pages cost extra requests on RapidAPI
            "country": "in",
            "date_posted": cfg.date_posted,
        }
        res.calls = 1
        try:
            data = await get_json(client, URL, params=params, retries=retries, headers=headers)
            res.jobs = parse(data)
        except SourceError as exc:
            res.error = str(exc)
        results.append(res)
    return results
