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
from radar.envfile import MAIL_KEYS
from radar.emailer import MailSettings, build_email, send_email
from radar.fetch import enrich_smartrecruiters, fetch_all
from radar.health import source_health, warnings
from radar.rank import pick_resume_variant, score
from radar.report import location_text, write_excel
from radar.screen import screen
from radar.sources import gmail_alerts
from radar.sources.base import SourceResult
from radar.store import Store, StoredJob
from radar.tracking import Entry, canonical_url, follow_ups, read_entries, week_stats

log = logging.getLogger("radar")


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Load .env (forgiving about Windows mistakes; see radar/envfile.py)."""
    from radar import envfile

    if path.is_file():
        for k, v in envfile.read_file(path).values.items():
            os.environ[k] = v
    else:
        envfile.load(path.parent)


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
            variant = pick_resume_variant(job, cfg)
            _, is_new = store.upsert(job, r.target, sc, sco, now=started, resume_variant=variant)
            if is_new:
                stats["new"] += 1
                new_counts[(r.source, r.target)] = new_counts.get((r.source, r.target), 0) + 1
    store.record_runs(uuid.uuid4().hex[:12], started, results, new_counts)
    stats["closed"] = store.close_missing(results, started) + store.close_jobs(results, started)
    stats["purged"] = store.purge(started)
    store.commit()
    return stats


def split_tracked(
    queue: list[StoredJob], latest: dict[str, Entry]
) -> tuple[list[StoredJob], list[StoredJob]]:
    """(still to do, already in status.csv). Any known link of the job counts as a match."""
    todo, tracked = [], []
    for j in queue:
        links = {canonical_url(u) for u in [j.url, j.apply_url or "", *j.urls] if u}
        (tracked if links & latest.keys() else todo).append(j)
    return todo, tracked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="Job Radar daily run")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--db", default="jobs.db")
    parser.add_argument("--dry-run", action="store_true", help="validate config and exit")
    parser.add_argument("--excel", default="out/apply_queue.xlsx")
    parser.add_argument("--companies", default="tools/companies.txt")
    parser.add_argument("--status", help="status.csv path (default: tracking.status_file)")
    parser.add_argument("--no-email", action="store_true", help="skip sending the email")
    parser.add_argument(
        "--profile",
        default="data/my_profile.json",
        help="your career profile from the dashboard; skills, roles and cities come from it",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _load_dotenv()
    cfg = load_config(args.config)
    from radar.me import apply_to_config, load_profile

    me = load_profile(args.profile)
    if me:
        cfg = apply_to_config(cfg, me)
        print(f"Using your profile ({args.profile}): {len(me.career.skills.all())} skills, "
              f"roles {', '.join(me.career.target_roles[:4]) or '-'}")
    if not args.dry_run:
        # Boards from config.yaml, else found from tools/companies.txt a batch per run (cached
        # next to the database), plus big companies' own career sites (official_boards.yaml).
        from radar.boards import ensure_boards, pending

        db_dir = Path(args.db).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        cfg = ensure_boards(cfg, db_dir, Path(args.companies))
        left = pending(Path(args.companies), db_dir)
        if left:
            print(f"Still looking up job boards for {left} companies (a batch every run)")
    print(
        f"Config OK: {cfg.companies.count()} ATS boards, "
        f"Adzuna {'on' if cfg.adzuna.enabled else 'off'}, "
        f"JSearch {'on' if cfg.jsearch.enabled else 'off'}, "
        f"alert emails {'on' if cfg.alerts.enabled else 'off'}"
    )
    if args.dry_run:
        return 0

    started = datetime.now(UTC)
    results = asyncio.run(fetch_all(cfg))
    for r in results:
        if r.source == "smartrecruiters" and r.jobs:
            r.jobs = asyncio.run(enrich_smartrecruiters(r.jobs, cfg))

    import os

    if cfg.alerts.enabled and any(
            os.environ.get(k, "").strip() for k in MAIL_KEYS if "PASSWORD" in k):
        results.extend(
            gmail_alerts.fetch_alerts(
                cfg.alerts.days, cfg.alerts.max_messages_per_site, cfg.alerts.folder
            )
        )

    status_path = Path(args.status or cfg.tracking.status_file)
    entries = read_entries(status_path)
    latest = {canonical_url(e.url): e for e in entries}
    today = started.date()
    due = follow_ups(latest, today, cfg.tracking.follow_up_after_days)
    stats_week = week_stats(entries, today)

    mail = MailSettings.from_env() if cfg.email.enabled and not args.no_email else None
    with Store(args.db, aliases=cfg.company_aliases) as store:
        stats = process(cfg, results, store, started)
        queue, tracked = split_tracked(store.pending(), latest)
        if tracked:
            store.mark_notified([j.id for j in tracked], started)  # you already acted on these
            store.commit()
        health = source_health(results, store.source_history(), cfg.health.warn_after_empty_runs)
        excel = write_excel(queue, args.excel)
        if mail:
            subject, html_body, text_body = build_email(
                queue,
                health,
                started,
                max_in_body=cfg.email.max_jobs_in_body,
                follow_ups=due,
                stats=stats_week,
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
        f"{f' ({len(tracked)} already in status.csv)' if tracked else ''}"
    )
    for j in queue[:25]:
        flags = f" [{', '.join(j.flags)}]" if j.flags else ""
        where = location_text(j)
        print(
            f"  #{j.id:<5} {j.verdict.upper():5} {j.score:3}  {j.title} - {j.company} - "
            f"{where}{flags}"
        )
    for h in health:
        print(f"  {h.source:18} targets {h.targets:3}  postings {h.postings:5}  {h.status}")
    for w in warnings(health):
        print(f"WARNING {w}")
    if due:
        print(f"Follow-ups due: {len(due)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
