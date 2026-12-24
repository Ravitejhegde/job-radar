"""Mass hiring from posts: TCS NQT, Infosys, Wipro Elite, walk-ins... with their dates.

Official programme pages rarely print a date (radar/drives.py watches them), but fresher channels
do: "Deadline extended to 31 Dec 2026", "24-31 Dec | direct interviews". The hourly search hands
the posts it read to `update`, which keeps the drives with their last date, test or walk-in days,
batches and link in announced.json. What you do with one (registered, hide) is kept apart in
announced_marks.json, so the search and the app never write the same file.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from radar.models import Job
from radar.tracking import canonical_url

FILE = "announced.json"
MARKS = "announced_marks.json"
KEEP_DAYS = 60  # a drive no post has named for this long, and without a coming date, is dropped
NO_DATE_DAYS = 21  # a drive without any date is shown this long after its last post
MAX_ITEMS = 400

_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                    "oct", "nov", "dec"], 1)}
_M = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
      r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_ORD = r"(?:\s?(?:st|nd|rd|th))?"
_Y = r"(?:,?\s*(20\d\d))?"
_DATES = [
    # 28 Dec 2026 to 3 Jan 2027
    ("two", re.compile(rf"\b(\d{{1,2}}){_ORD}\s+{_M}{_Y}\s*(?:-|to)\s*(\d{{1,2}}){_ORD}\s+{_M}{_Y}", re.I)),
    # 24-31 Dec 2026, 4th to 6th January
    ("range", re.compile(rf"\b(\d{{1,2}}){_ORD}\s*(?:-|to|&|and)\s*(\d{{1,2}}){_ORD}\s+(?:of\s+)?{_M}{_Y}",
                         re.I)),
    ("dm", re.compile(rf"\b(\d{{1,2}}){_ORD}[\s-]+(?:of\s+)?{_M}(?:[\s,'-]*(20\d\d))?", re.I)),
    ("md", re.compile(rf"\b{_M}\s+(\d{{1,2}})(?!\d){_ORD}{_Y}", re.I)),
    ("num", re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d)\b")),
    ("iso", re.compile(r"\b(20\d\d)-(\d{2})-(\d{2})\b")),
]

_LAST = re.compile(r"last date|dead ?line|(apply|register|registrations?|applications?)\W+"
                   r"(?:\w+\W+)?(by|before|till|until|ends?|closes?|closing|closed)\b|closing date|closes on|"
                   r"closed on|ends on|extended (to|till|until)|valid (till|until)|expir", re.I)
_TEST = re.compile(r"\b(test|exam|assessment|nqt|contest|round 1)\b[^\n]{0,30}\b(dates?|on|from|scheduled|"
                   r"starts?)\b|\b(test|exam|assessment)\s*[:|-]", re.I)
_WALK = re.compile(r"walk ?-?in|direct interviews?|interview dates?|drive dates?|venue|spot offers?",
                   re.I)

_DRIVE = re.compile(r"\b(off[ -]?campus|pool campus|mass hiring|mega (?:drive|walk|hiring|off)|"
                    r"hiring drive|recruitment drive|walk ?-?ins?|walk ?-?in drive|campus drive|"
                    r"talent hunt|national qualifier|nqt|bulk hiring)\b", re.I)

# (id, name, company, what the headline says). First match wins; the headline must name it.
PROGRAMMES = [
    ("tcs-ion-nqt", "TCS iON NQT (paid test)", "TCS", r"\btcs ion\b"),
    ("tcs-bps", "TCS BPS fresher hiring", "TCS", r"\btcs\b.*\bbps\b"),
    ("tcs-nqt", "TCS NQT hiring", "TCS",
     r"\btcs\b.*\b(nqt|national qualifier|off[ -]?campus|digital|ninja|prime|mass|all india|"
     r"smart hiring|fresher)|\bnqt\b.*\btcs\b"),
    ("infosys-sp", "Infosys Specialist Programmer / DSE", "Infosys",
     r"\binfosys\b.*(specialist programmer|digital specialist|\bdse\b)|hack ?with ?infy"),
    ("infosys-se", "Infosys Systems Engineer", "Infosys",
     r"\binfosys\b(?!\s*bpm).*(systems? engineer|off[ -]?campus|mass|fresher|operations executive)"),
    ("wipro-wilp", "Wipro WILP (BCA, B.Sc)", "Wipro", r"\bwipro\b.*(\bwilp\b|integrated learning)"),
    ("wipro-elite", "Wipro Elite", "Wipro",
     r"\bwipro\b.*(elite|\bnth\b|talent hunt|turbo|off[ -]?campus|mass|project engineer|fresher)"),
    ("cognizant-analyst", "Cognizant Analyst Trainee / Service Desk", "Cognizant",
     r"\bcognizant\b.*(analyst trainee|service desk|digital workplace|graduate hiring)"),
    ("cognizant-genc", "Cognizant GenC", "Cognizant",
     r"\bcognizant\b.*(gen ?c\b|off[ -]?campus|mass|programmer analyst|fresher)"),
    ("capgemini-exceller", "Capgemini Exceller", "Capgemini",
     r"\bcapgemini\b.*(exceller|off[ -]?campus|mass|\banalyst\b|fresher|software engineer)"),
    ("accenture-ase", "Accenture ASE", "Accenture",
     r"\baccenture\b.*(\bases?\b|associate software|off[ -]?campus|mass|fresher)"),
    ("hcl-get", "HCLTech freshers", "HCLTech",
     r"\bhcl(?:tech)?\b.*(graduate engineer|\bget\b|off[ -]?campus|mass|fresher|first careers)"),
    ("techm", "Tech Mahindra freshers", "Tech Mahindra",
     r"\btech mahindra\b.*(off[ -]?campus|mass|fresher|software engineer|associate)"),
    ("ltm", "LTIMindtree freshers", "LTIMindtree",
     r"\b(ltimindtree|ltm)\b.*(off[ -]?campus|mass|fresher|graduate engineer)"),
    ("deloitte", "Deloitte freshers", "Deloitte", r"\bdeloitte\b.*(off[ -]?campus|mass|nla|fresher)"),
    ("ibm", "IBM freshers", "IBM", r"\bibm\b.*(off[ -]?campus|mass|associate systems|fresher)"),
]
_PROGRAMMES = [(i, n, c, re.compile(rx, re.I)) for i, n, c, rx in PROGRAMMES]


@dataclass
class Item:
    key: str
    name: str
    company: str
    kind: str = "drive"  # drive | walkin
    link: str = ""  # the company's page when the post led there, else the post's link
    role: str = ""
    cities: list[str] = field(default_factory=list)
    last_date: str = ""
    event: str = ""  # "" | test | walkin: what the days below are
    start: str = ""
    end: str = ""
    text: str = ""  # the lines batch and degree rules are read from
    posted: str = ""
    seen: str = ""
    closed: bool = False


def _clean(text: str) -> str:
    return re.sub(r"[\u2010-\u2015\u2212]", "-", (text or "").replace("\xa0", " "))


def _near(d: int, m: int, y: str | None, base: date) -> date | None:
    """A post says "31 Dec" without a year: the one nearest to come after the post."""
    try:
        if y:
            return date(int(y), m, d)
        got = date(base.year, m, d)
        return date(base.year + 1, m, d) if got < base - timedelta(days=60) else got
    except ValueError:
        return None


def find_dates(text: str, base: date) -> list[tuple[int, int, date, date]]:
    """[(start, end in the text, first day, last day)] in reading order."""
    out: list[tuple[int, int, date, date]] = []
    for kind, rx in _DATES:
        for m in rx.finditer(text):
            if any(m.start() < e and m.end() > s for s, e, _, _ in out):
                continue  # already read as part of a longer date
            g = m.groups()
            if kind == "two":
                b = _near(int(g[3]), _MON[g[4][:3].lower()], g[5], base)
                a = _near(int(g[0]), _MON[g[1][:3].lower()], g[2] or (str(b.year) if b else None), base)
                if a and b and a > b:
                    a = a.replace(year=a.year - 1)
            elif kind == "range":
                mon = _MON[g[2][:3].lower()]
                b = _near(int(g[1]), mon, g[3], base)
                a = _near(int(g[0]), mon, str(b.year), base) if b else None
                if a and b and a > b:  # "28 to 3 January": the first day is the month before
                    a = _near(int(g[0]), mon - 1 or 12, str(b.year - (mon == 1)), base)
            elif kind == "dm":
                a = b = _near(int(g[0]), _MON[g[1][:3].lower()], g[2], base)
            elif kind == "md":
                a = b = _near(int(g[1]), _MON[g[0][:3].lower()], g[2], base)
            elif kind == "num":
                a = b = _near(int(g[0]), int(g[1]), g[2], base)
            else:
                a = b = _near(int(g[2]), int(g[1]), g[0], base)
            if a and b:
                out.append((m.start(), m.end(), a, b))
    return sorted(out)


def _what(text: str, at: int, end: int, floor: int) -> str:
    """What a date is for, from the closest words before it (same line, else the line above);
    `floor` is where the previous date ended."""
    line = text.rfind("\n", 0, at) + 1
    before = text[max(line, floor, at - 90):at]
    if not re.search(r"[a-z]{3}", before, re.I) and line > 0:
        before = text[max(text.rfind("\n", 0, line - 1) + 1, floor):at]
    best, pos = "", -1
    for name, rx in (("walkin", _WALK), ("test", _TEST), ("last", _LAST)):
        for m in rx.finditer(before):
            if m.end() > pos:
                best, pos = name, m.end()
    if best:
        return best
    stop = text.find("\n", end)
    after = text[end:stop if stop >= 0 else len(text)][:60]
    if re.match(r"\W*(?:is|was) the last date", after, re.I):
        return "last"
    return "walkin" if _WALK.search(after) else ""


def read_dates(text: str, base: date) -> dict[str, str]:
    """{'last_date', 'event', 'start', 'end'} (ISO days, '' when the text does not say)."""
    text = _clean(text)
    last: list[date] = []
    events: dict[str, tuple[date, date]] = {}
    floor = 0
    for s, e, a, b in find_dates(text, base):
        what = _what(text, s, e, floor)
        floor = e
        if what == "last":
            last.append(b)
        elif what and what not in events:
            events[what] = (a, b)
    out = {"last_date": "", "event": "", "start": "", "end": ""}
    if last:  # "last date 20 Dec ... extended to 31 Dec": the later one counts
        out["last_date"] = max(last).isoformat()
    for what in ("walkin", "test"):
        if what in events:
            a, b = events[what]
            out.update(event=what, start=a.isoformat(), end=b.isoformat())
            break
    return out


def _headline(company: str, title: str, text: str) -> str:
    first = next((ln for ln in text.splitlines() if re.search(r"[A-Za-z]{3}", ln)), "")
    return f"{'' if company == 'Unknown' else company} {title} {first[:140]}"


def read_post(job: Job, says: str = "", article: str = "", official: str = "",
              closed: bool = False, now: datetime | None = None) -> Item | None:
    """The hiring drive a post announces, or None when it is about an ordinary job."""
    now = now or datetime.now(UTC)
    posted = job.posted_at or now
    base = posted.date()
    text = _clean(job.description)
    head = _clean(_headline(job.company, job.title, text))
    prog = next((p for p in _PROGRAMMES if p[3].search(head)), None)
    if not prog and not _DRIVE.search(head):
        return None
    # The post itself first (it is the newest word on a deadline), then the page it led to.
    dates = read_dates(text, base)
    more = read_dates(f"{says}\n{article[:6000]}", base)
    if not dates["last_date"]:
        dates["last_date"] = more["last_date"]
    if not dates["event"]:
        dates.update({k: more[k] for k in ("event", "start", "end")})
    walkin = dates["event"] == "walkin" or bool(re.search(r"walk ?-?in", head, re.I))
    if not prog and not (dates["last_date"] or dates["event"]):
        return None  # "off campus drive" is on every blog headline: without a date it is a job
    link = official or job.apply_url or job.url
    company = prog[2] if prog else job.company
    if walkin:
        key = f"walkin|{canonical_url(link)}"
        name = f"{company} walk-in" if company != "Unknown" else (job.title or "Walk-in")[:120]
    elif prog:
        key, name = prog[0], prog[1]
    else:
        key, name = f"drive|{canonical_url(link)}", f"{company}: {job.title}"[:120]
    keep = "\n".join(x for x in (job.title, says, text, article[:1500]) if x)
    return Item(key=key, name=name, company=company, kind="walkin" if walkin else "drive",
                link=link, role=job.title[:140], cities=job.cities, text=keep[:4000],
                posted=posted.isoformat() if job.posted_at else "", seen=now.isoformat(timespec="seconds"),
                closed=closed, **dates)


# ---------------------------------------------------------------- memory


def _read(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def load(home: Path) -> dict[str, Item]:
    out = {}
    for k, v in _read(home / FILE).items():
        try:
            out[k] = Item(**v)
        except TypeError:
            continue
    return out


def _day(iso: str) -> date | None:
    try:
        return date.fromisoformat(iso[:10])
    except ValueError:
        return None


def merge(old: Item | None, new: Item) -> Item:
    """Newest post wins (one without a date of its own never does); a date it does not repeat is kept from the earlier posts of this round.
    A programme that opens again (its old last date had passed) starts clean."""
    if old is None:
        return new
    a, b = (old, new) if new.posted >= old.posted else (new, old)  # b is the newer post
    ended = _day(a.last_date)
    again = bool(ended and (_day(b.posted) or date.min) > ended)
    d = asdict(b)
    if not again:
        d["last_date"] = b.last_date or a.last_date
        if not b.event:
            d.update(event=a.event, start=a.start, end=a.end)
        d["cities"] = b.cities or a.cities
    d["seen"] = max(a.seen, b.seen)
    return Item(**d)


def update(home: Path, items: list[Item], now: datetime | None = None) -> int:
    """Add what this search read. Returns how many drives are new."""
    now = now or datetime.now(UTC)
    have = load(home)
    new = 0
    for it in sorted(items, key=lambda i: i.posted):
        new += it.key not in have
        have[it.key] = merge(have.get(it.key), it)
    old = (now - timedelta(days=KEEP_DAYS)).isoformat()
    today = now.date()

    def coming(i: Item) -> bool:
        return any((d := _day(x)) and d >= today for x in (i.last_date, i.end))

    kept = sorted((i for i in have.values() if i.seen >= old or coming(i)),
                  key=lambda i: i.seen, reverse=True)[:MAX_ITEMS]
    _write(home / FILE, {i.key: asdict(i) for i in kept})
    return new


def marks(home: Path) -> dict[str, dict[str, str]]:
    return _read(home / MARKS)


def set_mark(home: Path, key: str, state: str) -> None:
    """state: registered | hidden | '' (undo)."""
    m = marks(home)
    if state:
        m[key] = {"state": state, "at": datetime.now().isoformat(timespec="seconds")}
    else:
        m.pop(key, None)
    _write(home / MARKS, m)


# ---------------------------------------------------------------- is it for you

_MCA = re.compile(r"\bm\.?\s?c\.?\s?a\b|computer applications", re.I)
_ANY = re.compile(r"\bany (graduates?|degree|discipline|stream|graduation|branch)|all (degrees|graduates)|"
                  r"\bpost ?-?graduates?\b|\bpg\b", re.I)
_UG3 = re.compile(r"\b(3|three)[ -]?years?\W+(\w+\W+)?(ug|under ?-?graduates?|degree|graduates?|graduation|"
                  r"bachelor)", re.I)
_NOT = re.compile(r"[^.;\n]{0,80}\bnot (eligible|allowed|considered)", re.I)


def fit(item: Item, degree: str, year: int | None) -> tuple[str, str]:
    """('yes' | 'check' | 'no', why) from the post's degree and batch rules."""
    from radar.search import batch_fits, batch_years, degree_note

    text = _clean(item.text)
    barred = " ".join(m.group(0) for m in _NOT.finditer(text))
    allowed = _NOT.sub(" ", text)
    mca = bool(re.search(r"\bm\.?\s?c\.?\s?a\b|computer applications", degree or "", re.I))
    if mca and _MCA.search(barred):
        return "no", "The post says MCA is not eligible"
    job = SimpleNamespace(title="", description=allowed)
    fits_year = batch_fits(job, year)
    if _UG3.search(allowed) and not _MCA.search(allowed):
        return "check", "For 3-year degrees (BCA, B.Sc): check if your BCA year and marks fit"
    if not fits_year:
        return "no", f"For {', '.join(batch_years(job))} batch, yours is {year}"
    if mca and degree_note(job) and not _ANY.search(allowed):
        return "check", "Names only B.E / B.Tech: check if MCA is accepted"
    if mca and _MCA.search(allowed):
        return "yes", "MCA is accepted" + (f", {year} batch" if year and batch_years(job) else "")
    if year and batch_years(job):
        return "yes", f"Your {year} batch is accepted"
    return "check", "The post does not say which batch or degree"


def view(home: Path, degree: str = "", year: int | None = None,
         today: date | None = None) -> list[dict[str, Any]]:
    """Drives to show now, the most urgent first. Past and closed ones are left out."""
    today = today or date.today()
    mk = marks(home)
    out = []
    for it in load(home).values():
        state = mk.get(it.key, {})
        # "Registered" and "hide" are about one round: a drive that opens again shows again.
        gone = _day(it.last_date)
        since = _day(state.get("at", "")) if state else None
        if state and (posted := _day(it.posted)) and since and posted > since + timedelta(days=60):
            state = {}
        mine = state.get("state", "")
        if mine == "hidden":
            continue
        end, last = _day(it.end), gone
        if end and end < today:
            continue
        over = it.closed or bool(last and last < today)
        if over and not (mine == "registered" and end):
            continue
        if not last and not end and (_day(it.posted) or today) < today - timedelta(days=NO_DATE_DAYS):
            continue
        f, why = fit(it, degree, year)
        d = asdict(it)
        d.pop("text")
        next_day = end if (mine == "registered" and end) else (last or end)
        out.append({**d, "fit": f, "why": why, "state": mine,
                    "days_left": (next_day - today).days if next_day else None})
    order = {"yes": 0, "check": 1, "no": 2}
    return sorted(out, key=lambda r: (order[r["fit"]],
                                      r["days_left"] if r["days_left"] is not None else 999,
                                      r["name"]))
