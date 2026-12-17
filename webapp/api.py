"""Job Radar web app: a small JSON API plus the built React frontend in webapp/static.

Start it with `uv run python -m webapp` (no .exe needed). Everything runs on your PC; the only
outside calls are the job sources and, if you set a key, OpenRouter.
"""

from __future__ import annotations

import mimetypes
import os
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from radar import ai, envfile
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
from radar.search import Filters, ai_fit, filters_from_profile, search
from radar.store import Store, StoredJob
from radar.tracking import (
    STATUSES,
    append_status,
    follow_ups,
    read_entries,
    read_status,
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


def _env() -> None:
    envfile.load(Paths.root, data_home=Paths.home)


# ---------------------------------------------------------------- background tasks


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

    def state(self) -> dict[str, Any]:
        return {"name": self.name, "running": self.running, "started": self.started,
                "finished": self.finished, "code": self.code, "output": self.output}


TASKS: dict[str, Task] = {}


def _task(name: str) -> Task:
    if name == "private_fetch":
        args = ["-m", "radar", "--no-email", "--db", str(Paths.jobs_db),
                "--profile", str(Paths.profile), "--status", str(Paths.status)]
    elif name == "govt_check":
        args = ["-m", "radar.govt", "--db", str(Paths.govt_db)]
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


def _job_row(j: StoredJob) -> dict[str, Any]:
    return {"id": j.id, "title": j.title, "company": j.company, "where": location_text(j),
            "score": j.score, "verdict": j.verdict, "link": j.link, "flags": j.flags,
            "tier": j.company_tier, "posted": j.posted_at or j.first_seen,
            "new": (j.first_seen or "")[:10] == date.today().isoformat()}


@app.post("/api/private/search")
def private_search(body: SearchIn) -> dict[str, Any]:
    p = _need_profile()
    if not Paths.jobs_db.exists():
        return {"total": 0, "hits": [], "note": "No jobs yet. Press 'Fetch new jobs'."}
    base = filters_from_profile(p)
    f = Filters(
        cities=[CITY_KEY.get(c, c.lower()) for c in body.cities],
        include_remote=body.include_remote, levels=body.levels, families=body.families,
        job_types=body.job_types, work_modes=body.work_modes, must_skills=body.must_skills,
        any_skills=p.career.skills.all()[:30], company_tiers=body.tiers,
        posted_within_days=body.days, keyword=body.keyword,
        exclude_companies=body.exclude_companies, exclude_title_words=base.exclude_title_words,
        verdicts=body.verdicts, min_score=body.min_score, min_match=body.min_match,
    )
    with Store(Paths.jobs_db) as store:
        jobs = store.recent(days=max(body.days, 1), include_skipped="skip" in body.verdicts)
    if not body.show_tracked:
        jobs, _ = split_tracked(jobs, read_status(Paths.status))
    hits = search(jobs, f)
    return {
        "total": len(jobs),
        "hits": [
            {**_job_row(h.job), "level": h.level, "type": h.job_type, "mode": h.work_mode,
             "families": h.families, "matched": h.matched, "match": h.match_pct}
            for h in hits[:500]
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
    return {**_job_row(j), "description": j.description[:12000], "reasons": j.reasons,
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


@app.post("/api/status")
def set_status(body: StatusIn) -> dict[str, Any]:
    try:
        e = append_status(body.url, body.company, body.title, body.status, Paths.status,
                          notes=body.note)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return asdict(e)


@app.get("/api/applications")
def applications() -> dict[str, Any]:
    latest = read_status(Paths.status)
    apps = sorted(latest.values(), key=lambda e: e.date, reverse=True)
    due = follow_ups(latest, date.today())
    return {"rows": [asdict(e) for e in apps], "follow_ups": [asdict(e) for e in due]}


@app.get("/api/numbers")
def numbers() -> dict[str, Any]:
    entries = read_entries(Paths.status)
    w = week_stats(entries, date.today())
    return {"week": asdict(w), "weekly": weekly_counts(entries, date.today())}


# ---------------------------------------------------------------- apply kit and resumes


class KitIn(BaseModel):
    answers: dict[str, str] = {}
    bank: list[kit_mod.BankItem] = []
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
    k = kit_mod.ApplyKit(answers={k: str(v) for k, v in body.answers.items()},
                         bank=[b for b in body.bank if b.answer.strip() and b.match],
                         cover_letter=body.cover_letter)
    kit_mod.save_kit(k, Paths.data)
    return {"ok": True, "updated_at": k.updated_at}


@app.get("/api/apply/fill")
def fill_data() -> dict[str, Any]:
    """Everything the extension needs to fill a form."""
    _env()
    k = kit_mod.load_kit(Paths.data)
    return {"values": kit_mod.values(k, load_profile(Paths.profile)),
            "rules": kit_mod.RULES, "never": kit_mod.NEVER,
            "bank": [b.model_dump() for b in k.bank], "ai": ai.is_configured()}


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
    if Paths.jobs_db.exists():
        with Store(Paths.jobs_db) as store:
            recent = store.recent(days=30)
            row = store.db.execute("SELECT MAX(started_at) FROM runs").fetchone()
        day_ago = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        out["jobs"] = {"tracked_30d": len(recent), "last_fetch": row[0] if row else None,
                       "new_24h": sum(1 for j in recent if (j.first_seen or "") >= day_ago)}
        if out["has_profile"]:
            try:
                d = private_defaults()
                res = private_search(SearchIn(cities=d["cities"], families=d["families"],
                                              job_types=d["job_types"], days=7))
                out["top"] = res["hits"][:8]
                out["jobs"]["matching_7d"] = len(res["hits"])
            except HTTPException:
                pass
    if Paths.govt_db.exists():
        g = govt_notices()
        rows = g["rows"]
        out["govt"] = {"total": len(rows),
                       "eligible": sum(1 for r in rows if r["status"] == "eligible")}
        out["closing"] = sorted(
            [r for r in rows if r["days_left"] is not None and 0 <= r["days_left"] <= 14
             and r["status"] != "not_eligible"], key=lambda r: r["days_left"])[:8]
    entries = read_entries(Paths.status)
    out["apps"] = asdict(week_stats(entries, date.today()))
    out["follow_ups"] = [asdict(e) for e in follow_ups(read_status(Paths.status), date.today())]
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


@app.post("/api/settings")
def save_settings(body: SettingsIn) -> dict[str, Any]:
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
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
    return FileResponse(page)


@app.get("/favicon.png", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC / "favicon.png")


if (STATIC / "assets").exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")
