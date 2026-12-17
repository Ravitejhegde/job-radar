"""Daily HTML email over Gmail SMTP (app password), with the Excel queue attached."""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

from radar.health import SourceHealth, source_health
from radar.report import location_text
from radar.sources.base import SourceResult
from radar.store import StoredJob
from radar.tracking import Entry, WeekStats, manual_only

try:
    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # noqa: BLE001 - Windows without the tzdata package
    IST = timezone(timedelta(hours=5, minutes=30), "IST")
MAX_IN_BODY = 25
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


@dataclass
class MailSettings:
    sender: str
    password: str
    to: str

    @classmethod
    def from_env(cls) -> MailSettings | None:
        sender = os.environ.get("GMAIL_ADDRESS", "").strip()
        password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
        if not sender or not password:
            return None
        to = os.environ.get("REPORT_TO", "").strip() or sender
        return cls(sender, password, to)


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


_BADGE = {
    "apply": ("#1e7b34", "#e3f4e6", "APPLY"),
    "maybe": ("#8a6100", "#fff4d6", "MAYBE"),
}


def _chip(text: str) -> str:
    return (
        '<span style="background:#f1f1f1;border-radius:4px;padding:1px 6px;margin-right:4px;'
        f'font-size:12px">{_e(text)}</span>'
    )


def _job_html(j: StoredJob) -> str:
    color, bg, label = _BADGE.get(j.verdict, ("#555", "#eee", j.verdict.upper()))
    link = j.link
    flags = "".join(_chip(f) for f in j.flags)
    why = "; ".join(j.reasons[:5])
    ev = "".join(
        f'<div style="color:#555;font-size:12px;margin-top:2px"><b>{_e(k)}:</b> {_e(v)}</div>'
        for k, v in list(j.evidence.items())[:3]
    )
    tier = " · top payer" if j.company_tier == 1 else ""
    todo = []
    if j.resume_variant:
        todo.append(f"resume: <b>{_e(j.resume_variant)}</b>")
    if j.must_missing:
        todo.append(f"missing: {_e(', '.join(j.must_missing))}")
    if manual_only(link):
        todo.append("apply on the site (answers: <code>python -m assist answers</code>)")
    else:
        todo.append(f"assistant: <code>python -m assist apply {j.id}</code>")
    return f"""
<tr><td style="padding:10px 0;border-bottom:1px solid #eee">
  <span style="background:{bg};color:{color};font-weight:bold;font-size:11px;border-radius:4px;
   padding:2px 6px">{label}</span>
  <span style="color:#888;font-size:12px"> #{j.id} · score {j.score}{tier}</span><br>
  <a href="{_e(link)}" style="font-size:15px;font-weight:bold;color:#0b57d0;text-decoration:none">
   {_e(j.title)}</a><br>
  <span style="font-size:13px">{_e(j.company)} · {_e(location_text(j))}</span>
  <div style="margin-top:4px">{flags}</div>
  <div style="font-size:13px;margin-top:4px">{_e(why)}</div>{ev}
  <div style="font-size:12px;color:#333;margin-top:4px">{" · ".join(todo)}</div>
</td></tr>"""


def _health_html(rows: list[SourceHealth]) -> str:
    out = []
    for r in rows:
        style = ' style="color:#b3261e;font-weight:bold"' if r.warning else ""
        out.append(
            f"<tr><td>{_e(r.source)}</td><td align=right>{r.targets}</td>"
            f"<td align=right>{r.postings}</td><td{style}>{_e(r.status)}</td></tr>"
        )
    return (
        '<table cellpadding=4 style="font-size:12px;border-collapse:collapse;color:#555">'
        "<tr><th align=left>Source</th><th>Targets</th><th>Postings</th><th align=left>Status"
        "</th></tr>" + "".join(out) + "</table>"
    )


def _followups_html(items: list[Entry]) -> str:
    lis = "".join(
        f'<li><a href="{_e(e.url)}">{_e(e.title or e.url)}</a> - {_e(e.company)} '
        f'<span style="color:#888">(applied {_e(e.date)})</span></li>'
        for e in items[:20]
    )
    more = f"<p style='color:#555'>+ {len(items) - 20} more.</p>" if len(items) > 20 else ""
    return (
        f'<p style="font-size:13px;color:#555;margin:0">No reply after a week. A short polite '
        f"follow-up to the recruiter helps; mark replies in status.csv.</p><ul>{lis}</ul>{more}"
    )


def _stats_html(w: WeekStats) -> str:
    return (
        f'<p style="font-size:13px">Last 7 days: <b>{w.applied}</b> applied · '
        f"<b>{w.replies}</b> replies · <b>{w.interviews}</b> interviews · "
        f"{w.offers} offers · {w.rejected} rejections. All time: {w.total_applied} applied, "
        f"{w.open_applications} still open.</p>"
    )


def build_email(
    queue: list[StoredJob],
    health: list[SourceHealth] | list[SourceResult],
    when: datetime,
    extra_sections: list[tuple[str, str]] | None = None,
    max_in_body: int = MAX_IN_BODY,
    follow_ups: list[Entry] | None = None,
    stats: WeekStats | None = None,
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body)."""
    if health and isinstance(health[0], SourceResult):
        health = source_health(list(health), {})  # type: ignore[arg-type]
    rows: list[SourceHealth] = list(health)  # type: ignore[arg-type]
    day = when.astimezone(IST).strftime("%a %d %b")
    n_apply = sum(1 for j in queue if j.verdict == "apply")
    n_maybe = len(queue) - n_apply
    subject = f"Job Radar {day}: {n_apply} to apply, {n_maybe} to check"
    if not queue:
        subject = f"Job Radar {day}: no new matching jobs"
    alerts = [r for r in rows if r.warning and r.warning.startswith("WARN")]
    if alerts:
        subject += " (source warning)"
    shown = queue[:max_in_body]
    body_rows = "".join(_job_html(j) for j in shown)
    more = (
        f"<p style='color:#555'>+ {len(queue) - len(shown)} more in the attached Excel.</p>"
        if len(queue) > len(shown)
        else ""
    )
    sections = list(extra_sections or [])
    if follow_ups:
        sections.insert(0, (f"Follow-ups due ({len(follow_ups)})", _followups_html(follow_ups)))
    if stats and (stats.total_applied or stats.replies):
        sections.append(("Your week", _stats_html(stats)))
    extras = "".join(
        f"<h3 style='font-size:15px;margin-top:24px'>{_e(t)}</h3>{h}" for t, h in sections
    )
    adzuna = any("adzuna" in j.sources for j in queue)
    credit = (
        '<p style="font-size:12px"><a href="https://www.adzuna.in">Jobs by Adzuna</a></p>'
        if adzuna
        else ""
    )
    html_body = f"""<!doctype html><html><body style="font-family:Arial,sans-serif;max-width:680px;
margin:auto;color:#222">
<h2 style="margin-bottom:4px">Your apply queue, {_e(day)}</h2>
<p style="color:#555;margin-top:0">{n_apply} ready to apply · {n_maybe} worth a quick check.
Skipped jobs are left out. Each job shows the JD lines that decided it.</p>
<table width="100%" cellspacing=0>{body_rows}</table>{more}{extras}
<h3 style="font-size:15px;margin-top:24px">Source health</h3>{_health_html(rows)}
{credit}
<p style="font-size:11px;color:#999">Job Radar · rule-based screening · you always submit
applications yourself.</p></body></html>"""
    text_lines = [subject, ""]
    for j in shown:
        text_lines.append(
            f"[{j.verdict.upper()} {j.score}] #{j.id} {j.title} - {j.company} - "
            f"{location_text(j)}\n  {j.link}"
        )
    if follow_ups:
        text_lines += ["", "Follow-ups due:"] + [
            f"- {e.title} - {e.company} ({e.date})" for e in follow_ups
        ]
    if alerts:
        text_lines += ["", *[f"{r.source}: {r.warning}" for r in alerts]]
    if adzuna:
        text_lines += ["", "Jobs by Adzuna"]
    return subject, html_body, "\n".join(text_lines)


def send_email(
    settings: MailSettings,
    subject: str,
    html_body: str,
    text_body: str,
    attachment: Path | None = None,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Job Radar <{settings.sender}>"
    msg["To"] = settings.to
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    if attachment and attachment.exists():
        msg.add_attachment(
            attachment.read_bytes(),
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=attachment.name,
        )
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=30) as smtp:
        smtp.login(settings.sender, settings.password)
        smtp.send_message(msg)
