"""python -m assist <command>

apply 123            open job #123's form, fill it, wait for you to press Submit
apply https://...    same, for any Greenhouse / Lever / Ashby / Workable link
answers              print your answer bank (to paste into LinkedIn / Naukri forms)
status 123 interview mark a job: applied, interview, offer, rejected, not_interested
stats                this week's numbers and follow-ups due
list                 today's apply queue from your copy of jobs.db
sync                 download the latest jobs.db from the repo's data branch
push                 commit and push status.csv so tomorrow's email skips applied jobs
"""

from __future__ import annotations

import argparse
import contextlib
import subprocess
import sys
import webbrowser
from datetime import date
from pathlib import Path

from assist.ats import resolve
from assist.fields import fill_template
from assist.jobs import DEFAULT_DB, JobRef, find_db, resolve_job, sync_db
from assist.profile import Profile, load_profile
from radar.store import Store
from radar.tracking import (
    STATUSES,
    append_status,
    follow_ups,
    read_entries,
    read_status,
    week_stats,
)


def _ask(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


def push_status(path: Path, message: str) -> bool:
    """git add/commit/pull --rebase/push for status.csv only."""
    steps = [
        ["git", "add", str(path)],
        ["git", "commit", "-m", message, "--", str(path)],
        ["git", "pull", "--rebase", "--autostash"],
        ["git", "push"],
    ]
    for cmd in steps:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 and not (cmd[1] == "commit" and "nothing" in r.stdout + r.stderr):
            print(f"  {' '.join(cmd[:2])} failed: {(r.stderr or r.stdout).strip()}")
            return False
    print("  status.csv pushed: tomorrow's email will skip this job.")
    return True


def _log(job: JobRef, status_path: Path, push: bool, notes: str = "") -> None:
    append_status(job.url, job.company, job.title, "applied", status_path, notes=notes)
    print(f"Logged as applied in {status_path}: {job.title or job.url}")
    if push:
        push_status(status_path, f"Applied: {job.title or job.url} ({job.company})")
    else:
        print("Run `python -m assist push` to sync status.csv (or tick --push next time).")


def _print_answers(profile: Profile, context: dict[str, str]) -> None:
    basics = [
        ("Name", profile.full_name),
        ("Email", profile.email),
        ("Phone", profile.phone),
        ("City", profile.city),
        ("LinkedIn", profile.linkedin),
        ("GitHub", profile.github),
        ("Degree", f"{profile.degree}, {profile.college} ({profile.graduation_year or ''})"),
        ("Experience (years)", profile.years_of_experience),
        ("Notice period", profile.notice_period),
        ("Current CTC", profile.current_ctc),
        ("Expected CTC", profile.expected_ctc),
    ]
    for k, v in basics:
        if v and v.strip(", ()"):
            print(f"{k + ':':20} {v}")
    print()
    for a in profile.answers:
        text = fill_template(a.answer, context).strip()
        if text:
            print(f"[{' / '.join(a.match)}]\n{text}\n")


def cmd_apply(args: argparse.Namespace) -> int:
    job = resolve_job(args.target, args.db)
    target = resolve(job.url)
    status_path = Path(args.status)
    context = {"company": job.company, "title": job.title or "this"}
    print(f"Job: {job.title or '?'} - {job.company or '?'}\nLink: {job.url} ({target.ats})")
    if target.note:
        print(f"Note: {target.note}")
    already = read_status(status_path)
    from radar.tracking import canonical_url

    if canonical_url(job.url) in already:
        e = already[canonical_url(job.url)]
        print(f"Already in status.csv as '{e.status}' on {e.date}.")
        if not _ask("Open it anyway?"):
            return 0

    profile = load_profile(args.profile)
    if target.ats == "manual":
        print("\nYour answers to paste:\n")
        _print_answers(profile, context)
        webbrowser.open(job.url)
        if _ask("Did you apply?"):
            _log(job, status_path, args.push)
        return 0

    picked = (
        (args.resume, Path(profile.resumes[args.resume].path).expanduser())
        if args.resume and args.resume in profile.resumes
        else profile.pick_resume(f"{job.title}\n{job.description}", job.resume_variant)
    )
    resume_path: str | None = None
    if picked:
        name, path = picked
        if path.exists():
            resume_path = str(path)
            print(f"Resume: {name} ({path})")
        else:
            print(f"Resume '{name}' not found at {path}: you will attach it yourself.")
    else:
        print("No resumes in profile.yaml: you will attach one yourself.")

    from playwright.sync_api import sync_playwright

    from assist.browser import SubmitWatch, fill_form, launch, open_form, wait_for_outcome

    with sync_playwright() as pw:
        browser = launch(pw, headless=args.headless, channel=args.channel)
        context_b = browser.new_context(no_viewport=not args.headless)
        page = context_b.new_page()
        watch = SubmitWatch()
        watch.attach(page)
        print("Opening the form ...")
        fields = open_form(page, target.form_url)
        if not job.title:
            job.title = page.title()
            context["title"] = job.title
        if not fields:
            print("No form fields found on this page. Fill it by hand; the window stays open.")
        report = fill_form(page, profile, resume_path, context, url=page.url)
        print(f"\nFilled {len(report.filled)} fields:")
        for p in report.filled:
            shown = p.value if len(p.value) < 60 else p.value[:57] + "..."
            print(f"  ok   {p.field.label[:45]:45} {shown}")
        if report.for_you:
            print(f"\n{len(report.for_you)} need you (orange in the browser):")
            for p in report.for_you:
                star = "*" if p.field.required else " "
                print(f"  you{star} {p.field.label[:45] or p.field.name:45} {p.why}")
        if args.headless:
            browser.close()
            return 0
        print(
            "\nCheck every field in the browser, then press Submit yourself.\n"
            "I log the application when the thank-you page appears. Close the window when done."
        )
        outcome = wait_for_outcome(page, watch, timeout_s=args.timeout * 60)
        with contextlib.suppress(Exception):  # you may have closed it already
            browser.close()
    if outcome == "confirmed":
        print("Thank-you page seen.")
        _log(job, status_path, args.push)
    elif _ask("Did you submit the application?"):
        _log(job, status_path, args.push)
    else:
        print("Not logged. Run the same command again when you are ready.")
    return 0


def cmd_answers(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    context = {"company": "{company}", "title": "{title}"}
    if args.target:
        job = resolve_job(args.target, args.db)
        context = {"company": job.company, "title": job.title}
    _print_answers(profile, context)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    job = resolve_job(args.target, args.db)
    e = append_status(job.url, job.company, job.title, args.status, args.file, notes=args.notes)
    print(f"{e.status}: {e.title or e.url} ({e.company}) on {e.date}")
    if args.push:
        push_status(Path(args.file), f"{e.status.title()}: {e.title or e.url}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    entries = read_entries(args.file)
    today = date.today()
    w = week_stats(entries, today)
    print(
        f"Last 7 days: {w.applied} applied, {w.replies} replies, {w.interviews} interviews, "
        f"{w.offers} offers, {w.rejected} rejections.\n"
        f"All time: {w.total_applied} applied, {w.open_applications} still open."
    )
    due = follow_ups(read_status(args.file), today, args.days)
    if due:
        print(f"\nFollow-ups due ({len(due)}):")
        for e in due:
            print(f"  {e.date}  {e.title} - {e.company}  {e.url}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    path = find_db(args.db)
    if path is None or args.sync:
        path = sync_db(Path(args.db) if args.db else DEFAULT_DB)
    latest = read_status(args.file)
    from radar.main import split_tracked

    with Store(path) as st:
        jobs = st.recent(days=args.days)
    todo, _ = split_tracked(jobs, latest)
    for j in todo[: args.n]:
        print(f"#{j.id:<5} {j.verdict.upper():5} {j.score:3}  {j.title} - {j.company}")
    print(f"{len(todo)} open jobs from the last {args.days} days ({path}).")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    path = sync_db(Path(args.db) if args.db else DEFAULT_DB)
    with Store(path) as st:
        print(f"Downloaded {path}: {st.counts()}")
    return 0


def cmd_push(args: argparse.Namespace) -> int:
    return 0 if push_status(Path(args.file), "Update status.csv") else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="assist", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--db", help="jobs.db path (default data/jobs.db)")
        p.add_argument("--profile", default="profile.yaml")

    p = sub.add_parser("apply", help="fill a job's application form, you press Submit")
    p.add_argument("target", help="job number from the email, or a job link")
    common(p)
    p.add_argument("--status", default="status.csv")
    p.add_argument("--resume", help="resume name from profile.yaml (default: suggested one)")
    p.add_argument("--channel", help="chrome, msedge or chromium (default: first that works)")
    p.add_argument("--push", action="store_true", help="push status.csv after logging")
    p.add_argument("--timeout", type=int, default=30, help="minutes to wait for your Submit")
    p.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("answers", help="print your answer bank for copy-paste")
    p.add_argument("target", nargs="?")
    common(p)
    p.set_defaults(func=cmd_answers)

    p = sub.add_parser("status", help="mark a job applied / interview / offer / rejected")
    p.add_argument("target")
    p.add_argument("status", choices=STATUSES)
    p.add_argument("--notes", default="")
    p.add_argument("--file", default="status.csv")
    p.add_argument("--push", action="store_true")
    common(p)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("stats", help="weekly numbers and follow-ups due")
    p.add_argument("--file", default="status.csv")
    p.add_argument("--days", type=int, default=7, help="follow up after this many days")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("list", help="open jobs from your copy of jobs.db")
    p.add_argument("--n", type=int, default=25)
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--file", default="status.csv")
    p.add_argument("--sync", action="store_true", help="download a fresh jobs.db first")
    common(p)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("sync", help="download jobs.db from the data branch")
    common(p)
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("push", help="commit and push status.csv")
    p.add_argument("--file", default="status.csv")
    p.set_defaults(func=cmd_push)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (LookupError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
