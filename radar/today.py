"""Today's apply list: jobs posted in the last N hours that a fresher (0 years) can apply to.

Built for one morning routine: open Job Radar, press Today, apply to 30 jobs. Every job here
is an IT job in India whose experience check says 0 years is accepted:

* "0 yrs ok"       the job says so (0-x years, freshers, new grads, batch year, trainee ...),
* "Likely 0 yrs"   entry title (Associate, Junior, SDE 1, Engineer I) with no years stated, or
                   a fresher sign next to a conflicting number; the AI may have confirmed it,
* "Not stated"     an IT job whose full description was read and says nothing about
                   experience, with no senior title. Listed apart, hidden unless you open them.

A job whose description was not fetched is never "likely" or "not stated": without the text
nobody can say it accepts 0 years (it may say "4 to 9 years").

Jobs for 1+ years, senior titles, internships (unless asked) and "no freshers" are never shown.
Your cities come first; when they give fewer than the daily target, other Indian cities fill up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from radar.applylink import apply_kind, is_generic
from radar.experience import LevelResult
from radar.normalize import mentions_foreign, mentions_india
from radar.prefilter import is_junk_title
from radar.search import is_it_job, level_info, posted_when
from radar.sources.blogs import is_blog
from radar.store import StoredJob

_NOT_IT_EXTRA = re.compile(
    r"\b(cafe|caf\u00e9|barista|restaurant|food|kitchen|cook|chef|housekeep\w*|janitor|cashier|"
    r"retail|store associate|warehouse|delivery (executive|boy|associate|partner)|cab driver|security guard|nurse|"
    r"sales|account (manager|executive)|recruit\w*|"
    r"marketing|teacher|tutor|beautician|electrician|plumber|technician - hvac)\b", re.I)

TIERS = ("sure", "likely", "check")
TIER_LABEL = {"sure": "0 yrs ok", "likely": "Likely 0 yrs", "check": "Not stated"}


@dataclass
class TodayHit:
    job: StoredJob
    tier: str
    level: LevelResult
    near: bool  # in your cities (or remote)
    posted: datetime | None
    applied: bool = False


def fresher_tier(lv: LevelResult, include_interns: bool = False) -> str | None:
    if lv.level == "intern":
        return "sure" if include_interns else None
    if lv.level == "fresher":
        return "sure" if lv.confidence == "high" else "likely"
    if lv.level == "entry" and lv.min_years is None and lv.reason.startswith("title says"):
        return "likely"
    if lv.level == "unclear":
        return "check"
    return None


def has_jd(j: StoredJob) -> bool:
    """True when the job's own description was read (not just a title or a short snippet)."""
    return len((j.description or "").strip()) >= 300


def _in_india(j: StoredJob) -> bool:
    """Only jobs in India: an Indian city, or the word India. "Seattle, WA" or a bare
    "Distributed (remote)" from a US company is not shown."""
    loc = j.location_raw or ""
    if mentions_foreign(loc) and not mentions_india(loc):
        return False
    return bool(j.cities) or mentions_india(loc)


def build(jobs: list[StoredJob], *, cities: list[str], include_remote: bool = True,
          hours: int = 24, tracked_ids: set[int] | None = None,
          exclude_title_words: list[str] | None = None, exclude_companies: list[str] | None = None,
          include_interns: bool = False, now: datetime | None = None) -> list[TodayHit]:
    now = now or datetime.now(UTC)
    since = now - timedelta(hours=hours)
    tracked_ids = tracked_ids or set()
    bad_words = [w.lower() for w in exclude_title_words or [] if w.strip()]
    bad_cos = {c.lower().strip() for c in exclude_companies or [] if c.strip()}
    out: list[TodayHit] = []
    seen: set[tuple[str, str]] = set()
    for j in jobs:
        when = posted_when(j)
        if when is None or when < since:
            continue
        if "possible scam" in (j.flags or []) or is_junk_title(j.title) or not _in_india(j):
            continue
        if j.company.lower().strip() in bad_cos or any(w in j.title.lower() for w in bad_words):
            continue
        if not is_it_job(j) or _NOT_IT_EXTRA.search(j.title):
            continue
        lv = level_info(j)
        tier = fresher_tier(lv, include_interns)
        if tier is None:
            continue
        if tier in ("likely", "check") and not has_jd(j) and not lv.reason.startswith("AI check"):
            continue  # job text not read yet: cannot say it accepts 0 years, so never shown
        dup = (j.company.lower().strip(), j.title.lower().strip())
        if dup in seen:
            continue  # same role posted for several cities or found by two sources
        seen.add(dup)
        near = (not cities) or any(c in cities for c in j.cities) or (include_remote and j.remote)
        out.append(TodayHit(j, tier, lv, near, when, j.id in tracked_ids))
    rank = {t: i for i, t in enumerate(TIERS)}

    def key(h: TodayHit) -> tuple:
        direct = 3 if is_blog(h.job.link) else 0 if apply_kind(h.job.link) == "autofill" else 1 if not is_generic(h.job.link) else 2
        return (rank[h.tier], 0 if h.near else 1, direct, {1: 0, 2: 1}.get(h.job.company_tier or 0, 2),
                -h.job.score, -(h.posted.timestamp() if h.posted else 0))

    out.sort(key=key)
    return out


def summary(hits: list[TodayHit], target: int) -> dict[str, int]:
    main = [h for h in hits if h.tier != "check"]
    return {
        "target": target,
        "main": len(main),
        "sure": sum(h.tier == "sure" for h in hits),
        "likely": sum(h.tier == "likely" for h in hits),
        "check": sum(h.tier == "check" for h in hits),
        "near": sum(h.near for h in main),
        "applied": sum(h.applied for h in hits),
    }
