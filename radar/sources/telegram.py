"""Public Telegram fresher-job channels, read from their public web preview (t.me/s/<channel>).

No account, no sign-up, no Telegram app: the preview page is public. Each post that holds an
outside link and job words becomes a job. The company's own apply link is preferred (the same
rules as the blog reader), so Apply opens the company page. One request per channel per run.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from html.parser import HTMLParser

import httpx

from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceResult
from radar.sources.blogs import apply_link, split_title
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
            self._cur = {"id": a["data-post"], "html": "", "text": [], "time": None}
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
                self._cur["text"].append("\n")
            if tag == "a" and a.get("href"):
                self._cur["html"] += f'<a href="{a["href"]}">'

    def handle_endtag(self, tag):  # noqa: ANN001
        if self._text_depth:
            if tag == "a" and self._cur:
                self._cur["html"] += "</a>"
            if tag == "div":
                self._text_depth -= 1

    def handle_data(self, data):  # noqa: ANN001
        if self._text_depth and self._cur is not None:
            self._cur["text"].append(data)
            self._cur["html"] += data.replace("<", " ")


def parse(channel: str, html: str) -> list[Job]:
    p = _Posts()
    try:
        p.feed(html or "")
    except Exception:  # noqa: BLE001 - odd HTML: keep what was read
        pass
    jobs: list[Job] = []
    for post in p.posts:
        text = clean_ws("".join(post["text"]))
        if len(text) < 30 or not _JOBBY.search(text):
            continue
        link = apply_link(post["html"], "t.me")
        if not link:
            continue
        first = next((ln.strip() for ln in text.splitlines() if len(ln.strip()) > 8), text[:90])
        first = re.sub(r"^[^\w]+", "", first)[:140]
        company, role = split_title(first)
        if m := _COMPANY.search(text):
            company = m.group(1).strip(" *")
        if m := _ROLE.search(text):
            role = m.group(1).strip(" *")
        try:
            posted = datetime.fromisoformat(post["time"]) if post["time"] else None
        except ValueError:
            posted = None
        cities = find_cities(text[:2000])
        jobs.append(Job(
            source=NAME,
            source_job_id=hashlib.sha1(canonical_url(link).encode()).hexdigest()[:16],
            company=company or "Unknown", title=role or first,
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
