"""Hourly scheduler, live events and the new private-job filters."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from radar import home
from radar.search import Filters, batch_years, degree_note, search
from radar.store import StoredJob
from webapp import api


def _paths(tmp_path, monkeypatch):
    for k, v in {"root": tmp_path, "home": tmp_path, "data": tmp_path,
                 "jobs_db": tmp_path / "jobs.db", "govt_db": tmp_path / "govt.db",
                 "status": tmp_path / "status.csv",
                 "profile": tmp_path / "my_profile.json"}.items():
        monkeypatch.setattr(api.Paths, k, v)


def test_schedule_tick(tmp_path, monkeypatch):
    _paths(tmp_path, monkeypatch)
    started = []
    monkeypatch.setattr(api.Task, "start", lambda self: started.append(self.name))
    now = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
    # never run before
    assert api.schedule_tick(now) == ["private_fetch", "govt_check", "drives_check"]
    home.save_meta(tmp_path, {"last_private_fetch": (now - timedelta(minutes=30)).isoformat(),
                              "last_govt_check": (now - timedelta(hours=7)).isoformat(),
                              "last_drives_check": (now - timedelta(hours=1)).isoformat()})
    started.clear()
    assert api.schedule_tick(now) == ["govt_check"]
    assert api.SCHEDULE["next_private_fetch"].startswith("2026-12-17T10:30")
    home.save_settings(tmp_path, {"fetch_every_minutes": 0})
    assert api.schedule_tick(now + timedelta(days=1)) == ["govt_check", "drives_check"]
    c = TestClient(api.app)
    assert c.post("/api/settings", json={"fetch_every_minutes": 5}).json()[
        "fetch_every_minutes"] == 15
    assert c.get("/api/schedule").json()["fetch_every_minutes"] == 15


def test_bus():
    b = api.Bus()
    b.publish({"type": "a"})
    b.publish({"type": "b"})
    assert [e["type"] for e in b.since(1)] == ["b"] and b.since(2) == []


def _job(i, desc, hours_ago, source="lever"):
    when = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    return StoredJob(
        id=i, title="Software Engineer", company="Acme", cities=["bengaluru"], remote=False,
        location_raw="Bengaluru", url=f"https://x/{i}", apply_url=None, verdict="apply",
        score=70, reasons=[], flags=[], evidence=[], must_missing=[], exp_min=None,
        posted_at=when, first_seen=when, sources=[source], company_tier=1, resume_variant=None,
        urls=[], description=desc, notified_at=None, closed_at=None,
    )


def test_degree_and_batch():
    j = _job(1, "Eligibility: B.E/B.Tech in CSE only. 2025 batch.", 1)
    assert degree_note(j) == "btech_only" and batch_years(j) == ["2025"]
    assert degree_note(_job(2, "B.Tech or MCA welcome", 1)) == ""
    assert batch_years(_job(3, "Open to 2023 - 2025 pass-outs", 1)) == ["2023", "2024", "2025"]


def test_posted_within_hours_and_filters():
    jobs = [_job(1, "Python. Any graduate.", 5), _job(2, "Python", 40, "greenhouse"),
            _job(3, "Python. B.Tech only. 2024 batch", 100)]
    f = Filters(levels=[], verdicts=[], posted_within_hours=24)
    assert [h.job.id for h in search(jobs, f)] == [1]
    f = Filters(levels=[], verdicts=[], posted_within_hours=48)
    assert {h.job.id for h in search(jobs, f)} == {1, 2}
    f = Filters(levels=[], verdicts=[], sources=["greenhouse"])
    assert [h.job.id for h in search(jobs, f)] == [2]
    f = Filters(levels=[], verdicts=[], hide_btech_only=True, batch_year="2025")
    assert {h.job.id for h in search(jobs, f)} == {1, 2}
