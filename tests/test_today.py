"""v6.12: today's 0-year apply list, direct role links, more alert sites, daily API budgets."""

from datetime import UTC, datetime, timedelta

from radar import applylink, today
from radar.sources import gmail_alerts, jsearch
from radar.store import StoredJob

NOW = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)


def _sj(i, title, desc="", cities=("bengaluru",), hours_ago=3, company=None, url=None,
        loc="Bengaluru", remote=False, flags=()):
    return StoredJob(
        id=i, title=title, company=company or f"Co{i}", cities=list(cities), remote=remote,
        location_raw=loc, url=url or f"https://jobs.lever.co/co{i}/abc{i}", apply_url=None,
        verdict="maybe", score=50, reasons=[], flags=list(flags), evidence={}, must_missing=[],
        exp_min=None, posted_at=(NOW - timedelta(hours=hours_ago)).isoformat(),
        first_seen=(NOW - timedelta(hours=hours_ago)).isoformat(), sources=["lever"],
        company_tier=None, description=(desc + " " + FILL) if desc else "",
    )


FILL = "You will write clean code, review designs and ship features with the product team. " * 5


def test_only_zero_year_it_jobs_from_last_24h():
    jobs = [
        _sj(1, "Software Engineer", "Experience: 0-1 years. Python, SQL."),
        _sj(2, "Software Engineer", "We need 3+ years of experience in Java."),
        _sj(3, "Senior Software Engineer", "Freshers can also apply."),
        _sj(4, "Graduate Engineer Trainee - IT", "2025 and 2026 batch."),
        _sj(5, "Associate Software Engineer", "Build APIs in Python."),
        _sj(6, "Python Developer", "Freshers welcome.", hours_ago=30),  # too old
        _sj(7, "Software Engineer", "Build APIs. Work with the team on services."),
        _sj(8, "Sales Executive", "Freshers welcome."),  # not IT
        _sj(9, "Software Engineer Intern", "6 month internship."),
        _sj(10, "Data Analyst", "Freshers are not eligible. 2 years needed."),
        _sj(11, "Python Developer", "Freshers welcome.", cities=("pune",), loc="Pune"),
        _sj(12, "Python Developer", "Freshers welcome.", cities=(), loc="London, UK"),
        _sj(13, "Java Developer", "Freshers welcome. Pay a registration fee.",
            flags=["possible scam"]),
    ]
    hits = today.build(jobs, cities=["bengaluru"], hours=24, now=NOW)
    by = {h.job.id: h for h in hits}
    assert set(by) == {1, 4, 5, 7, 11}
    assert by[1].tier == "sure" and by[4].tier == "sure"
    assert by[5].tier == "likely"
    assert by[7].tier == "check"
    assert not by[11].near and by[1].near
    order = [h.job.id for h in hits]
    assert order.index(11) > order.index(4)  # your city first
    assert order[-1] == 7  # "not stated" last
    with_interns = today.build(jobs, cities=["bengaluru"], hours=24, now=NOW, include_interns=True)
    assert 9 in {h.job.id for h in with_interns}


def test_same_role_twice_is_listed_once():
    jobs = [_sj(1, "Software Engineer", "0-1 years", company="Acme"),
            _sj(2, "Software Engineer", "0-1 years", company="Acme", cities=("hyderabad",))]
    assert len(today.build(jobs, cities=["bengaluru"], now=NOW)) == 1


def test_generic_career_links_are_spotted():
    assert applylink.is_generic("https://www.acme.com/careers")
    assert applylink.is_generic("https://www.acme.com/")
    assert applylink.is_generic("https://acme.com/en-in/careers/")
    assert not applylink.is_generic("https://www.acme.com/careers?gh_jid=4512345")
    assert not applylink.is_generic("https://jobs.lever.co/acme/1b2c3d4e-aaaa-bbbb")
    assert not applylink.is_generic("https://acme.wd5.myworkdayjobs.com/en-US/Ext/job/Bangalore/SE_R12345")
    assert not applylink.is_generic("https://careers.acme.com/job/software-engineer-1234567")
    assert applylink.apply_kind("https://www.linkedin.com/jobs/view/123/") == "manual"
    assert applylink.apply_kind("https://job-boards.greenhouse.io/acme/jobs/1") == "autofill"


def test_jsearch_prefers_role_page_over_career_home():
    item = {
        "job_apply_link": "https://www.acme.com/careers",
        "job_apply_is_direct": True,
        "apply_options": [
            {"publisher": "Acme", "apply_link": "https://www.acme.com/careers", "is_direct": True},
            {"publisher": "LinkedIn", "apply_link": "https://in.linkedin.com/jobs/view/se-at-acme-3812345678",
             "is_direct": False},
            {"publisher": "Foo", "apply_link": "https://foojobs.in/job/software-engineer-998877",
             "is_direct": False},
        ],
    }
    assert jsearch.best_apply_link(item) == "https://foojobs.in/job/software-engineer-998877"
    item["apply_options"].append({"publisher": "Acme", "is_direct": True,
                                  "apply_link": "https://boards.greenhouse.io/acme/jobs/123"})
    assert jsearch.best_apply_link(item) == "https://boards.greenhouse.io/acme/jobs/123"


def test_greenhouse_apply_link_is_the_role_form():
    from radar.sources import greenhouse

    data = {"jobs": [{"id": 4512345, "title": "SE", "absolute_url": "https://acme.com/careers?gh_jid=4512345",
                      "location": {"name": "Bengaluru"}}]}
    job = greenhouse.parse("acme", data)[0]
    assert job.apply_url == "https://job-boards.greenhouse.io/acme/jobs/4512345"


def test_more_alert_sites_are_read():
    html = """<html><body>
      <a href="https://in.indeed.com/rc/clk?jk=0123456789abcdef&amp;from=ja">Python Developer</a>
      <div>Acme Pvt Ltd</div><div>Bengaluru, Karnataka</div>
      <a href="https://in.indeed.com/rc/clk?jk=fedcba9876543210">Java Developer (Fresher)</a>
      <div>Beta Labs</div><div>Hyderabad, Telangana</div>
    </body></html>"""
    got = gmail_alerts.parse_alert_html("indeed", html)
    assert [a.title for a in got] == ["Python Developer", "Java Developer (Fresher)"]
    assert got[0].url == "https://in.indeed.com/viewjob?jk=0123456789abcdef"
    assert gmail_alerts.site_for("Internshala <jobs@internshala.com>") == "internshala"
    assert gmail_alerts.site_for("foundit <alerts@foundit.in>") == "foundit"


def test_daily_budget(tmp_path, monkeypatch):
    from radar import quota

    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    assert quota.remaining("jsearch", 6) == 6
    quota.spend("jsearch", 4)
    assert quota.remaining("jsearch", 6) == 2
    quota.spend("jsearch", 5)
    assert quota.remaining("jsearch", 6) == 0


def test_screenshot_mistakes_dec17():
    from radar.experience import classify

    boiler = ("Our hybrid work model is designed to enable a culture of collaboration and "
              "apprenticeship that enriches the experience of our employees.")
    assert classify("Senior/Distinguished Member of Technical Staff, AI/ML Semiconductor").level == "senior"
    r = classify("Data Engineer, Aladdin Data, Associate", boiler)
    assert r.level == "entry" and r.min_years == 2
    assert classify("Associate, Front-end Developer", boiler).level == "entry"
    assert today.fresher_tier(classify("Associate, Front-end Developer", boiler)) is None
    assert classify("Apprentice - Technology", "Apprenticeship program for 2025 batch").level == "fresher"


def test_job_without_description_is_never_in_the_main_list():
    jobs = [_sj(1, "Software Engineer", ""), _sj(2, "Associate Software Engineer", ""),
            _sj(3, "Graduate Engineer Trainee", "")]
    got = {h.job.id: h.tier for h in today.build(jobs, cities=["bengaluru"], now=NOW)}
    # left out, or kept apart with a reason: never in the main list
    assert got == {2: "check", 3: "check"}


def test_foreign_and_non_it_jobs_are_out():
    jobs = [_sj(1, "Cafe Server", "Freshers welcome.", cities=(), loc="Seattle, WA"),
            _sj(2, "Python Developer", "Freshers welcome.", cities=(), loc="Distributed (remote)",
                remote=True),
            _sj(3, "Device Driver Engineer", "0-1 years. Linux kernel."),
            _sj(4, "Python Developer", "Freshers welcome.", cities=(), loc="India")]
    got = {h.job.id for h in today.build(jobs, cities=["bengaluru"], now=NOW)}
    assert got == {3, 4}


def test_workday_site_name_is_found_and_learnt(tmp_path, monkeypatch):
    import asyncio

    import httpx

    from radar.sources import workday

    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    hits = []

    def handler(req):
        hits.append(req.url.path)
        if req.url.path == "/wday/cxs/cisco/External/jobs":
            return httpx.Response(200, json={"jobPostings": []})
        return httpx.Response(422, json={"error": "bad site"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await workday.fetch(c, "cisco.wd5/cisco/WrongSite", retries=0)

    assert asyncio.run(run()) == []
    assert workday._load_sites()["cisco.wd5/cisco"] == "External"
    hits.clear()
    asyncio.run(run())
    assert hits == []  # read less than 3 hours ago: skipped
    workday._set("last:cisco.wd5/cisco/WrongSite", None)
    asyncio.run(run())
    assert hits == ["/wday/cxs/cisco/External/jobs"]  # remembered: one call
    assert workday.learn_from_links(
        ["https://acme.wd3.myworkdayjobs.com/en-US/Acme_Jobs/job/Bengaluru/SE_R1"]) == 1
    assert workday._load_sites()["acme.wd3/acme"] == "Acme_Jobs"


def test_workday_403_pauses_the_company(tmp_path, monkeypatch):
    import asyncio

    import httpx
    import pytest

    from radar.sources import workday

    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    hits = []

    def handler(req):
        hits.append(req.url.path)
        assert req.headers["Origin"] == "https://intel.wd1.myworkdayjobs.com"
        return httpx.Response(403)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await workday.fetch(c, "intel.wd1/intel/External", retries=0)

    with pytest.raises(workday.Paused):
        asyncio.run(run())
    assert len(hits) == 1  # no guessing after a 403
    hits.clear()
    assert asyncio.run(run()) == [] and hits == []  # resting, not a failure
