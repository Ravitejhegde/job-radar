"""Tests for the pieces that finish the daily pipeline: status.csv, aliases, health, JSearch."""

import asyncio
import json
import sqlite3
from datetime import UTC, date, datetime, timedelta

import httpx

from radar import main as radar_main
from radar.config import Config, JSearchConfig, ScreeningConfig
from radar.emailer import build_email
from radar.health import source_health, warnings
from radar.main import process, split_tracked
from radar.models import Job
from radar.rank import pick_resume_variant
from radar.screen import screen
from radar.sources import jsearch
from radar.sources.base import SourceResult
from radar.store import Store, fingerprint
from radar.tracking import (
    append_status,
    canonical_url,
    follow_ups,
    manual_only,
    read_entries,
    read_status,
    week_stats,
)

NOW = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)
LONG = " Build APIs in Python and SQL for fintech products used across India." * 12


def _job(**kw):
    base = dict(
        source="lever",
        source_job_id="a1",
        company="Razorpay",
        title="Software Engineer",
        url="https://jobs.lever.co/razorpay/a1",
        apply_url="https://jobs.lever.co/razorpay/a1/apply",
        cities=["bengaluru"],
        description="Freshers welcome. MCA eligible." + LONG,
        posted_at=NOW,
    )
    base.update(kw)
    return Job(**base)


def _res(*jobs, source="lever", target="razorpay", error=None):
    return SourceResult(source, target, jobs=list(jobs), error=error)


# ------------------------------------------------------------------ status.csv


def test_canonical_url_drops_tracking_and_slash():
    a = "https://Jobs.Lever.co/razorpay/a1/?lever-source=linkedin&utm_source=x#top"
    assert canonical_url(a) == "https://jobs.lever.co/razorpay/a1"
    assert canonical_url("https://x.com/j?id=5&gh_src=abc") == "https://x.com/j?id=5"


def test_status_roundtrip_followups_and_week(tmp_path):
    p = tmp_path / "status.csv"
    append_status("https://a.com/1", "A", "Dev", "applied", p, when=date(2026, 12, 1))
    append_status("https://a.com/2", "B", "Dev", "applied", p, when=date(2026, 12, 10))
    append_status("https://a.com/3", "C", "Dev", "applied", p, when=date(2026, 12, 2))
    append_status("https://a.com/3/", "C", "Dev", "interview", p, when=date(2026, 12, 9))
    latest = read_status(p)
    assert latest["https://a.com/3"].status == "interview"  # later row wins, slash ignored
    due = follow_ups(latest, date(2026, 12, 12), 7)
    assert [e.url for e in due] == ["https://a.com/1"]
    w = week_stats(read_entries(p), date(2026, 12, 12))
    assert (w.applied, w.interviews, w.replies, w.total_applied) == (1, 1, 1, 3)
    assert w.open_applications == 3


def test_status_rejects_unknown_value(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        append_status("https://a.com/1", "A", "Dev", "maybe later", tmp_path / "s.csv")


def test_manual_only_sites():
    assert manual_only("https://www.linkedin.com/jobs/view/1/")
    assert manual_only("https://www.naukri.com/job-listings-x-1")
    assert not manual_only("https://jobs.lever.co/x/1")


def test_tracked_jobs_leave_the_queue(tmp_path):
    p = tmp_path / "status.csv"
    with Store(tmp_path / "j.db") as st:
        b2 = _job(source_job_id="b2", title="Backend Dev", url="https://jobs.lever.co/razorpay/b2")
        process(Config(), [_res(_job(), b2.model_copy(update={"apply_url": None}))], st, NOW)
        append_status("https://jobs.lever.co/razorpay/a1/apply?utm_source=mail", "R", "SE", path=p)
        todo, tracked = split_tracked(st.pending(), read_status(p))
    assert [j.title for j in tracked] == ["Software Engineer"]
    assert [j.title for j in todo] == ["Backend Dev"]


# ------------------------------------------------------------------ store


def test_aliases_merge_duplicates(tmp_path):
    cfg = Config(company_aliases={"Rzp Fintech": "Razorpay"})
    assert fingerprint("Rzp Fintech Pvt Ltd", "SE", cfg.company_aliases) == fingerprint(
        "Razorpay", "SE"
    )
    other = _job(source="jsearch", source_job_id="z", company="RZP Fintech", url="https://z")
    with Store(tmp_path / "j.db", aliases=cfg.company_aliases) as st:
        stats = process(cfg, [_res(_job()), _res(other, source="jsearch", target="q")], st, NOW)
        assert stats["new"] == 1
        [j] = st.pending()
        assert set(j.sources) == {"lever", "jsearch"}
        assert "https://z" in j.urls


def test_migration_from_version_1(tmp_path):
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    from radar.store import _SCHEMA

    con.executescript(_SCHEMA)
    con.execute("PRAGMA user_version = 1")
    con.commit()
    con.close()
    with Store(db) as st:
        assert st.db.execute("PRAGMA user_version").fetchone()[0] == 2
        process(Config(), [_res(_job())], st, NOW)
        assert st.pending()[0].resume_variant == "backend"


def test_alert_jobs_are_not_closed_when_missing_next_day(tmp_path):
    alert = _job(source="linkedin_alert", source_job_id="41", url="https://www.linkedin.com/j/41")
    with Store(tmp_path / "j.db") as st:
        process(Config(), [_res(alert, source="linkedin_alert", target="inbox")], st, NOW)
        stats = process(
            Config(), [_res(source="linkedin_alert", target="inbox")], st, NOW + timedelta(days=1)
        )
        assert stats["closed"] == 0 and len(st.pending()) == 1


def test_get_and_source_history(tmp_path):
    with Store(tmp_path / "j.db") as st:
        process(Config(), [_res(_job()), _res(source="ashby", target="x")], st, NOW)
        process(Config(), [_res(_job()), _res(source="ashby", target="x")], st, NOW)
        assert st.get(1).title == "Software Engineer" and st.get(999) is None
        hist = st.source_history()
        assert hist["lever"] == [(1, 0, 1), (1, 0, 1)] and hist["ashby"][0] == (0, 0, 1)


# ------------------------------------------------------------------ health


def test_health_warns_after_three_empty_runs():
    today = [_res(source="ashby", target="atlan"), _res(_job(), source="lever")]
    history = {"ashby": [(0, 0, 1), (0, 0, 1), (0, 0, 1), (5, 0, 1)], "lever": [(1, 0, 1)]}
    rows = source_health(today, history, warn_after=3)
    by = {r.source: r for r in rows}
    assert by["ashby"].empty_streak == 3 and by["ashby"].warning.startswith("WARNING")
    assert by["lever"].status == "ok"
    assert warnings(rows) == ["ashby: " + by["ashby"].warning]


def test_health_missing_secret_is_not_a_warning():
    rows = source_health([_res(source="jsearch", target="all", error="RAPIDAPI_KEY not set")], {})
    assert rows[0].warning == "not set up (secret missing)" and warnings(rows) == []


# ------------------------------------------------------------------ screening and ranking


def test_screening_rules_from_config():
    cfg = Config(
        screening=ScreeningConfig(
            skip_title_words=["sap"], scam_phrases=["laptop charges"], skip_if_must_missing=True
        )
    )
    assert screen(_job(title="SAP Developer"), cfg).verdict == "skip"
    scam = screen(_job(description="Pay laptop charges of Rs 5000." + LONG), cfg)
    assert scam.verdict == "skip" and "possible scam" in scam.flags
    no_sql = _job(description="Freshers welcome. Python only." + " Build apps." * 80)
    assert screen(no_sql, cfg).verdict == "skip"
    assert screen(no_sql, Config()).verdict == "maybe"


def test_resume_variant_pick():
    cfg = Config()
    react = _job(title="React Developer", description="React, TypeScript and a little Python.")
    assert pick_resume_variant(react, cfg) == "fullstack"
    ml = _job(title="Machine Learning Engineer", description="PyTorch, computer vision, OpenCV.")
    assert pick_resume_variant(ml, cfg) == "ml"
    assert pick_resume_variant(_job(title="Clerk", description=""), cfg) == "backend"


# ------------------------------------------------------------------ JSearch


def test_jsearch_parse(load_fixture):
    jobs = jsearch.parse(load_fixture("jsearch.json"))
    a, b = jobs
    assert a.apply_url.startswith("https://jobs.lever.co/example/")  # ATS link beats LinkedIn
    assert a.cities == ["bengaluru"] and a.jd_complete
    assert a.salary_min == 600000 and a.salary_max == 840000
    assert b.remote and not b.jd_complete and "naukri.com" in b.url
    v = screen(a, Config())
    assert v.verdict == "apply", v


def test_jsearch_respects_call_cap(monkeypatch, load_fixture):
    monkeypatch.setenv("RAPIDAPI_KEY", "test-key")
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        assert req.headers["x-rapidapi-key"] == "test-key"
        assert req.url.params["num_pages"] == "1"
        return httpx.Response(200, json=load_fixture("jsearch.json"))

    cfg = JSearchConfig(queries=["a", "b", "c"], max_calls_per_run=2)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await jsearch.fetch_all(c, cfg, retries=0)

    res = asyncio.run(run())
    assert len(calls) == 2
    assert [r.error for r in res] == [None, None, "call cap reached"]
    assert sum(len(r.jobs) for r in res) == 4


# ------------------------------------------------------------------ email and main()


def test_email_sections(tmp_path):
    p = tmp_path / "s.csv"
    append_status("https://a.com/1", "OldCo", "Dev", path=p, when=date(2026, 12, 1))
    entries = read_entries(p)
    with Store(tmp_path / "j.db") as st:
        res = [_res(_job()), _res(source="ashby", target="x")]
        process(Config(), res, st, NOW)
        rows = source_health(res, {"ashby": [(0, 0, 1)] * 3})
        subject, html_body, text = build_email(
            st.pending(),
            rows,
            NOW,
            follow_ups=follow_ups(read_status(p), date(2026, 12, 12)),
            stats=week_stats(entries, date(2026, 12, 12)),
        )
    assert "(source warning)" in subject
    assert "#1" in html_body and "python -m assist apply 1" in html_body
    assert "resume: <b>backend</b>" in html_body
    assert "Follow-ups due (1)" in html_body and "OldCo" in html_body
    assert "Your week" in html_body and "no postings for 3 runs" in html_body
    assert "Follow-ups due:" in text


def test_main_end_to_end_without_email(tmp_path, monkeypatch):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "companies:\n  lever: [razorpay]\nadzuna: {enabled: false}\njsearch: {enabled: false}\n"
        "alerts: {enabled: false}\n"
    )
    status = tmp_path / "status.csv"
    append_status("https://jobs.lever.co/razorpay/a1/apply", "Razorpay", "SE", path=status)

    async def fake_fetch_all(cfg):
        b2 = _job(
            source_job_id="b2", title="Backend Developer", url="https://x.co/b2", apply_url=None
        )
        return [_res(_job(), b2)]

    monkeypatch.setattr(radar_main, "fetch_all", fake_fetch_all)
    monkeypatch.delenv("GMAIL_ADDRESS", raising=False)
    db = tmp_path / "data" / "jobs.db"
    rc = radar_main.main(
        [
            "--config",
            str(cfg_path),
            "--db",
            str(db),
            "--excel",
            str(tmp_path / "q.xlsx"),
            "--status",
            str(status),
        ]
    )
    assert rc == 0 and (tmp_path / "q.xlsx").exists()
    with Store(db) as st:
        rows = {r["title"]: r["notified_at"] for r in st.db.execute("SELECT * FROM jobs")}
    # The job already in status.csv is retired; the other waits for tomorrow's email.
    assert rows["Software Engineer"] is not None and rows["Backend Developer"] is None
    assert json.loads(json.dumps(rows))  # plain data


def test_send_email_and_failure_notice(monkeypatch, tmp_path):
    from radar import emailer, notify

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, context=None, timeout=None):
            assert (host, port) == ("smtp.gmail.com", 465)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, user, pw):
            assert pw == "abcdabcdabcdabcd"  # spaces in the app password are removed

        def send_message(self, msg):
            sent.append(msg)

    monkeypatch.setattr(emailer.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_ADDRESS", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd abcd abcd abcd")
    monkeypatch.setenv("REPORT_TO", "")
    xlsx = tmp_path / "q.xlsx"
    xlsx.write_bytes(b"PK\x03\x04")
    emailer.send_email(emailer.MailSettings.from_env(), "S", "<b>h</b>", "t", xlsx)
    assert notify.main(["Run failed", "https://github.com/x/runs/1"]) == 0
    assert [m["Subject"] for m in sent] == ["S", "Run failed"]
    assert sent[0]["To"] == "me@gmail.com"
    assert [p.get_filename() for p in sent[0].iter_attachments()] == ["q.xlsx"]
    assert "https://github.com/x/runs/1" in sent[1].get_body(("plain",)).get_content()


def test_workflows_are_valid_yaml():
    from pathlib import Path

    import yaml

    for wf in (Path(__file__).parent.parent / ".github" / "workflows").glob("*.yml"):
        data = yaml.safe_load(wf.read_text())
        assert "jobs" in data, wf
