"""Workday and amazon.jobs adapters, and the board list (config, discovery, official)."""

from datetime import UTC, datetime

from radar.boards import ensure_boards, pending
from radar.config import Config
from radar.sources import amazon, workday

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def test_workday_parse():
    posts = [{"title": "Software Engineer", "externalPath": "/job/Bangalore/SE_JR1",
              "locationsText": "Bangalore, India", "postedOn": "Posted 2 Days Ago",
              "bulletFields": ["JR1"]}]
    details = [{"jobPostingInfo": {"title": "Software Engineer - New College Grad",
                                   "jobDescription": "<p>Python and <b>SQL</b>. Freshers.</p>",
                                   "location": "Bangalore, India", "jobReqId": "JR1",
                                   "timeType": "Full time",
                                   "externalUrl": "https://nvidia.wd5.myworkdayjobs.com/x/job/1"}}]
    j = workday.parse("nvidia.wd5/nvidia/NVIDIAExternalCareerSite", posts, details, "NVIDIA",
                      now=NOW)[0]
    assert j.source_job_id == "nvidia:JR1" and j.company == "NVIDIA"
    assert j.cities == ["bengaluru"] and "Python and SQL" in j.description
    assert j.posted_at.date().isoformat() == "2026-12-15"
    assert j.url.endswith("/job/1")
    no_detail = workday.parse("nvidia.wd5/nvidia/Site", posts, [None], now=NOW)[0]
    assert no_detail.url == ("https://nvidia.wd5.myworkdayjobs.com/en-US/Site"
                             "/job/Bangalore/SE_JR1") and not no_detail.jd_complete
    assert workday.posted_days("Posted 30+ Days Ago") == 30
    assert workday.posted_days("Posted Today") == 0


def test_amazon_parse():
    items = [{"id_icims": "2890001", "title": "SDE I", "company_name": "Amazon Dev Center India",
              "normalized_location": "Bengaluru, KA, IND", "posted_date": "December 16, 2026",
              "description": "Build things.", "basic_qualifications": "- Java or Python",
              "preferred_qualifications": "", "job_path": "/en/jobs/2890001/sde-i"}]
    j = amazon.parse(items)[0]
    assert j.url == "https://www.amazon.jobs/en/jobs/2890001/sde-i"
    assert j.cities == ["bengaluru"] and "Java or Python" in j.description
    assert j.posted_at.date().isoformat() == "2026-12-16"


def test_boards_batches_and_official(tmp_path):
    names = tmp_path / "companies.txt"
    names.write_text("# c\nAcme\nBeta\nGamma\n", encoding="utf-8")
    official = tmp_path / "official.yaml"
    official.write_text("companies:\n  amazon: [india]\n  workday:\n"
                        "    - {slug: a.wd1/a/Ext, name: A}\n", encoding="utf-8")
    calls = []

    async def fake(batch):
        calls.append(list(batch))
        return {n: ([("lever", n.lower(), 3)] if n != "Beta" else []) for n in batch}

    import radar.boards as b
    b.PER_RUN = 2
    try:
        cfg = ensure_boards(Config(), tmp_path, names, discover=fake, official=official)
        assert calls == [["Acme", "Beta"]] and pending(names, tmp_path) == 1
        assert [x.slug for x in cfg.companies.lever] == ["acme"]
        assert cfg.companies.amazon[0].slug == "india" and len(cfg.companies.workday) == 1
        cfg = ensure_boards(Config(), tmp_path, names, discover=fake, official=official)
        assert calls[-1] == ["Gamma"] and pending(names, tmp_path) == 0
        assert {x.slug for x in cfg.companies.lever} == {"acme", "gamma"}
        ensure_boards(Config(), tmp_path, names, discover=fake, official=official)
        assert len(calls) == 2  # nothing left to look up
        own = Config.model_validate({"companies": {"lever": ["mine"]}})
        cfg = ensure_boards(own, tmp_path, names, discover=fake, official=official)
        assert [x.slug for x in cfg.companies.lever] == ["mine"]  # your list wins
        assert cfg.companies.workday  # official still added
    finally:
        b.PER_RUN = 40


def test_shipped_official_file_loads():
    from radar.boards import official_boards

    off = official_boards()
    assert len(off.workday) >= 30 and off.amazon
    for bd in off.workday:
        workday.split_slug(bd.slug)


def test_offline_batch_not_saved(tmp_path):
    names = tmp_path / "companies.txt"
    names.write_text("\n".join(f"C{i}" for i in range(6)), encoding="utf-8")

    async def offline(batch):
        return {n: [] for n in batch}

    ensure_boards(Config(), tmp_path, names, discover=offline, official=tmp_path / "none.yaml")
    assert pending(names, tmp_path) == 6
