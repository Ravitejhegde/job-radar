"""Pages that list many open fresher jobs, each with the company's own apply link.

freshershunt.in keeps one such page, updated daily: a line with the role, a line
"Company · City · 0–2 years", then an "Apply" link to the company's site. One page per run.
"""

from __future__ import annotations

import hashlib
import re

import httpx

from radar.follow import _read_html
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.pages import Reader
from radar.sources.base import SourceResult
from radar.sources.blogs import is_blog, not_job_link
from radar.tracking import canonical_url

NAME = "livelist"
_DOT = re.compile(r"\s+[·•|]\s+")


def parse(html: str) -> list[Job]:
    d = _read_html(html)
    jobs: list[Job] = []
    seen: set[str] = set()
    last = 0
    for i, href, text in d.links:
        if not re.match(r"\s*apply\b", text, re.I):
            continue
        # Words between the previous Apply link and this one, without the button itself.
        lines = [ln for ln in d.lines[last:i + 1] if ln and not re.match(r"apply\b", ln, re.I)]
        last = i + 1
        if not href.startswith("http") or is_blog(href) or not_job_link(href) or len(lines) < 2:
            continue
        info = re.sub(r"\s*apply\s*(now)?\s*\W*$", "", lines[-1], flags=re.I)
        bits = [b.strip() for b in _DOT.split(info) if b.strip()]
        title = lines[-2].strip()
        key = canonical_url(href)
        if len(bits) < 2 or not 3 <= len(title) <= 160 or key in seen:
            continue
        seen.add(key)
        place = bits[1]
        asks = " · ".join(bits[2:])
        jobs.append(Job(
            source=NAME, source_job_id=hashlib.sha1(key.encode()).hexdigest()[:16],
            company=bits[0][:80], title=title, location_raw=place if find_cities(place) else
            f"{place}, India", cities=find_cities(place), remote=is_remote(info),
            url=href, apply_url=href,
            description=f"{title}\n{info}" + (f"\nExperience: {asks}" if asks else ""),
            jd_complete=False,
        ))
    return jobs


async def fetch_all(client: httpx.AsyncClient, pages: list[str],
                    pause: float | None = None) -> list[SourceResult]:
    reader = Reader(client) if pause is None else Reader(client, pause)
    out = []
    for url in pages:
        res = SourceResult(NAME, url.split("//")[-1][:60], calls=1)
        page = await reader.get(url)
        if page.ok:
            res.jobs = parse(page.html)
            if not res.jobs:
                res.error = "page read, but its list looks different now"
        else:
            res.error = page.error or f"HTTP {page.status}"
        out.append(res)
    return out
