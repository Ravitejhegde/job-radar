"""status.csv: your application log.

You (by hand, on GitHub or with the apply assistant) are the only writer. The daily run only
reads it: tracked jobs leave the apply queue, and the email lists follow-ups and weekly numbers.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

HEADER = ["url", "company", "title", "status", "date", "notes"]
STATUSES = ["applied", "interview", "offer", "rejected", "not_interested"]
REPLY_STATUSES = {"interview", "offer", "rejected"}

# Query parameters that only track clicks; dropped so the same job always has one URL.
_TRACKING_PARAMS = {"gh_src", "source", "src", "ref", "refid", "trackingid", "trk", "lever-source"}


# Sites whose terms forbid bots: the assistant never fills these; you apply by hand.
MANUAL_ONLY_HOSTS = ("linkedin.com", "naukri.com", "indeed.", "foundit.in", "glassdoor.",
                     "internshala.com", "instahyre.com", "hirist.tech", "cutshort.io")


def manual_only(url: str) -> bool:
    host = urlsplit(url or "").netloc.lower()
    return any(h in host for h in MANUAL_ONLY_HOSTS)


def canonical_url(url: str) -> str:
    """Lower-case host, no fragment, no tracking parameters, no trailing slash."""
    url = (url or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


@dataclass
class Entry:
    url: str
    company: str
    title: str
    status: str
    date: str
    notes: str = ""

    @property
    def day(self) -> date | None:
        try:
            return date.fromisoformat(self.date[:10])
        except ValueError:
            return None


def read_entries(path: str | Path = "status.csv") -> list[Entry]:
    """Every row in file order (the history)."""
    p = Path(path)
    if not p.exists():
        return []
    out: list[Entry] = []
    with p.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            url = (row.get("url") or "").strip()
            if not url:
                continue
            out.append(
                Entry(
                    url=url,
                    company=(row.get("company") or "").strip(),
                    title=(row.get("title") or "").strip(),
                    status=(row.get("status") or "applied").strip().lower().replace(" ", "_"),
                    date=(row.get("date") or "").strip(),
                    notes=(row.get("notes") or "").strip(),
                )
            )
    return out


def read_status(path: str | Path = "status.csv") -> dict[str, Entry]:
    """Latest entry per job, keyed by canonical URL (later rows win)."""
    return {canonical_url(e.url): e for e in read_entries(path)}


def append_status(
    url: str,
    company: str,
    title: str,
    status: str = "applied",
    path: str | Path = "status.csv",
    when: date | None = None,
    notes: str = "",
) -> Entry:
    status = status.strip().lower().replace(" ", "_")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    p = Path(path)
    new = not p.exists() or p.stat().st_size == 0
    entry = Entry(url, company, title, status, (when or date.today()).isoformat(), notes)
    with p.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(HEADER)
        w.writerow([entry.url, entry.company, entry.title, entry.status, entry.date, entry.notes])
    return entry


def remove_status(url: str, path: str | Path = "status.csv") -> int:
    """Forget a job (an undo, or an application you deleted). Returns the rows removed."""
    key, p = canonical_url(url), Path(path)
    if not key or not p.exists():
        return 0
    entries = read_entries(p)
    keep = [e for e in entries if canonical_url(e.url) != key]
    if len(keep) == len(entries):
        return 0
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows([e.url, e.company, e.title, e.status, e.date, e.notes] for e in keep)
    tmp.replace(p)
    return len(entries) - len(keep)


def follow_ups(latest: dict[str, Entry], today: date, after_days: int = 7) -> list[Entry]:
    """Applications with no reply after `after_days` days, oldest first."""
    due = [
        e
        for e in latest.values()
        if e.status == "applied" and e.day and (today - e.day).days >= after_days
    ]
    return sorted(due, key=lambda e: e.date)


@dataclass
class WeekStats:
    applied: int
    replies: int
    interviews: int
    offers: int
    rejected: int
    total_applied: int
    open_applications: int


def week_stats(entries: list[Entry], today: date) -> WeekStats:
    """Counts for the last 7 days, plus all-time totals."""
    since = today - timedelta(days=6)
    week = Counter(e.status for e in entries if e.day and since <= e.day <= today)
    latest = {canonical_url(e.url): e for e in entries}
    return WeekStats(
        applied=week["applied"],
        replies=sum(week[s] for s in REPLY_STATUSES),
        interviews=week["interview"],
        offers=week["offer"],
        rejected=week["rejected"],
        total_applied=len({canonical_url(e.url) for e in entries if e.status == "applied"}),
        open_applications=sum(1 for e in latest.values() if e.status in {"applied", "interview"}),
    )


def weekly_counts(entries: list[Entry], today: date, weeks: int = 8) -> list[dict[str, object]]:
    """Applied / replies / interviews per week (Monday start), oldest week first."""
    monday = today - timedelta(days=today.weekday())
    starts = [monday - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    rows: list[dict[str, object]] = []
    for start in starts:
        end = start + timedelta(days=6)
        c = Counter(e.status for e in entries if e.day and start <= e.day <= end)
        rows.append(
            {
                "week": start.isoformat(),
                "applied": c["applied"],
                "replies": sum(c[s] for s in REPLY_STATUSES),
                "interviews": c["interview"],
            }
        )
    return rows
