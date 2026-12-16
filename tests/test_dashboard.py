"""The Streamlit dashboard renders and writes status changes (AppTest, no real browser)."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from radar.config import Config
from radar.main import process
from radar.models import Job
from radar.sources.base import SourceResult
from radar.store import Store
from radar.tracking import append_status, read_entries, read_status, weekly_counts

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parent.parent / "dashboard" / "app.py")


def _job(i, title):
    return Job(
        source="lever",
        source_job_id=str(i),
        company="Example Labs",
        title=title,
        url=f"https://jobs.lever.co/example/{i}",
        cities=["bengaluru"],
        description="Freshers welcome. Python and SQL." * 30,
    )


def test_weekly_counts():
    p_entries = []
    from radar.tracking import Entry

    p_entries.append(Entry("u1", "A", "T", "applied", "2026-12-07"))
    p_entries.append(Entry("u1", "A", "T", "interview", "2026-12-10"))
    p_entries.append(Entry("u2", "B", "T", "applied", "2026-12-01"))
    rows = weekly_counts(p_entries, date(2026, 12, 12), weeks=2)
    assert rows == [
        {"week": "2026-11-30", "applied": 1, "replies": 0, "interviews": 0},
        {"week": "2026-12-07", "applied": 1, "replies": 1, "interviews": 1},
    ]


def test_dashboard_tabs_and_mark_applied(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    now = datetime.now(UTC)
    with Store(tmp_path / "data" / "jobs.db") as st:
        res = SourceResult("lever", "example", jobs=[_job(1, "Backend Developer"), _job(2, "SDE")])
        process(Config(), [res], st, now)
    append_status(
        "https://jobs.lever.co/example/9",
        "Old Co",
        "Dev",
        "applied",
        "status.csv",
        when=date.today() - timedelta(days=10),
    )
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    queue = at.dataframe[0].value
    assert list(queue["title"]) == ["Backend Developer", "SDE"]
    assert "Follow-ups due (1)" in [s.value for s in at.subheader]
    at.button(key=None) if False else None
    mark = [b for b in at.button if b.label == "Mark applied"][0]
    mark.click().run()
    assert not at.exception
    latest = read_status(tmp_path / "status.csv")
    assert latest["https://jobs.lever.co/example/1"].status == "applied"
    assert list(at.dataframe[0].value["title"]) == ["SDE"]  # applied job left the queue
    assert len(read_entries(tmp_path / "status.csv")) == 2
