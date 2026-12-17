"""Application history: timeline, details kept from the job, status.csv sync, export."""

from datetime import date

from openpyxl import load_workbook

from radar import applications as A
from radar.tracking import Entry, read_status
from tests.test_profile_search_govt import ANSWERS
from tests.test_webapp import _seed_jobs, client  # noqa: F401
from webapp import api


def test_record_timeline_and_stats(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    r = A.record(con, "https://x.com/j/1?utm_source=a", "saved", company="X", title="Dev")
    assert r["status"] == "saved" and r["applied_on"] == ""
    r = A.record(con, "https://x.com/j/1", "applied", when=date(2026, 12, 1), company="Other")
    assert r["company"] == "X"  # never overwrite what we had
    assert r["applied_on"] == "2026-12-01" and r["next_action"] == "2026-12-08"
    r = A.record(con, "https://x.com/j/1", "interview", "HR call", when=date(2026, 12, 5))
    assert [e["status"] for e in r["events"]] == ["saved", "applied", "interview"]
    assert r["events"][-1]["note"] == "HR call"
    s = A.stats(con, date(2026, 12, 6))
    assert s["sent"] == 1 and s["reply_rate"] == 100 and s["avg_days_to_reply"] == 4
    r = A.record(con, "https://x.com/j/1", "rejected")
    assert not r["open"] and r["next_action"] == ""
    assert A.listing(con, q="dev")[0]["id"] == r["id"]
    assert A.listing(con, status="open") == []


def test_skills_and_salary():
    jd = "We use Python, Django and SQL with Git. Go to our site. CTC 4.5 - 6 LPA."
    assert A.skills_in(jd) == ["python", "sql", "django", "git"]
    assert A.salary_in(jd) == "4.5 - 6 LPA"
    assert A.skills_in("Languages: C, C++ and R.") == ["c", "c++", "r"]


def test_import_csv(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    entries = [Entry("https://a.com/1", "A", "Dev", "applied", "2026-11-01"),
               Entry("https://a.com/1", "A", "Dev", "interview", "2026-11-09"),
               Entry("https://b.com/2", "B", "QA", "not_interested", "2026-11-02")]
    assert A.import_entries(con, entries) == 2
    a = A.find(con, "https://a.com/1")
    assert a["status"] == "interview" and a["applied_on"] == "2026-11-01"
    assert A.import_entries(con, entries) == 0


def test_api_flow(client):  # noqa: F811
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed_jobs(api.Paths.jobs_db)
    hit = client.post("/api/private/search", json={"days": 14}).json()["hits"][0]
    r = client.post("/api/status", json={"url": hit["link"], "company": hit["company"],
                                         "title": hit["title"], "job_id": hit["id"]}).json()
    assert r["status"] == "applied" and "python" in r["skills_required"]
    assert "python" in r["skills_matched"] and r["jd"] and r["location"]
    assert read_status(api.Paths.status)  # status.csv still written
    rows = client.get("/api/applications").json()
    assert rows["stats"]["total"] == 1 and rows["rows"][0]["label"] == "Applied"
    e = client.patch(f"/api/applications/{r['id']}",
                     json={"status": "assessment", "note": "HackerRank link sent",
                           "portal_url": "https://x.com/status", "contact": "hr@x.com"}).json()
    assert e["status"] == "assessment" and e["events"][-1]["note"] == "HackerRank link sent"
    assert e["portal_url"] == "https://x.com/status"
    assert list(read_status(api.Paths.status).values())[-1].status == "interview"
    manual = client.post("/api/applications", json={
        "url": "https://www.linkedin.com/jobs/view/1", "company": "Infosys",
        "title": "Systems Engineer", "applied_on": "2026-12-10", "jd": "Java and SQL"}).json()
    assert manual["skills_required"] == ["java", "sql"] and manual["applied_on"] == "2026-12-10"
    assert client.post("/api/status", json={"url": "u", "status": "bogus"}).status_code == 400
    x = client.get("/api/applications/export.xlsx")
    assert x.status_code == 200
    p = api.Paths.home / "exports"
    wb = load_workbook(next(p.glob("*.xlsx")))
    assert wb.active.max_row == 3
    assert client.delete(f"/api/applications/{manual['id']}").json()["ok"]
    assert client.get(f"/api/applications/{manual['id']}").status_code == 404


def test_saved_then_later_stage_sets_applied_date(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    A.record(con, "https://w.com/1", "saved")
    r = A.record(con, "https://w.com/1", "interview", when=date(2026, 12, 3))
    assert r["applied_on"] == "2026-12-03"
