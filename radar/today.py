"""Today's apply list: jobs posted in the last N hours that a fresher (0 years) can apply to.

Built for one morning routine: open Job Radar, press Today, apply to 30 jobs. Every job here
is an IT job in India whose experience check says 0 years is accepted:

* "0 yrs ok"       the job says so (0-x years, freshers, new grads, batch year, trainee ...),
* "Likely 0 yrs"   entry title (Associate, Junior, SDE 1, Engineer I) with no years stated, or
                   a fresher sign next to a conflicting number; the AI may have confirmed it,
* "Check first"    listed apart, hidden unless you open them, each with the reason: the
                   description says nothing about experience, the title does not say whether it
                   is IT work, or an entry title whose job page could not be read.

A job whose page was not read and that shows no fresher sign at all is left out: without the
text nobody can say it accepts 0 years (it may say "4 to 9 years").

The same opening found twice (same company and title, or the same official link) is one row.
When one copy was read on the company's site and asks for years, the unread copy goes too.

Jobs for 1+ years, senior titles, internships (unless asked) and "no freshers" are never shown.
Your cities come first; when they give fewer than the daily target, other Indian cities fill up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from radar.applylink import apply_kind, is_generic
from radar.experience import LevelResult
from radar.normalize import mentions_foreign, mentions_india, norm_company
from radar.prefilter import is_junk_title
from radar.search import it_verdict, level_info, posted_when
from radar.sources.blogs import is_blog
from radar.store import StoredJob
from radar.tracking import canonical_url

# A title that names no field ("Analyst", "Graduate Trainee") but may still be IT work.
_OPEN_TITLE = re.compile(
    r"\b(engineer|engineering|analyst|associate|trainee|graduate|intern|internship|apprentice|"
    r"consultant|specialist|technology|technical|developer|programme?)\b", re.I)

TIERS = ("sure", "likely", "check")
TIER_LABEL = {"sure": "0 yrs ok", "likely": "Likely 0 yrs", "check": "Check first"}


@dataclass
class TodayHit:
    job: StoredJob
    tier: str
    level: LevelResult
    near: bool  # in your cities (or remote)
    posted: datetime | None
    applied: bool = False
    note: str = ""  # why it needs a look first (tier "check")
    unread: bool = False  # the job's own page was not read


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


def _link_key(j: StoredJob) -> str:
    """The official page of one job; empty for blog posts and careers home pages."""
    link = j.link
    return "" if not link or is_blog(link) or is_generic(link) else canonical_url(link)


def _title_words(j: StoredJob) -> set[str]:
    drop = {c.lower() for c in j.cities} | {"in", "at", "for", "and", "the", "of", "india"}
    return {w for w in re.findall(r"[a-z0-9+#.]+", j.title.lower()) if w not in drop}


def _same_role(a: StoredJob, b: StoredJob) -> bool:
    """Two rows with one link are one job unless a roundup post named different roles."""
    x, y = _title_words(a), _title_words(b)
    return not x or not y or len(x & y) >= 0.5 * min(len(x), len(y))


def _place(j: StoredJob, include_interns: bool) -> tuple[str | None, LevelResult, str]:
    """(tier, level, note) from the experience check and what is known about the job."""
    lv = level_info(j)
    tier, note, read = fresher_tier(lv, include_interns), "", has_jd(j)
    if tier is None:
        return None, lv, ""
    if tier == "sure" and not read and "no years stated" in (j.description or "").lower() \
            and lv.reason.startswith("says"):
        tier = "likely"  # a list calls it entry level; the company's page was not read
    elif tier in ("likely", "check") and not read and not lv.reason.startswith("AI check"):
        if tier == "check":
            return None, lv, ""
        tier, note = "check", "The job page could not be read: check the years it asks for"
    elif tier == "check":
        note = "The job says nothing about experience"
    if it_verdict(j) == "unsure":
        tier, note = "check", "The title does not say if this is IT work: read the job first"
    return tier, lv, note


def build(jobs: list[StoredJob], *, cities: list[str], include_remote: bool = True,
          hours: int = 24, tracked_ids: set[int] | None = None,
          hidden_ids: set[int] | None = None,
          exclude_title_words: list[str] | None = None, exclude_companies: list[str] | None = None,
          include_interns: bool = False, now: datetime | None = None) -> list[TodayHit]:
    """`tracked_ids` are jobs you applied to (shown as applied), `hidden_ids` jobs you hid."""
    now = now or datetime.now(UTC)
    since = now - timedelta(hours=hours)
    tracked_ids, hidden_ids = tracked_ids or set(), hidden_ids or set()
    bad_words = [w.lower() for w in exclude_title_words or [] if w.strip()]
    bad_cos = {c.lower().strip() for c in exclude_companies or [] if c.strip()}
    found: list[TodayHit] = []
    refused: dict[str, list[StoredJob]] = {}  # read on the company's page: not for 0 years
    for j in jobs:
        when = posted_when(j)
        if when is None or when < since:
            continue
        if "possible scam" in (j.flags or []) or is_junk_title(j.title) or not _in_india(j):
            continue
        if j.company.lower().strip() in bad_cos or any(w in j.title.lower() for w in bad_words):
            continue
        it = it_verdict(j)
        if it == "no" or (it == "unsure" and not _OPEN_TITLE.search(j.title)):
            continue
        tier, lv, note = _place(j, include_interns)
        if tier is None:
            if lv.level in ("entry", "senior") and has_jd(j) and _link_key(j):
                refused.setdefault(_link_key(j), []).append(j)
            continue
        near = (not cities) or any(c in cities for c in j.cities) or (include_remote and j.remote)
        found.append(TodayHit(j, tier, lv, near, when, j.id in tracked_ids, note, not has_jd(j)))
    rank = {t: i for i, t in enumerate(TIERS)}

    def key(h: TodayHit) -> tuple:
        direct = 3 if is_blog(h.job.link) else 0 if apply_kind(h.job.link) == "autofill" else 1 if not is_generic(h.job.link) else 2
        return (rank[h.tier], 0 if h.near else 1, direct, {1: 0, 2: 1}.get(h.job.company_tier or 0, 2),
                -h.job.score, -(h.posted.timestamp() if h.posted else 0))

    # The copy whose page was read speaks for the job, so it is placed before unread copies.
    out: list[TodayHit] = []
    by_name: dict[tuple[str, str], TodayHit] = {}
    by_link: dict[str, list[TodayHit]] = {}
    gone: set[int] = set()
    for h in sorted(found, key=lambda h: (h.unread, key(h))):
        link = _link_key(h.job)
        if h.unread and any(_same_role(h.job, r) for r in refused.get(link, [])):
            continue
        name = (norm_company(h.job.company), h.job.title.lower().strip())
        first = by_name.get(name) or next(
            (x for x in by_link.get(link, []) if _same_role(x.job, h.job)), None)
        if first is None:
            first = h
            out.append(h)
        else:  # the same opening again: one row that knows what you did with either copy
            first.applied = first.applied or h.applied
            first.near = first.near or h.near
        by_name.setdefault(name, first)
        if link:
            by_link.setdefault(link, []).append(first)
        if h.job.id in hidden_ids:
            gone.add(id(first))
    out = [h for h in out if h.applied or id(h) not in gone]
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
