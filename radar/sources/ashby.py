"""Ashby public Job Posting API. Docs: https://developers.ashbyhq.com/docs/public-job-posting-api"""

from __future__ import annotations

from typing import Any

import httpx

from radar.applylink import ashby_apply_url
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import get_json, parse_iso
from radar.text import html_to_text

NAME = "ashby"
BASE = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    data = await get_json(
        client, BASE.format(slug=slug), params={"includeCompensation": "true"}, retries=retries
    )
    return parse(slug, data, company)


def _locations(item: dict[str, Any]) -> str:
    locs = [item.get("location") or ""]
    for sec in item.get("secondaryLocations") or []:
        locs.append(sec.get("location") or "")
    postal = ((item.get("address") or {}).get("postalAddress")) or {}
    locs.append(", ".join(v for v in postal.values() if isinstance(v, str)))
    return ", ".join(x for x in locs if x)


def parse(slug: str, data: dict[str, Any], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        loc_text = _locations(item)
        workplace = (item.get("workplaceType") or "").lower()
        job_url = item.get("jobUrl") or ""
        jobs.append(
            Job(
                source=NAME,
                source_job_id=item.get("id") or job_url.rstrip("/").rsplit("/", 1)[-1],
                company=company or slug,
                title=(item.get("title") or "").strip(),
                location_raw=item.get("location") or "",
                cities=find_cities(loc_text),
                remote=bool(item.get("isRemote")) or workplace == "remote" or is_remote(loc_text),
                url=job_url,
                apply_url=item.get("applyUrl") or ashby_apply_url(job_url),
                description=item.get("descriptionPlain")
                or html_to_text(item.get("descriptionHtml")),
                posted_at=parse_iso(item.get("publishedAt")),
                employment_type=item.get("employmentType"),
            )
        )
    return jobs
