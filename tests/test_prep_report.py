"""Interview prep page and the report on what gets replies."""

import re
from datetime import date, timedelta

import yaml

from radar import appclean, prep
from radar import applications as A
from radar.me import build_profile
from tests.test_profile_search_govt import ANSWERS
from tests.test_webapp import client  # noqa: F401
from webapp import api

JD = """About us
We build things.

Key Responsibilities:
• Build REST APIs in Python and keep them fast
- Write SQL queries and reports for the finance team
Fix bugs reported by customers within two days
Requirements
Python, SQL, MongoDB, 0-1 years"""


def test_the_bank_uses_known_skills_and_every_question_has_an_answer():
    b = yaml.safe_load(prep.BANK.read_text(encoding="utf-8"))
    for s in [*b["skills"], *b["same_as"], *[k for k, _ in b["general"]]]:
        assert appclean.find_skills(f"Skills: {s}, x") and appclean.canonical(s) == s, s
    assert set(b["same_as"].values()) <= set(b["skills"])
    qs = [q for v in b["skills"].values() for q in v]
    assert all(len(q) == 2 and q[0].strip() and q[1].strip() for q in qs)
    ids = [prep.qid(q[0]) for q in qs]
    assert len(qs) >= 100 and len(set(q[0] for q in qs)) == len(set(ids))
    for c in b["companies"]:
        assert c["source"].startswith("https://") and re.compile(c["match"]) and c["rounds"]


def test_page_is_built_from_the_job_and_the_profile():
    p, _ = build_profile(ANSWERS, use_ai=False)
    app = {"id": 1, "company": "TCS", "title": "Python Developer", "jd": JD,
           "skills_required": ["python", "sql", "mongodb"], "skills_have": []}
    r = prep.build(app, p, {"why_company": "I like {company} for {title} work."}, {})
    assert r["points"] == ["Build REST APIs in Python and keep them fast",
                           "Write SQL queries and reports for the finance team",
                           "Fix bugs reported by customers within two days"]
    by = {s["skill"]: s for s in r["skills"]}
    assert by["python"]["state"] == "yours" and by["python"]["projects"] == ["CVisify"]
    assert by["mongodb"]["state"] == "missing" and by["dbms"]["state"] == "basics"
    assert list(by).index("python") < list(by).index("mongodb") < list(by).index("dbms")
    assert r["hr"][0]["a"].startswith("My degree is MCA 2026.")
    assert r["hr"][1]["q"] == "Why do you want to join TCS?"
    assert r["hr"][1]["a"] == "I like TCS for Python Developer work."
    assert r["projects"][0]["name"] == "CVisify" and r["rounds"]["source"].startswith("https://www.tcs")
    # a drive you registered for has no job text, and there may be no profile yet
    bare = prep.build({"id": 2, "company": "Acme"}, None, {}, {})
    assert bare["rounds"] is None and bare["points"] == [] and bare["total"] > 10


def test_ticks_and_notes_are_kept(client, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(api.Paths, "apps_db", tmp_path / "prep_apps.db")
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    a = client.post("/api/applications", json={"url": "https://acme.com/1", "company": "Acme",
                                               "title": "Dev", "jd": JD}).json()
    b = client.post("/api/applications", json={"url": "https://b.com/1", "company": "B",
                                               "status": "interview"}).json()
    rows = client.get("/api/prep").json()["rows"]
    assert [r["id"] for r in rows] == [b["id"], a["id"]]  # the interview comes first
    page = client.get(f"/api/prep/{a['id']}").json()
    q = page["skills"][0]["questions"][0]
    assert not q["done"] and page["done"] == 0
    client.post(f"/api/prep/{a['id']}", json={"item": q["id"], "done": True})
    client.post(f"/api/prep/{a['id']}", json={"item": q["id"], "note": "say dict lookups"})
    client.post(f"/api/prep/{a['id']}", json={"item": "notes", "note": "Ask about shifts"})
    page = client.get(f"/api/prep/{a['id']}").json()
    q = page["skills"][0]["questions"][0]
    assert q["done"] and q["note"] == "say dict lookups"
    assert page["done"] == 1 and page["notes"] == "Ask about shifts"
    assert client.get(f"/api/prep/{b['id']}").json()["done"] == 0
    assert client.get("/api/prep/999").status_code == 404
    client.delete(f"/api/applications/{a['id']}")
    with A.connect(api.Paths.apps_db) as con:
        assert con.execute("SELECT COUNT(*) FROM prep").fetchone()[0] == 0


def _apply(con, n, days, source, end="", resume="Main"):
    when = date(2026, 12, 24) - timedelta(days=days)
    for i in range(n):
        url = f"https://x.com/{source}/{days}/{end}/{i}"
        A.record(con, url, "applied", when=when, source=source, resume=resume)
        for st in filter(None, end.split(">")):
            A.record(con, url, st, when=when + timedelta(days=3))


def test_report_rates_wait_for_a_reply_and_need_enough(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    _apply(con, 8, 30, "telegram", "assessment>rejected")  # a test, then no: still a good sign
    _apply(con, 4, 30, "telegram")
    _apply(con, 12, 40, "greenhouse")
    _apply(con, 5, 3, "greenhouse")  # too early to say
    _apply(con, 2, 30, "blog", "interview", resume="Data")
    _apply(con, 3, 30, "blog", "withdrawn")
    A.record(con, "https://x.com/saved", "saved")
    r = A.report(con, date(2026, 12, 24))
    assert r["total"] == {"sent": 31, "finished": 26, "good": 10, "waiting": 5, "rate": 38}
    src = {g["name"]: g for g in r["tables"]["source"]}
    assert src["Telegram posts"]["rate"] == 67 and src["Greenhouse"]["rate"] == 0
    assert src["Greenhouse"]["waiting"] == 5
    assert src["Fresher blogs"]["few"] and r["tables"]["source"][-1]["name"] == "Fresher blogs"
    assert r["findings"] == ["Jobs from Telegram posts: 67% led to a test or interview, against "
                             "0% for Greenhouse."]


def test_report_makes_no_claim_from_luck(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    _apply(con, 2, 30, "telegram", "interview")
    _apply(con, 10, 30, "telegram")
    _apply(con, 1, 30, "lever", "interview")
    _apply(con, 11, 30, "lever")
    r = A.report(con, date(2026, 12, 24))
    assert r["findings"] == []
    assert A.report(A.connect(tmp_path / "none.db"))["total"]["rate"] is None
