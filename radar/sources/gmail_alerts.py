"""Read job-alert emails (LinkedIn, Naukri, Indeed, Foundit, Internshala, Instahyre, Hirist,
Glassdoor, Cutshort) from your own Gmail over IMAP.

No job-site pages are opened: title, company, location and any snippet come from the email.
Only messages from the alert senders are read, and only the last few days.
"""

from __future__ import annotations

import email
import imaplib
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from radar.models import Job
from radar.normalize import find_cities, is_remote
from radar.sources.base import SourceResult
from radar.text import clean_ws

NAME = "gmail_alerts"
IMAP_HOST = "imap.gmail.com"

SENDERS = {
    "linkedin": ["jobalerts-noreply@linkedin.com", "jobs-noreply@linkedin.com", "linkedin.com"],
    "naukri": ["naukri.com"],
    "indeed": ["indeed.com"],
    "foundit": ["foundit.in"],
    "internshala": ["internshala.com"],
    "instahyre": ["instahyre.com"],
    "hirist": ["hirist.tech"],
    "glassdoor": ["glassdoor.co.in", "glassdoor.com"],
    "cutshort": ["cutshort.io"],
}
# Each site: a pattern for its job links (group "id" is the job id) and the clean job address.
_SITE_LINKS: dict[str, tuple[re.Pattern[str], str]] = {
    "indeed": (re.compile(r"indeed\.[a-z.]+/(?:rc/clk|viewjob|pagead/clk|m/viewjob|applystart)"
                          r"[^\s\"']*?[?&](?:jk|vjk)=(?P<id>[0-9a-f]{16})", re.I),
               "https://in.indeed.com/viewjob?jk={id}"),
    "foundit": (re.compile(r"foundit\.in/(?:job|seeker/job-details)/(?P<slug>[a-z0-9-]*?)-?(?P<id>\d{6,})",
                           re.I), "https://www.foundit.in/job/{slug}-{id}"),
    "internshala": (re.compile(r"internshala\.com/(?:job|internship)/detail/(?P<slug>[a-z0-9-]*?)"
                               r"(?P<id>\d{6,})", re.I),
                    "https://internshala.com/job/detail/{slug}{id}"),
    "instahyre": (re.compile(r"instahyre\.com/job-(?P<id>\d{4,})(?P<slug>-[a-z0-9-]*)?", re.I),
                  "https://www.instahyre.com/job-{id}{slug}/"),
    "hirist": (re.compile(r"hirist\.tech/j/(?P<slug>[a-z0-9-]*?)-?(?P<id>\d{5,})", re.I),
               "https://www.hirist.tech/j/{slug}-{id}"),
    "glassdoor": (re.compile(r"glassdoor\.[a-z.]+/.*?[?&](?:jl|jobListingId)=(?P<id>\d{6,})", re.I),
                  "https://www.glassdoor.co.in/job-listing/x?jl={id}"),
    "cutshort": (re.compile(r"cutshort\.io/job/(?P<slug>[A-Za-z0-9-]*?)-?(?P<id>[A-Za-z0-9]{6,})(?:[/?#]|$)",
                            re.I), "https://cutshort.io/job/{slug}-{id}"),
}

_LINKEDIN_JOB_RE = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d{6,})", re.I)
_NAUKRI_JOB_RE = re.compile(r"naukri\.com/job-listings-([a-z0-9-]+?)-(\d{6,})", re.I)
_NOISE_RE = re.compile(
    r"^(view job|apply|easy apply|see all jobs|view all|unsubscribe|actively recruiting|"
    r"promoted|new|be an early applicant|\d+ (?:connections?|alumni|applicants?).*|"
    r"apply now|save|share|job alert.*|recommended.*|similar jobs.*)$",
    re.I,
)
_EXP_RE = re.compile(r"\b\d{1,2}\s*(?:-|to)\s*\d{1,2}\s*(?:yrs?|years?)\b", re.I)


# ----------------------------------------------------------------- HTML -> tokens


class _Tokenizer(HTMLParser):
    """Flatten an email into [(text, href or None)] in reading order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tokens: list[tuple[str, str | None]] = []
        self._href: list[str | None] = []
        self._buf: list[str] = []
        self._skip = 0

    def _flush(self) -> None:
        text = clean_ws(" ".join(self._buf)).replace("\n", " ")
        if text:
            self.tokens.append((text, self._href[-1] if self._href else None))
        self._buf = []

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        if tag in {"style", "script", "head"}:
            self._skip += 1
            return
        if tag == "a":
            self._flush()
            self._href.append(dict(attrs).get("href"))
        elif tag in {"td", "tr", "p", "div", "br", "li", "table", "span", "h1", "h2", "h3"}:
            self._flush()

    def handle_endtag(self, tag):  # noqa: ANN001
        if tag in {"style", "script", "head"} and self._skip:
            self._skip -= 1
            return
        if tag == "a":
            self._flush()
            if self._href:
                self._href.pop()
        elif tag in {"td", "tr", "p", "div", "li", "table", "span", "h1", "h2", "h3"}:
            self._flush()

    def handle_data(self, data):  # noqa: ANN001
        if not self._skip:
            self._buf.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def tokenize(html_text: str) -> list[tuple[str, str | None]]:
    t = _Tokenizer()
    t.feed(html_text)
    t.close()
    return t.tokens


# ----------------------------------------------------------------- parsing


def _clean_linkedin(href: str) -> tuple[str, str] | None:
    m = _LINKEDIN_JOB_RE.search(unquote(href))
    if not m:
        return None
    job_id = m.group(1)
    return job_id, f"https://www.linkedin.com/jobs/view/{job_id}/"


def _clean_naukri(href: str) -> tuple[str, str] | None:
    m = _NAUKRI_JOB_RE.search(unquote(href))
    if not m:
        return None
    parts = urlsplit(unquote(href))
    path = (
        parts.path if "job-listings" in parts.path else f"/job-listings-{m.group(1)}-{m.group(2)}"
    )
    return m.group(2), f"https://www.naukri.com{path}"


def _clean_generic(site: str, href: str) -> tuple[str, str] | None:
    pat, tmpl = _SITE_LINKS[site]
    raw = unquote(unquote(href))
    m = pat.search(raw)
    if not m:
        return None
    g = {k: (v or "") for k, v in m.groupdict().items()}
    return g["id"], tmpl.format(**g).replace("/-", "/")


def cleaner(site: str):  # noqa: ANN201
    if site == "linkedin":
        return _clean_linkedin
    if site == "naukri":
        return _clean_naukri
    return lambda href: _clean_generic(site, href)


@dataclass
class AlertJob:
    site: str
    job_id: str
    url: str
    title: str
    after: list[str] = field(default_factory=list)  # text tokens following the title


def parse_alert_html(site: str, html_text: str) -> list[AlertJob]:
    clean = cleaner(site)
    tokens = tokenize(html_text)
    jobs: dict[str, AlertJob] = {}
    order: list[str] = []
    for i, (text, href) in enumerate(tokens):
        if not href:
            continue
        hit = clean(href)
        if not hit:
            continue
        job_id, url = hit
        if _NOISE_RE.match(text) or len(text) < 3:
            continue  # "View job" buttons share the link; the title anchor is the one we want
        if job_id in jobs:
            continue
        after: list[str] = []
        for t2, h2 in tokens[i + 1 : i + 12]:
            if h2 and clean(h2) and clean(h2)[0] != job_id:
                break  # reached the next job
            if not _NOISE_RE.match(t2) and t2 != text:
                after.append(t2)
            if len(after) >= 6:
                break
        jobs[job_id] = AlertJob(site, job_id, url, text, after)
        order.append(job_id)
    return [jobs[k] for k in order]


def _split_company_location(after: list[str]) -> tuple[str, str]:
    """LinkedIn: 'Company · Location' or two lines; Naukri: company, exp, location lines."""
    if not after:
        return "Unknown", ""
    first = after[0]
    if "·" in first:
        company, _, loc = first.partition("·")
        return company.strip(), loc.strip()
    location = ""
    for t in after[1:4]:
        if find_cities(t) or is_remote(t) or re.search(r"\bindia\b", t, re.I):
            location = t
            break
    return first.strip(), location


def to_job(a: AlertJob, received: datetime | None) -> Job:
    company, location = _split_company_location(a.after)
    snippet = " | ".join(a.after)
    return Job(
        source=f"{a.site}_alert",
        source_job_id=a.job_id,
        company=company,
        title=a.title,
        location_raw=location,
        cities=find_cities(location),
        remote=is_remote(location),
        url=a.url,
        description=snippet,
        jd_complete=False,
        posted_at=received,
    )


# ----------------------------------------------------------------- IMAP


def _html_part(msg: Message) -> str:
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            payload = part.get_payload(decode=True) or b""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return ""


def site_for(sender: str) -> str | None:
    s = sender.lower()
    for site, needles in SENDERS.items():
        if any(n in s for n in needles):
            return site
    return None


def _select(imap: imaplib.IMAP4, folder: str) -> None:
    """Open `folder` read-only (never marks mail as read); fall back to INBOX."""
    for name in (folder, "INBOX"):
        quoted = f'"{name}"' if " " in name and not name.startswith('"') else name
        typ, _ = imap.select(quoted, readonly=True)
        if typ == "OK":
            return
    raise imaplib.IMAP4.error(f"could not open {folder} or INBOX")


def fetch_alerts(
    days: int = 2, max_messages: int = 60, folder: str = "[Gmail]/All Mail"
) -> list[SourceResult]:
    """Read recent alert emails from every mailbox set up (GMAIL_ADDRESS, GMAIL_ADDRESS_2...)."""
    from radar.inbox import accounts

    accs = [a for a in accounts() if a.password] or [None]
    merged: dict[str, SourceResult] = {}
    for a in accs:
        part = _fetch_one(a.user if a else "", a.password if a else "", days, max_messages,
                          folder if not a or a.host == "imap.gmail.com" else "INBOX",
                          a.host if a else IMAP_HOST)
        for r in part:
            m = merged.get(r.source)
            if m is None:
                merged[r.source] = r
                continue
            m.calls += r.calls
            have = {j.source_job_id for j in m.jobs}
            m.jobs += [j for j in r.jobs if j.source_job_id not in have]
            if r.error and not m.error:
                m.error = r.error
    return list(merged.values())


def _fetch_one(user: str, password: str, days: int, max_messages: int, folder: str,
               host: str = IMAP_HOST) -> list[SourceResult]:
    if not user or not password:
        return [SourceResult(NAME, "inbox", error="GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set")]
    since = (datetime.now(UTC) - timedelta(days=days)).strftime("%d-%b-%Y")
    results = {site: SourceResult(f"{site}_alert", "inbox") for site in SENDERS}
    try:
        with imaplib.IMAP4_SSL(host) as imap:
            imap.login(user, password)
            _select(imap, folder)
            for site in SENDERS:
                domain = SENDERS[site][-1]
                typ, data = imap.search(None, "SINCE", since, "FROM", domain)
                ids = (data[0] or b"").split()[-max_messages:] if typ == "OK" else []
                for mid in ids:
                    typ, msg_data = imap.fetch(mid, "(BODY.PEEK[])")
                    if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    msg = email.message_from_bytes(msg_data[0][1])
                    if site_for(msg.get("From", "")) != site:
                        continue
                    try:
                        received = parsedate_to_datetime(msg.get("Date"))
                    except (TypeError, ValueError):
                        received = None
                    results[site].calls += 1
                    for a in parse_alert_html(site, _html_part(msg)):
                        results[site].jobs.append(to_job(a, received))
    except (imaplib.IMAP4.error, OSError) as exc:
        return [SourceResult(NAME, "inbox", error=f"IMAP: {exc}")]
    out = []
    for r in results.values():
        seen: set[str] = set()
        r.jobs = [j for j in r.jobs if not (j.source_job_id in seen or seen.add(j.source_job_id))]
        out.append(r)
    return out
