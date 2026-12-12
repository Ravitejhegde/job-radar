"""Send a short "the run failed" email. Used by the daily workflow when a step crashes.

python -m radar.notify "Daily radar failed" "https://github.com/.../actions/runs/123"
"""

from __future__ import annotations

import html
import sys

from radar.emailer import MailSettings, send_email


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    subject = args[0] if args else "Job Radar run failed"
    link = args[1] if len(args) > 1 else ""
    mail = MailSettings.from_env()
    if mail is None:
        print("Failure email skipped: GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set")
        return 0
    text = (
        "Today's Job Radar run stopped with an error, so no apply queue was sent.\n"
        f"Open the run log to see why: {link}\n\n"
        "Your database was not changed. Tomorrow's run will try again automatically."
    )
    body = (
        "<p>Today's Job Radar run stopped with an error, so no apply queue was sent.</p>"
        f'<p><a href="{html.escape(link)}">Open the run log</a> to see why.</p>'
        "<p>Your database was not changed. Tomorrow's run will try again automatically.</p>"
    )
    send_email(mail, subject, body, text)
    print(f"Failure email sent to {mail.to}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
