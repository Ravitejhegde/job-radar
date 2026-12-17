"""v6.13: fresher blogs (RSS) and Brave Search ATS finder."""

import asyncio
import json
from datetime import UTC, datetime

import httpx

from radar.config import BraveConfig
from radar.sources import blogs, brave

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>Fiserv Off Campus Drive 2026: Technology Analyst Trainee | Bengaluru</title>
<link>https://www.offcampusjobs4u.com/fiserv-off-campus-drive/</link>
<pubDate>Wed, 16 Dec 2026 10:00:00 +0000</pubDate>
<content:encoded><![CDATA[<p>Experience: Freshers. Batch: 2025, 2026. Location: Bengaluru.</p>
<p>Join our <a href="https://t.me/offcampusjobs4u">Telegram</a></p>
<p><a href="https://www.offcampusjobs4u.com/tag/fiserv/">Fiserv</a></p>
<p><a href="https://fiserv.wd5.myworkdayjobs.com/EXT/job/Bengaluru/Technology-Analyst-Trainee_R123">Apply Link</a></p>]]></content:encoded></item>
<item><title>Deloitte Recruitment 2026 – Analyst Business Analysis</title>
<link>https://www.offcampusjobs4u.com/deloitte/</link>
<pubDate>Wed, 16 Dec 2026 09:00:00 +0000</pubDate>
<content:encoded><![CDATA[<p>Freshers can apply. <a href="https://www2.deloitte.com/in/careers">Click here to apply</a></p>]]></content:encoded></item>
</channel></rss>"""


def test_blog_feed_gives_company_role_and_official_link():
    jobs = blogs.parse("https://www.offcampusjobs4u.com/feed/", FEED)
    assert len(jobs) == 2
    a, b = jobs
    assert (a.company, a.title) == ("Fiserv", "Technology Analyst Trainee")
    assert a.apply_url.startswith("https://fiserv.wd5.myworkdayjobs.com/")
    assert "bengaluru" in a.cities and a.posted_at.day == 16
    assert (b.company, b.title) == ("Deloitte", "Analyst Business Analysis")
    assert b.apply_url == "https://www2.deloitte.com/in/careers"
    # the same apply link from two blogs is one job
    again = blogs.parse("https://freshershunt.in/feed/", FEED.replace("offcampusjobs4u", "freshershunt"))
    assert again[0].source_job_id == a.source_job_id


def test_feed_with_doctype_is_refused():
    import pytest

    from radar.sources.base import SourceError

    with pytest.raises(SourceError):
        blogs.parse("https://x.in/feed/", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>')


def test_brave_query_rotation():
    qs = [f"q{i}" for i in range(10)]
    assert brave.queries_for_run(qs, 3, 0) == ["q0", "q1", "q2"]
    assert brave.queries_for_run(qs, 3, 1) == ["q3", "q4", "q5"]
    seen = {q for h in range(4) for q in brave.queries_for_run(qs, 3, h)}
    assert seen == set(qs)


def test_brave_reads_ats_json_and_remembers_board(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    lever_id = "1b2c3d4e-0000-1111-2222-333344445555"

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.search.brave.com":
            assert req.headers["X-Subscription-Token"] == "test-key"
            assert req.url.params["freshness"] == "pd"
            return httpx.Response(200, json={"web": {"results": [
                {"url": f"https://jobs.lever.co/acme/{lever_id}", "title": "Associate SE - Acme",
                 "description": "0-1 years", "age": "3 hours ago"},
                {"url": "https://www.acme.com/careers", "title": "Careers"},
                {"url": "https://acme.darwinbox.in/ms/candidate/careers/a1b2c3d4e5", "title": "Trainee - Acme",
                 "description": "Freshers welcome. Bengaluru."},
            ]}})
        if req.url.host == "api.lever.co":
            return httpx.Response(200, json={
                "id": lever_id, "text": "Associate Software Engineer",
                "categories": {"location": "Bengaluru"}, "hostedUrl": f"https://jobs.lever.co/acme/{lever_id}",
                "descriptionPlain": "We hire freshers. 0-1 years.", "createdAt": 1797000000000})
        return httpx.Response(404)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            cfg = BraveConfig(queries=["site:jobs.lever.co India fresher"], max_calls_per_run=1)
            return await brave.fetch_all(c, cfg, now=datetime(2026, 12, 17, tzinfo=UTC),
                                         boards_file=tmp_path / "found.json")

    res = asyncio.run(run())
    jobs = res[0].jobs
    assert res[0].calls == 1 and len(jobs) == 2  # careers home skipped
    assert jobs[0].source == "lever" and jobs[0].title == "Associate Software Engineer"
    assert jobs[0].apply_url.endswith("/apply")
    assert jobs[1].source == "brave" and "darwinbox" in jobs[1].url
    assert json.loads((tmp_path / "found.json").read_text())["lever"] == {"acme": "acme"}


TG = """<div class="tgme_widget_message_wrap"><div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="freshersdunia/3683">
<div class="tgme_widget_message_bubble"><div class="tgme_widget_message_text js-message_text" dir="auto">
<b>Wipro Off Campus Drive 2026 | Developer</b><br/><br/>Batch: 2025 / 2026<br/>Experience: Freshers<br/>Location: Bengaluru<br/>
Apply Link: <a href="https://careers.wipro.com/job/Bengaluru-Developer/123456789/" target="_blank">https://careers.wipro.com/job/Bengaluru-Developer/123456789/</a><br/>
Join: <a href="https://t.me/freshersdunia">@freshersdunia</a></div>
<div class="tgme_widget_message_footer"><a class="tgme_widget_message_date" href="https://t.me/freshersdunia/3683"><time datetime="2026-12-17T08:10:00+00:00" class="time">08:10</time></a></div>
</div></div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message js-widget_message" data-post="freshersdunia/3684">
<div class="tgme_widget_message_text js-message_text">Good morning everyone!</div></div></div>"""


def test_telegram_preview_posts_become_jobs():
    from radar.sources import telegram

    jobs = telegram.parse("freshersdunia", TG)
    assert len(jobs) == 1
    j = jobs[0]
    assert j.company == "Wipro" and j.title == "Developer"
    assert j.apply_url == "https://careers.wipro.com/job/Bengaluru-Developer/123456789/"
    assert "bengaluru" in j.cities and j.posted_at.hour == 8
    assert "Freshers" in j.description


def test_store_reads_while_a_search_writes(tmp_path):
    import sqlite3

    from radar.store import Store

    db = tmp_path / "jobs.db"
    Store(db).close()
    w = sqlite3.connect(db, isolation_level=None)
    w.execute("BEGIN IMMEDIATE")
    with Store(db) as s:  # used to fail with "database is locked"
        assert s.recent(days=3) == []
    w.execute("ROLLBACK")
