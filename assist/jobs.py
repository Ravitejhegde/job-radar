"""Find a job by the #ID in the email (from jobs.db) or by its link."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from radar.store import Store
from radar.tracking import canonical_url

DEFAULT_DB = Path("data/jobs.db")


@dataclass
class JobRef:
    url: str
    company: str = ""
    title: str = ""
    resume_variant: str | None = None
    description: str = ""
    id: int | None = None


def sync_db(dest: Path = DEFAULT_DB, remote: str = "origin", branch: str = "data") -> Path:
    """Copy the latest jobs.db from the repo's `data` branch (written by the daily run)."""
    fetch = subprocess.run(
        ["git", "fetch", "--depth", "1", remote, f"+{branch}:refs/remotes/{remote}/{branch}"],
        capture_output=True,
        text=True,
    )
    if fetch.returncode != 0:
        raise RuntimeError(f"git fetch {branch} failed: {fetch.stderr.strip()}")
    show = subprocess.run(["git", "show", f"{remote}/{branch}:jobs.db"], capture_output=True)
    if show.returncode != 0 or not show.stdout:
        raise RuntimeError("the data branch has no jobs.db yet: let the daily run finish once")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(show.stdout)
    return dest


def find_db(explicit: str | None = None) -> Path | None:
    for cand in [explicit, str(DEFAULT_DB), "jobs.db"]:
        if cand and Path(cand).exists():
            return Path(cand)
    return None


def _from_store(st: Store, job_id: int) -> JobRef | None:
    j = st.get(job_id)
    if not j:
        return None
    return JobRef(j.link, j.company, j.title, j.resume_variant, j.description, j.id)


def resolve_job(target: str, db: str | None = None, auto_sync: bool = True) -> JobRef:
    """`target` is a job number from the email/Excel or a URL."""
    target = target.strip().lstrip("#")
    path = find_db(db)
    if target.isdigit():
        if path is None and auto_sync:
            path = sync_db(Path(db) if db else DEFAULT_DB)
        if path is None:
            raise LookupError("no jobs.db found: run `python -m assist sync` first")
        with Store(path) as st:
            ref = _from_store(st, int(target))
        if ref is None and auto_sync:
            sync_db(path)  # the job may be newer than your copy
            with Store(path) as st:
                ref = _from_store(st, int(target))
        if ref is None:
            raise LookupError(f"job #{target} is not in {path}")
        return ref
    if not target.startswith(("http://", "https://", "file://")):
        raise LookupError("give a job number from the email (e.g. 123) or a full https:// link")
    if path is not None:
        want = canonical_url(target)
        with Store(path) as st:
            for j in st.pending(include_skipped=True) + st.recent(days=90, include_skipped=True):
                links = {canonical_url(u) for u in [j.url, j.apply_url or "", *j.urls] if u}
                if want in links:
                    return JobRef(target, j.company, j.title, j.resume_variant, j.description, j.id)
    host = urlsplit(target).netloc
    return JobRef(target, company=host)
