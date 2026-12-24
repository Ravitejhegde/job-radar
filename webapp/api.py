"""Job Radar web app: a small JSON API plus the built React frontend in webapp/static.

Start it with `uv run python -m webapp` (no .exe needed). Everything runs on your PC; the only
outside calls are the job sources and, if you set a key, OpenRouter.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from radar import ai, envfile
from radar import applications as apps_mod
from radar import applykit as kit_mod
from radar import home as home_mod
from radar.govt import all_notices, check, connect, source_checks
from radar.main import split_tracked
from radar.me import (
    CITY_OPTIONS,
    JOB_TYPES,
    QUESTIONS,
    ROLE_FAMILIES,
    WORK_MODES,
    Eligibility,
    build_profile,
    load_profile,
    save_profile,
)
from radar.report import location_text
from radar.search import (
    IT_EXTRA_FAMILIES,
    Filters,
    ai_fit,
    batch_years,
    degree_note,
    filters_from_profile,
    level_info,
    search,
)
from radar.store import Store, StoredJob
from radar.tracking import (
    STATUSES,
    append_status,
    read_entries,
    read_status,
    remove_status,
    week_stats,
    weekly_counts,
)

ROOT = Path(__file__).resolve().parent.parent

# Windows can map .css/.js to text/plain in the registry; browsers then ignore the styles.
for _type, _ext in (("text/css", ".css"), ("text/javascript", ".js"), ("image/png", ".png"),
                    ("image/svg+xml", ".svg"), ("application/json", ".json")):
    mimetypes.add_type(_type, _ext)
STATIC = Path(__file__).resolve().parent / "static"


HOME = home_mod.home()


class Paths:
    """Where the app keeps its files: code in the app folder, your data in the data home
    (outside the app, so updates never touch it). Tests point these at a temp folder."""

    root: Path = ROOT
    home: Path = HOME
    jobs_db: Path = HOME / "jobs.db"
    govt_db: Path = HOME / "govt.db"
    apps_db: Path = HOME / "apps.db"
    inbox_db: Path = HOME / "inbox.db"
    status: Path = HOME / "status.csv"
    profile: Path = HOME / "my_profile.json"
    data: Path = HOME


def _daily_backups() -> None:
    while True:
        try:
            home_mod.backup_if_due(Paths.home)
        except Exception as exc:  # noqa: BLE001 - never let the backup thread die
            print(f"backup failed: {exc}")
        threading.Event().wait(3600)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    src = home_mod.import_old(Paths.home, Paths.root)
    if src:
        print(f"Imported your data from {src} into {Paths.home}")
    home_mod.migrate(Paths.home)
    threading.Thread(target=_daily_backups, daemon=True).start()
    threading.Thread(target=_scheduler, daemon=True).start()
    threading.Thread(target=_levels_refresh, daemon=True).start()
    yield


CITY_KEY = {c: c.lower().replace("delhi ncr", "delhi") for c in CITY_OPTIONS}
CITY_NAME = {v: k for k, v in CITY_KEY.items()}

app = FastAPI(title="Job Radar", docs_url="/api/docs", openapi_url="/api/openapi.json",
              lifespan=lifespan)
# Only this PC: refuse other host names (protects against DNS-rebinding pages), and let only
# browser extensions (your Job Radar autofill extension) call the API from another origin.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
app.add_middleware(CORSMiddleware, allow_origin_regex=r"^(chrome|moz)-extension://[a-z0-9-]+$",
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def _any_error(request: Request, exc: Exception):  # noqa: ANN201
    """Any unexpected error: print the details in the Job Radar window and send the page a
    short message it can show (never a bare "Internal Server Error")."""
    import traceback

    from fastapi.responses import JSONResponse

    traceback.print_exception(exc)
    busy = "locked" in str(exc).lower() or "busy" in str(exc).lower()
    msg = ("The job list is busy saving a search. Try again in a minute." if busy else
           f"Something went wrong on {request.url.path}: {exc.__class__.__name__}: {exc}"[:300])
    return JSONResponse({"detail": msg}, status_code=503 if busy else 500)


def _env() -> None:
    envfile.load(Paths.root, data_home=Paths.home)


# ---------------------------------------------------------------- experience levels


def _levels_refresh(ai_check: bool = False) -> None:
    """Load AI answers for unclear jobs, optionally ask about new ones, and pre-compute levels
    so the job pages open fast."""
    from radar import experience
    from radar import search as search_mod

    if not Paths.jobs_db.exists():
        return
    try:
        with Store(Paths.jobs_db) as store:
            jobs = store.recent(days=60, include_skipped=True)
        if ai_check:
            _env()
            if ai.is_configured():
                from radar.search import is_it_job

                # newest IT jobs first, so today's list gets checked before older jobs
                fresh = sorted((j for j in jobs if is_it_job(j)),
                               key=lambda j: j.posted_at or j.first_seen or "", reverse=True)[:400]
                n = experience.ai_check_unclear(Paths.jobs_db, fresh)
                if n:
                    print(f"AI checked the experience level of {n} unclear jobs")
        search_mod.AI_LEVELS.clear()
        search_mod.AI_LEVELS.update(experience.load_ai_levels(Paths.jobs_db))
        for j in jobs:
            experience.level_for(j.id, j.title, j.description or "")
    except Exception as exc:  # noqa: BLE001 - levels are a helper, never break the app
        print(f"level check skipped: {exc}")


# ---------------------------------------------------------------- background tasks


class Bus:
    """Live events for the screen (server-sent events). Thread-safe, last 200 kept."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.version = 0
        self.items: list[tuple[int, dict[str, Any]]] = []

    def publish(self, event: dict[str, Any]) -> None:
        with self.lock:
            self.version += 1
            self.items = [*self.items[-199:], (self.version, {**event, "id": self.version,
                          "at": datetime.now(UTC).isoformat(timespec="seconds")})]

    def since(self, version: int) -> list[dict[str, Any]]:
        with self.lock:
            return [e for v, e in self.items if v > version]


BUS = Bus()
_NEW_RE = re.compile(r"(\d+) new")


class Task:
    def __init__(self, name: str, args: list[str]) -> None:
        self.name, self.args = name, args
        self.running = False
        self.started: str | None = None
        self.finished: str | None = None
        self.code: int | None = None
        self.output = ""

    def start(self) -> None:
        if self.running:
            return
        self.running, self.code, self.output = True, None, ""
        self.started, self.finished = datetime.now(UTC).isoformat(timespec="seconds"), None
        threading.Thread(target=self._run, daemon=True).start()
        BUS.publish({"type": "task_started", "name": self.name})

    def _run(self) -> None:
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        try:
            proc = subprocess.run(
                [sys.executable, *self.args], cwd=Paths.root, capture_output=True, text=True,
                encoding="utf-8", errors="replace", check=False, env=env,
            )
            self.code = proc.returncode
            self.output = (proc.stdout + "\n" + proc.stderr)[-8000:]
        except Exception as exc:  # noqa: BLE001
            self.code, self.output = 1, str(exc)
        self.running = False
        self.finished = datetime.now(UTC).isoformat(timespec="seconds")
        m = _NEW_RE.search(self.output)
        with contextlib.suppress(OSError):
            home_mod.save_meta(Paths.home, {f"last_{self.name}": self.finished})
        BUS.publish({"type": "task_done", "name": self.name, "code": self.code,
                     "new": int(m.group(1)) if m else None})
        if self.name == "private_fetch":
            _levels_refresh(ai_check=True)
            with contextlib.suppress(Exception):  # a notice must never break the search
                _announce_new(self.started)
        if self.name == "inbox_scan":
            for line in self.output.splitlines():
                if line.startswith("IMPORTANT|"):
                    _, label, company, account, subject = (line.split("|", 4) + [""] * 4)[:5]
                    BUS.publish({"type": "job_email", "label": label, "company": company,
                                 "account": account, "subject": subject})

    def state(self) -> dict[str, Any]:
        return {"name": self.name, "running": self.running, "started": self.started,
                "finished": self.finished, "code": self.code, "output": self.output}


TASKS: dict[str, Task] = {}


def _task(name: str) -> Task:
    if name == "private_fetch":
        args = ["-m", "radar", "--no-email", "--db", str(Paths.jobs_db),
                "--status", str(Paths.status)]
        if Paths.profile.exists():
            args += ["--profile", str(Paths.profile)]
    elif name == "govt_check":
        args = ["-m", "radar.govt", "--db", str(Paths.govt_db)]
    elif name == "inbox_scan":
        args = ["-m", "radar.inbox", "--db", str(Paths.inbox_db), "--apps", str(Paths.apps_db),
                "--root", str(Paths.root), "--home", str(Paths.home)]
        if not home_mod.settings(Paths.home).get("inbox_ai", True):
            args.append("--no-ai")
    elif name == "drives_check":
        args = ["-m", "radar.drives", "--file", str(Paths.home / "drives.json"),
                "--sources", str(Paths.root / "drives.yaml")]
    else:
        raise HTTPException(404, "unknown task")
    t = TASKS.get(name)
    if t is None or not t.running:
        t = TASKS[name] = Task(name, args)
    return t


@app.post("/api/tasks/{name}")
def start_task(name: str) -> dict[str, Any]:
    t = _task(name)
    t.start()
    return t.state()


@app.get("/api/tasks/{name}")
def task_state(name: str) -> dict[str, Any]:
    t = TASKS.get(name)
    return t.state() if t else {"name": name, "running": False, "code": None, "output": ""}


# ---------------------------------------------------------------- schedule and live events

SCHEDULE: dict[str, Any] = {"next_private_fetch": None, "next_govt_check": None}


def _last(name: str) -> datetime | None:
    raw = home_mod.meta(Paths.home).get(f"last_{name}")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def schedule_tick(now: datetime | None = None) -> list[str]:
    """Start whatever is due. Called every minute by the scheduler thread."""
    now = now or datetime.now(UTC)
    st = home_mod.settings(Paths.home)
    started = []
    for name, every in (("private_fetch", timedelta(minutes=int(st["fetch_every_minutes"]))),
                        ("govt_check", timedelta(hours=int(st["govt_every_hours"]))),
                        ("drives_check", timedelta(hours=int(st["govt_every_hours"]))),
                        ("inbox_scan", timedelta(minutes=int(st.get("inbox_every_minutes", 60))))):
        if name == "inbox_scan" and not _mail_ready():
            SCHEDULE["next_inbox_scan"] = None
            continue
        if every.total_seconds() <= 0:
            SCHEDULE[f"next_{name}"] = None
            continue
        last = _last(name)
        due = (last + every) if last else now
        SCHEDULE[f"next_{name}"] = due.isoformat(timespec="seconds")
        t = TASKS.get(name)
        if due <= now and not (t and t.running):
            _task(name).start()
            started.append(name)
            SCHEDULE[f"next_{name}"] = (now + every).isoformat(timespec="seconds")
    return started


def _mail_ready() -> bool:
    from radar import inbox

    _env()
    return inbox.is_configured()


def reminders(today: date | None = None) -> list[dict[str, Any]]:
    """Deadline reminders 3 days, 1 day and on the day; each sent once."""
    today = today or date.today()
    sent = home_mod.meta(Paths.home).get("reminded", {})
    out = []
    for ev in calendar_events(today):
        if ev["kind"] == "followup" or (ev["kind"] == "test" and ev["status"] != "registered"):
            continue
        left = (date.fromisoformat(ev["date"]) - today).days
        if left not in (3, 1, 0):
            continue
        key = f"{ev['key']}|{left}"
        if key in sent:
            continue
        when = "today" if left == 0 else f"in {left} day{'s' if left > 1 else ''}"
        what = {"test": "Test", "walkin": "Walk-in"}.get(ev["kind"], "Last date")
        r = {"type": "reminder", "text": f"{what} {when}: {ev['title']}", "link": ev["link"]}
        BUS.publish(r)
        sent[key] = today.isoformat()
        out.append(r)
    if out:
        keep = {k: v for k, v in sent.items() if v >= (today - timedelta(days=30)).isoformat()}
        home_mod.save_meta(Paths.home, {"reminded": keep})
    return out


def _scheduler() -> None:
    threading.Event().wait(20)  # let the app open first
    while True:
        try:
            schedule_tick()
            reminders()
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive
            print(f"scheduler: {exc}")
        threading.Event().wait(60)


@app.get("/api/schedule")
def schedule() -> dict[str, Any]:
    st = home_mod.settings(Paths.home)
    m = home_mod.meta(Paths.home)
    now = datetime.now(UTC)
    for name, every in (("private_fetch", timedelta(minutes=int(st["fetch_every_minutes"]))),
                        ("govt_check", timedelta(hours=int(st["govt_every_hours"])))):
        if every.total_seconds() <= 0:
            SCHEDULE[f"next_{name}"] = None
        elif not SCHEDULE.get(f"next_{name}"):
            last = _last(name)
            SCHEDULE[f"next_{name}"] = max(now, last + every if last else now).isoformat(
                timespec="seconds")
    return {**SCHEDULE, "fetch_every_minutes": st["fetch_every_minutes"],
            "govt_every_hours": st["govt_every_hours"],
            "last_private_fetch": m.get("last_private_fetch"),
            "last_govt_check": m.get("last_govt_check"),
            "last_inbox_scan": m.get("last_inbox_scan"),
            "running": [n for n, t in TASKS.items() if t.running]}


@app.get("/api/events")
async def events(request: Request, since: int = 0) -> StreamingResponse:
    """Server-sent events: task started/finished, new jobs found. The screen updates live."""

    async def stream():
        seen = since or BUS.version
        yield f"retry: 3000\ndata: {json.dumps({'type': 'hello', 'id': seen})}\n\n"
        quiet = 0
        while not await request.is_disconnected():
            items = BUS.since(seen)
            for e in items:
                seen = e["id"]
                yield f"data: {json.dumps(e)}\n\n"
            quiet = 0 if items else quiet + 1
            if quiet >= 15:
                quiet = 0
                yield ": ping\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- meta and profile


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    _env()
    return {
        "ai": ai.is_configured(),
        "models": ai.models(),
        "has_profile": Paths.profile.exists(),
        "has_jobs": Paths.jobs_db.exists(),
        "has_govt": Paths.govt_db.exists(),
        "questions": [asdict(q) for q in QUESTIONS],
        "options": {"cities": list(CITY_OPTIONS), "families": list(ROLE_FAMILIES),
                    "job_types": list(JOB_TYPES), "work_modes": list(WORK_MODES),
                    "statuses": list(STATUSES)},
    }


@app.get("/api/profile")
def get_profile() -> dict[str, Any] | None:
    p = load_profile(Paths.profile)
    return p.model_dump() if p else None


class ProfileIn(BaseModel):
    answers: dict[str, Any]
    use_ai: bool = True


@app.post("/api/profile")
def post_profile(body: ProfileIn) -> dict[str, Any]:
    _env()
    profile, note = build_profile(body.answers, use_ai=body.use_ai)
    save_profile(profile, Paths.profile)
    return {"note": note, "profile": profile.model_dump()}


# ---------------------------------------------------------------- private jobs


def _need_profile():  # noqa: ANN202
    p = load_profile(Paths.profile)
    if not p:
        raise HTTPException(400, "Save your profile first.")
    return p


@app.get("/api/private/defaults")
def private_defaults() -> dict[str, Any]:
    p = _need_profile()
    f = filters_from_profile(p)
    return {
        "cities": [CITY_NAME[c] for c in f.cities if c in CITY_NAME],
        "include_remote": f.include_remote,
        "levels": f.levels,
        "families": [x for x in f.families if x in ROLE_FAMILIES],
        "job_types": [x for x in f.job_types if x in JOB_TYPES],
        "work_modes": list(WORK_MODES),
        "skills": p.career.skills.all(),
        "exclude_companies": f.exclude_companies,
        "exclude_title_words": f.exclude_title_words,
    }


class SearchIn(BaseModel):
    cities: list[str] = []
    include_remote: bool = True
    levels: list[str] = ["fresher", "entry", "unclear"]
    families: list[str] = []
    job_types: list[str] = []
    work_modes: list[str] = []
    must_skills: list[str] = []
    tiers: list[int] = []
    days: int = 14
    keyword: str = ""
    exclude_companies: list[str] = []
    verdicts: list[str] = ["apply", "maybe"]
    min_score: int = 0
    min_match: int = 0
    show_tracked: bool = False
    hours: int = 0  # posted within N hours (24, 48, 72, 168, 720); 0 = use days
    sources: list[str] = []
    hide_btech_only: bool = False
    batch_year: str = ""
    offset: int = 0
    limit: int = 100
    sort: str = "relevance"  # relevance | freshness


def _level_fields(h: Any) -> dict[str, Any]:
    lv = h.level_info
    if lv is None:
        return {}
    return {"level_conf": lv.confidence, "level_why": lv.reason, "level_quote": lv.evidence}


def _job_row(j: StoredJob) -> dict[str, Any]:
    return {"id": j.id, "title": j.title, "company": j.company, "where": location_text(j),
            "score": j.score, "verdict": j.verdict, "link": j.link, "flags": j.flags,
            "tier": j.company_tier, "posted": j.posted_at or j.first_seen,
            "new": (j.first_seen or "")[:10] == date.today().isoformat()}


@app.post("/api/private/search")
def private_search(body: SearchIn) -> dict[str, Any]:
    """Every matching job, best first, a page at a time (no fixed limit)."""
    p = _need_profile()
    if not Paths.jobs_db.exists():
        return {"total": 0, "total_hits": 0, "hits": [], "sources": [],
                "note": "No jobs yet. Press 'Find new jobs'."}
    base = filters_from_profile(p)
    window_days = -(-body.hours // 24) if body.hours else body.days
    f = Filters(
        cities=[CITY_KEY.get(c, c.lower()) for c in body.cities],
        include_remote=body.include_remote, levels=body.levels, families=body.families,
        job_types=body.job_types, work_modes=body.work_modes, must_skills=body.must_skills,
        any_skills=p.career.skills.all()[:30], company_tiers=body.tiers,
        posted_within_days=None if body.hours else body.days,
        posted_within_hours=body.hours or None, keyword=body.keyword,
        exclude_companies=body.exclude_companies, exclude_title_words=base.exclude_title_words,
        verdicts=body.verdicts, min_score=body.min_score, min_match=body.min_match,
        sources=body.sources, hide_btech_only=body.hide_btech_only, batch_year=body.batch_year,
        sort=body.sort,
    )
    with Store(Paths.jobs_db) as store:
        # posted dates can be older than when we first saw a job: look a bit further back
        jobs = store.recent(days=max(window_days + 3, 4), include_skipped="skip" in body.verdicts)
    if not body.show_tracked:
        jobs, _ = split_tracked(jobs, read_status(Paths.status))
    hits = search(jobs, f)
    sources = sorted({s for j in jobs for s in j.sources})
    page = hits[max(body.offset, 0): max(body.offset, 0) + max(1, min(body.limit, 500))]
    return {
        "total": len(jobs), "total_hits": len(hits), "offset": body.offset, "sources": sources,
        "hits": [
            {**_job_row(h.job), "level": h.level, "type": h.job_type, "mode": h.work_mode,
             "families": h.families, "matched": h.matched, "match": h.match_pct,
             "degree": degree_note(h.job), "batches": batch_years(h.job),
             **_level_fields(h),
             "strong": h.match_pct >= 20 or h.job.score >= 60}
            for h in page
        ],
    }


# ---------------------------------------------------------------- today's apply list


class TodayIn(BaseModel):
    hours: int = 24
    target: int = 30
    include_interns: bool = False
    near_only: bool = False


def _today_hits(p: Any, entries: dict[str, Any], hours: int, interns: bool = False) -> list[Any]:
    from radar import today as today_mod

    base = filters_from_profile(p)
    with Store(Paths.jobs_db) as store:
        jobs = store.recent(days=max(-(-hours // 24) + 3, 4), include_skipped=True)
    # A hidden job is not an applied job: it leaves the list instead of showing "Applied".
    hidden = {k: e for k, e in entries.items() if e.status == "not_interested"}
    applied = {k: e for k, e in entries.items() if e.status != "not_interested"}
    return today_mod.build(jobs, cities=base.cities, include_remote=base.include_remote,
                           hours=max(1, min(hours, 24 * 30)),
                           tracked_ids={j.id for j in split_tracked(jobs, applied)[1]},
                           hidden_ids={j.id for j in split_tracked(jobs, hidden)[1]},
                           exclude_title_words=base.exclude_title_words,
                           exclude_companies=base.exclude_companies, include_interns=interns)


def _announce_new(since: str | None) -> dict[str, Any] | None:
    """After a search: tell the screen about new 0-year jobs only, not every job fetched."""
    from radar.me import load_profile
    from radar.search import batch_fits

    p = load_profile(Paths.profile)
    if not p or not since or not Paths.jobs_db.exists():
        return None
    start = datetime.fromisoformat(since)
    new = [h for h in _today_hits(p, read_status(Paths.status), 48)
           if h.tier != "check" and not h.applied
           and datetime.fromisoformat(h.job.first_seen) >= start
           and batch_fits(h.job, p.career.graduation_year)]
    if not new:
        return None
    ev = {"type": "new_today", "count": len(new), "near": sum(h.near for h in new),
          "top": [f"{h.job.title} · {h.job.company}" for h in new[:3]]}
    BUS.publish(ev)
    return ev


@app.post("/api/today")
def today_list(body: TodayIn) -> dict[str, Any]:
    """Jobs posted in the last N hours that accept 0 years, best first, for the morning routine."""
    from radar import today as today_mod
    from radar.applylink import apply_kind, is_generic
    from radar.search import batch_fits
    from radar.sources.blogs import is_blog

    p = _need_profile()
    if not Paths.jobs_db.exists():
        return {"hits": [], "checks": [], "summary": today_mod.summary([], body.target),
                "note": "No jobs yet. Press 'Find new jobs'."}
    entries = read_status(Paths.status)
    hits = _today_hits(p, entries, body.hours, body.include_interns)
    if body.near_only:
        hits = [h for h in hits if h.near]
    year = p.career.graduation_year
    other = [h for h in hits if not h.applied and not batch_fits(h.job, year)]
    out_ids = {h.job.id for h in other}
    hits = [h for h in hits if h.job.id not in out_ids]
    today_s = date.today().isoformat()
    applied_today = sum(1 for e in entries.values()
                        if e.status == "applied" and (e.date or "")[:10] == today_s)

    from radar.normalize import norm_company

    applied_cos: dict[str, list[str]] = {}
    with contextlib.suppress(Exception), _apps() as con:  # "you applied here before" chips
        for r in con.execute("SELECT company, title, applied_on FROM apps WHERE status NOT IN "
                             "('saved', 'not_interested') AND applied_on >= ?",
                             ((date.today() - timedelta(days=180)).isoformat(),)):
            applied_cos.setdefault(norm_company(r["company"] or ""), []).append(
                f"{r['title']} ({r['applied_on']})")

    def row(h: Any) -> dict[str, Any]:
        link = h.job.link
        before = [] if h.applied else applied_cos.get(norm_company(h.job.company), [])
        return {**_job_row(h.job), "applied_before": before[:3], "tier": h.tier, "tier_label": today_mod.TIER_LABEL[h.tier],
                "near": h.near, "applied": h.applied, "opened": h.job.id in opened, "level": h.level.level,
                "level_why": h.level.reason, "note": h.note, "unread": h.unread, "level_quote": h.level.evidence,
                "apply_kind": apply_kind(link), "direct": not is_generic(link) and not is_blog(link),
                "blog": is_blog(link),
                "sources": h.job.sources, "degree": degree_note(h.job),
                "batches": batch_years(h.job)}

    opened = _opened_ids()
    main = [h for h in hits if h.tier != "check"]
    checks = [h for h in hits if h.tier == "check"]
    return {"hits": [row(h) for h in main], "checks": [row(h) for h in checks[:60]],
            "other_batch": [row(h) for h in other[:60]], "my_batch": year,
            "summary": {**today_mod.summary(hits, body.target), "applied_today": applied_today},
            "hours": body.hours}


@app.get("/api/sources/check")
def sources_check() -> dict[str, Any]:
    """The last search, per source: places read, jobs fetched, new jobs, failures and the
    first error. Shown on the Today page so a broken source is easy to spot."""
    import sqlite3
    from contextlib import closing

    if not Paths.jobs_db.exists():
        return {"run": None, "rows": [], "running": False}
    with closing(sqlite3.connect(Paths.jobs_db, timeout=60)) as db:
        last = db.execute("SELECT run_id, MAX(started_at) FROM runs").fetchone()
        if not last or not last[0]:
            return {"run": None, "rows": [], "running": False}
        rows = db.execute(
            """SELECT source, COUNT(*), SUM(fetched), SUM(new), SUM(error IS NOT NULL),
                      MIN(error) FROM runs WHERE run_id = (SELECT run_id FROM runs
                      ORDER BY started_at DESC LIMIT 1) GROUP BY source ORDER BY SUM(fetched) DESC"""
        ).fetchall()
        started = db.execute("SELECT MAX(started_at) FROM runs").fetchone()[0]
    names = {"blog": "Fresher blogs", "telegram": "Telegram channels", "livelist": "Live drive lists",
             "oracle": "Oracle career sites", "follow": "Opening posts", "workday": "Workday sites",
             "greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby",
             "smartrecruiters": "SmartRecruiters", "workable": "Workable", "amazon": "Amazon",
             "brave": "Brave search", "jsearch": "JSearch", "adzuna": "Adzuna",
             "gmail_alerts": "Gmail alerts"}
    out = []
    for r in rows:
        off = "not set" in (r[5] or "") and not (r[2] or 0)
        out.append({"source": r[0], "name": names.get(r[0], r[0]), "places": r[1],
                    "fetched": r[2] or 0, "new": r[3] or 0, "failed": 0 if off else (r[4] or 0),
                    "error": "off (needs a sign-up, not used)" if off else (r[5] or "")[:160]})
    t = TASKS.get("private_fetch")
    return {"run": started, "rows": out, "running": bool(t and t.running),
            "running_since": t.started if t and t.running else None,
            "last_code": t.code if t else None, "last_output": (t.output[-1500:] if t and t.code else "")}


# ---------------------------------------------------------------- all IT jobs


class ItSearchIn(BaseModel):
    """Every IT job in India, any role or level. Your profile only adds a skill match."""
    cities: list[str] = []
    include_remote: bool = True
    levels: list[str] = []
    families: list[str] = []
    job_types: list[str] = []
    work_modes: list[str] = []
    tiers: list[int] = []
    hours: int = 168
    keyword: str = ""
    sources: list[str] = []
    exclude_companies: list[str] = []
    show_tracked: bool = True
    sort: str = "relevance"  # relevance | freshness
    offset: int = 0
    limit: int = 100


IT_FAMILY_OPTIONS = [*ROLE_FAMILIES, *[f for f in IT_EXTRA_FAMILIES if f not in ROLE_FAMILIES],
                     "Other IT"]


@app.get("/api/it/options")
def it_options() -> dict[str, Any]:
    return {"families": IT_FAMILY_OPTIONS, "has_profile": Paths.profile.exists()}


@app.post("/api/it/search")
def it_search(body: ItSearchIn) -> dict[str, Any]:
    if not Paths.jobs_db.exists():
        return {"total": 0, "total_hits": 0, "hits": [], "sources": [],
                "note": "No jobs yet. Press 'Find new jobs now'."}
    skills: list[str] = []
    if Paths.profile.exists():
        try:
            skills = load_profile(Paths.profile).career.skills.all()[:30]
        except Exception:  # noqa: BLE001 - a broken profile must not hide the job list
            skills = []
    hours = max(body.hours, 1)
    f = Filters(
        cities=[CITY_KEY.get(c, c.lower()) for c in body.cities],
        include_remote=body.include_remote, levels=body.levels, families=body.families,
        job_types=body.job_types, work_modes=body.work_modes, any_skills=skills,
        company_tiers=body.tiers, posted_within_days=None, posted_within_hours=hours,
        keyword=body.keyword, exclude_companies=body.exclude_companies, verdicts=[],
        sources=body.sources, it_only=True, sort=body.sort,
    )
    with Store(Paths.jobs_db) as store:
        jobs = store.recent(days=-(-hours // 24) + 3, include_skipped=True)
    if not body.show_tracked:
        jobs, _ = split_tracked(jobs, read_status(Paths.status))
    hits = search(jobs, f)
    sources = sorted({s for j in jobs for s in j.sources})
    start = max(body.offset, 0)
    page = hits[start: start + max(1, min(body.limit, 500))]
    return {
        "total": len(jobs), "total_hits": len(hits), "offset": body.offset, "sources": sources,
        "has_profile": bool(skills),
        "hits": [
            {**_job_row(h.job), "level": h.level, "type": h.job_type, "mode": h.work_mode,
             "families": h.families, "matched": h.matched, "match": h.match_pct,
             "degree": degree_note(h.job), "batches": batch_years(h.job),
             **_level_fields(h), "strong": True}
            for h in page
        ],
    }


def _get_job(job_id: int) -> StoredJob:
    if not Paths.jobs_db.exists():
        raise HTTPException(404, "no jobs yet")
    with Store(Paths.jobs_db) as store:
        j = store.get(job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return j


@app.get("/api/private/job/{job_id}")
def private_job(job_id: int) -> dict[str, Any]:
    j = _get_job(job_id)
    lv = level_info(j)
    return {**_job_row(j), "description": j.description[:12000], "reasons": j.reasons,
            "level": lv.level, "level_conf": lv.confidence,
            "level_why": (lv.reason if len((j.description or "").strip()) >= 300 or lv.level != "unclear"
                          else "job description not fetched yet: open the job to check the experience"),
            "level_quote": lv.evidence,
            "evidence": j.evidence, "must_missing": j.must_missing,
            "resume": j.resume_variant, "urls": j.urls}


@app.post("/api/private/job/{job_id}/fit")
def private_fit(job_id: int) -> dict[str, Any]:
    _env()
    p = _need_profile()
    try:
        return ai_fit(_get_job(job_id), p).model_dump()
    except ai.AIUnavailable as exc:
        raise HTTPException(503, f"AI not available: {str(exc)[:200]}") from exc


# ---------------------------------------------------------------- government


@app.get("/api/govt/notices")
def govt_notices() -> dict[str, Any]:
    if not Paths.govt_db.exists():
        return {"has_profile": Paths.profile.exists(), "rows": [], "sites": []}
    p = load_profile(Paths.profile)
    mine = p.eligibility if p else Eligibility()
    con = connect(Paths.govt_db)
    today = date.today()
    rows = []
    for r in all_notices(con):
        n = r.notice
        v = check(n, mine, today) if n else None
        left = None
        if n and n.last_date:
            try:
                left = (date.fromisoformat(n.last_date) - today).days
            except ValueError:
                left = None
        rows.append({
            "id": r.id, "status": v.status if v else "check", "org": r.source,
            "type": r.org_type, "state": r.state or "All India", "title": r.title,
            "posts": v.posts_ok if v else [], "reasons": v.reasons if v else
            ["Could not read the notice"], "last_date": n.last_date if n else "",
            "days_left": left, "read_with": r.read_with, "link": r.url,
            "kannada": n.kannada_summary if n else "", "summary": n.summary if n else "",
            "fee": n.fee if n else "", "selection": n.selection if n else "",
            "first_seen": r.first_seen,
        })
    return {"has_profile": p is not None, "rows": rows, "sites": source_checks(con)}


# ---------------------------------------------------------------- applications


class StatusIn(BaseModel):
    url: str
    company: str = ""
    title: str = ""
    status: str = "applied"
    note: str = ""
    job_id: int | None = None
    resume: str = ""


@contextlib.contextmanager
def _apps():
    """apps.db, with status.csv history brought in the first time."""
    con = apps_mod.connect(Paths.apps_db)
    try:
        m = home_mod.meta(Paths.home)
        if not m.get("apps_imported"):
            apps_mod.import_entries(con, read_entries(Paths.status))
            home_mod.save_meta(Paths.home, {"apps_imported": datetime.now().isoformat()})
        if m.get("apps_cleaned") != "v6.28":  # once: tidy rows saved by older versions
            with contextlib.suppress(Exception):
                apps_mod.repair(con, _profile_skills(), _resume_skills)
            home_mod.save_meta(Paths.home, {"apps_cleaned": "v6.28"})
        yield con
    finally:
        con.close()


def _job_details(job_id: int | None, company: str) -> dict[str, Any]:
    """What the job said on the day you applied: kept even after the posting is gone."""
    out: dict[str, Any] = {}
    if job_id and Paths.jobs_db.exists():
        with Store(Paths.jobs_db) as store:
            j = store.get(job_id)
        if j:
            desc = j.description or ""
            need = apps_mod.skills_in(f"{j.title} {desc}")
            prof = load_profile(Paths.profile)
            mine = {s.lower() for s in (prof.career.skills.all() if prof else [])}
            out = {"company": j.company, "title": j.title, "location": location_text(j),
                   "source": (j.sources or [""])[0], "jd": desc[:30000], "job_id": j.id,
                   "skills_required": need, "skills_matched": [x for x in need if x in mine],
                   "salary": apps_mod.salary_in(desc),
                   "experience": "" if j.exp_min is None else f"{j.exp_min:g}+ years",
                   "work_mode": "Remote" if j.remote else ""}
    if company or out.get("company"):
        with contextlib.suppress(Exception):  # resumes are optional
            sug = kit_mod.suggest_resume(company or out["company"], out.get("jd", ""), Paths.data)
            if sug.get("resume"):
                out["resume"] = sug["resume"]["name"]
    return out


@app.post("/api/status")
def set_status(body: StatusIn) -> dict[str, Any]:
    if body.status not in apps_mod.STATUSES:
        raise HTTPException(400, f"status must be one of {', '.join(apps_mod.STATUSES)}")
    details = _job_details(body.job_id, body.company)
    details.setdefault("company", body.company)
    details.setdefault("title", body.title)
    if body.resume:
        details["resume"] = body.resume
    with _apps() as con:
        old = apps_mod.find(con, body.url)
        try:
            row = apps_mod.record(con, body.url, body.status, body.note, **details)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    if body.status == "saved":
        remove_status(body.url, Paths.status)
    else:  # status.csv keeps the hourly search from showing it again
        csv_status = apps_mod.CSV_STATUS.get(body.status, body.status)
        append_status(body.url, row["company"], row["title"], csv_status, Paths.status,
                      notes=body.note)
    BUS.publish({"type": "applications_changed"})
    return {**row, "created": old is None, "before": old["status"] if old else None}  # for Undo


@app.get("/api/applications")
def applications(q: str = "", status: str = "", sort: str = "updated") -> dict[str, Any]:
    with _apps() as con:
        rows = apps_mod.listing(con, q, status, sort)
        st = apps_mod.stats(con)
    today = date.today().isoformat()
    due = [r for r in rows if r["open"] and r["next_action"] and r["next_action"] <= today]
    return {"rows": rows, "follow_ups": due, "stats": st,
            "statuses": [{"id": s, "label": apps_mod.LABELS[s]} for s in apps_mod.STATUSES]}


class AppIn(BaseModel):
    url: str
    company: str = ""
    title: str = ""
    status: str = "applied"
    applied_on: str = ""
    location: str = ""
    salary: str = ""
    notes: str = ""
    portal_url: str = ""
    jd: str = ""


@app.post("/api/applications")
def add_application(body: AppIn) -> dict[str, Any]:
    """Add one you applied to outside Job Radar (LinkedIn, Naukri, a referral...)."""
    extra = {k: v for k, v in body.model_dump().items()
             if v and k not in ("url", "status", "applied_on")}
    if body.jd:
        extra["skills_required"] = apps_mod.skills_in(body.jd)
    when = None
    if body.applied_on:
        try:
            when = date.fromisoformat(body.applied_on[:10])
        except ValueError as exc:
            raise HTTPException(400, "applied_on must look like 2026-12-17") from exc
    with _apps() as con:
        try:
            row = apps_mod.record(con, body.url, body.status, when=when, **extra)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    if body.status != "saved":
        append_status(body.url, row["company"], row["title"],
                      apps_mod.CSV_STATUS.get(body.status, body.status), Paths.status,
                      when=when)
    BUS.publish({"type": "applications_changed"})
    return row


@app.get("/api/applications/export.xlsx")
def export_applications() -> FileResponse:
    with _apps() as con:
        rows = apps_mod.listing(con, sort="applied")
    path = Paths.home / "exports" / f"applications-{date.today().isoformat()}.xlsx"
    apps_mod.export_xlsx(rows, path)
    return FileResponse(path, filename=path.name, media_type=(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))


@app.get("/api/applications/{app_id}")
def application(app_id: int) -> dict[str, Any]:
    with _apps() as con:
        try:
            return apps_mod.get(con, app_id)
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc


@app.patch("/api/applications/{app_id}")
def edit_application(app_id: int, body: dict[str, Any]) -> dict[str, Any]:
    with _apps() as con:
        try:
            before = apps_mod.get(con, app_id)
            row = apps_mod.update(con, app_id, dict(body))
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    if body.get("status") == "saved" and before["status"] != "saved":
        remove_status(row["url"], Paths.status)  # not applied after all
    elif body.get("status") and body["status"] != before["status"]:
        append_status(row["url"], row["company"], row["title"],
                      apps_mod.CSV_STATUS.get(row["status"], row["status"]), Paths.status,
                      notes=str(body.get("note") or ""))
    BUS.publish({"type": "applications_changed"})
    return row


@app.delete("/api/applications/{app_id}")
def delete_application(app_id: int) -> dict[str, Any]:
    with _apps() as con:
        with contextlib.suppress(KeyError):  # Today must stop showing it as applied too
            remove_status(apps_mod.get(con, app_id)["url"], Paths.status)
        apps_mod.delete(con, app_id)
    BUS.publish({"type": "applications_changed"})
    return {"ok": True}


@app.get("/api/numbers")
def numbers() -> dict[str, Any]:
    entries = read_entries(Paths.status)
    w = week_stats(entries, date.today())
    return {"week": asdict(w), "weekly": weekly_counts(entries, date.today())}


@app.get("/api/report")
def reply_report() -> dict[str, Any]:
    """Which sources, resumes and habits lead to tests and interviews."""
    with _apps() as con:
        return apps_mod.report(con)


# ---------------------------------------------------------------- interview prep


@app.get("/api/prep")
def prep_list() -> dict[str, Any]:
    """Applications to prepare for: a test or interview first, then the ones still waiting."""
    from radar import prep

    keys = ("id", "company", "title", "status", "label", "next_action", "next_action_note",
            "applied_on")
    with _apps() as con:
        rows = [r for r in apps_mod.listing(con, status="open") if r["status"] != "saved"]
        con.execute(prep._SCHEMA)
        ticked = dict(con.execute("SELECT app_id, SUM(done) FROM prep GROUP BY app_id").fetchall())
    rows.sort(key=lambda r: ({"interview": 0, "assessment": 1}.get(r["status"], 2),
                             r["next_action"] or "9999"))
    return {"rows": [{**{k: r[k] for k in keys}, "ticked": ticked.get(r["id"]) or 0}
                     for r in rows[:150]]}


@app.get("/api/prep/{app_id}")
def prep_page(app_id: int) -> dict[str, Any]:
    """Everything to get ready for one application (made here, nothing is sent anywhere)."""
    from radar import inbox, prep

    profile = load_profile(Paths.profile)
    with _apps() as con:
        try:
            row = apps_mod.get(con, app_id)
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc
        ticks = prep.saved(con, app_id)
        answers = apps_mod.answers_for(con, app_id)
    mails: list[dict[str, Any]] = []
    if Paths.inbox_db.exists():
        con2 = inbox.connect(Paths.inbox_db)
        try:
            mails = [inbox.row_out(r) for r in con2.execute(
                "SELECT * FROM emails WHERE app_id = ? ORDER BY received DESC LIMIT 5", (app_id,))]
        finally:
            con2.close()
    keep = ("label", "subject", "received", "when_text", "summary", "links", "open_url",
            "ai_summary", "ai_action", "ai_deadline")
    kit = kit_mod.values(kit_mod.load_kit(Paths.data), profile)
    page = prep.build(row, profile, kit, ticks, [{k: m.get(k) for k in keep} for m in mails])
    return {**page, "answers": answers}


class PrepTick(BaseModel):
    item: str  # a question's id, or "notes"
    done: bool | None = None
    note: str | None = None


@app.post("/api/prep/{app_id}")
def prep_save(app_id: int, body: PrepTick) -> dict[str, Any]:
    from radar import prep

    with _apps() as con:
        try:
            apps_mod.get(con, app_id)
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc
        prep.save(con, app_id, body.item, body.done, body.note)
    return {"ok": True}


# ---------------------------------------------------------------- apply kit and resumes


class KitIn(BaseModel):
    answers: dict[str, str] = {}
    bank: list[kit_mod.BankItem] | None = None  # None: keep the learned answers as they are
    cover_letter: str = ""


@app.get("/api/apply/kit")
def get_kit() -> dict[str, Any]:
    k = kit_mod.load_kit(Paths.data)
    return {"questions": [asdict(q) for q in kit_mod.APPLY_QUESTIONS],
            "answers": k.answers, "bank": [b.model_dump() for b in k.bank],
            "cover_letter": k.cover_letter,
            "suggested": kit_mod.prefill(load_profile(Paths.profile))}


@app.post("/api/apply/kit")
def post_kit(body: KitIn) -> dict[str, Any]:
    old = kit_mod.load_kit(Paths.data)
    bank = old.bank if body.bank is None else [b for b in body.bank if b.answer.strip() and b.match]
    k = kit_mod.ApplyKit(answers={k: str(v) for k, v in body.answers.items()}, bank=bank,
                         cover_letter=body.cover_letter)
    kit_mod.save_kit(k, Paths.data)
    return {"ok": True, "updated_at": k.updated_at}


@app.get("/api/apply/fill")
def fill_data() -> dict[str, Any]:
    """Everything the extension needs to fill a form."""
    _env()
    k = kit_mod.load_kit(Paths.data)
    profile = load_profile(Paths.profile)
    vals = kit_mod.values(k, profile)
    return {"values": vals,
            "rules": kit_mod.RULES, "never": kit_mod.NEVER,
            "bank": [b.model_dump() for b in k.bank],
            "ai": ai.is_configured() and home_mod.settings(Paths.home).get("apply_ai", True),
            # kit questions' own wording, for matching forms that word a question differently
            "labels": [{"key": q.id, "label": q.label} for q in kit_mod.APPLY_QUESTIONS
                       if q.id not in kit_mod.ENTRY_ONLY],
            # blocks for a form's Education / Experience sections (pressing their "+ Add")
            "entries": kit_mod.entries(vals, profile)}


# ---- Apply from the app: the extension fills the page you open from Job Radar

INTENTS: list[dict[str, Any]] = []
EXTENSION: dict[str, Any] = {"last_seen": None, "version": ""}
INTENT_MINUTES = 45


def _host(url: str) -> str:
    from urllib.parse import urlsplit

    h = urlsplit(url or "").netloc.lower().split("@")[-1].split(":")[0]
    return h[4:] if h.startswith("www.") else h


class IntentIn(BaseModel):
    url: str
    job_id: int | None = None
    app_id: int | None = None
    company: str = ""
    title: str = ""
    tailored: bool = False  # attach a resume PDF made for this job
    queue: bool = False  # after the thank-you page, open the next job from Today
    view: dict[str, Any] | None = None  # the filters on the Today page: the queue keeps to them


OPENED: dict[int, datetime] = {}  # job id -> when Apply was pressed, for this day's work
OPENED_HOURS = 12
QUEUE_VIEW: dict[str, Any] = {}


def _opened_ids() -> set[int]:
    since = datetime.now(UTC) - timedelta(hours=OPENED_HOURS)
    return {k for k, t in OPENED.items() if t >= since}


@app.post("/api/apply/intent")
def apply_intent(body: IntentIn) -> dict[str, Any]:
    """You pressed Apply in Job Radar: the extension fills that page when it opens."""
    now = datetime.now(UTC)
    INTENTS[:] = [i for i in INTENTS if (now - i["created"]).total_seconds() < INTENT_MINUTES * 60]
    if body.job_id:
        OPENED[body.job_id] = now
    if body.view:
        QUEUE_VIEW.clear()
        QUEUE_VIEW.update({k: body.view[k] for k in ("hours", "include_interns", "near_only")
                           if k in body.view})
    resume = None
    with contextlib.suppress(Exception):
        details = _job_details(body.job_id, body.company)
        sug = kit_mod.suggest_resume(body.company, details.get("jd", ""), Paths.data)
        resume = (sug.get("resume") or {}).get("id")
    if body.tailored and body.job_id:
        resume = f"tailored:{body.job_id}"
    INTENTS.append({"url": body.url, "hosts": {_host(body.url)}, "created": now,
                    "claimed": False, "job_id": body.job_id, "app_id": body.app_id,
                    "company": body.company, "title": body.title, "resume_id": resume,
                    "queue": body.queue})
    seen = EXTENSION["last_seen"]
    ok = bool(seen and (now - seen).total_seconds() < 7 * 86400)
    return {"ok": True, "extension": ok, "prior": _prior(body.company, body.title, body.url)}


def _prior(company: str, title: str, url: str = "") -> list[dict[str, Any]]:
    from radar.applyplus import prior_applications
    from radar.tracking import canonical_url

    if not company:
        return []
    with contextlib.suppress(Exception), _apps() as con:
        return prior_applications(con, company, title, exclude_url_key=canonical_url(url))
    return []


@app.get("/api/apply/intent")
def find_intent(url: str, version: str = "") -> dict[str, Any]:
    """Asked by the extension when a page finishes loading. Only local, never sent out."""
    now = datetime.now(UTC)
    EXTENSION.update(last_seen=now, version=version or EXTENSION["version"])
    h = _host(url)
    live = [i for i in INTENTS if (now - i["created"]).total_seconds() < INTENT_MINUTES * 60]
    # the exact page first: in a bulk queue several tabs can be on the same ATS host
    hit = next((i for i in reversed(live) if i["url"].split("#")[0] == url.split("#")[0]), None)
    hit = hit or next((i for i in reversed(live) if not i["claimed"] and h in i["hosts"]), None)
    hit = hit or next((i for i in reversed(live) if h in i["hosts"]), None)
    if hit is None:  # first page after a redirect (job board -> company careers site)
        hit = next((i for i in reversed(live) if not i["claimed"]
                    and (now - i["created"]).total_seconds() < 180), None)
        if hit:
            hit["hosts"].add(h)
    if hit is None:
        return {"intent": None}
    hit["claimed"] = True
    return {"intent": {k: hit.get(k) for k in ("url", "job_id", "app_id", "company", "title",
                                               "resume_id", "queue")}}


@app.get("/api/apply/extension")
def extension_state() -> dict[str, Any]:
    seen = EXTENSION["last_seen"]
    return {"last_seen": seen.isoformat() if seen else None, "version": EXTENSION["version"]}


class LearnItem(BaseModel):
    question: str
    answer: str
    site: str = ""
    field: str = ""
    kind: str = "text"
    source: str = "typed"  # typed | corrected | picked | kept (an AI answer you submitted)


class LearnIn(BaseModel):
    items: list[LearnItem]


_ID_LIKE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b|\b[A-Z]{5}\d{4}[A-Z]\b")


def _norm_q(text: str) -> str:
    return " ".join(re.sub(r"[*:]", " ", text.lower()).split())[:160]


@app.post("/api/apply/learn")
def learn(body: LearnIn) -> dict[str, Any]:
    """Answers you typed, corrected or picked on a form, saved so next time they fill by
    themselves. A correction is kept for that site only; a new answer is used everywhere."""
    added, updated = _learn(body.items[:40])
    return {"added": added, "updated": updated}


_YOURS = {"typed", "corrected", "picked", "manual"}  # answers you gave yourself


def _learn(items: list[LearnItem]) -> tuple[int, int]:
    k = kit_mod.load_kit(Paths.data)
    never = [re.compile(p, re.I) for p in kit_mod.NEVER]
    now = datetime.now().isoformat(timespec="seconds")
    added = updated = 0
    for it in items:
        q = _norm_q(it.question)
        a = it.answer.strip()[:2000]
        if len(q) < 3 or not a or any(n.search(q) for n in never):
            continue
        if re.fullmatch(r"[\d\s+()-]{8,}", a) or _ID_LIKE.search(a):
            continue  # looks like an ID, phone or card number: never stored
        site = it.site.lower().removeprefix("www.")[:120] if it.source == "corrected" else ""
        old = next((b for b in k.bank if b.site == site
                    and (q in [m.lower() for m in b.match]
                         or (site and it.field and b.field == it.field))), None)
        if old:
            if it.source == "kept" and old.source in _YOURS:
                continue  # an AI answer never replaces one you gave yourself
            if old.answer != a or old.source != it.source:
                old.answer, old.source, old.updated_at = a, it.source, now
                old.kind = it.kind or old.kind
                updated += 1
        else:
            k.bank.append(kit_mod.BankItem(
                match=[q], answer=a, id=uuid.uuid4().hex[:10], site=site,
                field=it.field[:120] if site else "", kind=it.kind, source=it.source,
                created_at=now, updated_at=now))
            added += 1
    if added or updated:
        kit_mod.save_kit(k, Paths.data)
        BUS.publish({"type": "learned", "added": added, "updated": updated})
    return added, updated


def _keep_ai_answers(answers: list[dict[str, str]], company: str, title: str) -> int:
    """AI answers you submitted without changing them become your learned answers ("kept"),
    so the next form fills them by itself, without asking the AI again. The company's name and
    the role become {company} / {title}, so they fit the next company."""
    items = []
    for x in answers[:150]:
        if x.get("how") != "ai":
            continue
        a, q = str(x.get("a") or ""), str(x.get("q") or "")
        for name, ph in ((company.strip(), "{company}"), (title.strip(), "{title}")):
            if len(name) >= 3:
                a = re.sub(re.escape(name), ph, a, flags=re.I)
        # "Why do you want to join Acme?" is learned as "why do you want to join": any company
        if len(company.strip()) >= 3:
            left = re.sub(re.escape(company.strip()), " ", q, flags=re.I)
            left = re.sub(r"\s+", " ", left).strip().rstrip(" ?.!,")
            if left != q.strip() and len(left) >= 8:
                q = left
        items.append(LearnItem(question=q, answer=a, source="kept", kind="text"))
    return _learn(items)[0] if items else 0


class UsedIn(BaseModel):
    ids: list[str]


@app.post("/api/apply/used")
def used(body: UsedIn) -> dict[str, Any]:
    k = kit_mod.load_kit(Paths.data)
    now = datetime.now().isoformat(timespec="seconds")
    n = 0
    for b in k.bank:
        if b.id in body.ids:
            b.uses, b.last_used, n = b.uses + 1, now, n + 1
    if n:
        kit_mod.save_kit(k, Paths.data)
    return {"ok": True, "counted": n}


@app.get("/api/apply/learned")
def learned_list() -> dict[str, Any]:
    k = kit_mod.load_kit(Paths.data)
    rows = sorted(k.bank, key=lambda b: (b.updated_at or b.created_at or ""), reverse=True)
    return {"rows": [b.model_dump() for b in rows],
            "counts": {s: sum(1 for b in k.bank if b.source == s)
                       for s in ("typed", "corrected", "picked", "kept", "manual")}}


class LearnedIn(BaseModel):
    match: list[str] | None = None
    answer: str | None = None
    site: str | None = None


@app.post("/api/apply/learned")
def learned_add(body: LearnedIn) -> dict[str, Any]:
    if not body.answer or not body.match:
        raise HTTPException(400, "question words and an answer are needed")
    k = kit_mod.load_kit(Paths.data)
    now = datetime.now().isoformat(timespec="seconds")
    item = kit_mod.BankItem(match=[_norm_q(m) for m in body.match if m.strip()],
                            answer=body.answer.strip(), id=uuid.uuid4().hex[:10],
                            site=(body.site or "").lower().strip(), source="manual",
                            created_at=now, updated_at=now)
    k.bank.insert(0, item)
    kit_mod.save_kit(k, Paths.data)
    return item.model_dump()


@app.patch("/api/apply/learned/{item_id}")
def learned_edit(item_id: str, body: LearnedIn) -> dict[str, Any]:
    k = kit_mod.load_kit(Paths.data)
    b = next((x for x in k.bank if x.id == item_id), None)
    if b is None:
        raise HTTPException(404, "not found")
    if body.match is not None:
        b.match = [_norm_q(m) for m in body.match if m.strip()] or b.match
    if body.answer is not None and body.answer.strip():
        b.answer = body.answer.strip()
    if body.site is not None:
        b.site = body.site.lower().strip()
    b.updated_at = datetime.now().isoformat(timespec="seconds")
    kit_mod.save_kit(k, Paths.data)
    return b.model_dump()


@app.delete("/api/apply/learned/{item_id}")
def learned_delete(item_id: str) -> dict[str, Any]:
    k = kit_mod.load_kit(Paths.data)
    k.bank = [x for x in k.bank if x.id != item_id]
    kit_mod.save_kit(k, Paths.data)
    return {"ok": True}


class DraftIn(BaseModel):
    questions: list[str]
    company: str = ""
    title: str = ""
    page_text: str = ""


@app.post("/api/apply/draft")
def draft(body: DraftIn) -> dict[str, Any]:
    _env()
    try:
        d = kit_mod.draft_answers(body.questions, body.company, body.title, body.page_text,
                                  load_profile(Paths.profile))
    except ai.AIUnavailable as exc:
        raise HTTPException(503, f"AI not available: {str(exc)[:200]}") from exc
    return d.model_dump()


class AIFillQ(BaseModel):
    id: str
    q: str
    kind: str = "text"  # text | long | select | radio | checkbox | combo
    options: list[str] = []
    required: bool = False
    max: int = 0


class AIFillIn(BaseModel):
    questions: list[AIFillQ]
    company: str = ""
    title: str = ""
    page_text: str = ""
    site: str = ""


@app.post("/api/apply/ai-fill")
def apply_ai_fill(body: AIFillIn) -> dict[str, Any]:
    """The questions autofill left empty: your own answer when the AI finds that a kit or
    learned question asks the same, a choice from your skills, or a short draft for open
    questions. Facts about you that are not known stay for you (see radar/aifill.py)."""
    from radar import aifill

    _env()
    if not ai.is_configured():
        return {"answers": [], "asked": 0, "error": "AI is off (no OpenRouter key)"}
    if not home_mod.settings(Paths.home).get("apply_ai", True):
        return {"answers": [], "asked": 0, "error": "AI on forms is turned off in Settings"}
    k = kit_mod.load_kit(Paths.data)
    profile = load_profile(Paths.profile)
    vals = kit_mod.values(k, profile)
    try:
        return aifill.answer([q.model_dump() for q in body.questions], body.company, body.title,
                             body.page_text, _host(body.site) or body.site, k, vals, profile)
    except ai.AIUnavailable as exc:
        return {"answers": [], "asked": 0, "error": f"AI not available: {str(exc)[:160]}"}


# ---------------------------------------------------------------- apply helpers (v6.20)


class SubmittedIn(BaseModel):
    url: str  # the job link Apply opened (the intent's url)
    page_url: str = ""
    job_id: int | None = None
    company: str = ""
    title: str = ""
    answers: list[dict[str, str]] = []
    confirmed: bool = False  # True: the thank-you page was seen; False: Submit was only pressed


@app.post("/api/apply/submitted")
def apply_submitted(body: SubmittedIn) -> dict[str, Any]:
    """The extension saw you press Submit (answers are kept) or the thank-you page (marked
    applied). Only for pages you opened with Apply in Job Radar."""
    if body.confirmed:
        row = set_status(StatusIn(url=body.url, company=body.company, title=body.title,
                                  status="applied", job_id=body.job_id,
                                  note="Thank-you page seen by the extension"))
    else:
        details = _job_details(body.job_id, body.company)
        details.setdefault("company", body.company)
        details.setdefault("title", body.title)
        with _apps() as con:
            row = apps_mod.record(con, body.url, "saved", **details)
    n = 0
    if body.answers:
        with _apps() as con:
            n = apps_mod.save_answers(con, row["id"], body.answers, body.page_url)
        _keep_ai_answers(body.answers, row["company"], row["title"])
    BUS.publish({"type": "applications_changed"})
    return {"ok": True, "app_id": row["id"], "status": row["status"], "answers_saved": n}


# ---------------------------------------------------------------- any-site tracking (v6.23)


class TrackIn(BaseModel):
    """A job you applied to on any site, read from the page by the extension."""
    url: str  # the job's own page (where the details were read)
    page_url: str = ""  # the page where Submit was pressed / the thank-you page
    company: str = ""
    title: str = ""
    location: str = ""
    salary: str = ""
    experience: str = ""
    work_mode: str = ""
    jd: str = ""
    site: str = ""  # e.g. "LinkedIn", "Naukri", "careers.acme.com"
    posted: str = ""
    confirmed: bool = True  # False: Submit was pressed but no thank-you page was seen
    answers: list[dict[str, str]] = []
    resume_file: str = ""  # the file name the form had attached


def _job_id_for(url: str) -> int | None:
    """The same job in your Job Radar search, if it is there (by link)."""
    from radar.tracking import canonical_url

    if not url or not Paths.jobs_db.exists():
        return None
    key = canonical_url(url)
    with contextlib.suppress(Exception), Store(Paths.jobs_db) as store:
        for r in store.db.execute("SELECT id FROM jobs WHERE url = ? OR apply_url = ? "
                                   "OR url = ? OR apply_url = ?", (url, url, key, key)):
            return int(r["id"])
    return None


def _profile_skills() -> list[str]:
    prof = load_profile(Paths.profile)
    return [s.lower() for s in (prof.career.skills.all() if prof else [])]


def _resume_skills(name: str) -> list[str]:
    """Skills in the resume you sent, by its name in your Apply kit or the file name the form
    showed (read from the PDF/DOCX once, then cached)."""
    from radar import appclean

    if not name:
        return []
    key = re.sub(r"[^a-z0-9]", "", Path(name).stem.lower())
    with contextlib.suppress(Exception):
        idx = kit_mod.load_resumes(Paths.data)
        for r in idx.resumes:
            names = {re.sub(r"[^a-z0-9]", "", x.lower()) for x in (r.name, Path(r.filename).stem)}
            if key and (key in names or any(key in n or n in key for n in names if len(n) > 3)):
                return appclean.resume_skills(kit_mod.resume_dir(Paths.data) / r.filename)
    return []


def _resume_name(file_name: str) -> str:
    """The Apply kit name of the resume a form had attached (or the file name itself)."""
    if not file_name:
        return ""
    key = re.sub(r"[^a-z0-9]", "", Path(file_name).stem.lower())
    with contextlib.suppress(Exception):
        for r in kit_mod.load_resumes(Paths.data).resumes:
            if re.sub(r"[^a-z0-9]", "", Path(r.filename).stem.lower()) == key:
                return r.name
    return file_name[:120]


def _skill_fields(details: dict[str, Any], answers: list[dict[str, str]]) -> dict[str, Any]:
    """skills_required / _resume / _form / _matched for one application."""
    jd = details.get("jd") or ""
    need = details.get("skills_required") or (
        apps_mod.skills_in(f"{details.get('title', '')}\n{jd}") if jd else [])
    form_text = " \n".join(f"{a.get('q', '')}: {a.get('a', '')}" for a in answers or [])
    form = apps_mod.skills_in(form_text) if form_text else []
    res = _resume_skills(details.get("resume") or "")
    have = set(_profile_skills()) | set(form) | set(res)
    return {"skills_required": need, "skills_form": form, "skills_resume": res,
            "skills_matched": [s for s in need if s in have]}


@app.post("/api/apply/track")
def apply_track(body: TrackIn) -> dict[str, Any]:
    """Saves an application the extension saw you submit on any job site (LinkedIn, Naukri,
    Indeed, company career pages...). Only what the page showed; nothing is sent out.
    Titles, companies and places are cleaned (no links, cookie text or server names) and the
    skills the job asks for are compared with your resume and what you typed on the form."""
    from radar import appclean

    url = body.url or body.page_url
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "a job link is needed")
    job_id = _job_id_for(url)
    details: dict[str, Any] = {}
    if job_id:
        details = _job_details(job_id, body.company)
    for k in ("company", "title", "location", "salary", "experience", "work_mode", "jd",
              "posted"):
        v = (getattr(body, k) or "").strip()
        if v and not details.get(k):
            details[k] = v[:30000] if k == "jd" else v[:300]
    if not details.get("company") and not details.get("title"):
        raise HTTPException(400, "could not read the job title or company from the page")
    details = appclean.tidy(details, url)
    if not details.get("company") and not details.get("title"):
        raise HTTPException(400, "could not read the job title or company from the page")
    if not details.get("salary") and body.jd:
        details["salary"] = apps_mod.salary_in(body.jd)
    if body.site:
        details["source"] = details.get("source") or body.site
    if body.resume_file:
        details["resume"] = _resume_name(body.resume_file)
    else:
        with contextlib.suppress(Exception):  # which resume you probably sent
            sug = kit_mod.suggest_resume(details.get("company", ""), details.get("jd", ""),
                                         Paths.data)
            if sug.get("resume"):
                details.setdefault("resume", sug["resume"]["name"])
    details.update(_skill_fields(details, body.answers))
    note = (f"Saved by the extension on {body.site or _host(url)}"
            + ("" if body.confirmed else " (Submit pressed, no thank-you page seen: please check)"))
    with _apps() as con:
        before = apps_mod.find(con, url)
        try:
            row = apps_mod.record(con, url, "applied", note, **details)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        n = (apps_mod.save_answers(con, row["id"], body.answers, body.page_url)
             if body.answers else 0)
    if body.answers:
        _keep_ai_answers(body.answers, row["company"], row["title"])
    if not before or before["status"] != "applied":
        append_status(url, row["company"], row["title"],
                      apps_mod.CSV_STATUS.get("applied", "applied"), Paths.status, notes=note)
    BUS.publish({"type": "applications_changed"})
    return {"ok": True, "app_id": row["id"], "company": row["company"], "title": row["title"],
            "created": before is None, "before": before["status"] if before else None,
            "already": bool(before and before["status"] == "applied"), "answers_saved": n,
            "match_pct": row.get("match_pct"),
            "missing": [row["skill_labels"].get(x, x) for x in row.get("skills_missing", [])[:6]]}


@app.post("/api/applications/repair")
def repair_applications() -> dict[str, Any]:
    """Tidy every saved application again (titles, companies, places, skills)."""
    with _apps() as con:
        n = apps_mod.repair(con, _profile_skills(), _resume_skills)
    BUS.publish({"type": "applications_changed"})
    return {"ok": True, "changed": n}


class UndoIn(BaseModel):
    app_id: int
    created: bool = False
    before: str | None = None


@app.post("/api/apply/track/undo")
def apply_track_undo(body: UndoIn) -> dict[str, Any]:
    """'Undo' on the extension's "Saved to Job Radar" note: removes it, or puts back the
    status it had before."""
    with _apps() as con:
        try:
            row = apps_mod.get(con, body.app_id)
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc
        if body.created:
            apps_mod.delete(con, body.app_id)
            remove_status(row["url"], Paths.status)
        elif body.before and body.before != row["status"] and body.before in apps_mod.STATUSES:
            apps_mod.record(con, row["url"], body.before, "Undo: not applied")
            if body.before == "saved":
                remove_status(row["url"], Paths.status)
            else:
                append_status(row["url"], row["company"], row["title"],
                              apps_mod.CSV_STATUS.get(body.before, body.before), Paths.status,
                              notes="Undo: not applied")
    BUS.publish({"type": "applications_changed"})
    return {"ok": True}


class NextIn(BaseModel):
    hours: int = 24
    include_interns: bool = False
    near_only: bool = False
    skip_ids: list[int] = []
    count: int = 1


@app.post("/api/apply/next")
def apply_next(body: NextIn) -> dict[str, Any]:
    """The next jobs from Today for the queue: not applied to, not already open in another tab,
    with a page of their own, under the filters you chose on the Today page."""
    base = {"hours": body.hours, "include_interns": body.include_interns,
            "near_only": body.near_only}
    t = today_list(TodayIn(**{**base, **QUEUE_VIEW}))
    skip = set(body.skip_ids) | _opened_ids()
    out = [h for h in t["hits"] if not h["applied"] and h["id"] not in skip
           and h["apply_kind"] != "manual" and h["direct"]]
    return {"jobs": out[:max(1, min(body.count, 10))], "left": len(out)}


@app.get("/api/apply/prior")
def apply_prior(company: str, title: str = "", url: str = "") -> dict[str, Any]:
    return {"prior": _prior(company, title, url)}


def _job_text(job_id: int | None, company: str = "", title: str = "") -> tuple[str, str, str]:
    if job_id and Paths.jobs_db.exists():
        with Store(Paths.jobs_db) as store:
            j = store.get(job_id)
        if j:
            return j.company, j.title, j.description or ""
    return company, title, ""


class LetterIn(BaseModel):
    job_id: int | None = None
    company: str = ""
    title: str = ""
    jd: str = ""


@app.post("/api/apply/letter")
def apply_letter(body: LetterIn) -> dict[str, Any]:
    """A cover letter, a 'why this company' and an 'about your project' answer for one job."""
    from radar.applyplus import letter

    _env()
    p = _need_profile()
    company, title, jd = _job_text(body.job_id, body.company, body.title)
    return letter(p, company or body.company, title or body.title, body.jd or jd)


@app.get("/api/apply/resume")
def tailored_resume_info(job_id: int) -> dict[str, Any]:
    from radar.applyplus import tailored_content

    p = _need_profile()
    company, title, jd = _job_text(job_id)
    return {"company": company, "title": title, **tailored_content(p, jd, title)}


@app.get("/api/apply/resume.pdf")
def tailored_resume_pdf(job_id: int) -> Any:
    from fastapi.responses import Response

    from radar.applyplus import resume_pdf, tailored_content

    p = _need_profile()
    company, title, jd = _job_text(job_id)
    pdf = resume_pdf(tailored_content(p, jd, title))
    safe = re.sub(r"[^A-Za-z0-9]+", "_", f"{p.contact.full_name or 'Resume'}_{company}")[:60]
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{safe}.pdf"'})


class EmailIn(BaseModel):
    text: str
    sender: str = ""
    app_id: int | None = None  # you picked the application yourself
    save: bool = False


@app.post("/api/applications/email")
def application_email(body: EmailIn) -> dict[str, Any]:
    """Paste an email you got from a company: Job Radar says what it means and, if you say
    so, moves that application to the new status. Nothing is sent anywhere."""
    from radar.applyplus import email_status, match_application

    status = email_status(body.text)
    with _apps() as con:
        rows = apps_mod.listing(con, "", "", "updated")
        match = (next((r for r in rows if r["id"] == body.app_id), None) if body.app_id
                 else match_application(rows, body.text, body.sender))
        saved = None
        if body.save and status and match:
            note = "From an email: " + re.sub(r"\s+", " ", body.text)[:200]
            saved = apps_mod.record(con, match["url"], status, note)
    if saved:
        BUS.publish({"type": "applications_changed"})
    return {"status": status, "label": apps_mod.LABELS.get(status or "", ""),
            "match": {k: match[k] for k in ("id", "company", "title", "status")} if match else None,
            "saved": bool(saved)}


@app.get("/api/applications/email/scan")
def application_email_scan(days: int = 14) -> dict[str, Any]:
    """Optional: replies found in your Gmail (only if you ever add a Gmail app password)."""
    from radar.applyplus import gmail_replies

    _env()
    with _apps() as con:
        rows = apps_mod.listing(con, "", "open", "updated")
    return gmail_replies(rows, max(1, min(days, 60)))


# ---------------------------------------------------------------- job emails (inbox)


@app.get("/api/inbox")
def inbox_list(view: str = "important", q: str = "", days: int = 30,
               account: str = "") -> dict[str, Any]:
    """Important job emails found in your mailbox: shortlisted, interviews, tests, offers,
    recruiter messages, government updates and new openings. Read-only, all on this PC."""
    from radar import inbox

    _env()
    con = inbox.connect(Paths.inbox_db)
    try:
        items = inbox.listing(con, view, max(1, min(days, 365)), q.strip(), account.strip())
        c = inbox.counts(con, max(1, min(days, 365)))
    finally:
        con.close()
    user, _, host, _ = inbox.mail_settings()
    t = TASKS.get("inbox_scan")
    accs = [{"slot": a.slot, "address": a.user, "has_password": bool(a.password),
             "last": c["accounts"].get(a.user.lower())} for a in inbox.accounts()]
    return {"configured": inbox.is_configured(), "address": user, "host": host,
            "ai_on": ai.is_configured() and home_mod.settings(Paths.home).get("inbox_ai", True),
            "accounts": accs, "items": items, "counts": c, "running": bool(t and t.running),
            "categories": {k: v[0] for k, v in inbox.CATEGORIES.items()}}


@app.get("/api/inbox/summary")
def inbox_summary() -> dict[str, Any]:
    """Small numbers for the sidebar badge and the Today banner."""
    from radar import inbox

    if not Paths.inbox_db.exists():
        return {"important": 0, "unseen_important": 0, "top": [], "recent": []}
    con = inbox.connect(Paths.inbox_db)
    try:
        c = inbox.counts(con, 14)
        top = inbox.listing(con, "important", 14)[:12]
    finally:
        con.close()
    keys = ("msgid", "label", "company", "subject", "received", "category", "account", "seen",
            "open_url", "when_text", "urgent", "ai_summary", "ai_action", "ai_deadline")
    return {"important": c["important"], "unseen_important": c["unseen_important"],
            "urgent": c["by_category"].get("urgent", 0),
            "top": [{k: r[k] for k in keys} for r in top[:3]],
            "recent": [{k: r[k] for k in keys} for r in top]}


class MailAccountIn(BaseModel):
    address: str
    password: str = ""


@app.get("/api/inbox/accounts")
def inbox_accounts() -> dict[str, Any]:
    from radar import inbox

    _env()
    return {"max": envfile.MAIL_SLOTS,
            "accounts": [{"slot": a.slot, "address": a.user, "has_password": bool(a.password)}
                         for a in inbox.accounts()]}


@app.post("/api/inbox/accounts")
def inbox_add_account(body: MailAccountIn) -> dict[str, Any]:
    """Add a mailbox (or a new app password for one already added). Saved only in the
    data-home .env on this PC; the password is never sent back to the page."""
    from radar import inbox

    _env()
    addr = body.address.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", addr, re.I):
        raise HTTPException(400, "That does not look like an email address.")
    pw = body.password.replace(" ", "").strip()
    if len(pw) < 12:
        raise HTTPException(400, "Paste the 16-letter app password from Google (not your "
                                 "normal password).")
    accs = inbox.accounts()
    same = next((a for a in accs if a.user.lower() == addr.lower()), None)
    used = {a.slot for a in accs}
    slot = same.slot if same else next((n for n in range(1, envfile.MAIL_SLOTS + 1)
                                        if n not in used), None)
    if slot is None:
        raise HTTPException(400, f"Up to {envfile.MAIL_SLOTS} mailboxes. Remove one first.")
    sfx = "" if slot == 1 else f"_{slot}"
    envfile.save_values(Paths.home, {f"GMAIL_ADDRESS{sfx}": addr,
                                     f"GMAIL_APP_PASSWORD{sfx}": pw})
    _task("inbox_scan").start()
    return {"ok": True, "slot": slot}


@app.delete("/api/inbox/accounts/{slot}")
def inbox_remove_account(slot: int) -> dict[str, Any]:
    """Stop reading a mailbox. Emails already found from it stay until you mark them done."""
    if not 1 <= slot <= envfile.MAIL_SLOTS:
        raise HTTPException(404, "no such mailbox")
    sfx = "" if slot == 1 else f"_{slot}"
    envfile.save_values(Paths.home, {f"GMAIL_ADDRESS{sfx}": "", f"GMAIL_APP_PASSWORD{sfx}": ""})
    return {"ok": True}


class InboxMark(BaseModel):
    msgids: list[str]
    seen: bool | None = None
    done: bool | None = None


@app.post("/api/inbox/mark")
def inbox_mark(body: InboxMark) -> dict[str, Any]:
    from radar import inbox

    con = inbox.connect(Paths.inbox_db)
    try:
        for mid in body.msgids[:500]:
            if body.seen is not None:
                con.execute("UPDATE emails SET seen = ? WHERE msgid = ?", (int(body.seen), mid))
            if body.done is not None:
                con.execute("UPDATE emails SET done = ?, seen = 1 WHERE msgid = ?",
                            (int(body.done), mid))
        con.commit()
    finally:
        con.close()
    BUS.publish({"type": "inbox_changed"})
    return {"ok": True}


class InboxApply(BaseModel):
    msgid: str


@app.post("/api/inbox/update-application")
def inbox_update_application(body: InboxApply) -> dict[str, Any]:
    """Move the matching application to what this email says (interview, test, offer...)."""
    from radar import inbox

    con = inbox.connect(Paths.inbox_db)
    try:
        r = con.execute("SELECT * FROM emails WHERE msgid = ?", (body.msgid,)).fetchone()
        if r is None:
            raise HTTPException(404, "email not found")
        row = inbox.row_out(r)
        status = inbox.APP_STATUS.get(row["category"])
        if not (status and row.get("app_id")):
            raise HTTPException(400, "This email is not linked to one of your applications.")
        with _apps() as acon:
            app_row = apps_mod.get(acon, row["app_id"])
            saved = apps_mod.record(acon, app_row["url"], status,
                                    f"From an email: {row['subject']}"[:250])
        con.execute("UPDATE emails SET app_status = ? WHERE msgid = ?", (status, body.msgid))
        con.commit()
    finally:
        con.close()
    BUS.publish({"type": "applications_changed"})
    return {"ok": True, "status": status, "label": apps_mod.LABELS.get(status, status),
            "app_id": saved["id"]}


@app.get("/api/applications/{app_id}/followup")
def application_followup(app_id: int, kind: str = "followup") -> dict[str, Any]:
    """A follow-up or referral message for you to copy and send yourself."""
    from radar.applyplus import followup_text

    with _apps() as con:
        try:
            row = apps_mod.get(con, app_id)
        except KeyError as exc:
            raise HTTPException(404, "not found") from exc
    return {"text": followup_text(row, load_profile(Paths.profile),
                                  "referral" if kind == "referral" else "followup")}


@app.get("/api/applications/{app_id}/answers")
def application_answers(app_id: int) -> dict[str, Any]:
    with _apps() as con:
        return {"answers": apps_mod.answers_for(con, app_id)}


@app.get("/api/answers/search")
def answers_search(q: str = "") -> dict[str, Any]:
    """What you answered on earlier applications (to copy into a new form)."""
    with _apps() as con:
        return {"answers": apps_mod.search_answers(con, q)}


@app.get("/api/resumes")
def resumes() -> dict[str, Any]:
    return kit_mod.load_resumes(Paths.data).model_dump()


class ResumeIn(BaseModel):
    name: str
    filename: str
    data: str  # base64
    keywords: list[str] = []


@app.post("/api/resumes")
def add_resume(body: ResumeIn) -> dict[str, Any]:
    try:
        return kit_mod.add_resume(body.name, body.filename, body.data, body.keywords,
                                  Paths.data).model_dump()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class ResumeEdit(BaseModel):
    name: str | None = None
    keywords: list[str] | None = None
    default: bool | None = None


@app.patch("/api/resumes/{rid}")
def edit_resume(rid: str, body: ResumeEdit) -> dict[str, Any]:
    idx = kit_mod.load_resumes(Paths.data)
    r = next((x for x in idx.resumes if x.id == rid), None)
    if not r:
        raise HTTPException(404, "resume not found")
    if body.name is not None:
        r.name = body.name.strip() or r.name
    if body.keywords is not None:
        r.keywords = [k.strip().lower() for k in body.keywords if k.strip()]
    if body.default:
        for x in idx.resumes:
            x.default = x.id == rid
    kit_mod.save_resumes(idx, Paths.data)
    return r.model_dump()


@app.delete("/api/resumes/{rid}")
def delete_resume(rid: str) -> dict[str, Any]:
    idx = kit_mod.load_resumes(Paths.data)
    r = next((x for x in idx.resumes if x.id == rid), None)
    if not r:
        raise HTTPException(404, "resume not found")
    idx.resumes = [x for x in idx.resumes if x.id != rid]
    idx.by_company = {k: v for k, v in idx.by_company.items() if v != rid}
    (kit_mod.resume_dir(Paths.data) / r.filename).unlink(missing_ok=True)
    kit_mod.save_resumes(idx, Paths.data)
    return {"ok": True}


@app.get("/api/resumes/{rid}/file")
def resume_download(rid: str) -> FileResponse:
    try:
        r, path = kit_mod.resume_file(rid, Paths.data)
    except KeyError as exc:
        raise HTTPException(404, "resume not found") from exc
    if not path.exists():
        raise HTTPException(404, "file missing")
    return FileResponse(path, filename=r.filename)


class SuggestIn(BaseModel):
    company: str = ""
    text: str = ""


@app.post("/api/resumes/suggest")
def suggest(body: SuggestIn) -> dict[str, Any]:
    return kit_mod.suggest_resume(body.company, body.text, Paths.data)


class RememberIn(BaseModel):
    company: str
    id: str


@app.post("/api/resumes/remember")
def remember(body: RememberIn) -> dict[str, Any]:
    kit_mod.remember_resume(body.company, body.id, Paths.data)
    return {"ok": True}


# ---------------------------------------------------------------- AI setup check


@app.get("/api/ai/status")
def ai_status() -> dict[str, Any]:
    d = envfile.diagnose(Paths.root, data_home=Paths.home)
    d["models"] = ai.models()
    d["model_setting"] = os.environ.get("OPENROUTER_MODELS", "")
    return d


class KeyIn(BaseModel):
    key: str
    models: str | None = None


@app.get("/api/sources/keys")
def source_keys() -> dict[str, Any]:
    """Which job-source keys are set (values never returned, only a short hint)."""
    from radar import quota

    _env()
    out = {}
    for k in envfile.SOURCE_KEYS:
        v = os.environ.get(k, "").strip()
        out[k] = {"set": bool(v), "hint": (v[:3] + "…" + v[-2:]) if len(v) > 8 and "PASSWORD" not in k else ("set" if v else "")}
    used = {n: quota.remaining(n, 10**6) for n in ("brave", "jsearch", "adzuna")}
    return {"keys": out, "used_today": {n: 10**6 - left for n, left in used.items()}}


class SourceKeysIn(BaseModel):
    values: dict[str, str]


@app.post("/api/sources/keys")
def save_source_keys(body: SourceKeysIn) -> dict[str, Any]:
    try:
        path = envfile.save_values(Paths.home, body.values)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "file": str(path)}


@app.post("/api/ai/key")
def ai_key(body: KeyIn) -> dict[str, Any]:
    """Save the key from the Settings page into the data home .env (never sent anywhere else)."""
    try:
        path = envfile.save_key(Paths.home, body.key, body.models)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "file": str(path)}


@app.post("/api/ai/test")
def ai_test() -> dict[str, Any]:
    """Check the key with OpenRouter, then make one tiny call. Uses one free request."""
    d = envfile.diagnose(Paths.root, data_home=Paths.home)
    if not d["key_found"]:
        return {"ok": False, "step": "key", "message": "No key found. " + " ".join(d["problems"])}
    return ai.self_test()


# ---------------------------------------------------------------- dashboard


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    """Everything the Dashboard page shows, in one call."""
    out: dict[str, Any] = {"has_profile": Paths.profile.exists(), "jobs": {}, "top": [],
                           "govt": {}, "closing": [], "apps": {}, "follow_ups": []}
    errors: list[str] = []
    out["errors"] = errors
    try:
        _dash_jobs(out)
    except Exception as exc:  # noqa: BLE001 - show the rest of the dashboard anyway
        errors.append(f"jobs: {exc}")
    try:
        _dash_govt(out)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"government: {exc}")
    try:
        entries = read_entries(Paths.status)
        out["apps"] = asdict(week_stats(entries, date.today()))
        today = date.today().isoformat()
        with _apps() as con:
            due = [a for a in apps_mod.listing(con, status="open", sort="next")
                   if a["next_action"] and a["next_action"] <= today]
        out["follow_ups"] = [{"url": a["url"], "title": a["title"], "company": a["company"],
                              "date": (a["applied_on"] or "")[:10],
                              "note": a["next_action_note"]} for a in due[:8]]
    except Exception as exc:  # noqa: BLE001
        errors.append(f"applications: {exc}")
    return out


def _dash_jobs(out: dict[str, Any]) -> None:
    if Paths.jobs_db.exists():
        with Store(Paths.jobs_db) as store:
            recent = store.recent(days=30)
            row = store.db.execute("SELECT MAX(started_at) FROM runs").fetchone()
        # Counts use the same search and the same "posted" date as the job pages, so the
        # number you click is the number you see there.
        out["jobs"] = {"tracked_30d": len(recent), "last_fetch": row[0] if row else None,
                       "it_24h": it_search(ItSearchIn(hours=24, limit=1))["total_hits"],
                       "new_24h": None}
        if out["has_profile"]:
            try:
                d = private_defaults()
                base = {"cities": d["cities"], "families": d["families"],
                        "job_types": d["job_types"], "include_remote": d["include_remote"],
                        "levels": d["levels"]}
                res = private_search(SearchIn(**base, days=7))
                out["top"] = res["hits"][:8]
                out["jobs"]["matching_7d"] = res["total_hits"]
                out["jobs"]["new_24h"] = private_search(
                    SearchIn(**base, hours=24, limit=1))["total_hits"]
            except HTTPException:
                pass


def _dash_govt(out: dict[str, Any]) -> None:
    if Paths.govt_db.exists():
        g = govt_notices()
        rows = g["rows"]
        out["govt"] = {"total": len(rows),
                       "eligible": sum(1 for r in rows if r["status"] == "eligible")}
        out["closing"] = sorted(
            [r for r in rows if r["days_left"] is not None and 0 <= r["days_left"] <= 14
             and r["status"] != "not_eligible"], key=lambda r: r["days_left"])[:8]


# ---------------------------------------------------------------- top picks and drives


def _drives() -> list[dict[str, Any]]:
    from radar import drives as drives_mod

    states = drives_mod.load_state(Paths.home / "drives.json")
    known = {d.url: d for d in drives_mod.load(Paths.root / "drives.yaml")} if (
        Paths.root / "drives.yaml").exists() else {}
    rows = []
    today = date.today()
    for url, d in known.items():
        st = states.get(url)
        row = {"name": d.name, "company": d.company, "url": url, "verified": d.verified,
               "status": st.status if st else "not checked yet",
               "last_date": st.last_date if st else "", "batches": st.batches if st else [],
               "snippet": st.snippet if st else "", "checked_at": st.checked_at if st else "",
               "changed_at": st.changed_at if st else "", "error": st.error if st else ""}
        row["days_left"] = ((date.fromisoformat(row["last_date"]) - today).days
                            if row["last_date"] else None)
        rows.append(row)
    order = {"open": 0, "unknown": 1, "not checked yet": 2, "closed": 3, "failed": 4}
    return sorted(rows, key=lambda r: (order.get(r["status"], 5), r["days_left"] or 999))


def _announced() -> list[dict[str, Any]]:
    """Mass hiring and walk-ins read from posts, with whether your degree and batch fit."""
    from radar import hiring

    p = load_profile(Paths.profile)
    return hiring.view(Paths.home, p.eligibility.degree or p.career.degree if p else "",
                       p.career.graduation_year if p else None)


class HiringMark(BaseModel):
    key: str
    state: str = ""  # registered | hidden | "" (undo)


@app.get("/api/hiring")
def hiring_list() -> dict[str, Any]:
    return {"rows": _announced()}


@app.post("/api/hiring/mark")
def hiring_mark(body: HiringMark) -> dict[str, Any]:
    """You registered for a drive (it goes to Applications, with the test day as the next step),
    or do not want to see it."""
    from radar import hiring

    it = hiring.load(Paths.home).get(body.key)
    if it is None:
        raise HTTPException(404, "This drive is not in the list any more.")
    if body.state not in ("registered", "hidden", ""):
        raise HTTPException(400, "state must be registered, hidden or empty")
    hiring.set_mark(Paths.home, body.key, body.state)
    if body.state == "registered":
        row = set_status(StatusIn(url=it.link, company=it.company, title=it.name,
                                  status="applied", note="Registered for this drive"))
        if it.start:
            with _apps() as con:
                apps_mod.update(con, row["id"], {
                    "next_action": it.start,
                    "next_action_note": "Walk-in" if it.event == "walkin" else "Test day"})
    BUS.publish({"type": "applications_changed"})
    return {"ok": True}


def calendar_events(today: date | None = None) -> list[dict[str, Any]]:
    today = today or date.today()
    lo, hi = today - timedelta(days=7), today + timedelta(days=90)
    evs: list[dict[str, Any]] = []
    if Paths.govt_db.exists():
        for r in govt_notices()["rows"]:
            if r["last_date"] and r["status"] != "not_eligible":
                evs.append({"date": r["last_date"], "title": r["title"][:120], "kind": "govt",
                            "link": r["link"], "key": f"g{r['id']}", "status": r["status"]})
    for d in _drives():
        if d["last_date"] and d["status"] != "closed":
            evs.append({"date": d["last_date"], "title": d["name"], "kind": "drive",
                        "link": d["url"], "key": f"d{d['url']}", "status": d["status"]})
    for h in _announced():
        if h["fit"] == "no":
            continue
        done = h["state"] == "registered"
        base = {"title": h["name"], "link": h["link"], "status": h["state"] or "open"}
        if h["last_date"] and not done:
            evs.append({**base, "date": h["last_date"], "kind": "drive", "key": f"h{h['key']}"})
        if h["event"]:
            evs.append({**base, "date": h["start"], "kind": h["event"],
                        "key": f"h{h['key']}|{h['event']}"})
    with _apps() as con:
        for a in apps_mod.listing(con, status="open"):
            if a["next_action"]:
                evs.append({"date": a["next_action"], "kind": "followup", "link": a["url"],
                            "title": f"{a['next_action_note'] or 'Next step'}: "
                                     f"{a['title'] or a['company']}",
                            "key": f"a{a['id']}", "status": a["status"]})
        for a in apps_mod.listing(con, status="saved"):
            if a["deadline"]:
                evs.append({"date": a["deadline"], "kind": "drive", "link": a["url"],
                            "title": f"Apply by: {a['title'] or a['company']}",
                            "key": f"s{a['id']}", "status": "saved"})
    out = []
    for e in evs:
        try:
            d = date.fromisoformat(e["date"][:10])
        except ValueError:
            continue
        if lo <= d <= hi:
            out.append({**e, "date": d.isoformat()})
    return sorted(out, key=lambda e: e["date"])


def _pick(h: dict[str, Any], now: datetime) -> dict[str, Any]:
    why, bonus = [], 0
    try:
        posted = datetime.fromisoformat(str(h["posted"]).replace("Z", "+00:00"))
        posted = posted if posted.tzinfo else posted.replace(tzinfo=UTC)
        hours = (now - posted).total_seconds() / 3600
    except (ValueError, TypeError):
        hours = 999
    if hours <= 24:
        bonus += 20
        why.append("Posted in the last 24 hours")
    elif hours <= 72:
        bonus += 10
        why.append("Posted in the last 3 days")
    if h.get("tier") == 1:
        bonus += 15
        why.append("Top company")
    elif h.get("tier") == 2:
        bonus += 8
        why.append("Well-known company")
    if h["match"] >= 40:
        why.append(f"{h['match']}% of your skills")
    if h.get("level") == "fresher":
        bonus += 5
        why.append("Says freshers")
    return {**h, "pick": h["match"] + h["score"] // 2 + bonus, "why": why,
            "just_posted": hours <= 24 and h.get("tier") in (1, 2)}


@app.get("/api/picks")
def picks() -> dict[str, Any]:
    out: dict[str, Any] = {"must": [], "drives": _drives(), "closing": [],
                           "announced": _announced(),
                           "calendar": calendar_events(), "has_profile": Paths.profile.exists()}
    if Paths.profile.exists() and Paths.jobs_db.exists():
        d = private_defaults()
        res = private_search(SearchIn(cities=d["cities"], families=d["families"],
                                      job_types=d["job_types"], hours=168, limit=300))
        now = datetime.now(UTC)
        ranked = sorted((_pick(h, now) for h in res["hits"] if h["strong"]),
                        key=lambda h: h["pick"], reverse=True)
        out["must"] = ranked[:20]
    today = date.today()
    out["closing"] = [e for e in out["calendar"] if e["kind"] != "followup"
                      and 0 <= (date.fromisoformat(e["date"]) - today).days <= 7]
    return out


# ---------------------------------------------------------------- data home and backups


@app.get("/api/data")
def data_info() -> dict[str, Any]:
    m = home_mod.meta(Paths.home)
    return {"home": str(Paths.home), "schema": m.get("schema"), "last_backup": m.get("last_backup"),
            "imported_from": m.get("imported_from"), "backups": home_mod.backups(Paths.home),
            "settings": home_mod.settings(Paths.home)}


@app.post("/api/data/backup")
def data_backup() -> dict[str, Any]:
    return {"name": home_mod.backup(Paths.home, reason="manual").name}


class RestoreIn(BaseModel):
    name: str


@app.post("/api/data/restore")
def data_restore(body: RestoreIn) -> dict[str, Any]:
    try:
        safety = home_mod.restore(Paths.home, body.name)
    except FileNotFoundError as exc:
        raise HTTPException(404, "backup not found") from exc
    return {"ok": True, "safety_backup": safety.name}


@app.get("/api/data/backups/{name}")
def data_download(name: str) -> FileResponse:
    path = Paths.home / "backups" / Path(name).name
    if not path.is_file():
        raise HTTPException(404, "backup not found")
    return FileResponse(path, filename=path.name, media_type="application/zip")


class UploadIn(BaseModel):
    filename: str
    data: str  # base64


@app.post("/api/data/upload")
def data_upload(body: UploadIn) -> dict[str, Any]:
    import base64

    try:
        name = home_mod.add_backup_file(Paths.home, body.filename, base64.b64decode(body.data))
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"name": name}


class SettingsIn(BaseModel):
    backup_copy_dir: str | None = None
    start_with_windows: bool | None = None
    fetch_every_minutes: int | None = None
    govt_every_hours: int | None = None
    inbox_every_minutes: int | None = None
    inbox_ai: bool | None = None
    apply_ai: bool | None = None  # AI answers the questions autofill leaves empty
    notify: bool | None = None


@app.post("/api/settings")
def save_settings(body: SettingsIn) -> dict[str, Any]:
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if changes.get("fetch_every_minutes"):
        changes["fetch_every_minutes"] = max(15, changes["fetch_every_minutes"])  # be polite
    if changes.get("inbox_every_minutes"):
        changes["inbox_every_minutes"] = max(15, changes["inbox_every_minutes"])
    if changes.get("backup_copy_dir") and not Path(changes["backup_copy_dir"]).is_dir():
        raise HTTPException(400, "That folder does not exist on this PC.")
    return home_mod.settings(Paths.home) | home_mod.save_settings(Paths.home, changes)


@app.post("/api/data/open")
def open_folder() -> dict[str, Any]:
    """Open the data home in File Explorer (Windows only)."""
    if hasattr(os, "startfile"):
        os.startfile(Paths.home)  # noqa: S606 - a fixed local folder
        return {"ok": True}
    return {"ok": False, "path": str(Paths.home)}


# ---------------------------------------------------------------- frontend


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    page = STATIC / "index.html"
    if not page.exists():
        raise HTTPException(500, "Frontend not built: run `npm run build` in frontend/")
    # never cache the page itself: after an update it must point at the new files
    return FileResponse(page, headers={"Cache-Control": "no-store"})


@app.get("/favicon.png", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC / "favicon.png")


if (STATIC / "assets").exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")
