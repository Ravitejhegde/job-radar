"""status.csv: your application log. The daily run reads it; you (or the assistant) write it."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

HEADER = ["url", "company", "title", "status", "date", "notes"]
STATUSES = ["applied", "interview", "offer", "rejected", "not_interested"]


@dataclass
class Entry:
    url: str
    company: str
    title: str
    status: str
    date: str
    notes: str = ""


def read_status(path: str | Path = "status.csv") -> dict[str, Entry]:
    """Latest entry per URL (later rows win)."""
    p = Path(path)
    if not p.exists():
        return {}
    out: dict[str, Entry] = {}
    with p.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if not row.get("url"):
                continue
            out[row["url"].strip()] = Entry(
                url=row["url"].strip(),
                company=row.get("company", ""),
                title=row.get("title", ""),
                status=(row.get("status") or "applied").strip().lower(),
                date=row.get("date", ""),
                notes=row.get("notes", ""),
            )
    return out


def append_status(
    url: str,
    company: str,
    title: str,
    status: str = "applied",
    path: str | Path = "status.csv",
    when: date | None = None,
    notes: str = "",
) -> Entry:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    p = Path(path)
    new = not p.exists()
    entry = Entry(url, company, title, status, (when or date.today()).isoformat(), notes)
    with p.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(HEADER)
        w.writerow([entry.url, entry.company, entry.title, entry.status, entry.date, entry.notes])
    return entry
