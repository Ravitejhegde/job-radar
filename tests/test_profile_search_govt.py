"""Profile building, profile-driven search, government notices and the OpenRouter client."""

from datetime import date

import httpx
import pytest

from radar import ai
from radar.config import Config
from radar.govt import GovtNotice, GovtPost, check, find_links, read_by_rules
from radar.me import (
    Eligibility,
    apply_to_config,
    build_profile,
    load_profile,
    redact,
    save_profile,
)
from radar.models import Job
from radar.prefilter import is_junk_title, location_ok
from radar.search import Filters, level_of, search
from radar.store import StoredJob

ANSWERS = {
    "full_name": "Test Person",
    "email": "me@example.com",
    "phone": "+91 98765 43210",
    "degree": "MCA",
    "grad_year": "2026",
    "skills": "Python, FastAPI, reactjs, PostgreSQL, Docker, git, Kubernetes",
    "strong_skills": "python, sql, fastapi",
    "projects": "CVisify - Python, FastAPI, React - resume builder",
    "years_exp": "0",
    "target_roles": "Python developer, Backend developer",
    "cities": ["Bengaluru", "Hyderabad"],
    "work_modes": ["Onsite", "Hybrid", "Remote"],
    "job_types": ["Full time"],
    "avoid_words": "sales, SAP",
    "dob": "2001-05-10",
    "category": "OBC",
    "languages": "Kannada, English",
}


def _sj(i, title, desc="", cities=("bengaluru",), remote=False, loc="Bengaluru", exp=None,
        verdict="maybe", score=50, company="Acme"):
    return StoredJob(
        id=i, title=title, company=company, cities=list(cities), remote=remote,
        location_raw=loc, url=f"https://x/{i}", apply_url=None, verdict=verdict, score=score,
        reasons=[], flags=[], evidence={}, must_missing=[], exp_min=exp, posted_at=None,
        first_seen="2026-12-17T00:00:00+00:00", sources=["lever"], company_tier=None,
        description=desc,
    )


def test_rules_profile_and_config(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    p, note = build_profile(ANSWERS)
    assert "rules" in note.lower()
    assert p.career.level == "fresher"
    assert "python" in [s.lower() for s in p.career.skills.all()]
    assert p.career.top_skills[:2] == ["python", "sql"]
    assert p.eligibility.category == "OBC" and p.eligibility.dob == "2001-05-10"
    assert p.career.projects[0].name == "CVisify"
    path = save_profile(p, tmp_path / "me.json")
    assert load_profile(path).career.target_roles == ["Python developer", "Backend developer"]
    cfg = apply_to_config(Config(), p)
    assert cfg.profile.skills.must_have == ["python", "sql", "fastapi"]
    assert cfg.locations.preferred_cities == ["bengaluru"]
    assert cfg.locations.other_ok_cities == ["hyderabad"]
    assert "sap" in cfg.screening.skip_title_words
    assert any("python developer" in q for q in cfg.adzuna.queries)


def test_ai_profile_never_sees_personal_details(monkeypatch):
    seen = {}

    def fake(system, user, schema, **kw):
        seen["user"] = user
        return {"headline": "MCA fresher", "skills": {"languages": ["Python"]},
                "target_roles": [], "top_skills": ["Python"]}

    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(ai, "chat_json", fake)
    p, note = build_profile({**ANSWERS, "resume_text": "call 9876543210 or a@b.com"})
    assert note == "Built with AI."
    for secret in ("Test Person", "me@example.com", "98765", "2001-05-10", "OBC", "a@b.com"):
        assert secret not in seen["user"]
    assert p.career.target_roles == ["Python developer", "Backend developer"]  # rules fill gaps


def test_redact():
    assert redact("mail a.b@c.in, call +91 98765 43210") == "mail [email], call [phone]"


def test_junk_and_foreign_remote():
    assert is_junk_title("Test Employee - Executive") and is_junk_title("Test Jerin")
    assert not is_junk_title("Test Engineer") and not is_junk_title("Software Engineer")
    job = Job(source="greenhouse", source_job_id="1", company="Twilio", title="Support",
              url="https://x", location_raw="Remote - Japan", cities=["bengaluru"], remote=True)
    assert not location_ok(job, Config())


def test_search_filters_and_match():
    jobs = [
        _sj(1, "Python Developer", "We use Python, FastAPI and PostgreSQL. Freshers welcome."),
        _sj(2, "Senior Backend Engineer", "Python"),
        _sj(3, "Test Jerin"),
        _sj(4, "Frontend Developer", "React", cities=(), remote=True, loc="Remote - Japan"),
        _sj(5, "Java Developer", "Java Spring", cities=("pune",), loc="Pune"),
    ]
    f = Filters(cities=["bengaluru", "hyderabad"], levels=["fresher", "entry", "unclear"],
                any_skills=["Python", "FastAPI", "PostgreSQL", "Docker"])
    hits = search(jobs, f)
    assert [h.job.id for h in hits] == [1]
    assert hits[0].match_pct == 75
    assert level_of(jobs[1]) == "senior"
    assert search(jobs, Filters(families=["Frontend"], cities=[])) == []
    assert [h.job.id for h in search(jobs, Filters(cities=[], keyword="spring"))] == [5]


def test_govt_links_and_rules():
    html = """<a href="/adv/12.pdf">Recruitment of Assistant Programmer - Advt 12/2026</a>
              <a href="/res.pdf">Result of written exam</a><a href="/about">About us</a>"""
    links = find_links("https://psc.example.gov.in/", html)
    assert [lk.url for lk in links] == ["https://psc.example.gov.in/adv/12.pdf"]
    text = ("Qualification: MCA or B.E. in Computer Science. Age: 21 to 35 years. "
            "Last date for receipt of applications: 15/01/2027. Knowledge of Kannada is "
            "compulsory.")
    n = read_by_rules(text, "Assistant Programmer")
    assert n.last_date == "2027-01-15" and n.language_required == "Kannada"
    assert n.posts[0].age_max == 35 and n.posts[0].accepts_mca


def test_govt_eligibility():
    me = Eligibility(dob="2001-05-10", category="OBC", degree="MCA", marks="72%",
                     languages=["Kannada", "English"], home_state="Karnataka")
    ok = GovtNotice(last_date="2027-01-15", posts=[GovtPost(post_name="Programmer",
                    accepts_mca=True, age_max=30)])
    assert check(ok, me, date(2026, 12, 17)).status == "eligible"
    old = ok.model_copy(update={"posts": [GovtPost(post_name="P", accepts_mca=True,
                                                   age_max=20)]})
    v = check(old, me, date(2026, 12, 17))
    assert v.status == "not_eligible" and "age" in v.reasons[0]
    btech = GovtNotice(posts=[GovtPost(post_name="Engineer", accepts_mca=False,
                                       required_degrees=["B.E./B.Tech"])])
    assert check(btech, me).status == "not_eligible"
    anygrad = GovtNotice(posts=[GovtPost(post_name="PO", accepts_any_graduate=True)])
    assert check(anygrad, me).status == "eligible"
    unclear = GovtNotice(posts=[GovtPost(post_name="Clerk")])
    assert check(unclear, me).status == "check"
    closed = GovtNotice(last_date="2026-01-01", posts=[GovtPost(accepts_mca=True)])
    assert check(closed, me, date(2026, 12, 17)).status == "closed"
    telugu = GovtNotice(language_required="Telugu", posts=[GovtPost(accepts_mca=True)])
    assert check(telugu, me).status == "not_eligible"


def test_ai_client_fallbacks(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ai.AIUnavailable):
        ai.chat_json("s", "u", {})
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setenv("OPENROUTER_MODELS", "a:free,b:free")
    calls = []

    def handler(request):
        body = request.read().decode()
        calls.append(body)
        if '"a:free"' in body:
            return httpx.Response(429, json={})
        return httpx.Response(200, json={"choices": [{"message": {
            "content": '```json\n{"fit": 80}\n```'}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert ai.chat_json("s", "u", {}, client=client) == {"fit": 80}
    assert len(calls) == 2


def test_dashboard_new_tabs(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import radar.me as me_mod
    from radar.govt import connect
    from radar.main import process
    from radar.sources.base import SourceResult
    from radar.store import Store

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    prof = tmp_path / "my_profile.json"
    save_profile(build_profile(ANSWERS, use_ai=False)[0], prof)
    monkeypatch.setattr(me_mod, "PROFILE_PATH", prof)
    db = tmp_path / "jobs.db"
    job = Job(source="lever", source_job_id="1", company="Example Labs",
              title="Python Developer", url="https://jobs.lever.co/x/1", cities=["bengaluru"],
              description="Freshers welcome. Python, FastAPI and SQL. " * 20)
    with Store(db) as store:
        from datetime import UTC, datetime

        process(Config(), [SourceResult("lever", "x", jobs=[job])], store, datetime.now(UTC))
    con = connect(tmp_path / "govt.db")
    con.execute("INSERT INTO notices (source, org_type, state, title, url, first_seen, "
                "read_with, fields) VALUES ('KPSC','State','Karnataka','Programmer posts',"
                "'https://k/1.pdf','2026-12-17','rules',?)",
                (GovtNotice(posts=[GovtPost(post_name="Programmer", accepts_mca=True)])
                 .model_dump_json(),))
    con.commit()
    app = AppTest.from_file(str(Path(__file__).parent.parent / "dashboard" / "app.py"),
                            default_timeout=60)
    app.run()
    app.sidebar.text_input[0].set_value(str(db))
    app.sidebar.text_input[1].set_value(str(tmp_path / "govt.db"))
    app.run()
    assert not app.exception
    frames = [df.value for df in app.dataframe]
    private = next(f for f in frames if "match %" in f.columns)
    assert private["title"].tolist() == ["Python Developer"]
    govt = next(f for f in frames if "status" in f.columns and "org" in f.columns)
    assert govt["status"].tolist() == ["eligible"]
