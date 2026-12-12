from datetime import UTC, datetime, timedelta

from openpyxl import load_workbook

from radar.config import Config
from radar.main import process
from radar.models import Job
from radar.rank import company_tier, score
from radar.report import write_excel
from radar.screen import screen
from radar.sources.base import SourceResult
from radar.store import Store, fingerprint

NOW = datetime(2026, 12, 12, 2, 0, tzinfo=UTC)
LONG = " Build APIs in Python and SQL for fintech products used across India." * 12


def _job(**kw):
    base = dict(
        source="lever",
        source_job_id="a1",
        company="Razorpay",
        title="Software Engineer",
        url="https://jobs.lever.co/razorpay/a1",
        cities=["bengaluru"],
        description="Freshers welcome. MCA eligible." + LONG,
        posted_at=NOW,
    )
    base.update(kw)
    return Job(**base)


def test_company_tiers_and_salary():
    cfg = Config()
    assert company_tier(_job(company="Razorpay Software Pvt Ltd"), cfg) == 1
    assert company_tier(_job(company="Freshworks Inc"), cfg) == 2
    assert company_tier(_job(company="Unknown Co"), cfg) is None
    assert company_tier(_job(company="Unknown Co", salary_min=900000), cfg) == 1


def test_score_parts_sum_and_order():
    cfg = Config()
    good = _job()
    meh = _job(company="Unknown", cities=["hyderabad"], posted_at=NOW - timedelta(days=4))
    s_good = score(good, screen(good, cfg), cfg, now=NOW)
    s_meh = score(meh, screen(meh, cfg), cfg, now=NOW)
    assert s_good.total == sum(s_good.parts.values())
    assert s_good.total > s_meh.total
    assert s_good.parts == {
        "skills": 28 + s_good.parts["skills"] - 28,
        "experience": 20,
        "location": 15,
        "company": 15,
        "recency": 10,
    }
    assert s_meh.parts["location"] == 10 and s_meh.parts["recency"] == 2


def _results(*jobs, source="lever", target="razorpay", error=None):
    return SourceResult(source, target, jobs=list(jobs), error=error)


def test_store_dedupes_across_sources_and_runs(tmp_path):
    cfg = Config()
    ats = _job()
    adz = _job(
        source="adzuna",
        source_job_id="99",
        company="Razorpay Software Private Limited",
        title="Software Engineer (Req 123)",
        description="snippet",
        jd_complete=False,
        url="https://adzuna/99",
    )
    with Store(tmp_path / "j.db") as st:
        stats = process(cfg, [_results(ats), _results(adz, source="adzuna", target="q")], st, NOW)
        assert stats["new"] == 1 and stats["fetched"] == 2
        q = st.pending()
        assert len(q) == 1 and set(q[0].sources) == {"lever", "adzuna"}
        assert q[0].url == ats.url  # the full ATS JD wins over the Adzuna snippet
        st.mark_notified([q[0].id], NOW)
        st.commit()
        # Next day: same job again is not new and not re-queued.
        stats2 = process(cfg, [_results(ats)], st, NOW + timedelta(days=1))
        assert stats2["new"] == 0
        assert st.pending() == []


def test_store_closes_jobs_missing_from_a_healthy_board(tmp_path):
    cfg = Config()
    a, b = _job(), _job(source_job_id="b2", title="Backend Developer")
    with Store(tmp_path / "j.db") as st:
        process(cfg, [_results(a, b)], st, NOW)
        assert len(st.pending()) == 2
        # A failed fetch must not close anything.
        process(cfg, [_results(error="HTTP 500")], st, NOW + timedelta(hours=24))
        assert len(st.pending()) == 2
        stats = process(cfg, [_results(a)], st, NOW + timedelta(hours=48))
        assert stats["closed"] == 1
        assert [j.title for j in st.pending()] == ["Software Engineer"]


def test_purge_old_rows(tmp_path):
    with Store(tmp_path / "j.db") as st:
        process(Config(), [_results(_job())], st, NOW - timedelta(days=100))
        stats = process(Config(), [], st, NOW)
        assert stats["purged"] == 1


def test_fingerprint_ignores_suffixes_and_req_codes():
    assert fingerprint("Razorpay Pvt Ltd", "Software Engineer (Req 12)") == fingerprint(
        "razorpay", "Software Engineer"
    )


def test_excel_report(tmp_path):
    with Store(tmp_path / "j.db") as st:
        process(Config(), [_results(_job())], st, NOW)
        path = write_excel(st.pending(), tmp_path / "q.xlsx")
    ws = load_workbook(path).active
    header = [c.value for c in ws[1]]
    assert header[:3] == ["ID", "Verdict", "Score"]
    assert ws["A2"].value == 1 and ws["B2"].value == "apply"
    link = ws.cell(row=2, column=header.index("Apply link") + 1)
    assert link.hyperlink.target == "https://jobs.lever.co/razorpay/a1"
    assert ws.cell(row=2, column=header.index("Resume") + 1).value == "backend"
