"""v6.20 apply helpers: repeat warning, tailored resume, letters, email status, follow-ups,
saved answers and the extension's submit / next-job endpoints."""

import io
from datetime import date, timedelta

import pytest
from pypdf import PdfReader

from radar import applications as apps_mod
from radar import applyplus
from radar.me import CareerProfile
from tests.test_profile_search_govt import ANSWERS
from tests.test_webapp import _seed_jobs, client  # noqa: F401 - fixture


def _profile() -> CareerProfile:
    return CareerProfile.model_validate({
        "contact": {"full_name": "Asha Rao", "email": "asha@example.com", "phone": "9876543210",
                    "home_city": "Bengaluru"},
        "career": {"headline": "MCA graduate, backend developer", "degree": "MCA",
                   "graduation_year": 2025,
                   "skills": {"languages": ["Java", "Python", "SQL"], "frameworks": ["React", "FastAPI"]},
                   "projects": [{"name": "Shop UI", "tech": ["React"], "summary": "A store front."},
                                {"name": "Ledger API", "tech": ["Python", "FastAPI"],
                                 "summary": "REST API for invoices."}]},
    })


def test_prior_applications(tmp_path):
    con = apps_mod.connect(tmp_path / "apps.db")
    apps_mod.record(con, "https://x.com/1", "applied", company="Acme Corp", title="Software Engineer I")
    apps_mod.record(con, "https://x.com/2", "applied", company="Other", title="Software Engineer")
    old = (date.today() - timedelta(days=400))
    apps_mod.record(con, "https://x.com/3", "applied", when=old, company="Acme", title="Analyst")
    got = applyplus.prior_applications(con, "ACME Corp.", "Software Engineer")
    assert [g["title"] for g in got] == ["Software Engineer I"] and got[0]["same_role"]
    assert applyplus.prior_applications(con, "Acme", "Data Analyst",
                                        exclude_url_key="https://x.com/1") == []


def test_tailored_resume_orders_by_job_and_invents_nothing():
    p = _profile()
    c = applyplus.tailored_content(p, "We use Python and FastAPI. SQL is a plus.", "Backend Engineer")
    assert c["skills"][:2] == ["Python", "FastAPI"] or c["skills"][0] in ("Python", "FastAPI")
    assert set(c["skills"]) == {"Java", "Python", "SQL", "React", "FastAPI"}
    assert c["projects"][0]["name"] == "Ledger API"
    assert "Backend Engineer" in c["summary"]
    pdf = applyplus.resume_pdf(c)
    text = PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    assert "Asha Rao" in text and "Ledger API" in text and "SKILLS" in text


def test_letter_template_and_ai(monkeypatch):
    p = _profile()
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    t = applyplus.letter(p, "Acme", "Backend Engineer", "Python FastAPI")
    assert t["made_with"] == "template" and "Acme" in t["cover_letter"] and "Asha Rao" in t["cover_letter"]
    seen = {}

    def fake(system, user, schema, name):  # noqa: ARG001
        seen["user"] = user
        return {"cover_letter": "Hi", "why_company": "Because", "about_project": "Ledger"}
    a = applyplus.letter(p, "Acme", "Backend Engineer", "Python", chat=fake)
    assert a["made_with"] == "ai" and a["why_company"] == "Because"
    assert "9876543210" not in seen["user"] and "asha@example.com" not in seen["user"]

    def broken(*a, **k):
        raise RuntimeError("down")
    assert applyplus.letter(p, "Acme", "X", "", chat=broken)["made_with"] == "template"


@pytest.mark.parametrize("text,status", [
    ("Thank you for applying to Acme! We have received your application.", "applied"),
    ("Please complete the HackerRank coding test within 3 days", "assessment"),
    ("We would like to schedule an interview with you next week", "interview"),
    ("Unfortunately, we have decided to move forward with other candidates.", "rejected"),
    ("We are delighted to offer you the position. Your offer letter is attached.", "offer"),
    ("Your weekly newsletter", None),
])
def test_email_status(text, status):
    assert applyplus.email_status(text) == status


def test_match_application():
    rows = [{"id": 1, "company": "Acme", "title": "SDE"}, {"id": 2, "company": "Infosys", "title": "Systems Engineer"}]
    assert applyplus.match_application(rows, "Your application at Infosys")["id"] == 2
    assert applyplus.match_application(rows, "Hello", "careers@acme.com")["id"] == 1
    assert applyplus.match_application(rows, "Hello from nobody") is None


def test_followup_text():
    p = _profile()
    app = {"company": "Acme", "title": "SDE", "applied_on": "2026-12-01", "skills_matched": ["python"]}
    f = applyplus.followup_text(app, p)
    assert "Acme" in f and "2026-12-01" in f and "Asha Rao" in f
    assert "referring" in applyplus.followup_text(app, p, "referral")


def test_save_answers_skips_secrets(tmp_path):
    con = apps_mod.connect(tmp_path / "apps.db")
    row = apps_mod.record(con, "https://x.com/1", "applied", company="Acme")
    n = apps_mod.save_answers(con, row["id"], [
        {"q": "Notice period", "a": "Immediate"}, {"q": "Password", "a": "secret"},
        {"q": "PAN number", "a": "ABCDE1234F"}, {"q": "Notice period", "a": "15 days"},
        {"q": "", "a": "x"}])
    assert n == 2
    assert apps_mod.answers_for(con, row["id"]) == [
        {"at": apps_mod.answers_for(con, row["id"])[0]["at"], "page": "",
         "question": "Notice period", "answer": "15 days", "how": ""}]


def test_api_flow(client, tmp_path, monkeypatch):  # noqa: F811
    from webapp import api

    monkeypatch.setattr(api.Paths, "apps_db", tmp_path / "own-apps.db")  # not shared with other tests

    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed_jobs(api.Paths.jobs_db)
    hits = client.post("/api/today", json={"hours": 24}).json()["hits"]
    first, second = hits[0], hits[1]

    nxt = client.post("/api/apply/next", json={"skip_ids": [first["id"]], "count": 5}).json()
    assert first["id"] not in [j["id"] for j in nxt["jobs"]] and nxt["left"] >= 1

    r = client.post("/api/apply/intent", json={"url": first["link"], "job_id": first["id"],
                                               "company": first["company"], "title": first["title"],
                                               "tailored": True, "queue": True}).json()
    assert r["prior"] == []
    it = client.get("/api/apply/intent", params={"url": first["link"]}).json()["intent"]
    assert it["resume_id"] == f"tailored:{first['id']}" and it["queue"] is True

    # Submit pressed: answers kept, not marked applied yet
    s = client.post("/api/apply/submitted", json={
        "url": first["link"], "job_id": first["id"], "company": first["company"],
        "title": first["title"], "answers": [{"q": "Notice period", "a": "Immediate"}]}).json()
    assert s["status"] == "saved" and s["answers_saved"] == 1
    # thank-you page: applied
    s = client.post("/api/apply/submitted", json={
        "url": first["link"], "job_id": first["id"], "company": first["company"],
        "title": first["title"], "confirmed": True}).json()
    assert s["status"] == "applied"
    ans = client.get(f"/api/applications/{s['app_id']}/answers").json()["answers"]
    assert ans[0]["answer"] == "Immediate"

    # the same company again: warned, and the Today row shows it
    r = client.post("/api/apply/intent", json={"url": second["link"], "job_id": second["id"],
                                               "company": second["company"], "title": first["title"]}).json()
    assert r["prior"] and r["prior"][0]["same_role"]
    row2 = next(h for h in client.post("/api/today", json={"hours": 24}).json()["hits"] if h["id"] == second["id"])
    assert row2["applied_before"]

    pdf = client.get("/api/apply/resume.pdf", params={"job_id": first["id"]})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    let = client.post("/api/apply/letter", json={"job_id": first["id"]}).json()
    assert let["made_with"] == "template" and first["company"] in let["cover_letter"]

    e = client.post("/api/applications/email", json={
        "text": f"{first['company']}: we would like to schedule an interview"}).json()
    assert e["status"] == "interview" and e["match"]["id"] == s["app_id"] and not e["saved"]
    e = client.post("/api/applications/email", json={
        "text": f"{first['company']}: we would like to schedule an interview", "save": True}).json()
    assert e["saved"]
    assert client.get(f"/api/applications/{s['app_id']}").json()["status"] == "interview"

    f = client.get(f"/api/applications/{s['app_id']}/followup").json()["text"]
    assert first["company"] in f
    assert client.get("/api/applications/email/scan").json()["enabled"] is False
