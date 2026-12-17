"""amazon.jobs: Amazon's own careers site search (India, newest first)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import get_json
from radar.text import clean_ws, html_to_text

NAME = "amazon"
URL = "https://www.amazon.jobs/en/search.json"
LIMIT = 100
MAX_PAGES = 3


def _date(s: str | None) -> datetime | None:
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime((s or "").strip(), fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


async def fetch(
    client: httpx.AsyncClient, slug: str = "india", retries: int = 2, company: str | None = None
) -> list[Job]:
    items: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        params = {"normalized_country_code[]": "IND", "result_limit": LIMIT,
                  "offset": page * LIMIT, "sort": "recent", "base_query": ""}
        if slug and slug not in ("india", "all"):
            params["category[]"] = slug
        data = await get_json(client, URL, params=params, retries=retries)
        batch = data.get("jobs") or []
        items.extend(batch)
        if len(batch) < LIMIT:
            break
    return parse(items, company)


def parse(items: list[dict[str, Any]], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    for it in items:
        loc = it.get("normalized_location") or it.get("location") or it.get("city") or ""
        desc = "\n\n".join(x for x in (
            html_to_text(it.get("description") or ""),
            "Basic qualifications\n" + html_to_text(it.get("basic_qualifications") or ""),
            "Preferred qualifications\n" + html_to_text(it.get("preferred_qualifications") or ""),
        ) if x.strip())
        path = it.get("job_path") or ""
        jobs.append(Job(
            source=NAME, source_job_id=str(it.get("id_icims") or it.get("id") or path),
            company=company or it.get("company_name") or "Amazon",
            title=(it.get("title") or "").strip(), location_raw=loc, cities=find_cities(loc),
            remote=is_remote(loc), url=f"https://www.amazon.jobs{path}" if path else "",
            apply_url=it.get("url_next_step"), description=clean_ws(desc),
            posted_at=_date(it.get("posted_date")), employment_type=it.get("job_schedule_type"),
        ))
    return [j for j in jobs if j.url]
