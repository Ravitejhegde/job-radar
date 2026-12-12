"""Workable public jobs widget API (no key). Returns every published job for an account."""

from __future__ import annotations

from typing import Any

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import get_json, parse_iso
from radar.text import clean_ws, html_to_text

NAME = "workable"
BASE = "https://apply.workable.com/api/v1/widget/accounts/{slug}"


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    data = await get_json(
        client, BASE.format(slug=slug), params={"details": "true"}, retries=retries
    )
    return parse(slug, data, company)


def _loc_text(item: dict[str, Any]) -> tuple[str, bool]:
    texts: list[str] = []
    remote = False
    loc = item.get("location") or {}
    if loc.get("location_str"):
        texts.append(loc["location_str"])
    remote |= bool(loc.get("telecommuting"))
    for entry in item.get("locations") or []:
        texts.append(
            ", ".join(str(entry.get(k)) for k in ("city", "region", "country") if entry.get(k))
        )
        remote |= bool(entry.get("telecommuting"))
    for k in ("city", "state", "country"):
        if item.get(k):
            texts.append(str(item[k]))
    remote |= bool(item.get("telecommuting"))
    return ", ".join(t for t in texts if t), remote


def parse(slug: str, data: dict[str, Any], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    company = company or data.get("name") or slug
    for item in data.get("jobs") or []:
        loc_text, remote = _loc_text(item)
        desc = item.get("full_description") or item.get("description")
        jobs.append(
            Job(
                source=NAME,
                source_job_id=str(item.get("shortcode") or item.get("id")),
                company=company,
                title=(item.get("title") or "").strip(),
                location_raw=loc_text,
                cities=find_cities(loc_text),
                remote=remote or is_remote(loc_text),
                url=item.get("url") or item.get("shortlink") or "",
                apply_url=item.get("application_url"),
                description=clean_ws(html_to_text(desc)),
                posted_at=parse_iso(item.get("published_on") or item.get("created_at")),
                employment_type=item.get("employment_type"),
            )
        )
    return jobs
