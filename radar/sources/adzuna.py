"""Adzuna search API (India). Docs: https://developer.adzuna.com/docs/search

Adzuna returns a description snippet only, so jobs are marked jd_complete=False.
Their terms require a visible "Jobs by Adzuna" credit wherever results are shown.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from radar.config import AdzunaConfig
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceError, SourceResult, get_json, parse_iso
from radar.text import html_to_text

NAME = "adzuna"
BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


def credentials() -> tuple[str, str] | None:
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    return (app_id, app_key) if app_id and app_key else None


async def fetch_all(
    client: httpx.AsyncClient, cfg: AdzunaConfig, retries: int = 2
) -> list[SourceResult]:
    """Run every (query, where) pair, respecting max_calls_per_run."""
    creds = credentials()
    if creds is None:
        return [SourceResult(NAME, "all", error="ADZUNA_APP_ID / ADZUNA_APP_KEY not set")]
    app_id, app_key = creds
    results: list[SourceResult] = []
    calls = 0
    for where in cfg.where:
        for query in cfg.queries:
            res = SourceResult(NAME, f"{query} @ {where}")
            for page in range(1, cfg.max_pages_per_query + 1):
                if calls >= cfg.max_calls_per_run:
                    res.error = res.error or "call cap reached"
                    break
                params = {
                    "app_id": app_id,
                    "app_key": app_key,
                    "what": query,
                    "where": where,
                    "max_days_old": cfg.max_days_old,
                    "results_per_page": cfg.results_per_page,
                    "sort_by": "date",
                    "content-type": "application/json",
                }
                calls += 1
                res.calls += 1
                try:
                    data = await get_json(
                        client,
                        BASE.format(country=cfg.country, page=page),
                        params=params,
                        retries=retries,
                    )
                except SourceError as exc:
                    res.error = str(exc)
                    break
                batch = parse(data)
                res.jobs.extend(batch)
                if len(batch) < cfg.results_per_page:
                    break
            results.append(res)
    return results


def parse(data: dict[str, Any]) -> list[Job]:
    jobs: list[Job] = []
    for item in data.get("results") or []:
        loc = item.get("location") or {}
        area = loc.get("area") or []
        loc_text = ", ".join([loc.get("display_name") or "", *area])
        title = html_to_text(item.get("title"))
        jobs.append(
            Job(
                source=NAME,
                source_job_id=str(item["id"]),
                company=((item.get("company") or {}).get("display_name") or "Unknown").strip(),
                title=title,
                location_raw=loc.get("display_name") or "",
                cities=find_cities(loc_text),
                remote=is_remote(f"{loc_text} {title}"),
                url=item.get("redirect_url", ""),
                description=html_to_text(item.get("description")),
                jd_complete=False,
                posted_at=parse_iso(item.get("created")),
                employment_type=item.get("contract_time"),
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
            )
        )
    return jobs
