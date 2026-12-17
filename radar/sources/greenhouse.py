"""Greenhouse public Job Board API. Docs: https://developers.greenhouse.io/job-board.html"""

from __future__ import annotations

from typing import Any

import httpx

from radar.applylink import greenhouse_job_url
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import get_json, parse_iso
from radar.text import html_to_text

NAME = "greenhouse"
BASE = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    data = await get_json(
        client, BASE.format(slug=slug), params={"content": "true"}, retries=retries
    )
    return parse(slug, data, company)


def parse(slug: str, data: dict[str, Any], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    for item in data.get("jobs", []):
        location = (item.get("location") or {}).get("name", "") or ""
        offices = ", ".join(o.get("name", "") for o in item.get("offices") or [] if o.get("name"))
        loc_text = ", ".join(x for x in (location, offices) if x)
        jobs.append(
            Job(
                source=NAME,
                source_job_id=str(item["id"]),
                company=company or item.get("company_name") or slug,
                title=item.get("title", "").strip(),
                location_raw=location,
                cities=find_cities(loc_text),
                remote=is_remote(loc_text),
                url=item.get("absolute_url", ""),
                apply_url=greenhouse_job_url(slug, item["id"]),
                description=html_to_text(item.get("content")),
                posted_at=parse_iso(item.get("first_published")),
                updated_at=parse_iso(item.get("updated_at")),
            )
        )
    return jobs
