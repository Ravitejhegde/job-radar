"""Job emails: read your mailbox (read-only) and pick out the job emails that matter.

What it finds, most important first:
  offer, interview / shortlisted, online test, recruiter reached out, government update
  (admit card, result, exam date), hiring drive, application update, new openings
  (job alerts, with the jobs inside), not selected.

Everything runs on your PC. The mailbox is opened read-only (nothing is marked as read,
moved or deleted) and no email text is sent to any AI or website. Results are kept in
inbox.db in the data home so the page opens instantly.

python -m radar.inbox --db inbox.db [--apps apps.db] [--days 3]

Needs GMAIL_ADDRESS + GMAIL_APP_PASSWORD (or MAIL_IMAP_HOST for another provider).
"""

from __future__ import annotations

import argparse
import email as email_mod
import imaplib
import json
import os
import re
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from radar.sources import gmail_alerts

# category -> (label, score). "Important" = score >= IMPORTANT.
CATEGORIES: dict[str, tuple[str, int]] = {
    "offer": ("Offer", 100),
    "interview": ("Shortlisted / interview", 95),
    "assessment": ("Online test", 90),
    "recruiter": ("Recruiter reached out", 80),
    "govt": ("Government update", 75),
    "drive": ("Hiring drive", 70),
    "update": ("Application update", 55),
    "openings": ("New openings", 50),
    "rejected": ("Not selected", 40),
    "promo": ("Ad / promotion", 15),
    "not_job": ("Not about jobs", 0),
}
IMPORTANT = 65
# what an application moves to when this kind of email arrives
APP_STATUS = {"offer": "offer", "interview": "interview", "assessment": "assessment",
              "rejected": "rejected"}

# Applicant-tracking systems, test platforms and job sites: mail from these is about jobs.
JOB_DOMAINS = (
    "greenhouse.io", "greenhouse-mail.io", "lever.co", "hire.lever.co", "ashbyhq.com",
    "myworkday.com", "workday.com", "smartrecruiters.com", "workablemail.com", "workable.com",
    "icims.com", "successfactors.com", "sapsf.com", "taleo.net", "oraclecloud.com",
    "darwinbox.in", "darwinbox.io", "keka.com", "zohorecruit.com", "freshteam.com",
    "eightfold.ai", "phenompeople.com", "jobvite.com", "bamboohr.com", "recruitee.com",
    "hackerrank.com", "hackerearth.com", "codility.com", "mettl.com", "mercer-mettl.com",
    "amcat.com", "aspiringminds.com", "imocha.io", "codesignal.com", "testgorilla.com",
    "hirepro.in", "superset.com", "joinsuperset.com", "unstop.com", "naukri.com",
    "linkedin.com", "indeed.com", "foundit.in", "internshala.com", "instahyre.com",
    "hirist.tech", "glassdoor.com", "glassdoor.co.in", "cutshort.io", "wellfound.com",
    "apna.co", "shine.com", "timesjobs.com", "iimjobs.com", "freshersworld.com",
    "tcsion.com", "nextstep.tcs.com", "infosys.com", "wipro.com", "accenture.com",
)
GOVT_DOMAINS = (".gov.in", ".nic.in", "upsc.gov.in", "ssc.gov.in", "ibps.in", "kea.kar.nic.in",
                "kpsc.kar.nic.in", "rrbcdg.gov.in", "sbi.co.in", "rbi.org.in", "isro.gov.in")

_JOB_WORDS = re.compile(
    r"\b(?:jobs?|roles?|positions?|openings?|vacanc\w+|hiring|recruit\w*|interview\w*|"
    r"applications?|applied|applying|candidat\w+|careers?|resume|cv|shortlist\w*|placements?|"
    r"off[- ]?campus|drive|internships?|offer letter|admit card|hall ticket|call letter|"
    r"assessment|online test|aptitude|fresher\w*|walk[- ]?in|opportunit\w+|talent acquisition)\b",
    re.I)
# mail that is never about jobs (banks, shopping, OTPs, newsletters about other things)
_NOISE = re.compile(
    r"\b(?:otp|one[- ]time password|verification code|order (?:placed|confirmed|shipped)|"
    r"delivered|out for delivery|payment (?:received|successful|due)|transaction|statement|"
    r"invoice|receipt|credit card|debit card|e-?mandate|recharge|cashback|refund|emi|"
    r"password reset|sign[- ]in attempt|security alert|new login)\b", re.I)

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("offer", re.compile(
        r"offer letter|pleased to offer|offer of employment|we are (?:delighted|happy|excited) to "
        r"offer|letter of intent|extend(?:ing)? (?:an|this) offer|appointment letter|joining "
        r"letter", re.I)),
    ("rejected", re.compile(
        r"unfortunately,? (?:we|after|your|the)|regret to inform|not (?:be )?(?:moving|"
        r"proceed\w*) (?:forward|ahead|further|with your)|decided to (?:move|proceed|go) "
        r"(?:forward |ahead )?with other|not (?:been )?selected|position has been filled|"
        r"will not be (?:progressing|moving)|unable to (?:offer|move forward)|other candidates "
        r"whose|not a (?:fit|match) at this time|no longer (?:under consideration|considering)",
        re.I)),
    ("interview", re.compile(
        r"interview (?:invitation|invite|schedul\w*|slot|round|call|confirmation|details|with)|"
        r"schedule (?:an? |your )?(?:interview|call|chat|discussion)|invite you (?:to|for) "
        r"(?:an? |the )?(?:interview|discussion|conversation|round)|technical (?:round|interview)|"
        r"hr (?:round|interview|discussion)|(?:you|your (?:profile|application|candidature|"
        r"resume|cv))(?:'ve| have| has| are| is)? (?:been )?shortlisted|selected for (?:the )?"
        r"(?:next|interview|final)|(?:moved?|move|progress\w*) (?:you|your \w+ )?(?:to|into) "
        r"the next (?:round|stage|step)|you(?:'ve| have)? cleared (?:the )?(?:test|round|"
        r"assessment)|book (?:a|your) (?:slot|time)",
        re.I)),
    ("assessment", re.compile(
        r"(?:online|coding|aptitude|technical|written) (?:test|assessment|challenge|round|exam)|"
        r"assessment (?:link|invitation|invite)|take (?:the|this|your) (?:test|assessment)|"
        r"complete (?:the|this|your) (?:test|assessment|challenge|assignment)|test link|"
        r"hackerrank|hackerearth|codility|mettl|amcat|imocha|codesignal|testgorilla|"
        r"take[- ]home (?:assignment|task)", re.I)),
    ("recruiter", re.compile(
        r"came across your (?:profile|resume|cv)|(?:your|this) profile (?:matches|looks|is a)|"
        r"(?:are|would) you (?:be )?(?:open|interested|available) (?:to|for|in)|interested in "
        r"(?:exploring|discussing|this (?:role|opportunity|position))|job opportunity|exciting "
        r"opportunity|i(?:'m| am) (?:hiring|recruiting|reaching out)|we are hiring for|"
        r"recruiter (?:from \w+ )?(?:is interested|wants|sent you|messaged)|"
        r"(?:sent|has sent) you a (?:message|job)|invit\w+ you to apply|"
        r"share your (?:updated )?(?:resume|cv)|interested in your profile", re.I)),
    ("govt", re.compile(
        r"admit card|hall ticket|call letter|e-?admit|exam (?:date|city|centre|center|schedule)|"
        r"result (?:declared|announced|published)|merit list|document verification|"
        r"recruitment (?:notification|exam|\d{4})|registration (?:number|successful|complete)",
        re.I)),
    ("drive", re.compile(
        r"off[- ]?campus (?:drive|hiring|recruitment)|hiring drive|walk[- ]?in (?:drive|"
        r"interview)|mega (?:drive|hiring)|virtual drive|pool campus|freshers? (?:drive|hiring)|"
        r"register (?:now|before|by) .{0,40}(?:drive|hiring|batch)", re.I)),
    ("update", re.compile(
        r"(?:thank you|thanks) for (?:applying|your application|your interest|submitting)|"
        r"application (?:has been |was )?(?:received|submitted|viewed|under review|reviewed|"
        r"status|update)|we have received your application|(?:your )?application for|"
        r"viewed your (?:profile|application)|in review|being reviewed", re.I)),
    ("openings", re.compile(
        r"jobs? (?:for you|alert|matching|you may|recommended)|new jobs?|matching jobs?|"
        r"recommended jobs?|is hiring|are hiring|\d+\+? (?:new )?(?:jobs|openings|roles)|"
        r"jobs? based on|top jobs|apply (?:now|today)|new (?:opening|vacanc\w+|role)", re.I)),
]

_DATE = (r"(?:\d{1,2}(?:st|nd|rd|th)?[\s\-/.]*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|"
         r"nov|dec)[a-z]*[\s,\-/.]*(?:\d{2,4})?|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|"
         r"nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s*\d{4})?|\d{1,2}[/-]\d{1,2}[/-]"
         r"\d{2,4})")
_WHEN = re.compile(r"[^.\n]{0,90}\b(?:on|by|before|till|until|deadline|last date|scheduled|"
                   r"expires?|valid)\b[^.\n]{0,40}?" + _DATE + r"[^.\n]{0,50}", re.I)
_ACTION_LINK = re.compile(
    r"https?://[^\s\"'<>)]*(?:hackerrank|hackerearth|codility|mettl|amcat|imocha|codesignal|"
    r"testgorilla|zoom\.us|teams\.microsoft|meet\.google|calendly|calendar\.google|"
    r"greenhouse|lever\.co|ashbyhq|myworkday|smartrecruiters|workable|darwinbox|keka|"
    r"zohorecruit|hirepro|superset|unstop|tcsion)[^\s\"'<>)]*", re.I)
_COMPANY_IN_SUBJECT = (
    re.compile(r"\bat\s+([A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*){0,3})"),
    re.compile(r"\b(?:to|from|with|by|join)\s+([A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*){0,3})"),
)
_SENDER_JUNK = re.compile(r"\b(?:careers?|recruit\w*|talent|acquisition|team|hr|jobs?|no-?reply|"
                          r"notifications?|hiring|people|via \w+|alerts?|the)\b", re.I)
_PERSONAL_SKIP = re.compile(r"no-?reply|do-?not-?reply|notification|alert|news|digest|"
                            r"mailer|info@|updates?@|support@|hello@", re.I)


# paid courses, training institutes and "get placed" offers dressed up as jobs
_PROMO = re.compile(
    r"\b(?:course|enrol+|enrol+ment|upskill\w*|bootcamp|webinar|masterclass|certification "
    r"program|placement (?:guarantee|assistance)|pay after placement|scholarship test|"
    r"skill cent(?:re|er)|batch starts|seats? (?:left|filling)|limited seats|early bird|"
    r"discount|coupon|free trial|premium|subscribe|upgrade (?:to|your)|resume (?:writing|"
    r"service)|career counsel\w*|job guarantee)\b", re.I)
# words that only appear when the mail is about something YOU did (applied, test, interview)
_PERSONAL_ACTION = re.compile(
    r"your (?:application|candidature|interview|test|assessment|profile has been|resume has "
    r"been)|you (?:have )?applied|you(?:'ve| have) been (?:shortlisted|selected)|application "
    r"(?:id|no|number|reference)|we (?:have )?reviewed your|thank you for applying|"
    r"(?:dear|hi|hello) [a-z]+,? (?:we are pleased|congratulations)", re.I)
_SECRET = re.compile(
    r"(?i)\b(password|passcode|pass\s?word|pwd|otp|one[- ]time password|verification code|"
    r"login code|security code|pin|secret|access code)\b(\s*(?:is|:|=|-)?\s*)\S+")
_IDS = [
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[number]"),           # Aadhaar-like
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN]"),
]


def redact(text: str) -> str:
    """Hide passwords, OTPs, codes, Aadhaar and PAN (kept out of the page and the AI)."""
    out = _SECRET.sub(lambda m: f"{m.group(1)}{m.group(2) or ': '}[hidden]", text or "")
    for rx, sub in _IDS:
        out = rx.sub(sub, out)
    return out


def is_bulk(headers_text: str) -> bool:
    h = headers_text.lower()
    return "list-unsubscribe" in h or "precedence: bulk" in h or "precedence: list" in h


# ----------------------------------------------------------------- classification


@dataclass
class Found:
    msgid: str
    received: str
    sender: str
    sender_email: str
    subject: str
    category: str
    label: str
    score: int
    company: str = ""
    summary: str = ""
    when: str = ""
    links: list[str] = field(default_factory=list)
    jobs: list[dict[str, str]] = field(default_factory=list)
    reason: str = ""
    account: str = ""
    excerpt: str = ""

    @property
    def important(self) -> bool:
        return self.score >= IMPORTANT


def _domain(addr: str) -> str:
    return addr.rpartition("@")[2].lower().strip(">")


def is_job_sender(addr: str) -> bool:
    d = _domain(addr)
    return any(d == x or d.endswith("." + x) or d.endswith(x) for x in JOB_DOMAINS)


def is_govt_sender(addr: str) -> bool:
    d = _domain(addr)
    return any(d.endswith(x.lstrip(".")) for x in GOVT_DOMAINS)


def is_personal(addr: str, headers_text: str = "") -> bool:
    """Looks like a person wrote it (a recruiter), not a mailing robot."""
    return not _PERSONAL_SKIP.search(addr) and "list-unsubscribe" not in headers_text.lower()


def worth_reading(subject: str, sender: str, headers_text: str = "") -> bool:
    """Header-only check: skip mail that cannot be about jobs before downloading it."""
    addr = parseaddr(sender)[1]
    if is_job_sender(addr) or is_govt_sender(addr):
        return True
    if _JOB_WORDS.search(subject):
        return True
    if _NOISE.search(subject):
        return False
    return is_personal(addr, headers_text)  # recruiters often write "Hi <name>" subjects


def classify(subject: str, sender: str, body: str, headers_text: str = "") -> tuple[str, str] | None:
    """(category, reason) or None when the email is not about jobs."""
    addr = parseaddr(sender)[1]
    text = f"{subject}\n{body}"
    job_sender, govt_sender = is_job_sender(addr), is_govt_sender(addr)
    job_words = len(_JOB_WORDS.findall(text[:6000]))
    if not (job_sender or govt_sender or job_words >= 2):
        return None
    if _NOISE.search(subject) and not job_sender and job_words < 3:
        return None
    alert_site = gmail_alerts.site_for(sender)
    hits: dict[str, str] = {}
    for cat, rx in _RULES:
        # the subject says more than the footer: check it first, then the body
        m = rx.search(subject) or rx.search(body[:8000])
        if m:
            hits[cat] = m.group(0)
    if govt_sender and "govt" not in hits:
        hits["govt"] = "sent by a government site"
    # job-alert digests mention "interview" / "apply" in passing: they are openings
    if alert_site and "openings" in hits and not re.search(
            r"recruiter|shortlist|interview(?! opportunit)|application|viewed|assessment|"
            r"\btest\b|message|invit",
            subject, re.I):
        return "openings", hits["openings"]
    if "recruiter" in hits and not is_personal(addr, headers_text) and not alert_site:
        if not job_sender:
            hits.pop("recruiter")  # marketing mail saying "exciting opportunity"
    if "rejected" in hits and "offer" in hits:
        hits.pop("offer")  # "unable to offer you"
    personal = bool(_PERSONAL_ACTION.search(text[:8000]))
    promo = len(_PROMO.findall(text[:8000]))
    if promo >= 2 and not personal and not govt_sender:
        return "promo", _PROMO.search(text).group(0)
    if is_bulk(headers_text) and not personal and not govt_sender:
        # mass mail that says "interview" / "offer" is an advert, not news about you
        for cat in ("offer", "interview", "assessment", "rejected", "update"):
            hits.pop(cat, None)
        if not hits:
            return ("openings", "mass mail about jobs") if job_words >= 3 else None
    if "rejected" in hits:
        return "rejected", hits["rejected"]
    for cat in CATEGORIES:
        if cat in hits:
            return cat, hits[cat]
    if alert_site:
        # "You appeared in 12 searches", "Add a skill"... are not jobs
        if re.search(r"\bjobs?\b|opportunit|hiring|openings?|vacanc", subject, re.I):
            return "openings", f"job alert from {alert_site}"
        return None
    if job_sender and job_words >= 2 and re.search(r"application|candidate|role|position",
                                                   text[:4000], re.I):
        return "update", "from a hiring site"
    if is_personal(addr, headers_text) and job_words >= 3 and re.search(
            r"\b(?:role|position|opening|vacancy|resume|cv|ctc|notice period)\b", text[:4000],
            re.I):
        return "recruiter", "a person wrote about a job"
    return None


def company_of(subject: str, sender: str) -> str:
    m = _COMPANY_IN_SUBJECT[0].search(subject) or _COMPANY_IN_SUBJECT[1].search(subject)
    if m:
        name = re.sub(r"\s+(?:Careers?|Recruiting|Team|India)$", "", m.group(1)).strip(" .,-")
        if name.lower() not in {"the", "your", "our", "a", "an", "linkedin", "naukri", "indeed"}:
            return name[:60]
    display = parseaddr(sender)[0]
    clean = _SENDER_JUNK.sub(" ", display)
    clean = re.sub(r"[|@:()\[\]-]+", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    if clean:
        return clean[:60]
    d = _domain(parseaddr(sender)[1]).split(".")
    return d[-2].title() if len(d) >= 2 else ""


def when_of(text: str) -> str:
    m = _WHEN.search(text[:8000])
    return re.sub(r"\s+", " ", m.group(0)).strip(" ,:-")[:160] if m else ""


def summary_of(body: str, reason: str) -> str:
    """The sentence that made us decide, else the first real sentence."""
    flat = re.sub(r"\s+", " ", body)
    if reason:
        i = flat.lower().find(reason.lower())
        if i >= 0:
            start = max(flat.rfind(".", 0, i) + 1, i - 140)
            end = flat.find(".", i + len(reason))
            end = len(flat) if end < 0 or end - i > 220 else end + 1
            return flat[start:end].strip()[:260]
    for s in re.split(r"(?<=[.!?])\s+", flat):
        if len(s) > 30 and not re.match(r"^(?:hi|hello|dear)\b", s, re.I):
            return s[:260]
    return flat[:200]


def action_links(html_text: str, plain: str) -> list[str]:
    seen: list[str] = []
    hrefs = re.findall(r'href=["\']([^"\']+)', html_text or "", re.I)
    for u in [*hrefs, *_ACTION_LINK.findall(plain or "")]:
        u = u.replace("&amp;", "&")
        if _ACTION_LINK.fullmatch(u) and u not in seen and "unsubscribe" not in u.lower():
            seen.append(u)
        if len(seen) >= 3:
            break
    return seen


# ----------------------------------------------------------------- one message


def _decode(value: str | None) -> str:
    try:
        return str(make_header(decode_header(value or "")))
    except (ValueError, LookupError):
        return value or ""


def _bodies(msg: Message) -> tuple[str, str]:
    plain, html_text = "", ""
    for part in msg.walk():
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html") or part.get_filename():
            continue
        try:
            raw = part.get_payload(decode=True) or b""
            txt = raw.decode(part.get_content_charset() or "utf-8", errors="replace")
        except (LookupError, AssertionError):
            continue
        if ctype == "text/plain" and not plain:
            plain = txt
        elif ctype == "text/html" and not html_text:
            html_text = txt
    return plain, html_text


def _html_to_text(html_text: str) -> str:
    return " ".join(t for t, _ in gmail_alerts.tokenize(html_text))


def read_message(msg: Message, fallback_id: str = "") -> Found | None:
    subject = _decode(msg.get("Subject"))
    sender = _decode(msg.get("From"))
    headers_text = "\n".join(f"{k}: {v}" for k, v in msg.items())
    plain, html_text = _bodies(msg)
    body = plain if len(plain.strip()) > 40 or not html_text else _html_to_text(html_text)
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    got = classify(subject, sender, body, headers_text)
    if not got:
        return None
    cat, reason = got
    try:
        received = parsedate_to_datetime(msg.get("Date")).astimezone(UTC)
    except (TypeError, ValueError):
        received = datetime.now(UTC)
    jobs: list[dict[str, str]] = []
    site = gmail_alerts.site_for(sender)
    if cat == "openings" and site and html_text:
        for a in gmail_alerts.parse_alert_html(site, html_text)[:12]:
            j = gmail_alerts.to_job(a, received)
            jobs.append({"title": j.title, "company": j.company, "location": j.location_raw,
                         "url": j.url})
    msgid = (msg.get("Message-ID") or "").strip() or fallback_id or f"{sender}|{subject}|{received}"
    label, score = CATEGORIES[cat]
    when = when_of(f"{subject}. {body}") if cat in {"interview", "assessment", "govt", "drive",
                                                     "offer"} else ""
    if when and cat in {"interview", "assessment", "govt", "drive"}:
        score += 2  # something with a date to act on
    return Found(
        msgid=msgid, received=received.isoformat(timespec="seconds"), sender=sender[:200],
        sender_email=parseaddr(sender)[1].lower(), subject=redact(subject)[:250], category=cat,
        label=label, score=score,
        company="" if cat == "openings" and site else company_of(subject, sender),
        summary=redact(summary_of(body, reason)) if cat != "openings" else
        (f"{len(jobs)} jobs in this alert" if jobs else summary_of(body, "")),
        when=when, links=action_links(html_text, plain) if cat != "openings" else [],
        jobs=jobs, reason=reason[:120],
        excerpt=redact(re.sub(r"\s+", " ", body))[:2000] if cat != "openings" or not jobs else "")


# ----------------------------------------------------------------- storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS emails (
    msgid TEXT PRIMARY KEY,
    received TEXT NOT NULL,
    sender TEXT, sender_email TEXT, subject TEXT,
    category TEXT NOT NULL, score INTEGER NOT NULL,
    company TEXT, summary TEXT, when_text TEXT, reason TEXT,
    links TEXT DEFAULT '[]', jobs TEXT DEFAULT '[]',
    app_id INTEGER, app_status TEXT, app_title TEXT,
    seen INTEGER DEFAULT 0, done INTEGER DEFAULT 0,
    first_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS emails_received ON emails(received);
CREATE TABLE IF NOT EXISTS scans (
    at TEXT NOT NULL, ok INTEGER, read INTEGER, found INTEGER, new INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS account_scans (
    account TEXT PRIMARY KEY, at TEXT, ok INTEGER, read INTEGER, found INTEGER, error TEXT
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    migrate(con)
    return con


def migrate(con: sqlite3.Connection) -> None:
    """Add columns that newer versions use to an older inbox.db."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(emails)")}
    for name, typ in (("account", "TEXT DEFAULT ''"), ("ai_checked", "TEXT"),  # older inbox.db
                      ("ai_summary", "TEXT"), ("ai_action", "TEXT"), ("ai_deadline", "TEXT"),
                      ("ai_real", "INTEGER"), ("urgent", "INTEGER DEFAULT 0"),
                      ("rule_category", "TEXT"), ("body_excerpt", "TEXT")):
        if name not in cols:
            con.execute(f"ALTER TABLE emails ADD COLUMN {name} {typ}")
    con.commit()


def known_ids(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT msgid FROM emails")}


def save(con: sqlite3.Connection, items: list[Found], apps: list[dict[str, Any]] | None = None
         ) -> int:
    """Store new finds; link each to the application it is about. Returns how many were new."""
    from radar.applyplus import match_application

    new = 0
    now = datetime.now(UTC).isoformat(timespec="seconds")
    for f in items:
        if con.execute("SELECT 1 FROM emails WHERE msgid = ?", (f.msgid,)).fetchone():
            continue
        match = None
        if apps and f.category not in ("openings",):
            match = match_application(apps, f"{f.subject}\n{f.summary}\n{f.company}",
                                      f.sender_email)
        con.execute(
            "INSERT INTO emails (msgid, received, sender, sender_email, subject, category, score,"
            " company, summary, when_text, reason, links, jobs, app_id, app_status, app_title,"
            " first_seen, account, body_excerpt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f.msgid, f.received, f.sender, f.sender_email, f.subject, f.category, f.score,
             (match or {}).get("company") or f.company, f.summary, f.when, f.reason,
             json.dumps(f.links), json.dumps(f.jobs), (match or {}).get("id"),
             (match or {}).get("status"), (match or {}).get("title"), now, f.account,
             f.excerpt))
        new += 1
    con.commit()
    return new


def gmail_link(msgid: str, sender_email: str = "", account: str = "") -> str:
    """Opens the email in the right Gmail account (authuser picks it when you are signed in
    to several)."""
    base = (f"https://mail.google.com/mail/u/?authuser={quote(account)}" if account
            else "https://mail.google.com/mail/u/0/")
    if not msgid or msgid.count("|") >= 2 or msgid.count(":") >= 2 and "@" not in msgid:
        return f"{base}#search/from%3A{quote(sender_email)}"
    return f"{base}#search/rfc822msgid%3A" + quote(msgid.strip("<>"))


def row_out(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    d["summary"] = redact(d.get("summary") or "")
    d["subject"] = redact(d.get("subject") or "")
    d["links"] = json.loads(d.get("links") or "[]")
    d["jobs"] = json.loads(d.get("jobs") or "[]")
    d["label"] = CATEGORIES.get(d["category"], (d["category"], 0))[0]
    d["important"] = d["score"] >= IMPORTANT
    d["open_url"] = gmail_link(d["msgid"], d.get("sender_email") or "", d.get("account") or "")
    d["ai"] = bool(d.get("ai_checked"))
    d["urgent"] = bool(d.get("urgent"))
    d.pop("body_excerpt", None)
    d["suggest_status"] = (APP_STATUS.get(d["category"]) if d.get("app_id") and
                           APP_STATUS.get(d["category"]) != d.get("app_status") else None)
    return d


def listing(con: sqlite3.Connection, view: str = "important", days: int = 30,
            q: str = "", account: str = "") -> list[dict[str, Any]]:
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    sql, args = "SELECT * FROM emails WHERE received >= ?", [since]
    if account:
        sql += " AND lower(account) = lower(?)"
        args.append(account)
    if view == "important":
        sql += " AND score >= ? AND done = 0"
        args.append(IMPORTANT)
    elif view == "updates":
        sql += " AND category IN ('offer','interview','assessment','update','rejected')"
    elif view == "openings":
        sql += " AND category IN ('openings','drive','recruiter')"
    elif view == "ads":
        sql += " AND category IN ('promo','not_job')"
    elif view == "all":
        sql += " AND category NOT IN ('promo','not_job')"
    elif view == "govt":
        sql += " AND category = 'govt'"
    elif view == "done":
        sql += " AND done = 1"
    if q:
        sql += " AND (subject LIKE ? OR company LIKE ? OR sender LIKE ? OR summary LIKE ?)"
        args += [f"%{q}%"] * 4
    sql += (" ORDER BY COALESCE(urgent, 0) DESC, received DESC LIMIT 400" if view == "important"
            else " ORDER BY received DESC LIMIT 400")
    return [row_out(r) for r in con.execute(sql, args)]


def counts(con: sqlite3.Connection, days: int = 30) -> dict[str, Any]:
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    by_cat = {r[0]: r[1] for r in con.execute(
        "SELECT category, COUNT(*) FROM emails WHERE received >= ? GROUP BY category", (since,))}
    unseen = con.execute("SELECT COUNT(*) FROM emails WHERE received >= ? AND score >= ? AND "
                         "seen = 0 AND done = 0", (since, IMPORTANT)).fetchone()[0]
    important = con.execute("SELECT COUNT(*) FROM emails WHERE received >= ? AND score >= ? AND "
                            "done = 0", (since, IMPORTANT)).fetchone()[0]
    urgent = con.execute("SELECT COUNT(*) FROM emails WHERE received >= ? AND urgent = 1 AND "
                         "done = 0", (since,)).fetchone()[0]
    by_cat["urgent"] = urgent
    last = con.execute("SELECT * FROM scans ORDER BY at DESC LIMIT 1").fetchone()
    per = {r["account"]: dict(r) for r in con.execute("SELECT * FROM account_scans")}
    return {"by_category": by_cat, "important": important, "unseen_important": unseen,
            "last_scan": dict(last) if last else None, "accounts": per}


# ----------------------------------------------------------------- IMAP scan


def _host_for(user: str) -> str:
    return {"outlook.com": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
            "live.com": "outlook.office365.com", "yahoo.com": "imap.mail.yahoo.com",
            "yahoo.in": "imap.mail.yahoo.com", "zoho.com": "imap.zoho.in"}.get(
        _domain(user), "imap.gmail.com")


@dataclass
class Account:
    slot: int
    user: str
    password: str
    host: str
    folder: str


def accounts() -> list[Account]:
    """Every mailbox set up in Settings: GMAIL_ADDRESS / GMAIL_APP_PASSWORD, then
    GMAIL_ADDRESS_2 / GMAIL_APP_PASSWORD_2 and so on."""
    from radar.envfile import MAIL_SLOTS

    out: list[Account] = []
    for n in range(1, MAIL_SLOTS + 1):
        sfx = "" if n == 1 else f"_{n}"
        user = os.environ.get(f"GMAIL_ADDRESS{sfx}", "").strip()
        password = os.environ.get(f"GMAIL_APP_PASSWORD{sfx}", "")
        if n == 1:
            user = os.environ.get("MAIL_ADDRESS", "").strip() or user
            password = os.environ.get("MAIL_APP_PASSWORD", "") or password
        password = password.replace(" ", "").strip()
        if not user:
            continue
        host = (os.environ.get("MAIL_IMAP_HOST", "").strip() if n == 1 else "") or _host_for(user)
        folder = (os.environ.get("MAIL_FOLDER", "").strip() if n == 1 else "") or (
            "[Gmail]/All Mail" if host == "imap.gmail.com" else "INBOX")
        if user.lower() not in {a.user.lower() for a in out}:
            out.append(Account(n, user, password, host, folder))
    return out


def mail_settings() -> tuple[str, str, str, str]:
    """The first mailbox (kept for older callers)."""
    a = next(iter(accounts()), None)
    return (a.user, a.password, a.host, a.folder) if a else ("", "", "imap.gmail.com", "INBOX")


def is_configured() -> bool:
    return any(a.password for a in accounts())


def _header_fields(raw: bytes) -> Message:
    return email_mod.message_from_bytes(raw)


def scan(days: int = 3, limit: int = 600, skip: set[str] | None = None,
         account: Account | None = None) -> tuple[list[Found], int, str | None]:
    """Read the last `days` of one mailbox read-only. Returns (finds, how many read, error)."""
    account = account or next(iter(accounts()), None)
    if not account or not account.password:
        return [], 0, "Add your Gmail address and app password first."
    user, password, host, folder = account.user, account.password, account.host, account.folder
    skip = skip or set()
    since = (datetime.now(UTC) - timedelta(days=days)).strftime("%d-%b-%Y")
    found: list[Found] = []
    read = 0
    try:
        with imaplib.IMAP4_SSL(host, timeout=60) as imap:
            imap.login(user, password)
            gmail_alerts._select(imap, folder)
            typ, data = imap.search(None, "SINCE", since)
            ids = (data[0] or b"").split()[-limit:] if typ == "OK" else []
            want: list[bytes] = []
            # 1) headers only, in batches: cheap, and lets us skip shopping/bank mail
            for i in range(0, len(ids), 100):
                batch = b",".join(ids[i:i + 100]).decode()
                typ, rows = imap.fetch(batch, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT "
                                              "MESSAGE-ID LIST-UNSUBSCRIBE)])")
                if typ != "OK":
                    continue
                for item in rows:
                    if not isinstance(item, tuple):
                        continue
                    num = item[0].split()[0]
                    h = _header_fields(item[1])
                    mid = (h.get("Message-ID") or "").strip()
                    if mid and mid in skip:
                        continue
                    hdr = "\n".join(f"{k}: {v}" for k, v in h.items())
                    if worth_reading(_decode(h.get("Subject")), _decode(h.get("From")), hdr):
                        want.append(num)
            # 2) full text only for the candidates
            for num in want[-300:]:
                typ, msg_data = imap.fetch(num, "(BODY.PEEK[])")
                if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                read += 1
                msg = email_mod.message_from_bytes(msg_data[0][1])
                try:
                    f = read_message(msg, fallback_id=f"{host}:{folder}:{num.decode()}")
                except Exception as exc:  # noqa: BLE001 - one odd email never stops the scan
                    print(f"skipped one email: {exc}")
                    continue
                if f:
                    f.account = user
                    found.append(f)
    except imaplib.IMAP4.error as exc:
        msg = str(exc)
        if "AUTHENTICATIONFAILED" in msg.upper() or "invalid credentials" in msg.lower():
            msg = (f"Gmail refused the login for {user}. Use a 16-letter App password made "
                   "in that account (not your normal password).")
        return found, read, msg
    except OSError as exc:
        return found, read, f"Could not reach {host}: {exc}"
    return found, read, None


def run(db: Path, apps_db: Path | None = None, days: int | None = None,
        use_ai: bool = True) -> dict[str, Any]:
    """Scan every mailbox. A new mailbox (never scanned) looks back 3 weeks, others 3 days."""
    con = connect(db)
    apps: list[dict[str, Any]] = []
    if apps_db and apps_db.exists():
        from radar import applications as apps_mod

        acon = apps_mod.connect(apps_db)
        try:
            apps = apps_mod.listing(acon, "", "", "updated")
        finally:
            acon.close()
    accs = accounts()
    if not accs:
        accs = [Account(1, "", "", "imap.gmail.com", "INBOX")]
    total_read, all_found, errors, new, used_days = 0, [], [], 0, []
    for acc in accs:
        prev = con.execute("SELECT ok FROM account_scans WHERE account = ? AND ok = 1",
                           (acc.user.lower(),)).fetchone()
        legacy = acc.slot == 1 and con.execute(
            "SELECT 1 FROM scans WHERE ok = 1").fetchone() is not None
        d = days or (3 if prev or legacy else 21)
        used_days.append(d)
        found, read, error = scan(days=d, skip=known_ids(con), account=acc)
        new += save(con, found, apps)
        total_read += read
        all_found += found
        if error:
            errors.append(error)
        if acc.user:
            con.execute("INSERT OR REPLACE INTO account_scans (account, at, ok, read, found, "
                        "error) VALUES (?,?,?,?,?,?)",
                        (acc.user.lower(), datetime.now(UTC).isoformat(timespec="seconds"),
                         int(error is None), read, len(found), error))
    ai_out: dict[str, Any] = {"checked": 0, "calls": 0, "error": None}
    if use_ai:
        from radar import inbox_ai

        try:
            ai_out = inbox_ai.check(con)
        except Exception as exc:  # noqa: BLE001 - the AI is a helper; rules still stand
            ai_out = {"checked": 0, "calls": 0, "error": f"AI check failed: {exc}"[:200]}
    error = " | ".join(errors) or None
    con.execute("INSERT INTO scans (at, ok, read, found, new, error) VALUES (?,?,?,?,?,?)",
                (datetime.now(UTC).isoformat(timespec="seconds"), int(error is None),
                 total_read, len(all_found), new, error))
    con.commit()
    # only fresh mail pops up as a notification (a new mailbox looks back 3 weeks), and only
    # what is still important after the AI's second look
    recent = (datetime.now(UTC) - timedelta(hours=48)).isoformat(timespec="seconds")
    ids = [f.msgid for f in all_found if f.received >= recent]
    rows = {r["msgid"]: r for r in con.execute(
        f"SELECT msgid, category, score, urgent, ai_summary FROM emails WHERE msgid IN "
        f"({','.join('?' * len(ids))})", ids)} if ids else {}
    con.close()
    important_new = []
    for f in all_found:
        r = rows.get(f.msgid)
        if r and r["score"] >= IMPORTANT:
            f.category, f.score = r["category"], r["score"]
            f.label = ("URGENT: " if r["urgent"] else "") + CATEGORIES[r["category"]][0]
            f.summary = r["ai_summary"] or f.summary
            important_new.append(f)
    return {"ai": ai_out, "read": total_read, "found": len(all_found), "new": new, "error": error,
            "days": max(used_days), "accounts": [a.user for a in accs if a.user],
            "important_new": [asdict(f) | {"important": True} for f in important_new][:10]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--apps", type=Path)
    ap.add_argument("--days", type=int)
    ap.add_argument("--root", type=Path, default=Path.cwd())
    ap.add_argument("--home", type=Path)
    ap.add_argument("--no-ai", action="store_true")
    a = ap.parse_args(argv)
    from radar import envfile

    envfile.load(a.root, data_home=a.home or a.db.parent)
    out = run(a.db, a.apps, a.days, use_ai=not a.no_ai)
    print(f"Read {out['read']} emails in {len(out['accounts'])} mailbox(es): {out['found']} "
          f"about jobs, {out['new']} new, {len(out['important_new'])} important new")
    if out["ai"]["checked"] or out["ai"]["error"]:
        print(f"AI checked {out['ai']['checked']} emails" +
              (f" ({out['ai']['error']})" if out["ai"]["error"] else ""))
    for f in out["important_new"]:
        print(f"IMPORTANT|{f['label']}|{f['company']}|{f['account']}|{f['subject']}")
    if out["error"]:
        print(f"ERROR: {out['error']}")
        return 2 if not out["read"] else 0  # one mailbox failing does not fail the others
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
