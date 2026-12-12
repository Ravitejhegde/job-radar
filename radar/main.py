"""Command line entry point: python -m radar [--dry-run] [--config PATH] [--db PATH]."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from radar.config import Config, load_config
from radar.emailer import MailSettings, build_email, send_email
from radar.fetch import enrich_smartrecruiters, fetch_all
from radar.rank import score
from radar.report import location_text, write_excel
from radar.screen import screen
from radar.sources import gmail_alerts
from radar.sources.base import SourceResult
from radar.store import Store

log = logging.getLogger("radar")


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal .env loader so local runs need no extra dependency."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def process(
    cfg: Config, results: list[SourceResult], store: Store, started: datetime
) -> dict[str, int]:
    """Screen, score and store every fetched job. Returns run stats."""
    new_counts: dict[tuple[str, str], int] = {}
    stats = {"fetched": 0, "new": 0}
    for r in results:
        for job in r.jobs:
            stats["fetched"] += 1
            sc = screen(job, cfg)
            sco = score(job, sc, cfg, now=started)
            _, is_new = store.upsert(job, r.target, sc, sco, now=started)
            if is_new:
                stats["new"] += 1
                new_counts[(r.source, r.target)] = new_counts.get((r.source, r.target), 0) + 1
    store.record_runs(uuid.uuid4().hex[:12], started, results, new_counts)
    stats["closed"] = store.close_missing(results, started)
    stats["purged"] = store.purge(started)
    store.commit()
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="Job Radar daily run")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--db", default="jobs.db")
    parser.add_argument("--dry-run", action="store_true", help="validate config and exit")
    parser.add_argument("--excel", default="out/apply_queue.xlsx")
    parser.add_argument("--companies", default="tools/companies.txt")
    parser.add_argument("--no-email", action="store_true", help="skip sending the email")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _load_dotenv()
    cfg = load_config(args.config)
    if not args.dry_run and not cfg.companies.count():
        # No boards in config.yaml: discover once and cache next to the database.
        from tools.spike import ensure_boards

        db_dir = Path(args.db).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        cfg = ensure_boards(cfg, db_dir, Path(args.companies))
    print(
        f"Config OK: {cfg.companies.count()} ATS boards, "
        f"Adzuna {'on' if cfg.adzuna.enabled else 'off'}"
    )
    if args.dry_run:
        return 0

    started = datetime.now(UTC)
    results = asyncio.run(fetch_all(cfg))
    for r in results:
        if r.source == "smartrecruiters" and r.jobs:
            r.jobs = asyncio.run(enrich_smartrecruiters(r.jobs, cfg))

    if cfg.alerts.enabled:
        results.extend(gmail_alerts.fetch_alerts(cfg.alerts.days, cfg.alerts.max_messages_per_site))

    mail = MailSettings.from_env() if cfg.email.enabled and not args.no_email else None
    with Store(args.db) as store:
        stats = process(cfg, results, store, started)
        queue = store.pending()
        excel = write_excel(queue, args.excel)
        if mail:
            subject, html_body, text_body = build_email(
                queue, results, started, max_in_body=cfg.email.max_jobs_in_body
            )
            send_email(mail, subject, html_body, text_body, excel if queue else None)
            store.mark_notified([j.id for j in queue], started)
            store.commit()
            print(f"Emailed {len(queue)} jobs to {mail.to}")
        else:
            print("Email skipped (GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set or --no-email)")

    failed = [r for r in results if not r.ok]
    print(
        f"Fetched {stats['fetched']} postings, {stats['new']} new, {stats['closed']} closed, "
        f"{len(failed)} failed targets. Queue: {len(queue)} -> {args.excel}"
    )
    for j in queue[:25]:
        flags = f" [{', '.join(j.flags)}]" if j.flags else ""
        where = location_text(j)
        print(f"  {j.verdict.upper():5} {j.score:3}  {j.title} - {j.company} - {where}{flags}")
    for r in failed:
        print(f"  FAILED {r.source} {r.target}: {r.error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
