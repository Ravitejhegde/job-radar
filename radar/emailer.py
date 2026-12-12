"""Daily HTML email over Gmail SMTP (app password), with the Excel queue attached."""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

from radar.report import location_text
from radar.sources.base import SourceResult
from radar.store import StoredJob

IST = ZoneInfo("Asia/Kolkata")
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


def _job_html(j: StoredJob) -> str:
    color, bg, label = _BADGE.get(j.verdict, ("#555", "#eee", j.verdict.upper()))
    link = j.apply_url or j.url
    flags = "".join(
        f'<span style="background:#f1f1f1;border-radius:4px;padding:1px 6px;margin-right:4px;'
        f'font-size:12px">{_e(f)}</span>'
        for f in j.flags
    )
    why = "; ".join(j.reasons[:5])
    ev = "".join(
        f'<div style="color:#555;font-size:12px;margin-top:2px"><b>{_e(k)}:</b> {_e(v)}</div>'
        for k, v in list(j.evidence.items())[:3]
    )
    tier = " · top payer" if j.company_tier == 1 else ""
    return f"""
<tr><td style="padding:10px 0;border-bottom:1px solid #eee">
  <span style="background:{bg};color:{color};font-weight:bold;font-size:11px;border-radius:4px;
   padding:2px 6px">{label}</span>
  <span style="color:#888;font-size:12px"> score {j.score}{tier}</span><br>
  <a href="{_e(link)}" style="font-size:15px;font-weight:bold;color:#0b57d0;text-decoration:none">
   {_e(j.title)}</a><br>
  <span style="font-size:13px">{_e(j.company)} · {_e(location_text(j))}</span>
  <div style="margin-top:4px">{flags}</div>
  <div style="font-size:13px;margin-top:4px">{_e(why)}</div>{ev}
</td></tr>"""


def _health_html(results: list[SourceResult]) -> str:
    by_source: dict[str, list[SourceResult]] = {}
    for r in results:
        by_source.setdefault(r.source, []).append(r)
    rows = []
    for source, rs in sorted(by_source.items()):
        failed = [r for r in rs if not r.ok]
        jobs = sum(len(r.jobs) for r in rs)
        status = "ok" if not failed else f"{len(failed)} failed: {_e(failed[0].error)}"
        rows.append(
            f"<tr><td>{_e(source)}</td><td align=right>{len(rs)}</td>"
            f"<td align=right>{jobs}</td><td>{status}</td></tr>"
        )
    return (
        '<table cellpadding=4 style="font-size:12px;border-collapse:collapse;color:#555">'
        "<tr><th align=left>Source</th><th>Targets</th><th>Postings</th><th align=left>Status"
        "</th></tr>" + "".join(rows) + "</table>"
    )


def build_email(
    queue: list[StoredJob],
    results: list[SourceResult],
    when: datetime,
    extra_sections: list[tuple[str, str]] | None = None,
    max_in_body: int = MAX_IN_BODY,
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body)."""
    day = when.astimezone(IST).strftime("%a %d %b")
    n_apply = sum(1 for j in queue if j.verdict == "apply")
    n_maybe = len(queue) - n_apply
    subject = f"Job Radar {day}: {n_apply} to apply, {n_maybe} to check"
    if not queue:
        subject = f"Job Radar {day}: no new matching jobs"
    shown = queue[:max_in_body]
    body_rows = "".join(_job_html(j) for j in shown)
    more = (
        f"<p style='color:#555'>+ {len(queue) - len(shown)} more in the attached Excel.</p>"
        if len(queue) > len(shown)
        else ""
    )
    extras = "".join(
        f"<h3 style='font-size:15px;margin-top:24px'>{_e(t)}</h3>{h}"
        for t, h in extra_sections or []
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
<h3 style="font-size:15px;margin-top:24px">Source health</h3>{_health_html(results)}
{credit}
<p style="font-size:11px;color:#999">Job Radar · rule-based screening · you always submit
applications yourself.</p></body></html>"""
    text_lines = [subject, ""]
    for j in shown:
        text_lines.append(
            f"[{j.verdict.upper()} {j.score}] {j.title} - {j.company} - "
            f"{location_text(j)}\n  {j.apply_url or j.url}"
        )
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
