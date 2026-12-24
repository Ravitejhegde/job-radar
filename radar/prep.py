"""Interview prep for one application, made on this PC from what Job Radar already keeps.

What happens next (the emails about it and your next step), what the company says about its
rounds, questions to practise on the skills the job asks for, questions about your own projects,
and your own words for the usual HR questions. radar/interview_bank.yaml holds the questions.
"""

from __future__ import annotations

import functools
import hashlib
import re
import sqlite3
from pathlib import Path
from typing import Any

import yaml

from radar import appclean
from radar.me import CareerProfile

BANK = Path(__file__).with_name("interview_bank.yaml")
MAX_SKILLS = 10

_SCHEMA = """
CREATE TABLE IF NOT EXISTS prep (
  app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
  item TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (app_id, item)
)
"""


@functools.lru_cache(maxsize=1)
def bank() -> dict[str, Any]:
    return yaml.safe_load(BANK.read_text(encoding="utf-8"))


def qid(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


# ---------------------------------------------------------------- what you ticked and wrote


def saved(con: sqlite3.Connection, app_id: int) -> dict[str, dict[str, Any]]:
    con.execute(_SCHEMA)
    return {r["item"]: {"done": bool(r["done"]), "note": r["note"]} for r in con.execute(
        "SELECT item, done, note FROM prep WHERE app_id = ?", (app_id,))}


def save(con: sqlite3.Connection, app_id: int, item: str, done: bool | None = None,
         note: str | None = None) -> None:
    con.execute(_SCHEMA)
    old = saved(con, app_id).get(item, {"done": False, "note": ""})
    con.execute("INSERT OR REPLACE INTO prep VALUES (?, ?, ?, ?)",
                (app_id, item[:40], int(old["done"] if done is None else done),
                 (old["note"] if note is None else note)[:8000]))
    con.commit()


# ---------------------------------------------------------------- the parts


def questions_for(skill: str) -> list[list[str]]:
    b = bank()
    return b["skills"].get(skill) or b["skills"].get(b["same_as"].get(skill, ""), [])


_DUTY = re.compile(r"^(?:key |your |job |main |role )?(?:responsibilit\w+|duties|what you.{0,20}do|"
                   r"what you.ll.{0,20}|the role|day to day|role (?:description|overview))"
                   r"(?: and \w+)?\W*$", re.I)
_NEXT_HEAD = re.compile(r"^[A-Z][\w &/'’]{2,45}:?$")


def job_points(jd: str, limit: int = 8) -> list[str]:
    """The lines on what you would do in this job."""
    lines = [re.sub(r"^[\s•*·▪●o\-–]+(?=\S)", "", ln).strip() for ln in (jd or "").splitlines()]
    start = next((i for i, ln in enumerate(lines) if _DUTY.match(ln)), None)
    if start is None:
        return []
    out: list[str] = []
    for ln in lines[start + 1:]:
        if not ln:
            continue
        if _NEXT_HEAD.match(ln) and len(ln.split()) <= 6 and out:
            break
        if len(ln) >= 25:
            out.append(ln[:260])
        if len(out) >= limit:
            break
    return out


def company_rounds(company: str) -> dict[str, Any] | None:
    for c in bank()["companies"]:
        if re.search(c["match"], (company or "").strip(), re.I):
            return {k: c[k] for k in ("source", "checked", "note", "rounds")}
    return None


def project_questions(name: str, tech: list[str]) -> list[str]:
    out = [f"Explain {name} in one minute: the problem, what you built, the result.",
           f"What was the hardest bug or decision in {name}, and what did you do?",
           "Draw how the parts talk to each other. Where is the data kept, and in what tables?"]
    if tech:
        out.append(f"Why {tech[0]} and not something else?")
    out.append("What was your own part, and what would you do differently now?")
    return out


def _skills(app: dict[str, Any], p: CareerProfile | None) -> list[dict[str, Any]]:
    need = list(app.get("skills_required") or [])
    have = set(app.get("skills_have") or [])
    projects = p.career.projects if p else []
    mine = [appclean.canonical(s) for s in (p.career.skills.all() if p else [])]
    have |= {s for s in need if s in mine}
    basics = [k for k, _ in bank()["general"]]
    # Skills you claim come first: they are asked in depth. Then what the job needs and you lack.
    order = [s for s in need if s in have] + [s for s in need if s not in have]
    if not order:  # the job text is not known: your own strongest skills
        order = [appclean.canonical(s) for s in (p.career.top_skills if p else [])] or mine[:5]
    order = [s for s in order if questions_for(s)][:MAX_SKILLS]
    out, used = [], set()
    for s in dict.fromkeys([*order, *basics]):
        qs = [x for x in questions_for(s) if x[0] not in used]
        used |= {x[0] for x in qs}
        if not qs:
            continue
        state = ("yours" if s in have else "missing") if s in need else (
            "yours" if s in mine and s not in basics else "basics")
        shown = [pr.name for pr in projects
                 if s in {appclean.canonical(t) for t in pr.tech}
                 or s in appclean.find_skills(pr.summary)]
        out.append({"skill": s, "label": appclean.label(s), "state": state, "projects": shown,
                    "questions": [{"id": qid(q), "q": q, "a": a} for q, a in qs]})
    return out


_HR = [("why_company", "Why do you want to join {company}?"),
       ("why_role", "Why this role?"),
       ("why_hire", "Why should we hire you?"),
       ("strengths", "What are your strengths?"),
       ("weakness", "What is your weakness?"),
       ("challenge", "Tell me about a hard problem you solved."),
       ("teamwork", "Tell me about working in a team."),
       ("career_goals", "Where do you see yourself in 3 to 5 years?"),
       ("relocate", "Will you relocate?"),
       ("notice_period", "When can you join?"),
       ("expected_ctc", "What salary do you expect?")]


def about_you(p: CareerProfile | None) -> str:
    if not p:
        return ""
    c = p.career
    bits = []
    who = " ".join(x for x in (c.degree, str(c.graduation_year or "")) if x)
    if who:
        bits.append(f"My degree is {who}.")
    top = [appclean.label(s) for s in (c.top_skills or c.skills.all())[:4]]
    if top:
        bits.append(f"I work mostly with {', '.join(top)}.")
    if c.projects:
        pr = c.projects[0]
        bits.append(f"My main project is {pr.name}" + (f": {pr.summary}" if pr.summary else "."))
    if c.experience and c.experience[0].company:
        w = c.experience[0]
        bits.append(f"I worked at {w.company}" + (f" as {w.role}." if w.role else "."))
    return " ".join(b if b.endswith((".", "!")) else b + "." for b in bits)


ASK_THEM = [
    "What would I work on in the first three months?",
    "How is a new joiner trained, and who would I learn from?",
    "Which tools and languages does this team use every day?",
    "Is there a service agreement, and where is the posting?",
    "What are the next steps, and when will I hear back?",
]


def build(app: dict[str, Any], profile: CareerProfile | None, kit: dict[str, str],
          ticks: dict[str, dict[str, Any]], emails: list[dict[str, Any]] | None = None
          ) -> dict[str, Any]:
    company, title = app.get("company") or "", app.get("title") or ""

    def fill(s: str) -> str:
        return s.replace("{company}", company or "your company").replace(
            "{title}", title or "this role")

    hr = [{"q": "Tell me about yourself.", "a": about_you(profile)}]
    hr += [{"q": fill(q), "a": fill(str(kit.get(k) or ""))} for k, q in _HR]
    skills = _skills(app, profile)
    projects = [{"name": pr.name, "tech": pr.tech, "summary": pr.summary,
                 "questions": [{"id": qid(f"{pr.name}|{q}"), "q": q}
                               for q in project_questions(pr.name, pr.tech)]}
                for pr in (profile.career.projects if profile else [])[:4] if pr.name]
    for group in (hr, *[s["questions"] for s in skills], *[p["questions"] for p in projects]):
        for x in group:
            x.setdefault("id", qid(x["q"]))
            x["done"] = ticks.get(x["id"], {}).get("done", False)
            x["note"] = ticks.get(x["id"], {}).get("note", "")
    everything = {x["id"]: x["done"] for x in [
        *hr, *(q for s in skills for q in s["questions"]),
        *(q for p in projects for q in p["questions"])]}
    return {
        "app": {k: app.get(k) for k in ("id", "company", "title", "status", "label", "url", "location",
                                        "next_action", "next_action_note", "portal_url",
                                        "resume", "applied_on", "match_pct")},
        "has_jd": bool(app.get("jd")), "points": job_points(app.get("jd") or ""),
        "emails": emails or [], "rounds": company_rounds(company),
        "skills": skills, "projects": projects, "hr": hr, "ask": ASK_THEM,
        "notes": ticks.get("notes", {}).get("note", ""),
        "done": sum(everything.values()), "total": len(everything),
    }
