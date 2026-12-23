"""AI second look at job emails: is this a real step in one of YOUR applications (shortlisted,
interview, test, offer...) or just an advert / job alert? Plus a one-line summary, what to do
and whether it is urgent.

What is sent (to OpenRouter, then the model you chose there): the sender's name and domain,
the subject and the first ~1200 characters of the email text, after removing passwords, OTPs
and codes, registration / roll / application numbers, Aadhaar and PAN numbers, phone numbers,
email addresses and links. Nothing else from your mailbox is sent. Rules decide when the AI
is off, out of free calls, or unsure.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from email.utils import parseaddr
from typing import Any

from radar.inbox import CATEGORIES, IMPORTANT, redact

BATCH = 8           # emails per AI call
DAILY_CALLS = 20    # stays well under the free 50 requests/day, which other checks share
PER_RUN_CALLS = 4

KINDS = ["offer", "interview", "assessment", "rejected", "update", "recruiter", "govt", "drive",
         "openings", "promo", "not_job"]
PERSONAL = {"offer", "interview", "assessment", "rejected", "update"}

_SYSTEM = (
    "You check emails for a fresher job seeker in India. For each email decide what it really "
    "is. Be strict and sceptical.\n"
    "- offer / interview / assessment / rejected / update are ONLY for a real step in an "
    "application the reader made themselves: a named company tells THEM they are shortlisted, "
    "invited to an interview, sent a test, rejected, given an offer, or that their application "
    "was received or changed. real_action=true only then.\n"
    "- Mass mail, newsletters, job portals, training institutes and 'get shortlisted / get "
    "placed / roles are live / walk in to our centre' marketing are NOT personal: use promo "
    "(selling a course, service or paid programme), openings (job listings or alerts), drive "
    "(an open hiring drive or walk-in anyone can attend) or recruiter (a recruiter or company "
    "writing to them about a specific job, not yet an application).\n"
    "- govt: government exam / recruitment mail (registration, admit card, exam date, result).\n"
    "- not_job: anything else.\n"
    "summary: what it really says, at most 20 plain words, no greeting. action: what the reader "
    "should do next, at most 10 words, or empty. deadline: the date the reader must act by "
    "(YYYY-MM-DD) or empty. urgent=true only if the reader must act within about 3 days or "
    "something real (interview, test, offer, govt deadline) is waiting on them. Never invent "
    "facts that are not in the email.")

_SCHEMA = {
    "type": "object",
    "properties": {"emails": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "kind": {"type": "string", "enum": KINDS},
            "real_action": {"type": "boolean"},
            "summary": {"type": "string"},
            "action": {"type": "string"},
            "deadline": {"type": "string"},
            "urgent": {"type": "boolean"},
        },
        "required": ["id", "kind", "real_action", "summary", "urgent"],
    }}},
    "required": ["emails"],
}

_STRIP = [
    (re.compile(r"https?://\S+|www\.\S+", re.I), "[link]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"(?i)\b((?:registration|reg|roll|application|candidate|user|login|enrol+ment|"
                r"ref(?:erence)?|ticket|booking)\s*(?:no\.?|number|id|code)?)\s*[:#\-]?\s*"
                r"[A-Z0-9/-]*\d[A-Z0-9/-]*"), r"\1 [hidden]"),
    (re.compile(r"(?:\+?91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b"), "[phone]"),
    (re.compile(r"\b\d{6,}\b"), "[number]"),
]


def scrub(text: str) -> str:
    """What may leave this PC: secrets, ids, contacts and links removed."""
    out = redact(text or "")
    for rx, sub in _STRIP:
        out = rx.sub(sub, out)
    return re.sub(r"\s+", " ", out).strip()


def _sender(sender: str) -> str:
    name, addr = parseaddr(sender or "")
    dom = addr.rpartition("@")[2]
    return f"{name} (@{dom})".strip() if dom else name


def ensure_columns(con: sqlite3.Connection) -> None:
    """Columns are added by inbox.connect; kept for callers with their own connection."""
    from radar.inbox import SCHEMA, migrate

    con.executescript(SCHEMA)
    migrate(con)


def todo(con: sqlite3.Connection, days: int = 21, limit: int = 40) -> list[sqlite3.Row]:
    """Emails not checked yet, newest first. Job alerts with listed jobs are skipped (they are
    clearly openings); everything that could be news about you is checked."""
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    return list(con.execute(
        "SELECT * FROM emails WHERE ai_checked IS NULL AND received >= ? AND NOT "
        "(category = 'openings' AND jobs != '[]') AND category != 'not_job' "
        "ORDER BY (score >= ?) DESC, received DESC LIMIT ?", (since, IMPORTANT, limit)))


def apply(con: sqlite3.Connection, row: sqlite3.Row, x: dict[str, Any],
          today: date | None = None) -> None:
    today = today or date.today()
    kind = x.get("kind") if x.get("kind") in KINDS else row["category"]
    real = bool(x.get("real_action"))
    if kind in PERSONAL and not real:
        kind = "openings"  # the model itself says it is not about an application of yours
    deadline = str(x.get("deadline") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline):
        deadline = ""
    score = CATEGORIES.get(kind, ("", 0))[1]
    urgent = bool(x.get("urgent")) and kind not in ("promo", "not_job", "openings")
    if deadline:
        try:
            left = (date.fromisoformat(deadline) - today).days
            urgent = urgent or (0 <= left <= 3 and kind not in ("promo", "not_job", "openings"))
            if left < 0:
                urgent = False
        except ValueError:
            deadline = ""
    if urgent:
        score += 10
    con.execute(
        "UPDATE emails SET rule_category = COALESCE(rule_category, category), category = ?, "
        "score = ?, ai_real = ?, ai_summary = ?, ai_action = ?, ai_deadline = ?, urgent = ?, "
        "ai_checked = ? WHERE msgid = ?",
        (kind, score, int(real), redact(str(x.get("summary") or ""))[:240],
         redact(str(x.get("action") or ""))[:120], deadline, int(urgent),
         datetime.now(UTC).isoformat(timespec="seconds"), row["msgid"]))


def check(con: sqlite3.Connection, chat=None, today: date | None = None,  # noqa: ANN001
          per_run: int = PER_RUN_CALLS) -> dict[str, Any]:
    """Check unchecked emails in batches. Returns {"checked": n, "calls": n, "error": str|None}."""
    from radar import ai, quota

    ensure_columns(con)
    if chat is None:
        if not ai.is_configured():
            return {"checked": 0, "calls": 0, "error": "AI is off (no OpenRouter key)"}
        chat = ai.chat_json
    left = min(per_run, quota.remaining("inbox_ai", DAILY_CALLS))
    rows = todo(con, limit=BATCH * max(left, 0))
    checked, calls, error = 0, 0, None
    for i in range(0, len(rows), BATCH):
        if calls >= left:
            break
        batch = rows[i:i + BATCH]
        payload = [{"id": n, "from": _sender(r["sender"]), "subject": scrub(r["subject"]),
                    "rules_guess": r["category"],
                    "text": scrub(r["body_excerpt"] or r["summary"] or "")[:1200]}
                   for n, r in enumerate(batch)]
        calls += 1
        quota.spend("inbox_ai", 1)
        try:
            data = chat(_SYSTEM, json.dumps({"emails": payload}, ensure_ascii=False), _SCHEMA,
                        name="job_emails")
        except ai.AIUnavailable as exc:
            error = f"AI check skipped: {exc}"[:300]
            break
        got = {}
        for x in (data or {}).get("emails", []):
            try:
                got[int(x.get("id"))] = x
            except (TypeError, ValueError):
                continue
        for n, r in enumerate(batch):
            if n in got:
                apply(con, r, got[n], today)
                checked += 1
        con.commit()
    return {"checked": checked, "calls": calls, "error": error}
