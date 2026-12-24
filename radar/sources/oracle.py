"""Oracle Recruiting career sites (oraclecloud.com), through the JSON the site itself uses.

A board is written "host/site", for example "eeho.fa.us2/CX_45001", taken from the address
https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_45001/jobs . The site
part may also be a name ("Honeywell", "jobsearch"): its real number is read from the page once
and remembered. Only India jobs from the last days are kept, and only new ones get a details call.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote, mentions_foreign, mentions_india
from radar.sources.base import NotFound, SourceError, get_json, parse_iso
from radar.text import clean_ws, html_to_text

NAME = "oracle"
PAGE = 100
MAX_PAGES = 5
MAX_DETAILS = 40
MAX_DAYS = 7
EVERY_HOURS = 3  # each company at most every 3 hours
PAUSE_HOURS = 12  # after a refusal (HTTP 403 / 429), leave the site alone this long

_HOST = re.compile(r"^[a-z0-9-]+\.fa(\.[a-z0-9-]+)?$")
_SITE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
LINK = re.compile(r"^https?://([a-z0-9-]+\.fa(?:\.[a-z0-9-]+)?)\.oraclecloud\.com/hcmUI/"
                  r"CandidateExperience/(?:[A-Za-z-]+/)?sites/([A-Za-z0-9_-]+)/"
                  r"(?:jobs/preview|job|requisitions/job)/([A-Za-z0-9_-]+)", re.I)
_NUMBER = re.compile(r"""(?:data-site-?number|site_?number)["']?\s*[:=]\s*["'](\w+)["']""", re.I)


def split_slug(slug: str) -> tuple[str, str]:
    host, _, site = slug.strip().strip("/").partition("/")
    host = host.lower().replace(".oraclecloud.com", "")
    if not _HOST.match(host) or not _SITE.match(site):
        raise SourceError(f"oracle board must look like host/site, got {slug!r}")
    return host, site


def _file():  # noqa: ANN202
    from radar.home import home

    return home() / "oracle_sites.json"


def _load() -> dict[str, str]:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _set(key: str, value: str | None) -> None:
    data = _load()
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    try:
        _file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


def _since(key: str) -> timedelta:
    """Time since a saved moment (very long when there is none)."""
    try:
        return datetime.now(UTC) - datetime.fromisoformat(_load()[key])
    except (KeyError, ValueError, TypeError):
        return timedelta(days=9999)


async def site_number(client: httpx.AsyncClient, host: str, site: str) -> str:
    """'CX_1' stays; a site name is looked up on the career page (and remembered)."""
    if re.match(r"^CX_\d+$", site):
        return site
    key = f"number:{host}/{site}"
    if saved := _load().get(key):
        return saved
    try:
        r = await client.get(f"https://{host}.oraclecloud.com/hcmUI/CandidateExperience/en/sites/"
                             f"{site}/jobs", headers={"Accept": "text/html"})
    except httpx.HTTPError as exc:
        raise SourceError(f"network error: {exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise SourceError(f"HTTP {r.status_code}")
    if m := _NUMBER.search(r.text):
        _set(key, m.group(1))
        return m.group(1)
    return site  # the name itself is accepted by many of these sites


def _url(host: str, what: str, expand: str, finder: str) -> str:
    # Written out by hand: the ; , = signs inside "finder" must stay as they are.
    return (f"https://{host}.oraclecloud.com/hcmRestApi/resources/latest/{what}"
            f"?onlyData=true&expand={expand}&finder={finder}")


async def detail(client: httpx.AsyncClient, host: str, number: str, job_id: str,
                 retries: int = 1) -> dict[str, Any] | None:
    """One job's full text, or None when the job is closed (the site answers with nothing)."""
    data = await get_json(client, _url(host, "recruitingCEJobRequisitionDetails", "all",
                                       f'ById;Id=%22{job_id}%22,siteNumber={number}'),
                          retries=retries)
    items = data.get("items") if isinstance(data, dict) else None
    if items is None:
        raise SourceError("unexpected answer")
    return items[0] if items else None


def _places(p: dict[str, Any]) -> str:
    extra = [s.get("Name") for s in p.get("secondaryLocations") or [] if isinstance(s, dict)]
    return ", ".join(x for x in dict.fromkeys([p.get("PrimaryLocation"), *extra]) if x)


def _in_india(p: dict[str, Any]) -> bool:
    codes = [p.get("PrimaryLocationCountry"),
             *(s.get("CountryCode") for s in p.get("secondaryLocations") or []
               if isinstance(s, dict))]
    return "IN" in codes or mentions_india(_places(p))


def job_text(d: dict[str, Any]) -> str:
    parts = [html_to_text(d.get(k) or "") for k in (
        "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")]
    return clean_ws("\n\n".join(dict.fromkeys(x for x in parts if x)))


def to_job(host: str, site: str, p: dict[str, Any], d: dict[str, Any] | None,
           company: str | None = None) -> Job:
    """`p` is a list row (may be empty), `d` the details (may be missing)."""
    d = d or {}
    row = {**d, **{k: v for k, v in p.items() if v}}
    loc = _places(row)
    if row.get("PrimaryLocationCountry") == "IN" and not mentions_india(loc):
        loc = f"{loc}, India".strip(", ")
    jid = str(row.get("Id") or "")
    text = job_text(d)
    url = f"https://{host}.oraclecloud.com/hcmUI/CandidateExperience/en/sites/{site}/job/{jid}"
    return Job(
        source=NAME, source_job_id=f"{host}:{jid}",
        company=company or d.get("LegalEmployer") or host.split(".")[0],
        title=(row.get("Title") or "").strip(), location_raw=loc, cities=find_cities(loc),
        remote=is_remote(loc) or row.get("WorkplaceTypeCode") == "ORA_REMOTE"
        or str(row.get("WorkplaceType") or "").lower() == "remote",
        url=url, apply_url=url,
        description=text or clean_ws(html_to_text(row.get("ShortDescriptionStr") or "")),
        jd_complete=bool(text),
        posted_at=parse_iso(d.get("ExternalPostedStartDate")) or parse_iso(row.get("PostedDate")),
    )


async def read_job(client: httpx.AsyncClient, url: str, company: str | None = None) -> Job | None:
    """The job behind one Oracle link; None when it is closed."""
    m = LINK.match(url)
    if not m:
        raise SourceError("not an Oracle job link")
    host, site, jid = m.group(1).lower(), m.group(2), m.group(3)
    if _since(f"pause:{host}") < timedelta(hours=PAUSE_HOURS):
        raise SourceError("site is resting after a refusal")
    d = await detail(client, host, await site_number(client, host, site), jid)
    return to_job(host, site, {"Id": jid}, d, company) if d else None


async def fetch(
    client: httpx.AsyncClient, slug: str, retries: int = 2, company: str | None = None
) -> list[Job]:
    host, site = split_slug(slug)
    if _since(f"pause:{host}") < timedelta(hours=PAUSE_HOURS):
        return []  # resting after a refusal: quietly skipped
    if _since(f"last:{host}/{site}") < timedelta(hours=EVERY_HOURS):
        return []  # read a short while ago; its jobs are already saved
    try:
        jobs = await _fetch(client, host, site, retries, company)
    except NotFound:
        raise
    except SourceError as exc:
        if "403" in str(exc) or "429" in str(exc):
            _set(f"pause:{host}", datetime.now(UTC).isoformat())
            raise SourceError(f"{exc}: site asked to slow down, paused {PAUSE_HOURS} h") from exc
        raise
    _set(f"last:{host}/{site}", datetime.now(UTC).isoformat())
    return jobs


async def _fetch(client: httpx.AsyncClient, host: str, site: str, retries: int,
                 company: str | None) -> list[Job]:
    number = await site_number(client, host, site)
    oldest = datetime.now(UTC) - timedelta(days=MAX_DAYS + 1)
    rows: dict[str, dict[str, Any]] = {}
    offset = 0
    for _ in range(MAX_PAGES):
        data = await get_json(client, _url(
            host, "recruitingCEJobRequisitions", "requisitionList.secondaryLocations",
            f"findReqs;siteNumber={number},limit={PAGE},offset={offset},"
            "sortBy=POSTING_DATES_DESC"), retries=retries)
        top = next(iter((data or {}).get("items") or []), {})
        batch = top.get("requisitionList") or []
        for p in batch:
            rows.setdefault(str(p.get("Id")), p)  # pages shift while reading: keep each once
        offset += len(batch)
        dates = [parse_iso(p.get("PostedDate")) for p in batch]
        if not batch or offset >= int(top.get("TotalJobsCount") or 0) or all(
                d and d < oldest for d in dates):
            break
        await asyncio.sleep(0.5)
    keep = [p for p in rows.values() if _in_india(p)
            and (parse_iso(p.get("PostedDate")) or oldest) >= oldest
            and not (mentions_foreign(_places(p)) and not mentions_india(_places(p))
                     and p.get("PrimaryLocationCountry") != "IN")]
    sem = asyncio.Semaphore(3)

    async def one(p: dict[str, Any]) -> Job:
        async with sem:
            try:
                d = await detail(client, host, number, str(p["Id"]))
            except SourceError:
                d = None  # keep the list row; the text comes on a later run
            await asyncio.sleep(0.2)
        return to_job(host, site, p, d, company)

    jobs = list(await asyncio.gather(*(one(p) for p in keep[:MAX_DETAILS])))
    return jobs + [to_job(host, site, p, None, company) for p in keep[MAX_DETAILS:]]
