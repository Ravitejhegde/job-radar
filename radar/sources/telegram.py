"""Public Telegram fresher-job channels, read from their public web preview (t.me/s/<channel>).

No account, no sign-up, no Telegram app: the preview page is public. Each job link in a post
becomes a job: many posts list several companies, one link each. Most links go to the channel's
own blog; radar/follow.py then opens that page once and takes the company's apply link and the
full job text from it. One request per channel per run.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceResult
from radar.sources.blogs import best_apply, is_blog, not_job_link, split_title
from radar.text import clean_ws
from radar.tracking import canonical_url

NAME = "telegram"
_JOBBY = re.compile(r"\b(hiring|recruitment|off ?campus|drive|fresher|batch|apply|job|role|"
                    r"position|opening|vacanc|trainee|engineer|developer|analyst|intern)", re.I)
_ROLE = re.compile(r"(?:role|position|job title|designation|post)\s*[:\-–]\s*([^\n|]{3,80})", re.I)
_COMPANY = re.compile(r"(?:company(?: name)?)\s*[:\-–]\s*([^\n|]{2,60})", re.I)


class _Posts(HTMLParser):
    """Collect {id, html, text, time} for each message on a t.me/s page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.posts: list[dict] = []
        self._cur: dict | None = None
        self._text_depth = 0
        self._depth = 0

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "div" and "tgme_widget_message " in f"{cls} " and a.get("data-post"):
            self._cur = {"id": a["data-post"], "parts": [], "time": None}
            self.posts.append(self._cur)
        if self._cur is None:
            return
        if tag == "time" and a.get("datetime"):
            self._cur["time"] = a["datetime"]
        if tag == "div" and "tgme_widget_message_text" in cls:
            self._text_depth = 1
            return
        if self._text_depth:
            if tag == "div":
                self._text_depth += 1
            if tag == "br":
                self._cur["parts"].append(("text", "\n"))
            if tag == "a" and a.get("href"):
                self._cur["parts"].append(("link", a["href"]))

    def handle_endtag(self, tag):  # noqa: ANN001
        if self._text_depth:
            if tag == "div":
                self._text_depth -= 1

    def handle_data(self, data):  # noqa: ANN001
        if self._text_depth and self._cur is not None:
            self._cur["parts"].append(("text", data))


_URL_TEXT = re.compile(r"https?://\S+|\b(?:www\.)?[a-z0-9-]+\.[a-z]{2,}/\S+", re.I)
_FILLER = re.compile(r"\b(apply|now|here|link|click|register|official|online|fast|below|before|"
                     r"it|expires?|more|jobs?|updates?|details|notification|pdf|website|form)\b", re.I)


# First words of a headline that are not a company ("Hiring freshers", "Urgent opening").
_NO_COMPANY = re.compile(r"^(hiring|urgent\w*|top|jobs?|freshers?|latest|today\W?s?|mega|mass|off|"
                         r"walk\W?in|internships?|new|alert|breaking|great|we|apply|work|remote|"
                         r"free|multiple|\d+)\b", re.I)


def _title_from_slug(url: str) -> str:
    """'/ntt-data-recruitment-2026-graduate-trainee/' -> 'Ntt Data Recruitment 2026 Graduate Trainee'."""
    slug = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    words = [w for w in re.split(r"[-_]+", slug) if w]
    return " ".join(w.capitalize() for w in words) if len(words) >= 3 else ""


def _segments(parts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """[(job link, its text)]. One job: the whole post. A list of jobs: the lines above each link."""
    whole = clean_ws(_URL_TEXT.sub(" ", "".join(v for k, v in parts if k == "text")))
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    buf: list[str] = []
    for kind, value in parts:
        if kind == "text":
            buf.append(value)
            continue
        if not value.startswith("http") or not_job_link(value):
            continue
        key = canonical_url(value)
        if key in seen:
            continue
        seen.add(key)
        found.append((value, clean_ws(_URL_TEXT.sub(" ", "".join(buf)))))
        buf = []
    if len(found) <= 1:
        return [(u, whole) for u, _ in found]
    # A second link with no words of its own ("Apply", "Notification") belongs to the job above.
    own = [found[0]] + [(u, t) for u, t in found[1:]
                        if len(re.sub(r"\W+", "", _FILLER.sub("", t))) >= 8]
    if len(own) == 1:
        links = [(u, "apply") for u, _ in found]
        return [(best_apply(links) or found[0][0], whole)]
    return own


def _describe(url: str, text: str) -> tuple[str, str]:
    """(company, role) from a job's lines, else from the words in its link."""
    lines = [re.sub(r"^[^\w]+", "", ln.strip()) for ln in text.splitlines()]
    first = next((ln for ln in lines if len(re.sub(r"\W+", "", _FILLER.sub("", ln))) >= 8), "")[:140]
    slug = _title_from_slug(url) if is_blog(url) else ""
    company, role = split_title(first or slug or text[:90])
    if slug and (not first or company == first.split(" ")[0]):
        company = split_title(slug)[0]  # the line gave no company name: the link does
    company = re.sub(r"\s+(mega|mass|bulk|freshers?)$", "", company, flags=re.I)
    if _NO_COMPANY.match(company):
        company = split_title(slug)[0] if slug else ""
    if m := _COMPANY.search(text):
        company = m.group(1).strip(" *")
    if m := _ROLE.search(text):
        role = m.group(1).strip(" *")
    return company or "Unknown", role or first or slug


def parse(channel: str, html: str) -> list[Job]:
    p = _Posts()
    try:
        p.feed(html or "")
    except Exception:  # noqa: BLE001 - odd HTML: keep what was read
        pass
    jobs: list[Job] = []
    for post in p.posts:
        whole = clean_ws("".join(v for k, v in post["parts"] if k == "text"))
        if len(whole) < 30 or not _JOBBY.search(whole):
            continue
        try:
            posted = datetime.fromisoformat(post["time"]) if post["time"] else None
        except ValueError:
            posted = None
        for link, text in _segments(post["parts"]):
            company, role = _describe(link, text)
            cities = find_cities(text[:2000])
            jobs.append(Job(
                source=NAME,
                source_job_id=hashlib.sha1(canonical_url(link).encode()).hexdigest()[:16],
                company=company, title=role[:140],
                location_raw=", ".join(c.title() for c in cities) or "India", cities=cities,
                remote=is_remote(text[:600]), url=link, apply_url=link,
                description=text[:8000], jd_complete=len(text) > 600, posted_at=posted,
            ))
    return jobs


async def fetch_all(client: httpx.AsyncClient, channels: list[str]) -> list[SourceResult]:
    out: list[SourceResult] = []
    for ch in channels:
        ch = ch.strip().lstrip("@").rsplit("/", 1)[-1]
        res = SourceResult(NAME, ch, calls=1)
        try:
            r = await client.get(f"https://t.me/s/{ch}", headers={"Accept": "text/html"})
            if r.status_code >= 400:
                res.error = f"HTTP {r.status_code}"
            else:
                res.jobs = parse(ch, r.text)
        except httpx.HTTPError as exc:
            res.error = f"network error: {exc.__class__.__name__}"
        out.append(res)
    return out
