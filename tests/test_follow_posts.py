"""v6.32: announced jobs (Telegram, blogs, live lists) are followed to the company's own page.
Page shapes copy the real sites as they were in December 2026 (names and numbers made up)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from radar import fetch, follow
from radar.config import Config
from radar.main import process
from radar.pages import Reader, is_public
from radar.sources import blogs, livelist, oracle, telegram, workday
from radar.sources.base import SourceResult
from radar.store import Store

LONG = "You will design, build and test services in Python and SQL with the product team. " * 8


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    return tmp_path


def _post(n, inner, when="2026-12-24T01:00:00+00:00"):
    return (f'<div class="tgme_widget_message x" data-post="ch/{n}">'
            f'<div class="tgme_widget_message_text js">{inner}</div>'
            f'<time datetime="{when}"></time></div>')


FOOTER = ('<br/>-----<br/>Join WhatsApp: <a href="https://freshershunt.in/WhatsApp">link</a>'
          '<br/>Video: <a href="https://youtu.be/abc">watch</a>'
          '<br/>Telegram: <a href="https://telegram.me/freshershunt">join</a>')


def test_channel_posts_that_link_to_their_own_blog_are_kept():
    html = _post(1, 'IBM ISDL is hiring!<br/>Company: IBM<br/>Role: Software Engineer<br/>'
                    'Location: Bengaluru<br/>Experience: Freshers<br/>Apply: '
                    '<a href="https://freshershunt.in/ibm-isdl-2026/">https://freshershunt.in/ibm-isdl-2026/</a>'
                 + FOOTER)
    (j,) = telegram.parse("FreshersHunt", html)
    assert (j.company, j.title, j.cities) == ("IBM", "Software Engineer", ["bengaluru"])
    assert j.url == "https://freshershunt.in/ibm-isdl-2026/"


def test_one_post_with_many_jobs_gives_one_job_per_link():
    html = _post(2, 'Top Tech Job Update<br/>'
                    'NTT DATA Graduate Trainee | Bengaluru<br/>Apply Now: '
                    '<a href="https://freshersdunia.in/ntt-data-recruitment-2026-graduate-trainee/">x</a><br/>'
                    'Cisco Software Engineer | Hyderabad, 3+ years of experience<br/>Apply Now: '
                    '<a href="https://freshersdunia.in/cisco-off-campus-recruitment-2026/">x</a><br/>'
                    'American Express Analyst | Gurugram<br/>Apply Now: '
                    '<a href="https://freshersdunia.in/american-express-hiring-freshers-2026/">x</a><br/>'
                    'WhatsApp: <a href="https://freshersdunia.in/whatsapp/">x</a>')
    jobs = telegram.parse("freshersdunia", html)
    assert [j.cities for j in jobs] == [["bengaluru"], ["hyderabad"], ["gurugram"]]
    assert "3+ years" not in jobs[0].description and "3+ years" not in jobs[2].description
    assert len({j.source_job_id for j in jobs}) == 3


def test_two_links_for_one_job_stay_one_job_and_ads_are_no_jobs():
    html = (_post(3, 'Acme is hiring Python Developer freshers in Pune<br/>'
                     '<a href="https://acme.com/news/notice-2026-x">Notification</a><br/>'
                     '<a href="https://jobs.lever.co/acme/0f0f0f0f-1111-2222-3333-444455556666">Apply here</a>')
            + _post(4, 'Free Full Stack workshop, apply now for this job oriented course '
                       '<a href="https://link.guvi.in/x1">Register</a>'))
    (j,) = telegram.parse("x", html)
    assert "lever.co" in j.url


def test_link_rules():
    # "x.com" (Twitter) is not "fedex.com"
    assert not blogs.not_job_link("https://careers.fedex.com/job/1234")
    assert blogs.not_job_link("https://x.com/freshershunt1")
    official = "https://careers.cognizant.com/india-en/jobs/00069443878/analyst/"
    assert blogs.best_apply([("https://www.foundit.in/seeker/reg?jobid=1", "Click Here"),
                             (official, "Click Official Link")]) == official


ARTICLE = """<html><body><nav><a href="https://other.wd1.myworkdayjobs.com/X/job/P/Nav_R1">Apply</a></nav>
<h1>Acme Off Campus Drive 2026 | Data Analyst | Hyderabad</h1>
<table><tr><td>Company Name</td><td>Acme</td></tr><tr><td>Job Role</td><td>Data Analyst</td></tr>
<tr><td>Experience Required</td><td>0 to 4 Years (Freshers Considered)</td></tr>
<tr><td>Job Location</td><td>Hyderabad, India</td></tr></table>
<p>Join <a href="https://t.me/x">Telegram</a></p>
<h2>How to apply</h2><p><a href="{link}">Apply link</a></p>
<h2>Latest Off Campus Jobs for Freshers</h2>
<p>Beta needs 5+ years <a href="https://jobs.lever.co/beta/0f0f0f0f-1111-2222-3333-444455556666">Apply</a></p>
</body></html>"""


def test_article_gives_the_company_link_and_only_this_job():
    f = follow.read_article(ARTICLE.format(link="https://careers.acme.com/job/77812/data-analyst"),
                            "https://freshersdunia.in/acme/")
    assert f.official == "https://careers.acme.com/job/77812/data-analyst"
    assert (f.company, f.title, f.location) == ("Acme", "Data Analyst", "Hyderabad, India")
    assert "5+ years" not in f.post_text and "0 to 4 Years" in f.says
    shut = follow.read_article("<h1>Acme Drive</h1><h2>Applications Closed for this Acme Drive</h2>",
                               "https://jobsnet.in/acme/")
    assert shut.status == "closed"


def _ld(**kw):
    p = {"@type": "JobPosting", "title": "Data Analyst", "description": f"<p>{LONG}</p>",
         "hiringOrganization": {"name": "Acme"},
         "jobLocation": {"address": {"addressLocality": "Hyderabad", "addressCountry": "IN"}}, **kw}
    return f'<html><script type="application/ld+json">{json.dumps(p)}</script><h1>x</h1></html>'


def test_company_page_reading():
    f = follow.read_company_page(_ld())
    assert f.status == "open" and f.location == "Hyderabad, India" and "Python" in f.text
    assert follow.read_company_page(_ld(validThrough="2026-01-01")).status == "closed"
    assert follow.read_company_page("<h1>Sorry</h1>This job is no longer available").status == "closed"
    assert follow.read_company_page("<div id=root></div>").status == "unknown"  # drawn by scripts


def test_only_public_addresses_are_opened():
    for bad in ("http://127.0.0.1:8000/api/x", "http://localhost/x", "http://192.168.1.1/",
                "http://127.1/", "http://0x7f.0.0.1/", "file:///etc/passwd", "http://[::1]/",
                "http://router.local/", "https://a.com:8443/x", "http://u:p@a.com/"):
        assert not is_public(bad), bad
    assert is_public("https://careers.acme.co.in/job/1")

    def handler(req):
        assert req.url.host == "tinyurl.com"
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/api/profile"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await Reader(c, 0).get("https://tinyurl.com/abc")

    assert asyncio.run(run()).status == 0


def test_robots_txt_is_respected():
    seen = []

    def handler(req):
        seen.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /feed/")
        return httpx.Response(200, text="ok")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            r = Reader(c, 0)
            return await r.get("https://b.in/feed/"), await r.get("https://b.in/post/")

    no, yes = asyncio.run(run())
    assert no.error == "robots.txt says no" and yes.ok and "/feed/" not in seen


# ---------------------------------------------------------------- the whole step


class Web:
    """A tiny web: a blog with four posts, company sites, one closed job."""

    def __init__(self):
        self.seen: list[str] = []
        self.ld = _ld(description=f"<p>1-4 years of experience in reconciliation. {LONG}</p>")

    def __call__(self, req):
        u = str(req.url)
        self.seen.append(u)
        if u.endswith("/robots.txt"):
            return httpx.Response(404)
        pages = {
            "https://freshersdunia.in/acme/": ARTICLE.format(link="https://careers.acme.com/job/77812/x"),
            "https://careers.acme.com/job/77812/x": self.ld,
            "https://freshersdunia.in/gone/": ARTICLE.format(link="https://careers.gone.com/job/99999/x"),
            "https://freshersdunia.in/noapply/": "<h1>Zed Drive 2026</h1><p>Company: Zed</p><p>Role: "
                                                 f"Junior Developer</p><p>Experience: Freshers</p>{LONG}",
        }
        if u in pages:
            return httpx.Response(200, text=pages[u])
        return httpx.Response(404)


def _announce(*paths):
    return [SourceResult("telegram", "ch", jobs=telegram.parse("ch", "".join(
        _post(i, f'Hiring freshers: Analyst role at company number {i}, Hyderabad<br/>'
                 f'<a href="https://freshersdunia.in/{p}/">Apply</a>') for i, p in enumerate(paths))))]


def _enrich(web, results, home, **kw):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(web)) as c:
            return await follow.enrich(c, results, home, pause=0, **kw)

    return asyncio.run(run())


def test_jobs_are_followed_once_and_the_companys_words_decide(_home):
    web, results = Web(), _announce("acme", "gone", "noapply")
    _enrich(web, results, _home)
    by = {j.company: j for j in results[0].jobs}
    acme = by["Acme"]
    assert acme.apply_url == "https://careers.acme.com/job/77812/x" and acme.verified
    # The blog said "0 to 4 Years (Freshers Considered)", the company says 1-4 years.
    from radar.experience import classify

    assert classify(acme.title, acme.description).level != "fresher"
    assert by["Zed"].title == "Junior Developer" and not by["Zed"].verified
    assert len(results[0].closed) == 1 and len(results[0].jobs) == 2
    n = len(web.seen)
    _enrich(web, _announce("acme", "gone", "noapply"), _home)
    assert len(web.seen) == n  # everything remembered


def test_limit_per_run_and_a_site_that_is_down(_home):
    web, results = Web(), _announce("acme", "gone", "noapply")
    _enrich(web, results, _home, per_run=1)
    assert len(results[0].jobs) + len(results[0].closed) == 3

    def down(req):
        raise httpx.ConnectError("no route")

    results = _announce("a1", "a2")
    _enrich(down, results, _home)
    assert len(results[0].jobs) == 2  # still shown, with the post's own link


def test_closed_and_corrected_jobs_in_the_database(_home):
    cfg, now = Config(), datetime.now(UTC)
    with Store(_home / "jobs.db") as store:
        process(cfg, _announce("acme", "gone"), store, now - timedelta(hours=1))
        assert len(store.recent(include_skipped=True)) == 2
        results = _announce("acme", "gone")
        _enrich(Web(), results, _home)
        stats = process(cfg, results, store, now)
        (job,) = store.recent(include_skipped=True)
    assert stats["closed"] == 1
    assert job.title == "Data Analyst" and job.link == "https://careers.acme.com/job/77812/x"
    assert "1-4 years" in job.description


LIVE = """<h1>Off Campus Drives</h1><h2>Live drives</h2>
<div><p>Digital IC Design Engineer</p><p>Texas Instruments · Bengaluru · Entry level (no years stated)</p>
<a href="https://edbz.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/jobsearch/job/25021057">Apply →</a></div>
<div><p>Associate, Full-Stack Engineer</p><p>BNY · Pune · 0–3 years (freshers can apply)</p>
<a href="https://eofe.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/84743">Apply →</a></div>
<h2>All posts</h2><a href="https://freshershunt.in/slb/">Apply Now</a>"""


@pytest.mark.parametrize("html", [
    LIVE,
    LIVE.replace("<p>", "<span>").replace("</p>", "</span><br>"),
    LIVE.replace("</p>\n<a", " <a").replace("</a></div>", "</a></p></div>"),
])
def test_live_list(html):
    a, b = livelist.parse(html)
    assert (a.company, a.title, a.cities) == ("Texas Instruments", "Digital IC Design Engineer",
                                              ["bengaluru"])
    assert b.company == "BNY" and "0–3 years" in b.description and "oraclecloud" in b.url


# ---------------------------------------------------------------- Oracle career sites


class OracleSite:
    def __init__(self):
        self.calls: list[str] = []
        today = datetime.now(UTC).date()
        self.rows = [
            {"Id": "1", "Title": "Graduate Software Engineer", "PostedDate": str(today),
             "PrimaryLocation": "Bengaluru, Karnataka, India", "PrimaryLocationCountry": "IN"},
            {"Id": "2", "Title": "Engineer", "PostedDate": str(today),
             "PrimaryLocation": "Austin, TX, United States", "PrimaryLocationCountry": "US"},
            {"Id": "3", "Title": "Old job", "PostedDate": str(today - timedelta(days=60)),
             "PrimaryLocation": "Pune, India", "PrimaryLocationCountry": "IN"},
        ]

    def __call__(self, req):
        u = str(req.url)
        self.calls.append(u)
        if "/sites/jobsearch/jobs" in u:
            return httpx.Response(200, text='<base data-apibaseurl="x" data-sitenumber="CX_45001">')
        if "RequisitionDetails" in u:
            assert 'siteNumber=CX_45001' in u and "finder=ById;Id=%22" in u
            if "%221%22" in u:
                return httpx.Response(200, json={"items": [{
                    "Id": "1", "Title": "Graduate Software Engineer",
                    "PrimaryLocation": "Bengaluru, Karnataka, India", "PrimaryLocationCountry": "IN",
                    "ExternalDescriptionStr": f"<p>{LONG}</p>",
                    "ExternalQualificationsStr": "<p>0-1 years of experience</p>",
                    "ExternalPostedStartDate": "2026-12-24T01:02:03+00:00"}]})
            return httpx.Response(200, json={"items": []})
        assert "finder=findReqs;siteNumber=CX_45001,limit=100,offset=0,sortBy=POSTING_DATES_DESC" in u
        return httpx.Response(200, json={"items": [{"TotalJobsCount": 3, "requisitionList": self.rows}]})


def _with(handler, fn):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fn(c)

    return asyncio.run(run())


def test_oracle_board_reads_recent_india_jobs_with_full_text():
    web = OracleSite()
    (j,) = _with(web, lambda c: oracle.fetch(c, "eeho.fa.us2/jobsearch", 0, "Oracle"))
    assert (j.company, j.cities, j.jd_complete) == ("Oracle", ["bengaluru"], True)
    assert "0-1 years" in j.description
    assert j.url.endswith("/sites/jobsearch/job/1") and oracle.LINK.match(j.url)
    n = len(web.calls)
    assert _with(web, lambda c: oracle.fetch(c, "eeho.fa.us2/jobsearch", 0, "Oracle")) == []
    assert len(web.calls) == n  # not asked again within 3 hours


def test_oracle_closed_job_and_refusal():
    url = "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/jobsearch/job/9"
    assert _with(OracleSite(), lambda c: oracle.read_job(c, url)) is None
    calls = []

    def refuse(req):
        calls.append(1)
        return httpx.Response(403)

    with pytest.raises(Exception, match="paused"):
        _with(refuse, lambda c: oracle.fetch(c, "zz.fa.us2/CX_1", 0))
    n = len(calls)
    assert _with(refuse, lambda c: oracle.fetch(c, "zz.fa.us2/CX_1", 0)) == [] and len(calls) == n


def test_boards_are_learnt_from_followed_jobs(_home):
    seen = [follow.boards_from(u, c) for u, c in (
        ("https://puma.wd502.myworkdayjobs.com/Jobs_at_Puma/job/Bangalore/Intern_R45004", "PUMA"),
        ("https://jobs.smartrecruiters.com/NielsenIQ/744000168516933-apprentice", "NielsenIQ"),
        ("https://hczw.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/17717", "CSC"),
        ("https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/210817367", "JPMC"),
    )]
    assert fetch.learn_boards(seen) == 3
    assert fetch.learn_boards(seen) == 0
    data = json.loads((_home / "found_boards.json").read_text())
    assert data["workday"] == {"puma.wd502/puma/Jobs_at_Puma": "PUMA"}
    assert "jpmc" not in json.dumps(data)
    from radar.boards import ensure_boards

    cfg = ensure_boards(Config(), _home, _home / "none.txt")
    assert "hczw.fa.us2/CX_1001" in {b.slug for b in cfg.companies.oracle}
    assert "eeho.fa.us2/CX_45001" in {b.slug for b in cfg.companies.oracle}


def test_a_companys_second_workday_site_is_read_too():
    paths = []

    def handler(req):
        paths.append(req.url.path)
        return httpx.Response(200, json={"jobPostings": []})

    for site in ("campussite", "External_Careers"):
        _with(handler, lambda c, s=site: workday.fetch(c, f"genpact.wd108/genpact/{s}", 0))
    assert paths == ["/wday/cxs/genpact/campussite/jobs", "/wday/cxs/genpact/External_Careers/jobs"]


def test_whole_search_with_posts_only(_home):
    """fetch_all: channel post -> blog page -> company page, in one run."""
    web = Web()
    cfg = Config.model_validate({
        "blogs": {"feeds": [], "lists": []}, "telegram": {"channels": ["ch"]},
        "adzuna": {"enabled": False}, "jsearch": {"enabled": False}})
    page = _post(1, 'Acme hiring freshers, Data Analyst, Hyderabad<br/>'
                    '<a href="https://freshersdunia.in/acme/">Apply</a>')

    def handler(req):
        return httpx.Response(200, text=page) if req.url.host == "t.me" else web(req)

    (r,) = _with(handler, lambda c: fetch.fetch_all(cfg, c))
    assert r.ok and r.jobs[0].apply_url == "https://careers.acme.com/job/77812/x"
