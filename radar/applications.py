"""Application history: every job you applied to, with its full story.

Kept in apps.db in your data home (backed up with everything else). Each application keeps the
job's details as they were on the day you applied (title, company, location, skills, salary,
the job description), which resume you sent, and a timeline of every status change.
status.csv is still written too, so the hourly search keeps hiding jobs you already handled.
"""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from radar import appclean as clean_mod
from radar.tracking import Entry, canonical_url

STATUSES = ["saved", "applied", "assessment", "interview", "offer", "rejected", "withdrawn",
            "not_interested"]
OPEN = {"saved", "applied", "assessment", "interview"}
REPLIED = {"assessment", "interview", "offer", "rejected"}
LABELS = {"saved": "Saved", "applied": "Applied", "assessment": "Online test",
          "interview": "Interview", "offer": "Offer", "rejected": "Rejected",
          "withdrawn": "Withdrawn", "not_interested": "Not interested"}
# status.csv knows fewer statuses; map the rest so older code keeps working.
CSV_STATUS = {"saved": "applied", "assessment": "interview", "withdrawn": "not_interested"}

FIELDS = ["url", "company", "title", "location", "source", "status", "applied_on", "deadline",
          "next_action", "next_action_note", "resume", "salary", "skills_required",
          "skills_matched", "contact", "referral", "portal_url", "notes", "jd", "job_id",
          "experience", "work_mode", "skills_resume", "skills_form", "posted"]
EDITABLE = set(FIELDS) - {"url", "jd", "job_id"}
SKILL_LISTS = ("skills_required", "skills_matched", "skills_resume", "skills_form")
# columns added after the first version: (name, SQL type and default)
_NEW_COLS = [("skills_resume", "TEXT DEFAULT '[]'"), ("skills_form", "TEXT DEFAULT '[]'"),
             ("posted", "TEXT DEFAULT ''")]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS apps (
  id INTEGER PRIMARY KEY,
  key TEXT UNIQUE NOT NULL,
  url TEXT NOT NULL,
  company TEXT DEFAULT '', title TEXT DEFAULT '', location TEXT DEFAULT '',
  source TEXT DEFAULT '', status TEXT DEFAULT 'applied',
  applied_on TEXT DEFAULT '', deadline TEXT DEFAULT '',
  next_action TEXT DEFAULT '', next_action_note TEXT DEFAULT '',
  resume TEXT DEFAULT '', salary TEXT DEFAULT '',
  skills_required TEXT DEFAULT '[]', skills_matched TEXT DEFAULT '[]',
  contact TEXT DEFAULT '', referral TEXT DEFAULT '', portal_url TEXT DEFAULT '',
  notes TEXT DEFAULT '', jd TEXT DEFAULT '', job_id INTEGER,
  experience TEXT DEFAULT '', work_mode TEXT DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
  at TEXT NOT NULL, status TEXT NOT NULL, note TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_app ON events(app_id);
CREATE TABLE IF NOT EXISTS answers (
  id INTEGER PRIMARY KEY,
  app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
  at TEXT NOT NULL, page TEXT DEFAULT '', question TEXT NOT NULL, answer TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS answers_app ON answers(app_id);
"""

_SALARY = re.compile(r"\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?\s*(?:lpa|lakhs?(?: per annum)?)\b|"
                     r"(?:₹|\brs\.?|\binr)\s?\d[\d,.]*\s*(?:lpa|lakhs?|l|k)?"
                     r"(?:\s*(?:-|to)\s*(?:₹|\brs\.?|\binr)?\s?\d[\d,.]*\s*(?:lpa|lakhs?|l|k)?)?|"
                     r"\d+(?:\.\d+)?\s*lpa\b", re.I)


_EXPERIENCE = re.compile(r"\b\d{1,2}\s*(?:-|to|–)\s*\d{1,2}\s*(?:years?|yrs?)\b|"
                         r"\b\d{1,2}\+?\s*(?:years?|yrs?)"
                         r"\s+(?:of\s+)?(?:relevant\s+|work\s+)?experience", re.I)


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(_SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(apps)")}
    for name, kind in _NEW_COLS:
        if name not in have:
            con.execute(f"ALTER TABLE apps ADD COLUMN {name} {kind}")
    if "how" not in {r[1] for r in con.execute("PRAGMA table_info(answers)")}:
        con.execute("ALTER TABLE answers ADD COLUMN how TEXT DEFAULT ''")
    con.commit()
    return con


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def skills_in(text: str) -> list[str]:
    """Skills named in a job description (or resume, or form answers), in a stable order.
    Different spellings count as one skill: "ReactJS", "React.js" -> react."""
    return clean_mod.find_skills(text)


def salary_in(text: str) -> str:
    m = _SALARY.search(text or "")
    return m.group(0).strip() if m else ""


def _row(r: sqlite3.Row, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    d = dict(r)
    for k in SKILL_LISTS:
        try:
            d[k] = json.loads(d.get(k) or "[]")
        except ValueError:
            d[k] = []
    d.update(skill_summary(d))
    d["label"] = LABELS.get(d["status"], d["status"])
    d["open"] = d["status"] in OPEN
    try:
        d["days"] = (date.today() - date.fromisoformat(d["applied_on"][:10])).days
    except ValueError:
        d["days"] = None
    if events is not None:
        d["events"] = events
    return d


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in data.items():
        if k not in FIELDS or v is None:
            continue
        if k in SKILL_LISTS:
            v = json.dumps([str(x) for x in (v if isinstance(v, list) else str(v).split(","))
                            if str(x).strip()])
        elif k == "job_id":
            v = int(v) if str(v).isdigit() else None
        else:
            v = str(v).strip()
        out[k] = v
    if "status" in out and out["status"] not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    return out


def skill_summary(d: dict[str, Any]) -> dict[str, Any]:
    """What the job needs vs what you showed (resume, form answers, profile match)."""
    need = d.get("skills_required") or []
    shown = list(dict.fromkeys([*(d.get("skills_resume") or []), *(d.get("skills_form") or [])]))
    have = set(shown) | set(d.get("skills_matched") or [])
    matched = [s for s in need if s in have]
    missing = [s for s in need if s not in have]
    extra = [s for s in shown if s not in need]
    labels = {s: clean_mod.label(s) for s in [*need, *shown]}
    return {"skills_have": matched, "skills_missing": missing, "skills_extra": extra,
            "match_pct": round(100 * len(matched) / len(need)) if need else None,
            "skill_labels": labels}


def repair(con: sqlite3.Connection, profile_skills: list[str] | None = None,
           resume_skills: Any = None) -> int:
    """Tidy every saved application: real titles, companies and places (no links, cookie text
    or "career5"), skills from the JD, your resume and your form answers. Never touches what
    you typed in notes. Returns how many rows changed."""
    n = 0
    mine = {clean_mod.canonical(s) for s in (profile_skills or [])}
    for r in con.execute("SELECT * FROM apps").fetchall():
        d = dict(r)
        new = clean_mod.tidy({"title": d["title"], "company": d["company"],
                              "location": d["location"]}, d["url"])
        upd: dict[str, Any] = {k: v for k, v in new.items() if v != (d[k] or "")}
        jd = d["jd"] or ""
        need = skills_in(f"{new.get('title') or d['title']}\n{jd}") if jd else \
            [clean_mod.canonical(x) for x in json.loads(d["skills_required"] or "[]")]
        answers = " \n".join(f"{a['question']}: {a['answer']}" for a in con.execute(
            "SELECT question, answer FROM answers WHERE app_id = ?", (d["id"],)))
        form = skills_in(answers) if answers else []
        res = list(resume_skills(d["resume"]) or []) if resume_skills and d["resume"] else []
        have = mine | set(form) | set(res)
        lists = {"skills_required": need, "skills_form": form, "skills_resume": res,
                 "skills_matched": [s for s in need if s in have]}
        for k, v in lists.items():
            if json.dumps(v) != (d.get(k) or "[]"):
                upd[k] = json.dumps(v)
        if not d["salary"] and jd:
            sal = salary_in(jd)
            if sal:
                upd["salary"] = sal
        if not d["experience"] and jd:
            m = _EXPERIENCE.search(jd)
            if m:
                upd["experience"] = re.sub(r"\s+", " ", m.group(0)).strip()[:40]
            elif re.search(r"\bfreshers?\b", jd, re.I):
                upd["experience"] = "Fresher"
        if upd:
            con.execute(f"UPDATE apps SET {', '.join(f'{k} = ?' for k in upd)} WHERE id = ?",
                        [*upd.values(), d["id"]])
            n += 1
    con.commit()
    return n


def find(con: sqlite3.Connection, url: str) -> dict[str, Any] | None:
    r = con.execute("SELECT * FROM apps WHERE key = ?", (canonical_url(url),)).fetchone()
    return _row(r) if r else None


def record(con: sqlite3.Connection, url: str, status: str = "applied", note: str = "",
           when: date | None = None, **details: Any) -> dict[str, Any]:
    """Add an application or move an existing one to a new status (keeps the timeline)."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    key = canonical_url(url)
    if not key:
        raise ValueError("a link is needed")
    day = (when or date.today()).isoformat()
    now = _now()
    data = _clean(details)
    old = con.execute("SELECT * FROM apps WHERE key = ?", (key,)).fetchone()
    if old is None:
        data.setdefault("applied_on", day if status not in ("saved", "not_interested") else "")
        if status in ("applied", "saved"):
            data.setdefault("next_action", (date.fromisoformat(day) + timedelta(days=7)).isoformat()
                            if status == "applied" else "")
            data.setdefault("next_action_note",
                            "Follow up if no reply" if status == "applied" else "")
        cols = ["key", "url", "status", "created_at", "updated_at", *data]
        vals = [key, url, status, now, now, *data.values()]
        cur = con.execute(f"INSERT INTO apps ({', '.join(cols)}) VALUES "
                          f"({', '.join('?' * len(cols))})", vals)
        app_id = cur.lastrowid
    else:
        app_id = old["id"]
        # fill only what we did not know yet; never overwrite what you typed
        upd = {k: v for k, v in data.items() if not old[k] or old[k] in ("[]",)
               or (k in ("title", "company") and clean_mod.is_junk(old[k]))}
        if status not in ("saved", "not_interested") and not old["applied_on"]:
            upd["applied_on"] = day
        if status == "applied" and old["status"] == "saved":
            upd["next_action"] = (date.fromisoformat(day) + timedelta(days=7)).isoformat()
            upd["next_action_note"] = "Follow up if no reply"
        if status not in OPEN:
            upd["next_action"], upd["next_action_note"] = "", ""
        upd.update(status=status, updated_at=now)
        con.execute(f"UPDATE apps SET {', '.join(f'{k} = ?' for k in upd)} WHERE id = ?",
                    [*upd.values(), app_id])
        if old["status"] == status and not note:
            con.commit()
            return get(con, app_id)
    con.execute("INSERT INTO events (app_id, at, status, note) VALUES (?, ?, ?, ?)",
                (app_id, day if when else now, status, note))
    con.commit()
    return get(con, app_id)


def get(con: sqlite3.Connection, app_id: int) -> dict[str, Any]:
    r = con.execute("SELECT * FROM apps WHERE id = ?", (app_id,)).fetchone()
    if r is None:
        raise KeyError(app_id)
    ev = [dict(e) for e in con.execute(
        "SELECT at, status, note FROM events WHERE app_id = ? ORDER BY id", (app_id,))]
    for e in ev:
        e["label"] = LABELS.get(e["status"], e["status"])
    return _row(r, ev)


def update(con: sqlite3.Connection, app_id: int, data: dict[str, Any]) -> dict[str, Any]:
    get(con, app_id)
    status = data.pop("status", None)
    note = str(data.pop("note", "") or "")
    upd = _clean({k: v for k, v in data.items() if k in EDITABLE})
    if upd:
        upd["updated_at"] = _now()
        con.execute(f"UPDATE apps SET {', '.join(f'{k} = ?' for k in upd)} WHERE id = ?",
                    [*upd.values(), app_id])
        con.commit()
    if status:
        r = get(con, app_id)
        return record(con, r["url"], status, note)
    return get(con, app_id)


def delete(con: sqlite3.Connection, app_id: int) -> None:
    con.execute("DELETE FROM apps WHERE id = ?", (app_id,))
    con.commit()


def listing(con: sqlite3.Connection, q: str = "", status: str = "",
            sort: str = "updated") -> list[dict[str, Any]]:
    sql, args = "SELECT * FROM apps", []
    where = []
    if status == "open":
        where.append(f"status IN ({', '.join('?' * len(OPEN))})")
        args += sorted(OPEN)
    elif status:
        where.append("status = ?")
        args.append(status)
    if q:
        where.append("(company LIKE ? OR title LIKE ? OR notes LIKE ? OR skills_required LIKE ? "
                     "OR EXISTS (SELECT 1 FROM answers a WHERE a.app_id = apps.id "
                     "AND (a.question LIKE ? OR a.answer LIKE ?)))")
        args += [f"%{q}%"] * 6
    if where:
        sql += " WHERE " + " AND ".join(where)
    order = {"updated": "updated_at DESC", "applied": "applied_on DESC, updated_at DESC",
             "company": "company COLLATE NOCASE, title", "next": "CASE WHEN next_action = '' "
             "THEN 1 ELSE 0 END, next_action"}.get(sort, "updated_at DESC")
    return [_row(r) for r in con.execute(f"{sql} ORDER BY {order}", args)]


def stats(con: sqlite3.Connection, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    rows = listing(con)
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    sent = [r for r in rows if r["applied_on"]]
    replied = [r for r in sent if r["status"] in REPLIED]
    gaps = []
    for r in replied:
        ev = con.execute("SELECT MIN(at) FROM events WHERE app_id = ? AND status IN "
                         "('assessment','interview','offer','rejected')", (r["id"],)).fetchone()[0]
        with contextlib.suppress(TypeError, ValueError):
            gaps.append((date.fromisoformat(ev[:10])
                         - date.fromisoformat(r["applied_on"][:10])).days)
    t = today.isoformat()
    due = [r for r in rows if r["open"] and r["next_action"] and r["next_action"] <= t]
    week = (today - timedelta(days=6)).isoformat()
    return {"total": len(rows), "counts": counts, "sent": len(sent),
            "reply_rate": round(100 * len(replied) / len(sent)) if sent else 0,
            "avg_days_to_reply": round(sum(gaps) / len(gaps), 1) if gaps else None,
            "due": len(due),
            "this_week": sum(1 for r in sent if r["applied_on"] >= week)}


WAIT_DAYS = 14  # with no reply by then, an application counts as "no reply"
ENOUGH = 10  # fewer finished applications than this say nothing about a source or resume
GOOD = ("assessment", "interview", "offer")


def _groups(r: dict[str, Any]) -> dict[str, str]:
    src = (r["source"] or "").split(",")[0].strip().lower()
    names = {"blog": "Fresher blogs", "telegram": "Telegram posts", "livelist": "FreshersHunt list",
             "gmail_alerts": "Alert emails", "amazon": "amazon.jobs", "jsearch": "JSearch"}
    pct = r["match_pct"]
    return {
        "source": names.get(src) or (src[:1].upper() + src[1:] if src else "Not known"),
        "resume": r["resume"] or "Not known",
        "match": "Not known" if pct is None else "70% or more of the skills" if pct >= 70
        else "40 to 69% of the skills" if pct >= 40 else "Under 40% of the skills",
        "speed": _speed(r),
    }


def _speed(r: dict[str, Any]) -> str:
    try:
        d = (date.fromisoformat(r["applied_on"][:10]) - date.fromisoformat(r["posted"][:10])).days
    except (ValueError, TypeError):
        return "Not known"
    return "Same or next day" if d <= 1 else "2 to 7 days later" if d <= 7 else "After a week"


def _mid(kind: str, name: str) -> str:
    """A group's name inside a sentence; sources and resumes keep their capitals."""
    return name if kind in ("source", "resume") else name[:1].lower() + name[1:]


def _differs(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Is a's rate really above b's, or could it be luck? (two proportions, about 90% sure)"""
    n1, n2 = a["finished"], b["finished"]
    if min(n1, n2) < ENOUGH:
        return False
    p = (a["good"] + b["good"]) / (n1 + n2)
    se = (p * (1 - p) * (1 / n1 + 1 / n2)) ** 0.5
    return se > 0 and (a["good"] / n1 - b["good"] / n2) / se >= 1.64


def report(con: sqlite3.Connection, today: date | None = None) -> dict[str, Any]:
    """What gets tests and interviews: by source, resume, skill match and how fast you applied.
    An application still inside its first two weeks without a reply is "waiting", not a failure,
    and is left out of the rates."""
    today = today or date.today()
    reached = {r[0] for r in con.execute(
        f"SELECT DISTINCT app_id FROM events WHERE status IN ({', '.join('?' * len(GOOD))})", GOOD)}
    tables: dict[str, dict[str, dict[str, Any]]] = {
        k: {} for k in ("source", "resume", "match", "speed")}
    total = {"sent": 0, "finished": 0, "good": 0, "waiting": 0}
    for r in listing(con):
        # withdrawn by you before any answer says nothing about the resume or the source
        good = r["id"] in reached or r["status"] in GOOD
        if not r["applied_on"] or (r["status"] in ("withdrawn", "not_interested", "saved") and not good):
            continue
        try:
            age = (today - date.fromisoformat(r["applied_on"][:10])).days
        except ValueError:
            continue
        done = good or r["status"] == "rejected" or age >= WAIT_DAYS
        rows = [total] + [tables[k].setdefault(v, {"name": v, "sent": 0, "finished": 0, "good": 0,
                                                   "waiting": 0}) for k, v in _groups(r).items()]
        for g in rows:
            g["sent"] += 1
            g["finished"] += done
            g["waiting"] += not done
            g["good"] += good
    out: dict[str, Any] = {"total": total, "wait_days": WAIT_DAYS, "enough": ENOUGH, "tables": {},
                           "findings": []}
    label = {"source": "Jobs from {}", "resume": "The resume {}", "match": "Jobs where you have {}",
             "speed": "Applying {}"}
    for k, groups in tables.items():
        for g in groups.values():
            g["rate"] = round(100 * g["good"] / g["finished"]) if g["finished"] else None
            g["few"] = g["finished"] < ENOUGH
        rows = sorted(groups.values(), key=lambda g: (g["few"], -(g["rate"] or 0), -g["sent"]))
        out["tables"][k] = rows
        known = [g for g in rows if g["name"] != "Not known" and not g["few"]]
        if len(known) >= 2 and _differs(known[0], known[-1]):
            a, b = known[0], known[-1]
            out["findings"].append(
                f"{label[k].format(_mid(k, a['name']))}: {a['rate']}% led to a test or interview, against "
                f"{b['rate']}% for {_mid(k, b['name'])}.")
    total["rate"] = round(100 * total["good"] / total["finished"]) if total["finished"] else None
    return out


def import_entries(con: sqlite3.Connection, entries: list[Entry]) -> int:
    """Bring status.csv history in (once). Returns how many applications were added."""
    added = 0
    for e in entries:
        st = e.status if e.status in STATUSES else "applied"
        known = find(con, e.url)
        try:
            when = date.fromisoformat(e.date[:10])
        except ValueError:
            when = None
        if known and known["status"] == st:
            continue
        record(con, e.url, st, e.notes, when=when, company=e.company, title=e.title)
        added += 0 if known else 1
    return added


def export_xlsx(rows: list[dict[str, Any]], path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Applications"
    cols = [("Company", "company", 22), ("Role", "title", 34), ("Status", "label", 14),
            ("Applied on", "applied_on", 12), ("Days", "days", 6), ("Location", "location", 18),
            ("Salary", "salary", 14), ("Skills required", "skills_required", 34),
            ("Skills I have", "skills_matched", 26), ("Resume", "resume", 16),
            ("Next step", "next_action", 12), ("Next step note", "next_action_note", 22),
            ("Deadline", "deadline", 12), ("Contact", "contact", 18), ("Referral", "referral", 14),
            ("Status page", "portal_url", 30), ("Job link", "url", 40), ("Notes", "notes", 40)]
    ws.append([c[0] for c in cols])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2563EB")
    for r in rows:
        ws.append([", ".join(r[k]) if isinstance(r.get(k), list) else r.get(k) for _, k, _ in cols])
    for i, (_, _, w) in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


_NEVER_KEEP = re.compile(r"password|aadhaa?r|\bpan\b|otp|captcha|bank|ifsc|account number|ssn",
                         re.I)


HOW = ("radar", "ai", "guess", "you")  # who gave an answer: autofill, its AI, a guess, you


def save_answers(con: sqlite3.Connection, app_id: int, items: list[dict[str, str]],
                 page: str = "") -> int:
    """What you answered on the form, kept with the application (never passwords or IDs), with
    who gave each answer (HOW). A question answered again (next page, second Submit) replaces
    the old answer."""
    n = 0
    now = _now()
    for it in items[:300]:
        q = str(it.get("q") or "").strip()[:500]
        a = str(it.get("a") or "").strip()[:4000]
        if not q or not a or _NEVER_KEEP.search(q):
            continue
        how = str(it.get("how") or "")
        con.execute("DELETE FROM answers WHERE app_id = ? AND question = ?", (app_id, q))
        con.execute("INSERT INTO answers (app_id, at, page, question, answer, how) "
                    "VALUES (?,?,?,?,?,?)",
                    (app_id, now, page[:500], q, a, how if how in HOW else ""))
        n += 1
    con.commit()
    return n


def answers_for(con: sqlite3.Connection, app_id: int) -> list[dict[str, Any]]:
    return [dict(r) for r in con.execute(
        "SELECT at, page, question, answer, how FROM answers WHERE app_id = ? ORDER BY id",
        (app_id,))]


def search_answers(con: sqlite3.Connection, q: str, limit: int = 40) -> list[dict[str, Any]]:
    """Your answers on earlier applications whose question or answer has these words (newest
    first, one per question and answer), to reuse on a new form."""
    words = [w for w in re.split(r"\s+", q.strip()) if len(w) >= 2][:6]
    if not words:
        return []
    cond = " AND ".join(["(a.question LIKE ? OR a.answer LIKE ?)"] * len(words))
    args: list[Any] = [x for w in words for x in (f"%{w}%", f"%{w}%")]
    out, seen = [], set()
    for r in con.execute(
            "SELECT a.question, a.answer, a.how, a.at, p.id AS app_id, p.company, p.title "
            f"FROM answers a JOIN apps p ON p.id = a.app_id WHERE {cond} "
            "ORDER BY a.at DESC, a.id DESC LIMIT 400", args):
        key = (r["question"].lower(), r["answer"].lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(r))
        if len(out) >= limit:
            break
    return out
