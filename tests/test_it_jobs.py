"""All IT jobs page, relevance or freshness sort, dashboard counts that match the job pages."""

from datetime import UTC, datetime, timedelta

from radar.config import Config
from radar.main import process
from radar.models import Job
from radar.sources.base import SourceResult
from radar.store import Store
from tests.test_profile_search_govt import ANSWERS
from tests.test_webapp import client  # noqa: F401 - fixture
from webapp import api

NOW = datetime.now(UTC)


def _seed(path):
    rows = [
        (1, "Python Developer", ["bengaluru"], NOW - timedelta(hours=3)),
        (2, "Senior Staff Software Engineer", ["bengaluru"], NOW - timedelta(hours=5)),
        (3, "Sales Executive", ["bengaluru"], NOW - timedelta(hours=2)),
        (4, "Network Engineer", ["pune"], NOW - timedelta(hours=1)),
        (5, "Backend Developer", ["bengaluru"], NOW - timedelta(days=3)),  # posted earlier
        (6, "SAP ABAP Consultant", ["hyderabad"], NOW - timedelta(days=2)),
        (7, "Data Analyst", ["london"], NOW - timedelta(hours=4)),  # foreign: never shown
    ]
    jobs = [Job(source="lever", source_job_id=str(i), company="Example Labs", title=t,
                url=f"https://jobs.lever.co/x/{i}", cities=c, posted_at=when,
                location_raw="London, UK" if c == ["london"] else "",
                description="Freshers welcome. Python, FastAPI and SQL. " * 20)
            for i, t, c, when in rows]
    with Store(path) as store:
        process(Config(), [SourceResult("lever", "x", jobs=jobs)], store, NOW)


def _titles(res):
    return [h["title"] for h in res["hits"]]


def test_it_jobs_without_profile(client):  # noqa: F811
    _seed(api.Paths.jobs_db)
    res = client.post("/api/it/search", json={"hours": 168}).json()
    t = _titles(res)
    assert "Senior Staff Software Engineer" in t and "SAP ABAP Consultant" in t
    assert "Network Engineer" in t and "Sales Executive" not in t and "Data Analyst" not in t
    assert not res["has_profile"]

    day = _titles(client.post("/api/it/search", json={"hours": 24}).json())
    assert "Backend Developer" not in day and "SAP ABAP Consultant" not in day
    assert "Python Developer" in day

    fresh = _titles(client.post("/api/it/search", json={"hours": 168, "sort": "freshness"}).json())
    assert fresh[0] == "Network Engineer" and fresh[-1] == "Backend Developer"

    erp = _titles(client.post("/api/it/search", json={"families": ["ERP and CRM"]}).json())
    assert erp == ["SAP ABAP Consultant"]
    opts = client.get("/api/it/options").json()
    assert "Other IT" in opts["families"] and "Networking" in opts["families"]


def test_dashboard_24h_matches_private_jobs_page(client):  # noqa: F811
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed(api.Paths.jobs_db)
    d = client.get("/api/dashboard").json()["jobs"]
    defaults = client.get("/api/private/defaults").json()
    page = client.post("/api/private/search", json={
        "cities": defaults["cities"], "families": defaults["families"],
        "job_types": defaults["job_types"], "include_remote": defaults["include_remote"],
        "levels": defaults["levels"], "hours": 24}).json()
    assert d["new_24h"] == page["total_hits"]
    assert "Backend Developer" not in _titles(page)  # posted 3 days ago, though fetched today
    assert d["it_24h"] == client.post("/api/it/search", json={"hours": 24}).json()["total_hits"]
    assert d["it_24h"] >= 2

    rel = client.post("/api/it/search", json={"hours": 168}).json()
    assert rel["has_profile"] and rel["hits"][0]["match"] > 0
