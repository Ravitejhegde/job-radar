"""SmartRecruiters public Posting API. Docs: https://developers.smartrecruiters.com/docs/endpoints

The list endpoint has no job description; details are fetched per posting only for
jobs that pass the cheap title/location filter (see `fetch_details`).
"""

from __future__ import annotations

from typing import Any

import httpx

from radar.models import Job
from radar.normalize import find_cities
from radar.sources.base import get_json, parse_iso
from radar.text import clean_ws, html_to_text

NAME = "smartrecruiters"
LIST_URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings/{id}"
PAGE = 100
MAX_PAGES = 10


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    jobs: list[Job] = []
    for page in range(MAX_PAGES):
        data = await get_json(
            client,
            LIST_URL.format(slug=slug),
            params={"limit": PAGE, "offset": page * PAGE, "country": "in"},
            retries=retries,
        )
        batch = parse(slug, data, company)
        jobs.extend(batch)
        if len(data.get("content") or []) < PAGE:
            break
    return jobs


def parse(slug: str, data: dict[str, Any], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    for item in data.get("content") or []:
        loc = item.get("location") or {}
        loc_text = ", ".join(str(loc.get(k)) for k in ("city", "region", "country") if loc.get(k))
        name = company or (item.get("company") or {}).get("name") or slug
        pid = str(item["id"])
        jobs.append(
            Job(
                source=NAME,
                source_job_id=pid,
                company=name,
                title=(item.get("name") or "").strip(),
                location_raw=loc_text,
                cities=find_cities(loc_text),
                remote=bool(loc.get("remote")),
                url=f"https://jobs.smartrecruiters.com/{slug}/{pid}",
                description="",
                jd_complete=False,
                posted_at=parse_iso(item.get("releasedDate")),
                employment_type=(item.get("typeOfEmployment") or {}).get("label"),
            )
        )
    return jobs


def parse_detail(job: Job, data: dict[str, Any]) -> Job:
    sections = ((data.get("jobAd") or {}).get("sections")) or {}
    parts = []
    for key in ("jobDescription", "qualifications", "additionalInformation"):
        sec = sections.get(key) or {}
        text = html_to_text(sec.get("text"))
        if text:
            title = sec.get("title")
            parts.append(f"{title}\n{text}" if title else text)
    desc = clean_ws("\n\n".join(parts))
    return job.model_copy(
        update={
            "description": desc,
            "jd_complete": bool(desc),
            "url": data.get("postingUrl") or job.url,
            "apply_url": data.get("applyUrl") or job.apply_url,
        }
    )


async def fetch_details(client: httpx.AsyncClient, slug: str, job: Job, retries: int = 2) -> Job:
    data = await get_json(
        client, DETAIL_URL.format(slug=slug, id=job.source_job_id), retries=retries
    )
    return parse_detail(job, data)
