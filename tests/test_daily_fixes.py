"""v6.34: what went wrong on a normal day with real job posts."""

from datetime import UTC, datetime, timedelta

import pytest

from radar import today
from radar.applications import connect
from radar.itrole import by_title, verdict
from radar.search import is_it_job
from radar.tracking import append_status, read_status, remove_status
from tests.it_titles import NO, UNSURE, YES
from tests.test_today import NOW, _sj
from tests.test_webapp import client  # noqa: F401 - fixture
from webapp import api

READ = "You will test software, write SQL and Python scripts and log defects. " * 8
URL = "https://ptc.wd1.myworkdayjobs.com/PTC/job/Pune/Associate-QA-Analyst_JR113320"


def _job(i, title, desc="", url="", company="Acme"):
    j = _sj(i, title)
    j.description = desc
    j.company = company
    if url:
        j.url = j.apply_url = url
    return j


def _build(jobs, **kw):
    return today.build(jobs, cities=["bengaluru"], now=NOW, **kw)


def test_real_titles():
    assert [t for t in YES if by_title(t) == "no"] == []
    assert [t for t in NO if by_title(t) == "yes"] == []
    assert sum(by_title(t) == "yes" for t in YES) >= len(YES) - 3
    assert sum(by_title(t) == "no" for t in UNSURE) == 0


def test_job_text_decides_an_open_title():
    it = ("You will write code in Java and Python, use SQL databases and Git, and fix bugs in "
          "web applications with the software team. ") * 3
    plant = ("Bachelor in mechanical engineering. Work on the shop floor of the manufacturing "
             "plant with AutoCAD and HVAC drawings. ") * 4
    assert verdict("Graduate Engineer Trainee") == "unsure"
    assert verdict("Graduate Engineer Trainee", it) == "yes"
    assert verdict("Graduate Engineer Trainee", plant) == "no"
    assert not is_it_job(_job(1, "Credit Risk Analyst I", it))
    assert is_it_job(_job(2, "Service Desk Trainee"))


def test_unread_and_open_titles_are_kept_apart_with_a_reason():
    lst = "Test Engineer\nAcme · Pune\nExperience: Entry level (no years stated)"
    hits = {h.job.id: h for h in _build([
        _job(1, "Test Engineer", lst), _job(2, "Graduate Engineer Trainee"),
        _job(3, "Retail Team Member", "Freshers welcome. " + "Greet shoppers. " * 30)])}
    assert hits[1].tier == "likely" and hits[1].unread
    assert hits[2].tier == "check" and "IT work" in hits[2].note
    assert 3 not in hits


def test_same_official_link_is_one_row_and_knows_you_applied():
    a = _job(1, "Associate QA Analyst", READ, URL, "PTC")
    b = _job(2, "Associate QA Analyst - Pune", READ, URL + "?utm_source=telegram", "PTC Inc")
    assert len(_build([a, b])) == 1
    hit = _build([a, b], tracked_ids={2})
    assert len(hit) == 1 and hit[0].applied
    assert _build([a, b], hidden_ids={1}) == []


def test_roundup_link_with_different_roles_stays_two_rows():
    jobs = [_job(1, "Python Developer", "Freshers welcome. " + READ, URL),
            _job(2, "Network Support Engineer", "Freshers welcome. " + READ, URL)]
    assert len(_build(jobs)) == 2


def test_company_page_beats_the_list_that_says_fresher():
    listed = _job(1, "Test Engineer", "Test Engineer\nExperience: Fresher", URL, "PTC")
    official = _job(2, "Test Engineer", "Requires 3-5 years of experience. " + READ, URL, "PTC")
    assert len(_build([listed])) == 1
    assert _build([listed, official]) == []


def test_remove_status(tmp_path):
    p = tmp_path / "status.csv"
    append_status(URL, "PTC", "QA", "applied", p)
    append_status("https://x.com/jobs/1234", "X", "Dev", "applied", p)
    assert remove_status(URL + "?utm_source=a", p) == 1
    assert len(read_status(p)) == 1 and remove_status(URL, p) == 0


@pytest.fixture
def day(client, tmp_path, monkeypatch):  # noqa: F811
    """The app with three jobs on Today."""
    from radar.config import Config
    from radar.main import process
    from radar.models import Job
    from radar.sources.base import SourceResult
    from radar.store import Store
    from tests.test_profile_search_govt import ANSWERS

    monkeypatch.setattr(api.Paths, "apps_db", tmp_path / "apps.db")
    connect(tmp_path / "apps.db").close()
    monkeypatch.setattr(api, "OPENED", {})
    monkeypatch.setattr(api, "QUEUE_VIEW", {})
    client.post("/api/profile", json={"answers": ANSWERS, "use_ai": False})
    now = datetime.now(UTC)
    jobs = [Job(source="greenhouse", source_job_id=str(i), company=f"Co{i}", title=t,
                url=f"https://job-boards.greenhouse.io/co{i}/jobs/{i}000", cities=["bengaluru"],
                location_raw="Bengaluru, India", posted_at=now - timedelta(hours=h),
                description="Freshers welcome. " + READ, jd_complete=True)
            for i, t, h in [(1, "Python Developer", 2), (2, "QA Engineer", 3),
                            (3, "Java Developer", 30)]]
    with Store(api.Paths.jobs_db) as store:
        process(Config(), [SourceResult("greenhouse", "x", jobs=jobs)], store, now)
    return client


def _today(c, hours=48):
    return {h["title"]: h for h in c.post("/api/today", json={"hours": hours}).json()["hits"]}


def _mark(c, h, status):
    return c.post("/api/status", json={"url": h["link"], "company": h["company"],
                                       "title": h["title"], "status": status,
                                       "job_id": h["id"]}).json()


def test_hide_leaves_the_list_and_undo_brings_it_back(day):
    hits = _today(day)
    assert len(hits) == 3
    r = _mark(day, hits["QA Engineer"], "not_interested")
    assert "QA Engineer" not in _today(day)  # it used to stay with a green "Applied"
    assert not r["applied_on"]
    day.post("/api/apply/track/undo", json={"app_id": r["id"], "created": r["created"],
                                            "before": r["before"]})
    assert not _today(day)["QA Engineer"]["applied"]


def test_undo_and_delete_forget_the_application_everywhere(day):
    h = _today(day)["QA Engineer"]
    r = _mark(day, h, "applied")
    assert _today(day)["QA Engineer"]["applied"]
    day.delete(f"/api/applications/{r['id']}")
    t = day.post("/api/today", json={"hours": 48}).json()
    assert not any(x["applied"] for x in t["hits"]) and t["summary"]["applied_today"] == 0


def test_queue_keeps_your_filters_and_skips_open_tabs(day):
    hits = _today(day)
    for t in ("Python Developer", "QA Engineer"):  # opened together in two tabs
        day.post("/api/apply/intent", json={"url": hits[t]["link"], "job_id": hits[t]["id"],
                                            "queue": True, "view": {"hours": 48}})
    # the extension asks with its own default of 24 hours
    r = day.post("/api/apply/next", json={"hours": 24, "skip_ids": []}).json()
    assert [j["title"] for j in r["jobs"]] == ["Java Developer"]
    assert _today(day)["QA Engineer"]["opened"]
