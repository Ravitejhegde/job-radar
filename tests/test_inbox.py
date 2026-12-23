"""Job emails page: which emails count as important job emails, and the API around them."""

from email.message import EmailMessage

import pytest

from radar import applications as apps_mod
from radar import inbox
from tests.test_webapp import client  # noqa: F401 - fixture
from webapp import api


def _msg(subject, sender, body, html=None, mid=None, headers=None):
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, sender, "me@gmail.com"
    m["Date"] = "Fri, 18 Dec 2026 10:00:00 +0530"
    m["Message-ID"] = mid or f"<{abs(hash(subject + sender))}@mail.example>"
    for k, v in (headers or {}).items():
        m[k] = v
    m.set_content(body)
    if html:
        m.add_alternative(html, subtype="html")
    return m


CASES = [
    # (subject, sender, body, expected category or None)
    ("Interview invitation: Software Engineer at Acme",
     "Acme Recruiting <no-reply@us.greenhouse-mail.io>",
     "Hi Ravi, you have been shortlisted. Please book your slot for the technical round on "
     "22 Dec 2026 using the link below.", "interview"),
    ("Congratulations! You are shortlisted for the next round",
     "Talent Team <careers@zentech.in>",
     "We are happy to inform you that your application for Graduate Engineer Trainee has been "
     "moved to the next round.", "interview"),
    ("Online assessment for Associate Developer role",
     "Infosys Careers <careers@infosys.com>",
     "Please complete the online test on HackerRank before 21 December 2026. Test link: "
     "https://www.hackerrank.com/test/abc123", "assessment"),
    ("Offer letter - Trainee Software Engineer",
     "HR <hr@brightsoft.com>",
     "We are delighted to offer you the position of Trainee Software Engineer. Your joining "
     "date is 5 Jan 2027. Please find the offer letter attached.", "offer"),
    ("Update on your application",
     "Northwind Hiring <no-reply@hire.lever.co>",
     "Thank you for your interest in Northwind. Unfortunately, we have decided to move forward "
     "with other candidates for the Backend Intern position.", "rejected"),
    ("Thank you for applying to Contoso",
     "Contoso <noreply@myworkday.com>",
     "We have received your application for Junior Developer. Our team will review it.",
     "update"),
    ("Opportunity at Fabrikam - Java Developer (0-1 yrs)",
     "Priya Sharma <priya.sharma@fabrikam.com>",
     "Hi, I came across your profile on Naukri and think you would be a great fit for a Java "
     "developer role in Bengaluru. Would you be open to a quick call? Please share your "
     "updated resume.", "recruiter"),
    ("KEA Recruitment 2026: Admit card released",
     "KEA <noreply@kea.kar.nic.in>",
     "The admit card for the Assistant Programmer recruitment exam is available. Exam date: "
     "10 January 2027.", "govt"),
    ("TCS off campus drive for 2025 batch - register before 24 Dec",
     "Fresher Updates <jobs@freshersworld.com>",
     "TCS is hiring freshers through an off campus drive. Register before 24 Dec 2026.",
     "drive"),
    ("Your OTP for login is 482910",
     "HDFC Bank <alerts@hdfcbank.net>",
     "Your one time password is 482910. Do not share it with anyone.", None),
    ("Your Amazon order has been delivered",
     "Amazon <shipment-tracking@amazon.in>",
     "Your package was delivered. Rate your experience.", None),
    ("Weekend plans?", "Friend <friend@gmail.com>", "Shall we go for a movie on Saturday?", None),
]


@pytest.mark.parametrize(("subject", "sender", "body", "want"), CASES)
def test_classify(subject, sender, body, want):
    got = inbox.read_message(_msg(subject, sender, body))
    assert (got.category if got else None) == want


def test_linkedin_alert_is_openings_with_jobs():
    html = """<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=x">
      Software Engineer - Fresher</a></td></tr><tr><td>Acme India · Bengaluru, Karnataka</td></tr>
      <tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345679/">Python Developer</a>
      </td></tr><tr><td>Globex · Hyderabad</td></tr></table>"""
    f = inbox.read_message(_msg("Software Engineer: Acme India and more interview opportunities",
                                "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>",
                                "New jobs match your preferences.", html))
    assert f.category == "openings" and not f.important
    assert [j["title"] for j in f.jobs] == ["Software Engineer - Fresher", "Python Developer"]
    assert f.jobs[0]["url"] == "https://www.linkedin.com/jobs/view/4012345678/"


def test_details_extracted():
    f = inbox.read_message(_msg(*CASES[2][:3]))
    assert f.important and f.company == "Infosys"
    assert "21 December 2026" in f.when
    assert f.links == ["https://www.hackerrank.com/test/abc123"]
    o = inbox.read_message(_msg(*CASES[0][:3]))
    assert o.company == "Acme" and "22 Dec 2026" in o.when


def test_marketing_opportunity_mail_is_not_recruiter():
    f = inbox.read_message(_msg(
        "An exciting opportunity to upskill", "EduCorp <newsletter@educorp.com>",
        "Join our data science course. Exciting opportunity for your career!",
        headers={"List-Unsubscribe": "<https://educorp.com/u>"}))
    assert f is None or f.category != "recruiter"


def test_worth_reading_skips_noise_by_headers():
    assert not inbox.worth_reading("Payment received", "Bank <alerts@bank.com>",
                                   "List-Unsubscribe: x")
    assert inbox.worth_reading("Hi Ravi", "Priya <priya@fabrikam.com>")
    assert inbox.worth_reading("Anything", "x <no-reply@greenhouse-mail.io>")


def test_save_links_application(tmp_path):
    acon = apps_mod.connect(tmp_path / "apps.db")
    apps_mod.record(acon, "https://boards.greenhouse.io/acme/jobs/1", "applied",
                    company="Acme", title="Software Engineer")
    rows = apps_mod.listing(acon, "", "", "updated")
    con = inbox.connect(tmp_path / "inbox.db")
    f = inbox.read_message(_msg(*CASES[0][:3]))
    assert inbox.save(con, [f], rows) == 1
    assert inbox.save(con, [f], rows) == 0  # same email twice is stored once
    item = inbox.listing(con, "important")[0]
    assert item["app_id"] and item["suggest_status"] == "interview"
    assert item["open_url"].startswith("https://mail.google.com/mail/u/0/#search/rfc822msgid")


class FakeImap:
    def __init__(self, msgs):
        self.msgs = msgs

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        if p != "goodpassword":
            raise inbox.imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    def select(self, name, readonly=False):
        assert readonly
        return "OK", [b"1"]

    def search(self, *_):
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.msgs)))]

    def fetch(self, nums, what):
        out = []
        for n in nums.split(b"," if isinstance(nums, bytes) else ","):
            raw = self.msgs[int(n) - 1].as_bytes()
            if "HEADER.FIELDS" in what:
                raw = raw.split(b"\n\n", 1)[0] + b"\n\n"
            out.append((f"{int(n)} (BODY[] {{{len(raw)}}}".encode(), raw))
            out.append(b")")
        return "OK", out


def test_scan_and_api(client, monkeypatch):  # noqa: F811
    msgs = [_msg(*c[:3]) for c in CASES]
    monkeypatch.setenv("GMAIL_ADDRESS", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "goodpassword")
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", lambda *a, **k: FakeImap(msgs))
    monkeypatch.setattr(api.Paths, "inbox_db", api.Paths.home / "inbox.db")
    monkeypatch.setattr(api.Paths, "apps_db", api.Paths.home / "apps.db")
    out = inbox.run(api.Paths.inbox_db)
    assert out["error"] is None and out["found"] == 9 and out["new"] == 9
    assert out["days"] == 21  # first scan looks back 3 weeks
    assert inbox.run(api.Paths.inbox_db)["new"] == 0

    r = client.get("/api/inbox").json()
    cats = [i["category"] for i in r["items"]]
    assert r["configured"] and set(cats) == {"interview", "assessment", "offer", "recruiter",
                                             "govt", "drive"}
    assert client.get("/api/inbox?view=updates").json()["items"]
    s = client.get("/api/inbox/summary").json()
    assert s["unseen_important"] == 7  # two interview emails + one of each other kind
    first = r["items"][0]["msgid"]
    client.post("/api/inbox/mark", json={"msgids": [first], "done": True})
    assert client.get("/api/inbox/summary").json()["important"] == 6
    assert client.get("/api/inbox?view=done").json()["items"][0]["msgid"] == first


def test_wrong_password_message(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "wrong")
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", lambda *a, **k: FakeImap([]))
    out = inbox.run(tmp_path / "inbox.db")
    assert "App password" in out["error"]


def test_two_mailboxes(client, monkeypatch):  # noqa: F811
    """Both Gmail accounts are read; each email remembers which mailbox it came from, and one
    mailbox with a wrong password does not stop the other."""
    from datetime import UTC, datetime
    from email.utils import format_datetime

    def fresh(c, n):
        m = _msg(*c[:3], mid=f"<{n}@x>")
        del m["Date"]
        m["Date"] = format_datetime(datetime.now(UTC))
        return m

    boxes = {"one@gmail.com": [fresh(CASES[0], 1), fresh(CASES[9], 2)],
             "two@gmail.com": [fresh(CASES[2], 3), fresh(CASES[6], 4)]}

    class Box(FakeImap):
        def login(self, u, p):
            if p != "goodpassword":
                raise inbox.imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
            self.msgs = boxes[u]

    monkeypatch.setenv("GMAIL_ADDRESS", "one@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "goodpassword")
    monkeypatch.setenv("GMAIL_ADDRESS_2", "two@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD_2", "good password".replace(" ", ""))
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", lambda *a, **k: Box([]))
    monkeypatch.setattr(api.Paths, "inbox_db", api.Paths.home / "inbox.db")
    assert [a.user for a in inbox.accounts()] == ["one@gmail.com", "two@gmail.com"]
    out = inbox.run(api.Paths.inbox_db)
    assert out["error"] is None and out["new"] == 3
    assert {f["account"] for f in out["important_new"]} == {"one@gmail.com", "two@gmail.com"}
    r = client.get("/api/inbox").json()
    assert {i["account"] for i in r["items"]} == {"one@gmail.com", "two@gmail.com"}
    assert len(r["accounts"]) == 2 and all(a["last"]["ok"] for a in r["accounts"])
    two = client.get("/api/inbox?account=two@gmail.com").json()["items"]
    assert {i["account"] for i in two} == {"two@gmail.com"}
    assert "authuser=two%40gmail.com" in two[0]["open_url"]
    s = client.get("/api/inbox/summary").json()
    assert s["unseen_important"] == 3 and len(s["recent"]) == 3

    monkeypatch.setenv("GMAIL_APP_PASSWORD_2", "wrongpassword")
    out = inbox.run(api.Paths.inbox_db)
    assert "two@gmail.com" in out["error"] and out["read"] >= 0


def test_add_and_remove_mailbox(client, monkeypatch):  # noqa: F811
    for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "GMAIL_ADDRESS_2", "GMAIL_APP_PASSWORD_2"):
        monkeypatch.setenv(k, "x")  # so the test's saved values are undone afterwards
        monkeypatch.delenv(k)
    api.Paths.home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(api, "_task", lambda name: type("T", (), {"start": lambda self: None})())
    monkeypatch.setattr(api, "_env", lambda: None)
    assert client.post("/api/inbox/accounts", json={"address": "one@gmail.com",
                                                    "password": "short"}).status_code == 400
    assert client.post("/api/inbox/accounts", json={"address": "one@gmail.com",
                       "password": "abcd efgh ijkl mnop"}).json()["slot"] == 1
    assert client.post("/api/inbox/accounts", json={"address": "two@gmail.com",
                       "password": "qrst uvwx yzab cdef"}).json()["slot"] == 2
    # same address again just replaces its password
    assert client.post("/api/inbox/accounts", json={"address": "TWO@gmail.com",
                       "password": "zzzz zzzz zzzz zzzz"}).json()["slot"] == 2
    env = (api.Paths.home / ".env").read_text()
    assert "GMAIL_ADDRESS_2=TWO@gmail.com" in env and "GMAIL_APP_PASSWORD_2=zzzzzzzzzzzzzzzz" in env
    got = client.get("/api/inbox/accounts").json()["accounts"]
    assert [a["slot"] for a in got] == [1, 2] and "password" not in str(got).replace("has_password", "")
    client.delete("/api/inbox/accounts/1")
    got = client.get("/api/inbox/accounts").json()["accounts"]
    assert [a["address"] for a in got] == ["TWO@gmail.com"]
    assert client.post("/api/inbox/accounts", json={"address": "three@gmail.com",
                       "password": "abcdabcdabcdabcd"}).json()["slot"] == 1


# ----------------------------------------------------------------- v6.30: AI second look

SCREENSHOT_CASES = [
    # the two wrong labels Ravitej saw, plus the govt mail with a password in it
    ("Ravitej, 54 roles are live on the portal today.",
     "Tanya from AccioJob <tanyasingh@acciojob-team.org>",
     "Hi Ravitej, 54 roles are live. In-Person Hiring Drives 3 roles. Walk in to an AccioJob "
     "Skill Centre, clear the in-person assessment and get shortlisted for the company rounds.",
     {"List-Unsubscribe": "<https://x/u>"}),
    ("Walk-in interview | Operations Intern in Bengaluru",
     "Sfj Business Solutions <ta7124c2ZqYnMuY29t@naukri.com>",
     "We are hiring Operations Interns. If you are interested, please send your resume, "
     "current city and earliest joining date to ta7124@sfjbs.com.", None),
]


def test_screenshot_mails_are_not_shortlist_or_offer():
    for subject, sender, body, headers in SCREENSHOT_CASES:
        f = inbox.read_message(_msg(subject, sender, body, headers=headers))
        assert f.category not in ("interview", "offer"), subject
        assert f.when == ""  # the subject is never shown as a date


def test_passwords_hidden_everywhere():
    f = inbox.read_message(_msg(
        "Application for Direct Recruitment for the post of Officers",
        "IBPRBI <ibpsreg@ibps.in>",
        "Dear RAVITEJ HEGDE, Provisional Registration Number: 831778 Password: 63ZETCB Note: "
        "your application has been registered. OTP is 482910."))
    assert f.category == "govt"
    assert "63ZETCB" not in f.summary + f.excerpt and "482910" not in f.excerpt
    from radar.inbox_ai import scrub
    sent = scrub(f.excerpt + " call 9876543210 or mail me@x.com https://ibps.in/login?t=abc")
    for secret in ("63ZETCB", "831778", "482910", "9876543210", "me@x.com", "ibps.in/login"):
        assert secret not in sent


def test_ai_check_relabels_and_flags_urgent(tmp_path, monkeypatch):
    from datetime import date

    from radar import inbox_ai, quota

    monkeypatch.setattr(quota, "_path", lambda: tmp_path / "quota.json")
    con = inbox.connect(tmp_path / "inbox.db")
    mails = [inbox.read_message(_msg(*CASES[2][:3])),          # real test (Infosys)
             inbox.read_message(_msg(*CASES[8][:3]))]          # TCS drive mail
    mails[1].category, mails[1].score = "interview", 95        # pretend the rules got it wrong
    inbox.save(con, mails)
    sent = {}

    def fake_chat(system, user, schema, name):
        sent["user"] = user
        return {"emails": [
            {"id": 0, "kind": "assessment", "real_action": True, "urgent": True,
             "summary": "Infosys sent your online test on HackerRank.",
             "action": "Take the test", "deadline": "2026-12-21"},
            {"id": 1, "kind": "interview", "real_action": False, "urgent": False,
             "summary": "Fresher site advertises a TCS drive.", "action": "", "deadline": ""},
        ]}

    out = inbox_ai.check(con, chat=fake_chat, today=date(2026, 12, 19))
    assert out == {"checked": 2, "calls": 1, "error": None}
    assert "hackerrank.com/test" not in sent["user"]  # links never leave the PC
    rows = {r["category"]: r for r in inbox.listing(con, "all")}
    assert rows["assessment"]["urgent"] and rows["assessment"]["ai_action"] == "Take the test"
    assert "openings" in rows  # "interview" that is not about you is demoted
    imp = inbox.listing(con, "important")
    assert [r["category"] for r in imp] == ["assessment"]
    assert inbox_ai.check(con, chat=fake_chat)["checked"] == 0  # each email checked once


def test_ai_off_keeps_rules(tmp_path, monkeypatch):
    from radar import inbox_ai

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    con = inbox.connect(tmp_path / "inbox.db")
    inbox.save(con, [inbox.read_message(_msg(*CASES[0][:3]))])
    assert "AI is off" in inbox_ai.check(con)["error"]
    assert inbox.listing(con, "important")[0]["category"] == "interview"
