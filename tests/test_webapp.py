"""The web app API: profile, private search, government eligibility, status tracking."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from radar.config import Config
from radar.govt import GovtNotice, GovtPost, connect
from radar.main import process
from radar.models import Job
from radar.sources.base import SourceResult
from radar.store import Store
from radar.tracking import Entry, weekly_counts
from tests.test_profile_search_govt import ANSWERS
from webapp import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(api.Paths, "root", tmp_path)
    monkeypatch.setattr(api.Paths, "jobs_db", tmp_path / "data" / "jobs.db")
    monkeypatch.setattr(api.Paths, "govt_db", tmp_path / "data" / "govt.db")
    monkeypatch.setattr(api.Paths, "status", tmp_path / "status.csv")
    monkeypatch.setattr(api.Paths, "profile", tmp_path / "data" / "my_profile.json")
    monkeypatch.setattr(api.Paths, "data", tmp_path / "data")
    monkeypatch.setattr(api.Paths, "home", tmp_path / "data")
    return TestClient(api.app)


def _seed_jobs(path):
    jobs = [
        Job(source="lever", source_job_id=str(i), company="Example Labs", title=t,
            url=f"https://jobs.lever.co/x/{i}", cities=["bengaluru"],
            description="Freshers welcome. Python, FastAPI and SQL. " * 20)
        for i, t in [(1, "Python Developer"), (2, "Backend Developer"), (3, "Test Jerin")]
    ]
    with Store(path) as store:
        process(Config(), [SourceResult("lever", "x", jobs=jobs)], store, datetime.now(UTC))


def test_flow(client):
    m = client.get("/api/meta").json()
    assert not m["has_profile"] and not m["ai"]
    assert any(q["id"] == "dob" and q["private"] for q in m["questions"])
    assert client.post("/api/private/search", json={}).status_code == 400

    r = client.post("/api/profile", json={"answers": ANSWERS, "use_ai": True}).json()
    assert "rules" in r["note"].lower()
    assert client.get("/api/profile").json()["eligibility"]["category"] == "OBC"

    d = client.get("/api/private/defaults").json()
    assert d["cities"] == ["Bengaluru", "Hyderabad"] and "python" in d["skills"]

    _seed_jobs(api.Paths.jobs_db)
    body = {"cities": d["cities"], "levels": d["levels"], "days": 14}
    hits = client.post("/api/private/search", json=body).json()["hits"]
    titles = [h["title"] for h in hits]
    assert "Python Developer" in titles and "Test Jerin" not in titles
    first = hits[0]
    detail = client.get(f"/api/private/job/{first['id']}").json()
    assert "Python" in detail["description"]
    assert client.post(f"/api/private/job/{first['id']}/fit").status_code == 503  # no key

    client.post("/api/status", json={"url": first["link"], "company": first["company"],
                                     "title": first["title"], "status": "applied"})
    after = [h["id"] for h in client.post("/api/private/search", json=body).json()["hits"]]
    assert first["id"] not in after  # applied jobs leave the list
    apps = client.get("/api/applications").json()
    assert apps["rows"][0]["status"] == "applied"
    assert client.get("/api/numbers").json()["week"]["applied"] == 1
    assert client.post("/api/status", json={"url": "u", "status": "bogus"}).status_code == 400


def test_govt(client):
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    con = connect(api.Paths.govt_db)
    for i, post in enumerate([GovtPost(post_name="Programmer", accepts_mca=True),
                              GovtPost(post_name="Engineer", accepts_mca=False,
                                       required_degrees=["B.E./B.Tech"])]):
        con.execute("INSERT INTO notices (source, org_type, state, title, url, first_seen, "
                    "read_with, fields) VALUES ('KPSC','State','Karnataka',?,?,'2026-12-17',"
                    "'rules',?)", (f"Notice {i}", f"https://k/{i}.pdf",
                                   GovtNotice(posts=[post]).model_dump_json()))
    con.commit()
    rows = {r["title"]: r["status"] for r in client.get("/api/govt/notices").json()["rows"]}
    assert rows == {"Notice 0": "eligible", "Notice 1": "not_eligible"}


def test_frontend_served(client):
    if not (api.STATIC / "index.html").exists():
        pytest.skip("frontend not built")
    assert "<div id=\"root\">" in client.get("/").text


def test_task_unknown(client):
    assert client.post("/api/tasks/nope").status_code == 404


def test_weekly_counts():
    entries = [Entry("u1", "A", "T", "applied", "2026-12-07"),
               Entry("u1", "A", "T", "interview", "2026-12-10"),
               Entry("u2", "B", "T", "applied", "2026-12-01")]
    assert weekly_counts(entries, date(2026, 12, 12), weeks=2) == [
        {"week": "2026-11-30", "applied": 1, "replies": 0, "interviews": 0},
        {"week": "2026-12-07", "applied": 1, "replies": 1, "interviews": 1},
    ]


def test_dotenv_with_bom(tmp_path, monkeypatch):
    from radar.main import _load_dotenv

    monkeypatch.delenv("JR_TEST_KEY", raising=False)
    (tmp_path / ".env").write_text("\ufeffJR_TEST_KEY=abc\n", encoding="utf-8")
    _load_dotenv(tmp_path / ".env")
    import os

    assert os.environ["JR_TEST_KEY"] == "abc"


def test_static_types_even_if_windows_registry_is_wrong(client):
    import mimetypes

    mimetypes.add_type("text/plain", ".css")  # what a broken registry does
    from importlib import reload

    reload(api)
    from fastapi.testclient import TestClient

    c = TestClient(api.app)
    css = next((api.STATIC / "assets").glob("*.css")).name
    js = next((api.STATIC / "assets").glob("*.js")).name
    assert c.get(f"/assets/{css}").headers["content-type"].startswith("text/css")
    assert "javascript" in c.get(f"/assets/{js}").headers["content-type"]


def test_dashboard(client):
    empty = client.get("/api/dashboard").json()
    assert empty["jobs"] == {} and empty["apps"]["applied"] == 0
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    from webapp import api as a
    _seed_jobs(a.Paths.jobs_db)
    d = client.get("/api/dashboard").json()
    assert d["jobs"]["new_24h"] >= 2 and d["top"] and d["top"][0]["title"]


def test_today_list(client):
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed_jobs(api.Paths.jobs_db)
    r = client.post("/api/today", json={"hours": 24, "target": 30}).json()
    titles = [h["title"] for h in r["hits"]]
    assert "Python Developer" in titles and "Test Jerin" not in titles
    first = r["hits"][0]
    assert first["tier"] == "sure" and first["apply_kind"] == "autofill"
    assert r["summary"]["target"] == 30 and r["summary"]["applied_today"] == 0
    client.post("/api/status", json={"url": first["link"], "company": first["company"],
                                     "title": first["title"], "status": "applied",
                                     "job_id": first["id"]})
    r2 = client.post("/api/today", json={"hours": 24}).json()
    assert r2["summary"]["applied_today"] == 1
    assert next(h for h in r2["hits"] if h["id"] == first["id"])["applied"]


def test_source_keys(client, monkeypatch):
    for k in ("BRAVE_API_KEY", "GMAIL_APP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("JOBRADAR_HOME", str(api.Paths.home))
    api.Paths.home.mkdir(parents=True, exist_ok=True)
    assert not client.get("/api/sources/keys").json()["keys"]["BRAVE_API_KEY"]["set"]
    r = client.post("/api/sources/keys", json={"values": {"BRAVE_API_KEY": "BSAabcdef123456",
                                                          "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop"}})
    assert r.status_code == 200
    env = (api.Paths.home / ".env").read_text()
    assert "BRAVE_API_KEY=BSAabcdef123456" in env and "GMAIL_APP_PASSWORD=abcdefghijklmnop" in env
    k = client.get("/api/sources/keys").json()["keys"]
    assert k["BRAVE_API_KEY"]["set"] and "abcdef" not in k["BRAVE_API_KEY"]["hint"]
    assert client.post("/api/sources/keys", json={"values": {"PATH": "x"}}).status_code == 400


def test_sources_check(client):
    assert client.get("/api/sources/check").json()["rows"] == []
    _seed_jobs(api.Paths.jobs_db)
    rows = client.get("/api/sources/check").json()["rows"]
    assert rows[0]["source"] == "lever" and rows[0]["fetched"] == 3 and rows[0]["failed"] == 0


def test_today_other_batch_and_new_job_notice(client):
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed_jobs(api.Paths.jobs_db)
    base = client.post("/api/today", json={"hours": 24}).json()
    year = base["my_batch"]
    assert year and base["other_batch"] == []

    from datetime import UTC, datetime, timedelta

    from radar.config import Config
    from radar.main import process
    from radar.models import Job
    from radar.sources.base import SourceResult
    from radar.store import Store

    now = datetime.now(UTC)

    def job(n, title, text):
        return Job(source="telegram", source_job_id=n, company=f"Zed{n}", title=title,
                   location_raw="Bengaluru", cities=["bengaluru"], posted_at=now,
                   url=f"https://jobs.lever.co/zed{n}/1234567{n}", description=text + " Python. " * 50)

    with Store(api.Paths.jobs_db) as store:
        process(Config(), [SourceResult("telegram", "x", jobs=[
            job("1", "Python Developer", f"Freshers. Eligible batch: {year + 1}, {year + 2}."),
            job("2", "Java Developer", f"Freshers. Eligible batch: {year}, {year + 1}."),
            job("3", "Web Developer", f"Freshers. Batch: {year - 2} or later."),
            job("4", "Senior Developer", "8+ years of experience."),
        ])], store, now)
    r = client.post("/api/today", json={"hours": 24}).json()
    assert [h["company"] for h in r["other_batch"]] == ["Zed1"]
    shown = {h["company"] for h in r["hits"]}
    assert {"Zed2", "Zed3"} <= shown and not {"Zed1", "Zed4"} & shown
    ev = api._announce_new((now - timedelta(seconds=2)).isoformat())
    assert ev["count"] == len(r["hits"]) and ev["near"] <= ev["count"]
    assert api._announce_new((now + timedelta(minutes=5)).isoformat()) is None
