"""SQLite storage: one row per real job, many source rows per job, one row per fetch target."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from radar.models import Job
from radar.normalize import norm_company, norm_title
from radar.rank import Score
from radar.screen import Screen
from radar.sources.base import SourceResult

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    company_norm TEXT NOT NULL,
    cities TEXT NOT NULL DEFAULT '[]',
    remote INTEGER NOT NULL DEFAULT 0,
    location_raw TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL,
    apply_url TEXT,
    description TEXT NOT NULL DEFAULT '',
    jd_complete INTEGER NOT NULL DEFAULT 1,
    exp_min REAL,
    exp_max REAL,
    salary_min REAL,
    salary_max REAL,
    posted_at TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    closed_at TEXT,
    notified_at TEXT,
    verdict TEXT,
    score INTEGER,
    score_parts TEXT,
    reasons TEXT,
    flags TEXT,
    evidence TEXT,
    must_missing TEXT,
    company_tier INTEGER
);
CREATE INDEX IF NOT EXISTS jobs_pending ON jobs (notified_at, verdict, score);

CREATE TABLE IF NOT EXISTS job_sources (
    job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    source_job_id TEXT NOT NULL,
    url TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    UNIQUE (source, source_job_id)
);
CREATE INDEX IF NOT EXISTS job_sources_job ON job_sources (job_id);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    fetched INTEGER NOT NULL,
    new INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    calls INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0
);
"""


def fingerprint(company: str, title: str) -> str:
    key = f"{norm_company(company)}|{norm_title(title)}"
    return hashlib.sha1(key.encode()).hexdigest()[:20]


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).isoformat(timespec="seconds") if dt else None


@dataclass
class StoredJob:
    id: int
    title: str
    company: str
    cities: list[str]
    remote: bool
    location_raw: str
    url: str
    apply_url: str | None
    verdict: str
    score: int
    reasons: list[str]
    flags: list[str]
    evidence: dict[str, str]
    must_missing: list[str]
    exp_min: float | None
    posted_at: str | None
    first_seen: str
    sources: list[str]
    company_tier: int | None


class Store:
    def __init__(self, path: str | Path = "jobs.db") -> None:
        self.path = str(path)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        self.db.commit()
        self.db.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _migrate(self) -> None:
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            self.db.executescript(_SCHEMA)
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.db.commit()

    # ------------------------------------------------------------------ writes

    def upsert(
        self, job: Job, target: str, sc: Screen, score: Score, now: datetime
    ) -> tuple[int, bool]:
        """Insert or merge a job. Returns (job_id, is_new)."""
        ts = _iso(now)
        fp = fingerprint(job.company, job.title)
        row = self.db.execute(
            "SELECT job_id FROM job_sources WHERE source = ? AND source_job_id = ?",
            (job.source, job.source_job_id),
        ).fetchone()
        job_id = row["job_id"] if row else None
        if job_id is None:
            r = self.db.execute("SELECT id FROM jobs WHERE fingerprint = ?", (fp,)).fetchone()
            job_id = r["id"] if r else None

        analysis = {
            "verdict": sc.verdict,
            "score": score.total,
            "score_parts": json.dumps(score.parts),
            "reasons": json.dumps(sc.reasons + score.reasons),
            "flags": json.dumps(sc.flags),
            "evidence": json.dumps(sc.evidence, ensure_ascii=False),
            "must_missing": json.dumps(sc.must_missing),
            "exp_min": sc.exp_min,
            "exp_max": sc.exp_max,
            "company_tier": score.company_tier,
        }
        is_new = job_id is None
        if is_new:
            cur = self.db.execute(
                """INSERT INTO jobs (fingerprint, title, company, company_norm, cities, remote,
                   location_raw, url, apply_url, description, jd_complete, salary_min, salary_max,
                   posted_at, first_seen, last_seen, verdict, score, score_parts, reasons, flags,
                   evidence, must_missing, exp_min, exp_max, company_tier)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    fp,
                    job.title,
                    job.company,
                    norm_company(job.company),
                    json.dumps(job.cities),
                    int(job.remote),
                    job.location_raw,
                    job.url,
                    job.apply_url,
                    job.description,
                    int(job.jd_complete),
                    job.salary_min,
                    job.salary_max,
                    _iso(job.posted_at),
                    ts,
                    ts,
                    *analysis.values(),
                ),
            )
            job_id = int(cur.lastrowid)
        else:
            old = self.db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            cities = list(dict.fromkeys([*json.loads(old["cities"]), *job.cities]))
            # Keep the most complete description we have seen (ATS beats Adzuna snippet).
            better = job.jd_complete and len(job.description) > len(old["description"])
            self.db.execute(
                f"""UPDATE jobs SET cities = ?, remote = ?, last_seen = ?, closed_at = NULL,
                    description = ?, jd_complete = ?, url = ?, apply_url = COALESCE(?, apply_url),
                    posted_at = COALESCE(posted_at, ?),
                    {", ".join(f"{k} = ?" for k in analysis)}
                    WHERE id = ?""",
                (
                    json.dumps(cities),
                    int(job.remote or old["remote"]),
                    ts,
                    job.description if better else old["description"],
                    int(job.jd_complete or old["jd_complete"]),
                    job.url if better else old["url"],
                    job.apply_url,
                    _iso(job.posted_at),
                    *analysis.values(),
                    job_id,
                ),
            )
        self.db.execute(
            """INSERT INTO job_sources (job_id, source, target, source_job_id, url, first_seen,
               last_seen) VALUES (?,?,?,?,?,?,?)
               ON CONFLICT (source, source_job_id) DO UPDATE SET last_seen = excluded.last_seen,
               job_id = excluded.job_id""",
            (job_id, job.source, target, job.source_job_id, job.url, ts, ts),
        )
        return job_id, is_new

    def record_runs(
        self,
        run_id: str,
        started: datetime,
        results: Iterable[SourceResult],
        new_counts: dict[tuple[str, str], int],
    ) -> None:
        self.db.executemany(
            """INSERT INTO runs (run_id, started_at, source, target, fetched, new, error, calls,
               duration_ms) VALUES (?,?,?,?,?,?,?,?,?)""",
            [
                (
                    run_id,
                    _iso(started),
                    r.source,
                    r.target,
                    len(r.jobs),
                    new_counts.get((r.source, r.target), 0),
                    r.error,
                    r.calls,
                    r.duration_ms,
                )
                for r in results
            ],
        )

    def close_missing(self, results: Iterable[SourceResult], run_started: datetime) -> int:
        """Mark jobs closed when a board fetched fine but no longer lists them."""
        ok_targets = [(r.source, r.target) for r in results if r.ok and r.source != "adzuna"]
        if not ok_targets:
            return 0
        ts = _iso(run_started)
        closed = 0
        for source, target in ok_targets:
            cur = self.db.execute(
                """UPDATE jobs SET closed_at = ? WHERE closed_at IS NULL AND id IN (
                     SELECT js.job_id FROM job_sources js WHERE js.source = ? AND js.target = ?
                     AND js.last_seen < ?)
                   AND NOT EXISTS (SELECT 1 FROM job_sources o WHERE o.job_id = jobs.id
                     AND o.last_seen >= ?)""",
                (ts, source, target, ts, ts),
            )
            closed += cur.rowcount
        return closed

    def purge(self, now: datetime, days: int = 90) -> int:
        cutoff = _iso(now - timedelta(days=days))
        cur = self.db.execute("DELETE FROM jobs WHERE last_seen < ?", (cutoff,))
        return cur.rowcount

    def mark_notified(self, ids: Iterable[int], now: datetime) -> None:
        self.db.executemany(
            "UPDATE jobs SET notified_at = ? WHERE id = ?", [(_iso(now), i) for i in ids]
        )

    def commit(self) -> None:
        self.db.commit()

    # ------------------------------------------------------------------ reads

    def pending(self, include_skipped: bool = False, limit: int | None = None) -> list[StoredJob]:
        """Open jobs never emailed before: apply first, then maybe, best score first."""
        where = "notified_at IS NULL AND closed_at IS NULL"
        if not include_skipped:
            where += " AND verdict != 'skip'"
        sql = f"""SELECT j.*, GROUP_CONCAT(DISTINCT s.source) AS srcs FROM jobs j
                  LEFT JOIN job_sources s ON s.job_id = j.id WHERE {where} GROUP BY j.id
                  ORDER BY CASE verdict WHEN 'apply' THEN 0 WHEN 'maybe' THEN 1 ELSE 2 END,
                  score DESC, first_seen DESC"""
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [self._to_stored(r) for r in self.db.execute(sql)]

    def counts(self) -> dict[str, int]:
        rows = self.db.execute(
            "SELECT COALESCE(verdict, '?') v, COUNT(*) n FROM jobs WHERE closed_at IS NULL "
            "GROUP BY v"
        )
        return {r["v"]: r["n"] for r in rows}

    @staticmethod
    def _to_stored(r: sqlite3.Row) -> StoredJob:
        return StoredJob(
            id=r["id"],
            title=r["title"],
            company=r["company"],
            cities=json.loads(r["cities"]),
            remote=bool(r["remote"]),
            location_raw=r["location_raw"],
            url=r["url"],
            apply_url=r["apply_url"],
            verdict=r["verdict"],
            score=r["score"] or 0,
            reasons=json.loads(r["reasons"] or "[]"),
            flags=json.loads(r["flags"] or "[]"),
            evidence=json.loads(r["evidence"] or "{}"),
            must_missing=json.loads(r["must_missing"] or "[]"),
            exp_min=r["exp_min"],
            posted_at=r["posted_at"],
            first_seen=r["first_seen"],
            sources=(r["srcs"] or "").split(",") if r["srcs"] else [],
            company_tier=r["company_tier"],
        )
