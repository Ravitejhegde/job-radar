"""Mass hiring read from posts: dates, who it is for, new rounds, calendar and marks."""

from datetime import UTC, date, datetime, timedelta

import pytest

from radar import hiring
from radar.models import Job
from tests.test_webapp import client  # noqa: F401
from webapp import api

NOW = datetime(2026, 12, 23, 6, tzinfo=UTC)
DAY = NOW.date()


def post(title, text, company="Unknown", link="https://freshershunt.in/x/", at=NOW, **kw):
    return Job(source="telegram", source_job_id="1", company=company, title=title, url=link,
               description=text, posted_at=at, **kw)


@pytest.mark.parametrize("text, want", [
    ("Deadline extended to 31 Dec 2026, 11:59 PM", ("2026-12-31", "", "", "")),
    ("Last Date: 10th January 2027!", ("2027-01-10", "", "", "")),
    ("Last date to apply: 5 Jan", ("2027-01-05", "", "", "")),  # no year: the next one
    ("Apply before 28/12/2026", ("2026-12-28", "", "", "")),
    ("24–31 Dec | Direct interviews · Spot offers", ("", "walkin", "2026-12-24", "2026-12-31")),
    ("Walk-in Date: 28 Dec to 3 Jan", ("", "walkin", "2026-12-28", "2027-01-03")),
    ("Walk-in Date: 28 Dec 2026 - 3rd Jan 2027", ("", "walkin", "2026-12-28", "2027-01-03")),
    ("Walk-in dates: 29th to 2nd January 2027", ("", "walkin", "2026-12-29", "2027-01-02")),
    ("Registration ends on 13 January 2027\nTest date: 25 January 2027",
     ("2027-01-13", "test", "2027-01-25", "2027-01-25")),
    ("Last date\n30 December 2026", ("2026-12-30", "", "", "")),
    ("Last date: 20 Dec 2026. Extended till 31 Dec 2026", ("2026-12-31", "", "", "")),
    ("Posted on 21 December 2026. Joining: March 2027. Batch 2024, 2025", ("", "", "", "")),
    ("Born after 1 January 2000. Salary 5 to 7 LPA", ("", "", "", "")),
])
def test_dates_and_what_they_are_for(text, want):
    d = hiring.read_dates(text, DAY)
    assert (d["last_date"], d["event"], d["start"], d["end"]) == want


def test_reads_the_programme_from_the_headline_only():
    it = hiring.read_post(post("Off campus drive", "Wipro Elite Mass Hiring\nBatch: 2024-2026"), now=NOW)
    assert it.key == "wipro-elite" and it.company == "Wipro"
    # another company's post that mentions TCS NQT further down is not TCS hiring
    other = hiring.read_post(post("Software Engineer", "Acme is hiring\nBetter than TCS NQT",
                                  "Acme"), now=NOW)
    assert other is None
    # "off campus drive" on a blog headline, without a date, is an ordinary job
    assert hiring.read_post(post("Off Campus Drive 2026", "Acme hiring freshers", "Acme"), now=NOW) is None
    dated = hiring.read_post(post("Off Campus Drive", "Acme\nLast date: 2 Jan 2027", "Acme"), now=NOW)
    assert dated.last_date == "2027-01-02" and dated.company == "Acme"
    quiz = hiring.read_post(post("Tata Crucible quiz", "TCS presents a business quiz", "Tata"), now=NOW)
    assert quiz is None


@pytest.mark.parametrize("text, year, want", [
    ("Batch: 2024-2026. Degree: B.E, B.Tech, MCA", 2026, "yes"),
    ("Batch: 2027. MCA, B.Tech", 2026, "no"),
    ("2024, 2025 and 2026 batch. Any graduate", 2025, "yes"),
    ("3-year UG degree only (BCA, BSc). 2024-2026 batch. B.E/B.Tech not eligible", 2026, "check"),
    ("B.E / B.Tech, 2026 batch", 2026, "check"),
    ("MCA not eligible. BCA only. 2026 batch", 2026, "no"),
    ("Mega hiring", 2026, "check"),
])
def test_is_it_for_you(text, year, want):
    it = hiring.Item("k", "n", "c", text=text)
    assert hiring.fit(it, "MCA", year)[0] == want


def test_a_later_post_moves_the_date_and_a_new_round_starts_clean(tmp_path):
    def add(text, at):
        hiring.update(tmp_path, [hiring.read_post(post("TCS NQT", text, "TCS", at=at), now=at)], at)
        return hiring.load(tmp_path)["tcs-nqt"]

    add("Last date: 28 Dec 2026\nTest date: 10 Jan 2027", NOW)
    it = add("Deadline extended to 31 Dec 2026", NOW + timedelta(days=1))
    assert it.last_date == "2026-12-31" and it.start == "2027-01-10"
    it = add("Last date: 1 Dec 2026", NOW - timedelta(days=20))  # an older post, read late
    assert it.last_date == "2026-12-31"
    hiring.set_mark(tmp_path, "tcs-nqt", "hidden")
    assert hiring.view(tmp_path, today=DAY) == []
    it = add("TCS NQT is open again", NOW + timedelta(days=90))
    assert it.last_date == "" and it.event == ""
    assert hiring.view(tmp_path, today=DAY + timedelta(days=91))  # the hide was for last round


def test_past_closed_and_old_drives_are_not_shown(tmp_path):
    items = [
        hiring.Item("past", "a", "A", last_date="2026-12-20", posted=NOW.isoformat(), seen=NOW.isoformat()),
        hiring.Item("shut", "b", "B", closed=True, posted=NOW.isoformat(), seen=NOW.isoformat()),
        hiring.Item("old", "c", "C", posted="2026-11-01T00:00:00+00:00", seen=NOW.isoformat()),
        hiring.Item("ok", "d", "D", last_date="2026-12-31", posted=NOW.isoformat(), seen=NOW.isoformat()),
    ]
    hiring.update(tmp_path, items, NOW)
    assert [r["key"] for r in hiring.view(tmp_path, today=DAY)] == ["ok"]


def test_app_shows_drives_marks_them_and_reminds(client, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(api.Paths, "apps_db", tmp_path / "drive_apps.db")
    home = api.Paths.home
    today = date.today()
    soon, test_day = (today + timedelta(days=n) for n in (3, 20))
    now = datetime.now(UTC)
    text = (f"TCS NQT registration open\nLast date: {soon:%d %B %Y}\nTest date: {test_day:%d %B %Y}\n"
            "MCA accepted")
    hiring.update(home, [hiring.read_post(post("TCS NQT", text, "TCS", "https://nextstep.tcs.com/",
                                               at=now), now=now)], now)
    d = client.get("/api/picks").json()
    row = d["announced"][0]
    assert row["key"] == "tcs-nqt" and row["days_left"] == 3
    assert {(e["date"], e["kind"]) for e in d["calendar"]} >= {
        (soon.isoformat(), "drive"), (test_day.isoformat(), "test")}
    sent = []
    monkeypatch.setattr(api.BUS, "publish", sent.append)
    api.reminders()
    assert any("Last date in 3 days: TCS NQT" in s["text"] for s in sent)

    r = client.post("/api/hiring/mark", json={"key": "tcs-nqt", "state": "registered"})
    assert r.status_code == 200
    apps = client.get("/api/applications").json()["rows"]
    assert apps[0]["title"] == "TCS NQT hiring" and apps[0]["next_action"] == test_day.isoformat()
    d = client.get("/api/picks").json()
    assert d["announced"][0]["state"] == "registered"
    assert not any(e["kind"] == "drive" for e in d["calendar"])  # done: no more last date
    sent.clear()
    api.reminders(test_day - timedelta(days=1))
    assert [s["text"] for s in sent] == ["Test in 1 day: TCS NQT hiring"]
    client.post("/api/hiring/mark", json={"key": "tcs-nqt", "state": "hidden"})
    assert client.get("/api/picks").json()["announced"] == []
    assert client.post("/api/hiring/mark", json={"key": "nope", "state": "hidden"}).status_code == 404


def test_the_hourly_search_finds_the_date_on_the_page_a_post_leads_to(tmp_path, monkeypatch):
    """Channel post without a date -> its blog page with "Last Date | ..." -> announced.json."""
    import httpx

    from radar import fetch
    from radar.config import Config
    from tests.test_follow_posts import LONG, _post, _with

    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    last = date.today() + timedelta(days=9)
    blog = (f"<h1>Wipro Elite Hiring 2026</h1><p>Company: Wipro</p><p>Role: Project Engineer</p>"
            f"<p>Batch: 2024, 2025, 2026</p><p>Qualification: BE, BTech, MCA</p>"
            f"<table><tr><td>Last Date</td><td>{last:%d %B %Y}</td></tr></table>"
            f'<p>{LONG}</p><p><a href="https://careers.wipro.com/job/4455667/x">Apply Now</a></p>')
    page = _post(1, 'Wipro Elite Mass Hiring<br/>Role: Project Engineer<br/>'
                    '<a href="https://freshersdunia.in/wipro/">Apply</a>',
                 when=datetime.now(UTC).isoformat())

    def handler(req):
        if req.url.host == "t.me":
            return httpx.Response(200, text=page)
        if str(req.url) == "https://freshersdunia.in/wipro/":
            return httpx.Response(200, text=blog)
        return httpx.Response(404 if req.url.path == "/robots.txt" else 503)

    cfg = Config.model_validate({
        "blogs": {"feeds": [], "lists": []}, "telegram": {"channels": ["ch"]},
        "adzuna": {"enabled": False}, "jsearch": {"enabled": False}})
    res = _with(handler, lambda c: fetch.fetch_all(cfg, c))
    assert all(r.ok for r in res)
    (row,) = hiring.view(tmp_path, "MCA", 2026)
    assert row["key"] == "wipro-elite" and row["last_date"] == last.isoformat()
    assert row["fit"] == "yes" and row["link"] == "https://careers.wipro.com/job/4455667/x"
