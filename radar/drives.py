"""Hiring drives: watch official fresher-programme pages for "registration open" and last dates.

    uv run python -m radar.drives [--file drives.json] [--sources drives.yaml]

Each page is read once per run (every 6 hours by default). Nothing is submitted anywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import yaml
from pydantic import BaseModel

from radar.govt import UA, _Text, parse_date

SOURCES = Path("drives.yaml")

OPEN = re.compile(r"(registration|applications?|apply)\s*(is|are)?\s*(now\s*)?(open|live)|"
                  r"apply now|register now|register here|registrations? open", re.I)
CLOSED = re.compile(r"(registrations?|applications?)\s*(status\s*:?\s*)?(is|are|has|have)?\s*(now\s*)?(been\s*)?"
                    r"closed|no (open|current) (drives?|openings)", re.I)
DEADLINE = re.compile(r"last date|deadline|apply (by|before)|registration (ends|closes|"
                      r"closing)|closing date|register (by|before)|ends on", re.I)
_D3 = re.compile(r"(january|february|march|april|may|june|july|august|september|october|"
                 r"november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.?\s+"
                 r"(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)", re.I)
_D4 = re.compile(r"(20\d\d)-(\d{2})-(\d{2})")
_M = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                  "oct", "nov", "dec"], 1)}


class Drive(BaseModel):
    name: str
    company: str
    url: str
    verified: bool = False


class DriveState(BaseModel):
    name: str
    company: str
    url: str
    status: str = "unknown"  # open | closed | unknown | failed
    last_date: str = ""
    batches: list[str] = []
    snippet: str = ""
    checked_at: str = ""
    changed_at: str = ""
    error: str = ""
    digest: str = ""


def load(path: str | Path = SOURCES) -> list[Drive]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    return [Drive(**d) for d in data]


def _date_any(text: str) -> date | None:
    d = parse_date(text)
    if d:
        return d
    m = _D3.search(text)
    if m:
        try:
            return date(int(m.group(3)), _M[m.group(1)[:3].lower()], int(m.group(2)))
        except (ValueError, KeyError):
            return None
    m = _D4.search(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def read_page(text: str, today: date | None = None) -> dict[str, object]:
    """Status, last date, batch years and a short snippet from a programme page's text."""
    today = today or date.today()
    last = None
    for m in DEADLINE.finditer(text):
        d = _date_any(text[m.start(): m.start() + 120])
        if d and d >= today.replace(year=today.year - 1):
            last = d
            break
    closed = bool(CLOSED.search(text))
    is_open = bool(OPEN.search(text)) and not closed
    if last and last < today:
        is_open, closed = False, True
    years = sorted(set(re.findall(r"\b(20[2-3]\d)\s*(?:batch|pass(?:ed)?[- ]?outs?|graduates)",
                                  text, re.I)))
    snip = ""
    m = OPEN.search(text) or DEADLINE.search(text)
    if m:
        snip = text[max(0, m.start() - 80): m.start() + 160].strip()
    return {"status": "open" if is_open else "closed" if closed else "unknown",
            "last_date": last.isoformat() if last else "", "batches": years, "snippet": snip}


def check(drives: list[Drive], old: dict[str, DriveState],
          client: httpx.Client) -> dict[str, DriveState]:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    out: dict[str, DriveState] = {}
    for d in drives:
        prev = old.get(d.url)
        st = DriveState(name=d.name, company=d.company, url=d.url, checked_at=now,
                        changed_at=prev.changed_at if prev else "")
        try:
            r = client.get(d.url)
            r.raise_for_status()
            p = _Text()
            p.feed(r.text)
            text = " ".join(" ".join(p.parts).split())
            info = read_page(text)
            st = st.model_copy(update=info)
            st.digest = hashlib.sha1(text[:20000].encode()).hexdigest()[:16]
            if not prev or prev.digest != st.digest or prev.status != st.status:
                st.changed_at = now
        except httpx.HTTPError as exc:
            st.status, st.error = "failed", f"{type(exc).__name__}: {str(exc)[:160]}"
            if prev:  # keep what we knew
                st.last_date, st.batches, st.snippet = prev.last_date, prev.batches, prev.snippet
        out[d.url] = st
    return out


def load_state(path: Path) -> dict[str, DriveState]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {k: DriveState(**v) for k, v in raw.items()}
    except (OSError, ValueError):
        return {}


def save_state(path: Path, states: dict[str, DriveState]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: v.model_dump() for k, v in states.items()}, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="radar.drives")
    ap.add_argument("--file", default="data/drives.json")
    ap.add_argument("--sources", default=str(SOURCES))
    args = ap.parse_args(argv)
    path = Path(args.file)
    path.parent.mkdir(parents=True, exist_ok=True)
    old = load_state(path)
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA}) as c:
        new = check(load(args.sources), old, c)
    save_state(path, new)
    n_open = sum(1 for s in new.values() if s.status == "open")
    failed = [s.name for s in new.values() if s.status == "failed"]
    print(f"Checked {len(new)} hiring drive pages: {n_open} open, {len(failed)} failed")
    for name in failed:
        print(f"  FAILED {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
