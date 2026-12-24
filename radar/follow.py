"""From a post about a job to the job itself.

Telegram posts and fresher blogs only announce a job: their link usually opens a blog page, and
that page holds the company's apply link. For every announced job this module, once per link:

1. opens the blog page and takes the company, role and official apply link from the article,
2. reads the official page (the ATS's own JSON, or the JobPosting data / text on the page),
3. drops the job when the company has closed it.

So Apply opens the company's form, and the experience check reads the company's own words: a blog
may say "freshers" where the company asks for 1 to 4 years. Results are kept in links.db, a page
is not opened again for days, and only a limited number of new pages is opened per run.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from radar.applylink import is_generic
from radar.experience import classify
from radar.models import Job
from radar.normalize import find_cities, is_remote, mentions_india
from radar.pages import Reader
from radar.sources import oracle
from radar.sources.base import NotFound, SourceError, SourceResult, get_json, parse_iso
from radar.sources.blogs import best_apply, is_blog, not_job_link
from radar.text import clean_ws, html_to_text
from radar.tracking import canonical_url, manual_only

PER_RUN = 90  # new links opened per run; the rest wait for the next hour
AT_ONCE = 8
TIME_LIMIT = 240  # seconds for the whole step; what is left waits for the next run
KEEP_DAYS = 21
AGAIN = {"open": timedelta(days=2), "closed": timedelta(days=7), "unknown": timedelta(hours=12)}

_SHORTENERS = ("tinyurl.com", "bit.ly", "cutt.ly", "rb.gy", "shorturl.at", "lnkd.in", "t.ly",
               "is.gd", "ow.ly", "goo.gl")
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table",
          "section", "article", "header", "footer", "nav", "aside"}
# Headings after which a blog page is no longer about this job.
_STOP = re.compile(
    r"^(latest .{0,40}jobs|related (drives|posts|jobs|articles)|also check|trending|"
    r"you may (also )?like|post navigation|recent posts?|share (and enjoy|this)|"
    r"leave a (comment|reply)|watch the video|discover more|explore jobs|"
    r"frequently asked|.{0,80}\bfaqs?$|ready to apply|top categories)", re.I)
_CLOSED = re.compile(
    r"\b(applications? (are |is )?(now )?closed\b|registrations? (are |is )?(now )?closed|"
    r"(drive|job|position|posting|vacancy|requisition|role) (is|has been|has|was) (now |already )?"
    r"(closed|filled|expired|removed)|no longer (available|accepting|open|active)|"
    r"(job|posting) (has )?expired)", re.I)
_STILL_OPEN = re.compile(r"\bstill (open|accepting)\b", re.I)
_FIELDS = {
    "company": re.compile(r"^(?:company(?: name)?|hiring organi[sz]ation|organi[sz]ation(?: name)?)"
                          r"\s*[:|–-]+\s*(.{2,80})$", re.I),
    "role": re.compile(r"^(?:job role(?: / designation)?|role|job title|designation|position|"
                       r"post name|job profile)\s*[:|–-]+\s*(.{3,120})$", re.I),
    "location": re.compile(r"^(?:job )?locations?\s*[:|–-]+\s*(.{2,160})$", re.I),
}
_SAYS = re.compile(r"^(experience(?: required)?|eligible batch(?:es)?|batch(?:es)?|"
                   r"passing year|(?:educational |academic )?qualification|eligibility|"
                   r"education|(?:application |registration )?(?:last date|deadline)(?: to \w+)?|"
                   r"(?:walk-?in|interview|drive|test|exam|assessment)(?: dates?)?|venue)"
                   r"\s*[:|–-]+\s*.{2,200}$", re.I)


class _Doc(HTMLParser):
    """Page as lines of text, links with the line they are on, the first <h1>, and JSON-LD."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = [""]
        self.links: list[tuple[int, str, str]] = []
        self.h1 = -1  # line where the first h1 starts
        self.data: list[str] = []
        self._skip = 0
        self._json = False
        self._href: str | None = None
        self._link_text = ""

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        a = dict(attrs)
        if tag == "script" and "ld+json" in (a.get("type") or "").lower():
            self._json = True
            self.data.append("")
        elif tag in ("script", "style", "noscript", "template"):
            self._skip += 1
        if tag in _BLOCK:
            self.lines.append("")
        if tag == "h1" and self.h1 < 0:
            self.h1 = len(self.lines) - 1
        if tag in ("td", "th") and self.lines[-1].strip():
            self.lines[-1] += " | "
        if tag == "a" and a.get("href"):
            self._href, self._link_text = a["href"].strip(), ""

    def handle_endtag(self, tag):  # noqa: ANN001
        if tag == "script" and self._json:
            self._json = False
        elif tag in ("script", "style", "noscript", "template") and self._skip:
            self._skip -= 1
        if tag == "a" and self._href:
            self.links.append((len(self.lines) - 1, self._href, self._link_text.strip()))
            self._href = None
        if tag in _BLOCK:
            self.lines.append("")

    def handle_data(self, data):  # noqa: ANN001
        if self._json:
            self.data[-1] += data
        elif not self._skip:
            self.lines[-1] += re.sub(r"\s+", " ", data)
            if self._href is not None:
                self._link_text += data


def _read_html(html: str) -> _Doc:
    d = _Doc()
    with contextlib.suppress(Exception):  # odd HTML: keep what was read
        d.feed(html or "")
        d.close()
    d.lines = [ln.replace("\xa0", " ").strip(" |") for ln in d.lines]
    return d


@dataclass
class Found:
    """What one link led to (also the row kept in links.db)."""

    status: str = "unknown"  # open | closed | unknown
    official: str = ""  # the company's page for this job
    company: str = ""
    named: bool = False  # company is the everyday name, not an ATS account name
    title: str = ""
    location: str = ""
    remote: bool = False
    text: str = ""  # the company's own job text
    says: str = ""  # the post's lines on experience, batch, degree
    post_text: str = ""  # the blog article, when the company's text could not be read


def read_article(html: str, url: str) -> Found:
    """The job a blog page is about."""
    d = _read_html(html)
    start = max(d.h1, 0)
    end = next((i for i in range(start + 1, len(d.lines)) if _STOP.match(d.lines[i])), len(d.lines))
    body = [ln for ln in d.lines[start:end] if ln]
    out = Found(status="open")
    for ln in body:
        for name, rx in _FIELDS.items():
            if not getattr(out, "title" if name == "role" else name) and (m := rx.match(ln)):
                setattr(out, "title" if name == "role" else name, m.group(1).strip(" |:"))
    out.named = bool(out.company)
    out.says = "\n".join(dict.fromkeys(ln for ln in body if _SAYS.match(ln)))[:1200]
    text = "\n".join(body)
    out.post_text = clean_ws(text)[:9000]
    if _CLOSED.search(text) and not _STILL_OPEN.search(text):
        out.status = "closed"
    links = [(urljoin(url, h), t) for i, h, t in d.links if start <= i < end]
    own = urlsplit(url).netloc.lower().removeprefix("www.")
    out.official = best_apply(links, own)
    if not out.official and end < len(d.lines):
        # Some pages repeat the button only below ("Ready to apply?"): a link that says Apply.
        later = [(urljoin(url, h), t) for i, h, t in d.links
                 if i >= end and re.match(r"\s*(apply|official)", t, re.I)]
        out.official = best_apply(later[:1], own)
    return out


def _postings(blocks: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(v: Any) -> None:
        if isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            kind = v.get("@type")
            if "JobPosting" in (kind if isinstance(kind, list) else [kind]):
                out.append(v)
            walk(v.get("@graph"))

    for raw in blocks:
        with contextlib.suppress(ValueError):
            walk(json.loads(raw.strip(), strict=False))
    return out


def _place(loc: Any) -> str:
    parts = []
    for x in loc if isinstance(loc, list) else [loc]:
        a = (x or {}).get("address") if isinstance(x, dict) else x
        if isinstance(a, dict):
            c = a.get("addressCountry")
            c = c.get("name") if isinstance(c, dict) else c
            bits = [a.get("addressLocality"), a.get("addressRegion"), "India" if c == "IN" else c]
            parts.append(", ".join(str(b) for b in bits if b))
        elif isinstance(a, str):
            parts.append(a)
    return "; ".join(p for p in parts if p)


def read_company_page(html: str, now: datetime | None = None) -> Found:
    """A company's own job page: its JobPosting data, else its visible text."""
    now = now or datetime.now(UTC)
    d = _read_html(html)
    text = clean_ws("\n".join(ln for ln in d.lines[max(d.h1, 0):] if ln))
    if posts := _postings(d.data):
        p = posts[0]
        org = p.get("hiringOrganization")
        until = parse_iso(str(p.get("validThrough") or "")[:25])
        loc = _place(p.get("jobLocation"))
        return Found(
            status="closed" if until and until < now - timedelta(days=1) else "open",
            company=(org_name := str((org.get("name") if isinstance(org, dict) else org)
                                     or "").strip()), named=bool(org_name),
            title=unescape(str(p.get("title") or "")).strip(), location=loc,
            remote=p.get("jobLocationType") == "TELECOMMUTE" or is_remote(loc),
            text=html_to_text(str(p.get("description") or ""))[:20000])
    if _CLOSED.search(text[:1500]):
        return Found(status="closed")
    # Pages drawn by scripts give almost no text here: that says nothing about the job.
    if len(text) >= 800 and len(re.findall(
            r"\b(experience|qualifications?|responsibilit\w+|requirements?|skills)\b", text, re.I)) >= 2:
        return Found(status="open", text=text[:20000])
    return Found()


_SR = re.compile(r"^https?://(?:jobs|careers)\.smartrecruiters\.com/([^/]+)/(\d{6,})", re.I)


def _from_job(j: Job) -> Found:
    return Found("open", j.apply_url or j.url, j.company, False, j.title, j.location_raw,
                 j.remote, j.description if j.jd_complete else "")


async def read_official(client: httpx.AsyncClient, reader: Reader, url: str) -> Found:
    """The company's own words for one apply link."""
    from radar.sources import brave

    if not url or manual_only(url) or is_generic(url):
        return Found(official=url)  # job portals are never read; a careers home names no job
    try:
        if oracle.LINK.match(url):
            j = await oracle.read_job(client, url)
            return _from_job(j) if j else Found("closed", url)
        if m := _SR.match(url):
            data = await get_json(client, "https://api.smartrecruiters.com/v1/companies/"
                                  f"{m.group(1)}/postings/{m.group(2)}", retries=1)
            if data.get("active") is False:
                return Found("closed", url)
            parts = ((data.get("jobAd") or {}).get("sections") or {}).values()
            text = "\n\n".join(html_to_text(s.get("text") or "") for s in parts if s)
            loc = _sr_place(data.get("location") or {})
            name = (data.get("company") or {}).get("name") or ""
            return Found("open", url, name, bool(name), data.get("name") or "", loc,
                         bool((data.get("location") or {}).get("remote")), clean_ws(text)[:20000])
        jobs, _board = await brave.read_role(client, url)
        if jobs:
            f = _from_job(jobs[0])
            f.official = url
            return f
    except NotFound:
        return Found("closed", url)
    except (SourceError, KeyError, TypeError, AttributeError, ValueError):
        return Found(official=url)
    page = await reader.get(url)
    if page.status in (404, 410):
        return Found("closed", url)
    if not page.ok:
        return Found(official=url)
    f = read_company_page(page.html)
    f.official = url
    return f


def _sr_place(loc: dict[str, Any]) -> str:
    country = "India" if str(loc.get("country") or "").lower() == "in" else loc.get("country")
    return ", ".join(str(x) for x in (loc.get("city"), loc.get("region"), country) if x)


async def follow(client: httpx.AsyncClient, reader: Reader, url: str) -> Found:
    """Follow one announced link (blog page, short link or company page) to the company's job."""
    post = Found()
    if is_blog(url) or urlsplit(url).netloc.lower().removeprefix("www.") in _SHORTENERS:
        page = await reader.get(url)
        if page.status in (404, 410):
            return Found("closed")
        if not page.ok:
            # A short link that leads to a page we may not read still tells where it goes.
            moved = canonical_url(page.url) != canonical_url(url) and not is_blog(page.url)
            return Found(official=page.url if moved and not not_job_link(page.url) else "")
        if not_job_link(page.url):
            return Found("closed")  # a course, a chat invitation: not a job
        if is_blog(page.url):
            post = read_article(page.html, page.url)
            if post.status == "closed":
                return post
            if not post.official:
                return post
            url = post.official
        else:
            url = page.url
    f = await read_official(client, reader, url)
    f.official = f.official or url
    # The blog's company name is the usual one ("BNY", not "BNY Mellon India LLP 0231").
    if post.company:
        f.company, f.named = post.company, True
    f.title = f.title or post.title
    f.location = f.location or post.location
    f.says, f.post_text = post.says, "" if f.text else post.post_text
    if f.status == "unknown" and post.status == "open":
        f.status = "open"
    return f


# ---------------------------------------------------------------- memory


class Memory:
    """links.db: what each link led to, so a page is opened once."""

    def __init__(self, path: Path) -> None:
        self.path = path
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS links (url TEXT PRIMARY KEY, at TEXT NOT NULL,"
                       " found TEXT NOT NULL)")
            db.execute("DELETE FROM links WHERE at < ?",
                       ((datetime.now(UTC) - timedelta(days=KEEP_DAYS)).isoformat(),))

    @contextlib.contextmanager
    def _db(self):  # noqa: ANN202
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            yield db

    def get(self, url: str) -> tuple[Found, bool] | None:
        """(result, still fresh) or None."""
        with self._db() as db:
            row = db.execute("SELECT at, found FROM links WHERE url = ?",
                             (canonical_url(url),)).fetchone()
        if not row:
            return None
        try:
            f = Found(**json.loads(row[1]))
            age = datetime.now(UTC) - datetime.fromisoformat(row[0])
        except (TypeError, ValueError):
            return None
        return f, age < AGAIN.get(f.status, AGAIN["unknown"])

    def put(self, url: str, f: Found) -> None:
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO links VALUES (?, ?, ?)",
                       (canonical_url(url), datetime.now(UTC).isoformat(),
                        json.dumps(asdict(f), ensure_ascii=False)))


# ---------------------------------------------------------------- jobs


def apply_found(job: Job, f: Found) -> Job:
    """The announced job with the company's link, title, place and text."""
    up: dict[str, Any] = {}
    if f.official:
        up["url"] = up["apply_url"] = f.official
    if f.company and (job.company == "Unknown" or (f.named and is_blog(job.url))):
        up["company"] = f.company[:80]
    if f.title:
        up["title"] = f.title[:140]
    if f.location:
        up["location_raw"], up["cities"] = f.location[:200], find_cities(f.location)
    up["remote"] = f.remote or job.remote
    says = f.says or "\n".join(ln for ln in job.description.splitlines() if _SAYS.match(ln.strip()))
    if len(f.text) >= 300:
        # The company's text decides. The post's lines are added only when it is silent on
        # experience, so "freshers" on a blog never hides the company's "1 to 4 years".
        own = classify(f.title or job.title, f.text)
        extra = f"\n\nFrom the post:\n{says}" if says and own.level == "unclear" else ""
        up.update(description=f.text + extra, jd_complete=True, verified=True)
    elif f.post_text:
        up.update(description=f.post_text, jd_complete=len(f.post_text) > 600)
    return job.model_copy(update=up)


def boards_from(url: str, company: str) -> tuple[str, str, str] | None:
    """(ATS, board, company) when the link sits on a company board Job Radar can read whole."""
    if m := oracle.LINK.match(url):
        return ("oracle", f"{m.group(1).lower()}/{m.group(2)}", company)
    if m := _SR.match(url):
        return ("smartrecruiters", m.group(1), company)
    from radar.sources import brave

    if m := brave._WD.match(url):
        tenant, wd, site, _ = m.groups()
        return ("workday", f"{tenant.lower()}.{wd.lower()}/{tenant.lower()}/{site}", company)
    for ats, rx in (("greenhouse", brave._GH), ("lever", brave._LEVER), ("ashby", brave._ASHBY)):
        if m := rx.match(url):
            return (ats, m.group(1), company)
    return None


def announced(jobs: list[Job], home: Path) -> list[Any]:
    """The hiring drives among the posts, with what their pages said (see radar/hiring.py).
    `jobs` as the posts gave them, before enrich() put the company's text in."""
    from radar import hiring

    memory = Memory(home / "links.db")
    out = []
    for j in jobs:
        hit = memory.get(j.apply_url or j.url)
        f = hit[0] if hit else Found()
        out.append(hiring.read_post(j, f.says, f.post_text, f.official, f.status == "closed"))
    return [i for i in out if i]


async def enrich(client: httpx.AsyncClient, results: list[SourceResult], home: Path,
                 per_run: int = PER_RUN, pause: float | None = None,
                 time_limit: float = TIME_LIMIT) -> list[tuple[str, str, str]]:
    """Follow every announced job in `results` (changed in place). Returns company boards seen."""
    memory = Memory(home / "links.db")
    reader = Reader(client) if pause is None else Reader(client, pause)
    known: dict[str, Found] = {}
    asked: set[str] = set()
    todo: list[tuple[datetime, str]] = []
    oldest = datetime.min.replace(tzinfo=UTC)
    for r in results:
        for j in r.jobs:
            link = j.apply_url or j.url
            key = canonical_url(link)
            if key in asked:
                continue
            asked.add(key)
            hit = memory.get(link)
            if hit:
                known[key] = hit[0]
            if not hit or not hit[1]:
                todo.append((j.posted_at or oldest, link))
    todo.sort(key=lambda t: t[0], reverse=True)  # newest posts first
    sem = asyncio.Semaphore(AT_ONCE)

    async def one(url: str) -> None:
        async with sem:
            try:
                f = await follow(client, reader, url)
            except Exception:  # noqa: BLE001 - one odd page never stops the search
                return
        key = canonical_url(url)
        old = known.get(key)
        if f.status == "unknown" and old and old.text:
            f = old  # could not read it this time: keep what we know
        known[key] = f
        memory.put(url, f)

    tasks = [asyncio.create_task(one(u)) for _, u in todo[:per_run]]
    if tasks:
        _, late = await asyncio.wait(tasks, timeout=time_limit)
        for t in late:
            t.cancel()
        await asyncio.gather(*late, return_exceptions=True)
    boards: dict[tuple[str, str], tuple[str, str, str]] = {}
    for r in results:
        jobs: list[Job] = []
        for j in r.jobs:
            f = known.get(canonical_url(j.apply_url or j.url))
            if f is None:
                jobs.append(j)
            elif f.status == "closed":
                r.closed.append(j.source_job_id)
            else:
                new = apply_found(j, f)
                jobs.append(new)
                if f.text and mentions_india(new.location_raw) and (
                        b := boards_from(f.official, new.company)):
                    boards.setdefault(b[:2], b)
        r.jobs = jobs
    return list(boards.values())
