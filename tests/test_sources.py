from datetime import UTC, datetime

from radar.sources import adzuna, ashby, greenhouse, lever, smartrecruiters, workable


def test_greenhouse_parse(load_fixture):
    jobs = greenhouse.parse("acme", load_fixture("greenhouse.json"))
    assert len(jobs) == 2
    j = jobs[0]
    assert j.source_job_id == "4012345"
    assert j.cities == ["bengaluru"]
    assert "freshers with Python & SQL" in j.description
    assert "<" not in j.description and "&amp;" not in j.description
    assert j.updated_at is not None and j.posted_at is None
    assert jobs[1].remote is True and jobs[1].cities == []


def test_lever_parse(load_fixture):
    jobs = lever.parse("acme", load_fixture("lever.json"))
    j = jobs[0]
    assert j.title == "Backend Developer (Python)"
    assert j.cities == ["bengaluru"]
    assert j.remote is True  # "Remote - India" in allLocations
    assert "Requirements" in j.description and "- Python" in j.description
    assert "Freshers welcome." in j.description
    assert j.posted_at == datetime(2025, 12, 11, 8, 0, tzinfo=UTC)
    assert j.apply_url.endswith("/apply")
    assert jobs[1].cities == ["pune"]


def test_ashby_parse_skips_unlisted(load_fixture):
    jobs = ashby.parse("acme", load_fixture("ashby.json"))
    assert len(jobs) == 1
    j = jobs[0]
    assert set(j.cities) == {"bengaluru", "mysuru"}
    assert j.posted_at.year == 2026
    assert j.employment_type == "FullTime"


def test_smartrecruiters_list_and_detail(load_fixture):
    jobs = smartrecruiters.parse("Acme", load_fixture("smartrecruiters_list.json"))
    assert len(jobs) == 1
    j = jobs[0]
    assert j.company == "Acme India"
    assert j.cities == ["bengaluru"]
    assert j.jd_complete is False
    full = smartrecruiters.parse_detail(j, load_fixture("smartrecruiters_detail.json"))
    assert full.jd_complete is True
    assert "Build APIs in Python." in full.description
    assert "2025 batch" in full.description
    assert "About us" not in full.description  # company blurb is skipped
    assert full.apply_url.endswith("oga=true")


def test_workable_parse(load_fixture):
    jobs = workable.parse("acmelabs", load_fixture("workable.json"))
    assert [j.company for j in jobs] == ["Acme Labs", "Acme Labs"]
    assert jobs[0].cities == ["bengaluru"]
    assert jobs[0].source_job_id == "AB12CD34"
    assert jobs[1].remote is True


def test_adzuna_parse(load_fixture):
    jobs = adzuna.parse(load_fixture("adzuna.json"))
    assert jobs[0].title == "Python Developer Fresher"
    assert jobs[0].jd_complete is False
    assert jobs[0].cities == ["bengaluru"]
    assert jobs[1].cities == ["hyderabad"]
