"""Hiring drives page reader, calendar, reminders and Top picks."""

import json
from datetime import date

from radar import drives
from tests.test_profile_search_govt import ANSWERS
from tests.test_webapp import _seed_jobs, client  # noqa: F401
from webapp import api

TODAY = date(2026, 12, 17)


def test_read_open_page_with_last_date():
    t = ("TCS NQT hiring for 2025 batch and 2026 passouts. Registration is now open. "
         "Last date to apply: 28 December 2026. Apply now.")
    r = drives.read_page(t, TODAY)
    assert r["status"] == "open"
    assert r["last_date"] == "2026-12-28"
    assert r["batches"] == ["2025", "2026"]
    assert "Registration" in r["snippet"]


def test_read_closed_and_past_deadline():
    closed = drives.read_page("Registrations are closed. Watch this space.", TODAY)
    assert closed["status"] == "closed"
    r = drives.read_page("Apply now! Last date: Dec 1, 2026", TODAY)
    assert r["status"] == "closed" and r["last_date"] == "2026-12-01"
    assert drives.read_page("About our graduate programme.", TODAY)["status"] == "unknown"


def test_drives_yaml_loads():
    rows = drives.load("drives.yaml")
    assert len(rows) >= 10 and all(d.url.startswith("https://") for d in rows)


def _state(client, url, **kw):  # noqa: F811
    st = drives.DriveState(name="Test drive", company="TestCo", url=url, **kw)
    drives.save_state(api.Paths.home / "drives.json", {url: st})


def test_picks_calendar_and_reminders(client, monkeypatch):  # noqa: F811
    api.Paths.home.mkdir(parents=True, exist_ok=True)
    (api.Paths.root / "drives.yaml").write_text(
        "- name: Test drive\n  company: TestCo\n  url: https://example.com/drive\n",
        encoding="utf-8")
    last = date.today().toordinal() + 3
    _state(client, "https://example.com/drive", status="open",
           last_date=date.fromordinal(last).isoformat())

    r = client.get("/api/picks").json()
    assert not r["has_profile"] and r["must"] == []
    assert r["drives"][0]["status"] == "open" and r["drives"][0]["days_left"] == 3
    assert any(e["kind"] == "drive" for e in r["calendar"])
    assert r["closing"] and r["closing"][0]["title"] == "Test drive"

    sent = []
    monkeypatch.setattr(api.BUS, "publish", sent.append)
    assert len(api.reminders()) == 1 and "in 3 days" in sent[0]["text"]
    assert api.reminders() == []  # only once

    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    _seed_jobs(api.Paths.jobs_db)
    must = client.get("/api/picks").json()["must"]
    assert must and must[0]["why"]
    assert all(m["title"] != "Test Jerin" for m in must)
    assert json.loads((api.Paths.home / "drives.json").read_text(encoding="utf-8"))
