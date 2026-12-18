"""Fresher job blogs (offcampusjobs4u, freshershunt, freshersnow ...), read from their RSS feeds.

Every post on these sites is for freshers or recent batches. A post names the company and role
in its title and links to the company's own apply page inside the text: that link becomes the
job's apply link, so Apply opens the company page, not the blog. The post text is kept as the
description, so the experience check and the scam check read it like any job.

Only the feed is read (one request per site per run), never the site's pages.
"""

from __future__ import annotations

import asyncio

import hashlib
import re
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET  # noqa: S405 - DOCTYPE/ENTITY refused before parsing

import httpx

from radar.applylink import is_ats, is_generic
from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceError, SourceResult
from radar.text import clean_ws, html_to_text
from radar.tracking import canonical_url

NAME = "blog"
NS = {"content": "http://purl.org/rss/1.0/modules/content/"}

# Links that are never the apply page.
_NOT_APPLY = re.compile(
    r"(t\.me|telegram|whatsapp|wa\.me|facebook|instagram|youtube|youtu\.be|twitter|x\.com|"
    r"linkedin\.com/(company|in|groups)|pinterest|play\.google|apps\.apple|amazon\.in/dp|"
    r"amzn\.|bit\.ly/join|wp-content|gravatar|feedburner|/tag/|/category/|/author/|"
    r"blogger|blogspot|offcampusjobs4u|freshershunt|freshersnow|fresherstech|enggwave|"
    r"freshersworld|jobrise|sarkari|resume|mock-test|course|udemy|coursera|unstop\.com/p)",
    re.I)
_APPLY_TEXT = re.compile(r"\b(apply|click here|official|register|registration link|career)", re.I)
_TITLE_SPLIT = re.compile(
    r"\s+(?:off[- ]?campus(?: drive| hiring| recruitment)?|recruitment|hiring|careers?|"
    r"internship|walk[- ]?in(?: drive)?|mass hiring|is hiring|jobs?|freshers? drive|"
    r"registration)\b", re.I)
_YEAR = re.compile(r"\b20\d\d\b(\s*(batch|start))?", re.I)


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):  # noqa: ANN001
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):  # noqa: ANN001
        if tag == "a" and self._href:
            self.links.append((self._href.strip(), " ".join(self._text).strip()))
            self._href = None


def apply_link(html: str, blog_host: str) -> str:
    """The company's apply link inside a post: an ATS role page first, then a link whose text
    says Apply, then any other outside link that names one job."""
    p = _Links()
    try:
        p.feed(html or "")
    except Exception:  # noqa: BLE001 - broken HTML: no link
        return ""
    cands = []
    for href, text in p.links:
        if not href.startswith("http"):
            continue
        host = urlsplit(href).netloc.lower()
        if not host or blog_host in host or _NOT_APPLY.search(href):
            continue
        cands.append((href, text))
    for href, _ in cands:
        if is_ats(href) and not is_generic(href):
            return href
    for href, text in cands:
        if _APPLY_TEXT.search(text):
            return href
    for href, _ in cands:
        if not is_generic(href):
            return href
    return cands[0][0] if cands else ""


def split_title(title: str) -> tuple[str, str]:
    """'Fiserv Off Campus Drive 2026: Technology Analyst Trainee | Bengaluru' ->
    ('Fiserv', 'Technology Analyst Trainee')."""
    t = clean_ws(title)
    m = _TITLE_SPLIT.search(t)
    company = t[: m.start()].strip(" -–:|") if m else ""
    rest = t[m.end():] if m else t
    rest = _YEAR.sub("", rest)
    parts = [x.strip(" -–:|") for x in re.split(r"\s[-–|]\s|:\s", rest) if x.strip(" -–:|")]
    role = parts[0] if parts else ""
    if not company:
        company = t.split(" ")[0]
    if not role or len(role) < 3:
        role = t
    company = _YEAR.sub("", company).strip(" -–:|") or "Unknown"
    return company, role


def _safe_xml(text: str) -> ET.Element:
    head = text[:4000].lower()
    if "<!doctype" in head or "<!entity" in head:
        raise SourceError("feed has a DOCTYPE; refused")
    try:
        return ET.fromstring(text)  # noqa: S314 - no DOCTYPE/ENTITY, checked above
    except ET.ParseError as exc:
        raise SourceError(f"feed is not valid XML: {exc}") from exc


def parse(feed_url: str, xml_text: str) -> list[Job]:
    root = _safe_xml(xml_text)
    blog_host = urlsplit(feed_url).netloc.lower().removeprefix("www.")
    jobs: list[Job] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        post = (item.findtext("link") or "").strip()
        html = item.findtext("content:encoded", default="", namespaces=NS) or (
            item.findtext("description") or "")
        if not title or not post:
            continue
        link = apply_link(html, blog_host)
        company, role = split_title(title)
        text = html_to_text(html)
        try:
            posted = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            posted = None
        target = link or post
        key = hashlib.sha1(canonical_url(target).encode()).hexdigest()[:16]
        jobs.append(Job(
            source=NAME, source_job_id=key, company=company, title=role,
            location_raw=", ".join(c.title() for c in find_cities(f"{title} {text[:3000]}")) or "India",
            cities=find_cities(f"{title} {text[:3000]}"), remote=is_remote(title),
            url=target, apply_url=link or None,
            description=clean_ws(f"{title}\n{text}")[:20000], jd_complete=len(text) > 600,
            posted_at=posted,
        ))
    return jobs


async def fetch_all(client: httpx.AsyncClient, feeds: list[str],
                    retries: int = 1) -> list[SourceResult]:
    out: list[SourceResult] = []
    for url in feeds:
        host = urlsplit(url).netloc
        res = SourceResult(NAME, host, calls=1)
        for attempt in range(2):  # one retry: small blogs drop connections now and then
            try:
                r = await client.get(url, headers={"Accept": "application/rss+xml, application/xml"},
                                     timeout=30)
                if r.status_code >= 400:
                    raise SourceError(f"{host}: HTTP {r.status_code}")
                res.jobs = parse(url, r.text)
                res.error = None
                break
            except SourceError as exc:
                res.error = str(exc)
                break
            except (httpx.HTTPError, ValueError) as exc:
                res.error = f"{host}: site not reachable ({exc.__class__.__name__}), other blogs still read"
                if attempt == 0:
                    await asyncio.sleep(2)
        out.append(res)
    return out

