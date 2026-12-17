"""Lever public Postings API. Docs: https://github.com/lever/postings-api"""

from __future__ import annotations

from typing import Any

import httpx

from radar.applylink import lever_apply_url
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import get_json, parse_epoch_ms
from radar.text import clean_ws, html_to_text

NAME = "lever"
BASE = "https://api.lever.co/v0/postings/{slug}"


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    data = await get_json(client, BASE.format(slug=slug), params={"mode": "json"}, retries=retries)
    return parse(slug, data, company)


def _description(item: dict[str, Any]) -> str:
    parts = [item.get("descriptionPlain") or html_to_text(item.get("description"))]
    for lst in item.get("lists") or []:
        heading = lst.get("text", "")
        body = html_to_text(lst.get("content"))
        parts.append(f"{heading}\n{body}" if heading else body)
    parts.append(item.get("additionalPlain") or html_to_text(item.get("additional")))
    return clean_ws("\n\n".join(p for p in parts if p))


def parse(slug: str, data: list[dict[str, Any]], company: str | None = None) -> list[Job]:
    jobs: list[Job] = []
    for item in data or []:
        cats = item.get("categories") or {}
        location = cats.get("location") or ""
        all_locs = ", ".join(cats.get("allLocations") or [])
        loc_text = ", ".join(x for x in (location, all_locs) if x)
        workplace = (item.get("workplaceType") or "").lower()
        jobs.append(
            Job(
                source=NAME,
                source_job_id=str(item["id"]),
                company=company or slug,
                title=(item.get("text") or "").strip(),
                location_raw=location,
                cities=find_cities(loc_text),
                remote=workplace == "remote" or is_remote(loc_text),
                url=item.get("hostedUrl", ""),
                apply_url=item.get("applyUrl") or lever_apply_url(item.get("hostedUrl", "")),
                description=_description(item),
                posted_at=parse_epoch_ms(item.get("createdAt")),
                employment_type=cats.get("commitment"),
            )
        )
    return jobs
