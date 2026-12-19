"""v6.23: the extension saves jobs you apply to on any site (tracker.js + /api/apply/track)."""

import os
from pathlib import Path

import pytest

from tests.test_webapp import client  # noqa: F401

EXT = Path(__file__).parent.parent / "extension"
PAGES = Path(__file__).parent / "fixtures" / "jobpages"


def test_track_saves_and_undo(client, tmp_path):  # noqa: F811
    (tmp_path / "data").mkdir(exist_ok=True)
    body = {"url": "https://www.linkedin.com/jobs/view/4100000001/", "company": "Acme Software",
            "title": "Backend Engineer", "location": "Bengaluru, Karnataka", "site": "LinkedIn",
            "jd": "Python, SQL and FastAPI. 6 - 9 LPA. Freshers welcome.", "confirmed": True}
    r = client.post("/api/apply/track", json=body).json()
    assert r["created"] and not r["already"]
    a = client.get(f"/api/applications/{r['app_id']}").json()
    assert a["status"] == "applied" and a["source"] == "LinkedIn"
    assert a["location"] == "Bengaluru, Karnataka"
    assert "python" in [s.lower() for s in a["skills_required"]]
    assert "Saved by the extension on LinkedIn" in a["events"][-1]["note"]
    # the same job again (LinkedIn list page, tracking params): not a second row
    again = client.post("/api/apply/track",
                        json={**body, "url": body["url"] + "?trk=abc"}).json()
    assert again["app_id"] == r["app_id"] and again["already"]
    # Undo on the note removes the new row
    undo = client.post("/api/apply/track/undo", json={"app_id": r["app_id"], "created": True})
    assert undo.json()["ok"]
    assert client.get(f"/api/applications/{r['app_id']}").status_code == 404


def test_track_undo_keeps_older_row(client, tmp_path):  # noqa: F811
    (tmp_path / "data").mkdir(exist_ok=True)
    url = "https://careers.zeta.tech/jobs/42"
    saved = client.post("/api/status", json={"url": url, "company": "Zeta", "title": "SDE",
                                             "status": "saved"}).json()
    r = client.post("/api/apply/track", json={"url": url, "title": "SDE", "company": "Zeta",
                                              "confirmed": False}).json()
    assert r["before"] == "saved" and not r["created"]
    a = client.get(f"/api/applications/{saved['id']}").json()
    assert a["status"] == "applied" and "please check" in a["events"][-1]["note"]
    client.post("/api/apply/track/undo", json={"app_id": saved["id"], "before": "saved"})
    assert client.get(f"/api/applications/{saved['id']}").json()["status"] == "saved"


def test_track_needs_a_job(client):  # noqa: F811
    assert client.post("/api/apply/track", json={"url": "https://x.com/a"}).status_code == 400
    bad = client.post("/api/apply/track", json={"url": "javascript:1", "title": "x"})
    assert bad.status_code == 400


@pytest.fixture(scope="module")
def page():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH") or None
        try:
            b = p.chromium.launch(executable_path=exe)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser: {exc}")
        yield b.new_page()
        b.close()


def _read(page, name):
    page.goto((PAGES / name).as_uri())
    page.add_script_tag(path=str(EXT / "tracker.js"))
    return page.evaluate("window.__jrExtract()")


def test_reads_schema_job(page):
    j = _read(page, "schema.html")
    assert j["title"] == "Backend Engineer (Fresher)" and j["company"] == "Acme Software"
    assert j["location"] == "Bengaluru, Karnataka, IN"
    assert j["salary"] == "INR 600000 - 900000 / year" and j["experience"] == "0+ years"
    assert j["jd"].startswith("Build APIs with Python and SQL") and j["posted"] == "2026-12-18"
    assert j["score"] >= 4
    assert page.evaluate("window.__pwned") is None  # the JD's HTML is never run


def test_reads_plain_career_page(page):
    j = _read(page, "plain.html")
    assert j["title"] == "Graduate Software Engineer" and j["company"] == "Zeta"
    assert j["location"] == "Hyderabad, Telangana" and j["work_mode"] == "Hybrid"
    assert j["experience"].startswith("0-1 years") and "LPA" in j["salary"]
    assert "Java and React" in j["jd"]
