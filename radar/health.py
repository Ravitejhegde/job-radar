"""Per-source run health: how many postings each source gave today and whether it has gone quiet.

A source that returns nothing for several runs in a row usually means a changed board slug or a
moved API, so the email warns about it instead of failing silently.
"""

from __future__ import annotations

from dataclasses import dataclass

from radar.sources.base import SourceResult


@dataclass
class SourceHealth:
    source: str
    targets: int
    failed: int
    postings: int
    first_error: str | None
    empty_streak: int  # runs in a row (today included) with zero postings
    warning: str | None = None

    @property
    def status(self) -> str:
        if self.warning:
            return self.warning
        if self.failed:
            return f"{self.failed} of {self.targets} failed: {self.first_error}"
        return "ok"


def _streak(history: list[tuple[int, int, int]]) -> int:
    n = 0
    for fetched, _failed, _targets in history:
        if fetched:
            break
        n += 1
    return n


def source_health(
    results: list[SourceResult],
    history: dict[str, list[tuple[int, int, int]]],
    warn_after: int = 3,
) -> list[SourceHealth]:
    """Combine today's results with stored run history (newest run first, today included)."""
    by_source: dict[str, list[SourceResult]] = {}
    for r in results:
        by_source.setdefault(r.source, []).append(r)
    rows: list[SourceHealth] = []
    for source in sorted(by_source):
        rs = by_source[source]
        failed = [r for r in rs if not r.ok]
        postings = sum(len(r.jobs) for r in rs)
        hist = history.get(source) or [(postings, len(failed), len(rs))]
        streak = _streak(hist)
        row = SourceHealth(
            source=source,
            targets=len(rs),
            failed=len(failed),
            postings=postings,
            first_error=failed[0].error if failed else None,
            empty_streak=streak,
        )
        not_configured = failed and all("not set" in (r.error or "") for r in failed)
        if not_configured:
            row.warning = "not set up (secret missing)"
        elif streak >= warn_after:
            reason = f": {row.first_error}" if row.first_error else ""
            row.warning = f"WARNING: no postings for {streak} runs in a row{reason}"
        rows.append(row)
    return rows


def warnings(rows: list[SourceHealth]) -> list[str]:
    return [f"{r.source}: {r.warning}" for r in rows if r.warning and r.warning.startswith("WARN")]
