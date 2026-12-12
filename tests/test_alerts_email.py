from datetime import UTC, datetime
from pathlib import Path

from radar import emailer
from radar.config import Config
from radar.main import process
from radar.screen import screen
from radar.sources.base import SourceResult
from radar.sources.gmail_alerts import parse_alert_html, site_for, to_job
from radar.store import Store

ALERTS = Path(__file__).parent / "fixtures" / "alerts"
NOW = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)


def test_linkedin_alert_parsing():
    jobs = parse_alert_html("linkedin", (ALERTS / "linkedin.html").read_text())
    assert [a.title for a in jobs] == [
        "Associate Software Engineer",
        "Senior Java Developer",
        "Python Developer - Fresher",
    ]
    j = to_job(jobs[0], NOW)
    assert j.url == "https://www.linkedin.com/jobs/view/4123456789/"
    assert j.company == "Acme Technologies" and j.cities == ["bengaluru"]
    assert j.jd_complete is False
    remote = to_job(jobs[2], NOW)
    assert remote.remote and remote.company == "Startup Labs"


def test_naukri_alert_parsing_and_screening():
    alerts = parse_alert_html("naukri", (ALERTS / "naukri.html").read_text())
    assert [a.title for a in alerts] == ["Graduate Engineer Trainee", "Tele Sales Executive"]
    get = to_job(alerts[0], NOW)
    assert get.company == "Example Soft Pvt Ltd"
    assert get.cities == ["bengaluru"]
    assert "?" not in get.url and get.source_job_id == "101224500123"
    assert screen(get, Config()).verdict == "apply"
    assert screen(to_job(alerts[1], NOW), Config()).verdict == "skip"


def test_site_for():
    assert site_for("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>") == "linkedin"
    assert site_for("Naukri <info@naukri.com>") == "naukri"
    assert site_for("someone@example.com") is None


def test_email_build_and_send(tmp_path, monkeypatch):
    alerts = parse_alert_html("linkedin", (ALERTS / "linkedin.html").read_text())
    res = SourceResult("linkedin_alert", "inbox", jobs=[to_job(a, NOW) for a in alerts])
    with Store(tmp_path / "j.db") as st:
        process(Config(), [res], st, NOW)
        queue = st.pending()
    assert [j.title for j in queue][0] in {
        "Associate Software Engineer",
        "Python Developer - Fresher",
    }
    subject, html_body, text = emailer.build_email(queue, [res], NOW)
    assert "to apply" in subject and "Senior Java" not in html_body
    assert "https://www.linkedin.com/jobs/view/4123456789/" in html_body

    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, context=None, timeout=None):
            sent["host"] = host

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, user, pw):
            sent["login"] = (user, pw)

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(emailer.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
    settings = emailer.MailSettings.from_env()
    xlsx = tmp_path / "q.xlsx"
    xlsx.write_bytes(b"x")
    emailer.send_email(settings, subject, html_body, text, xlsx)
    assert sent["login"] == ("me@example.com", "abcdefghijklmnop")
    assert sent["msg"]["To"] == "me@example.com"
    assert any(p.get_filename() == "q.xlsx" for p in sent["msg"].iter_attachments())


def test_mail_settings_missing(monkeypatch):
    monkeypatch.delenv("GMAIL_ADDRESS", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    assert emailer.MailSettings.from_env() is None


def test_fetch_alerts_reads_inbox_readonly(monkeypatch):
    from email.message import EmailMessage

    from radar.sources import gmail_alerts

    msg = EmailMessage()
    msg["From"] = "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>"
    msg["Date"] = "Fri, 11 Dec 2026 07:00:00 +0530"
    msg["Subject"] = "fresher software developer"
    msg.set_content("text")
    msg.add_alternative((ALERTS / "linkedin.html").read_text(), subtype="html")
    raw = msg.as_bytes()
    calls = {}

    class FakeIMAP:
        def __init__(self, host):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, u, p):
            calls["login"] = u

        def select(self, box, readonly=False):
            calls["readonly"] = readonly
            return "OK", [b"1"]

        def search(self, charset, *criteria):
            return ("OK", [b"1"]) if "linkedin.com" in criteria else ("OK", [b""])

        def fetch(self, mid, what):
            calls["fetch"] = what
            return "OK", [(b"1 (BODY[] {1})", raw)]

    monkeypatch.setattr(gmail_alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    results = gmail_alerts.fetch_alerts(days=2)
    li = next(r for r in results if r.source == "linkedin_alert")
    assert len(li.jobs) == 3 and li.ok
    assert calls["readonly"] is True and "PEEK" in calls["fetch"]
    assert li.jobs[0].posted_at.year == 2026
