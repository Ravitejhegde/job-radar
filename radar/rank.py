"""Score out of 100 with a reason for every point awarded.

Skills 40 · Experience 20 · Location 15 · Company 15 · Recency 10
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from radar.config import Config
from radar.models import Job
from radar.normalize import KARNATAKA_CITIES, norm_company
from radar.screen import Screen


@dataclass
class Score:
    total: int
    parts: dict[str, int] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    company_tier: int | None = None


def company_tier(job: Job, cfg: Config) -> int | None:
    tiers = cfg.company_tiers
    name = norm_company(cfg.company_aliases.get(job.company, job.company))
    if name in {norm_company(n) for n in tiers.tier1}:
        return 1
    if job.salary_min and job.salary_min >= tiers.good_salary_inr:
        return 1
    if name in {norm_company(n) for n in tiers.tier2}:
        return 2
    return None


def score(job: Job, sc: Screen, cfg: Config, now: datetime | None = None) -> Score:
    now = now or datetime.now(UTC)
    parts: dict[str, int] = {}
    reasons: list[str] = []
    must = cfg.profile.skills.must_have

    # Skills (40): must-haves up to 28, nice-to-haves up to 12; a title hit adds weight.
    must_pts = round(28 * len(sc.must_found) / len(must)) if must else 28
    nice_pts = min(12, 3 * len(sc.nice_found))
    title = job.title.lower()
    if any(s in title for s in sc.must_found + sc.nice_found):
        nice_pts = min(12, nice_pts + 3)
    parts["skills"] = must_pts + nice_pts
    if sc.must_found or sc.nice_found:
        reasons.append("skills: " + ", ".join(sc.must_found + sc.nice_found))

    # Experience (20)
    if sc.exp_min is None:
        parts["experience"] = 10
        reasons.append("experience not stated")
    elif sc.exp_min < 1:
        parts["experience"] = 20
        reasons.append("fresher / 0-1 years")
    elif sc.exp_min <= cfg.profile.max_min_experience_years:
        parts["experience"] = 5
        reasons.append(f"asks {sc.exp_min:g}+ years (stretch)")
    else:
        parts["experience"] = 0

    # Location (15)
    preferred = set(cfg.locations.preferred_cities)
    if preferred.intersection(job.cities):
        parts["location"] = 15
        reasons.append("Bengaluru" if "bengaluru" in job.cities else "preferred city")
    elif KARNATAKA_CITIES.intersection(job.cities):
        parts["location"] = 12
        reasons.append("Karnataka")
    elif job.remote and not job.cities:
        parts["location"] = 12
        reasons.append("remote")
    elif set(cfg.locations.other_ok_cities).intersection(job.cities):
        parts["location"] = 10
        reasons.append(", ".join(c.title() for c in job.cities[:2]))
    else:
        parts["location"] = 0

    # Company (15)
    tier = company_tier(job, cfg)
    parts["company"] = {1: 15, 2: 9}.get(tier, 3)
    if tier:
        reasons.append(f"tier {tier} company")
    if job.salary_min:
        reasons.append(f"salary from ₹{job.salary_min / 100000:.1f} LPA")

    # Recency (10): 10 on day 0, -2 per day.
    when = job.posted_at or job.fetched_at
    age_days = max(0, (now - when).days)
    parts["recency"] = max(0, 10 - 2 * age_days)
    if age_days <= 1:
        reasons.append("new today" if age_days == 0 else "posted yesterday")

    return Score(total=sum(parts.values()), parts=parts, reasons=reasons, company_tier=tier)


def pick_resume_variant(job: Job, cfg: Config) -> str | None:
    """Name of the resume version whose keywords appear most in the title and JD.

    Title hits count three times. Ties go to the first variant listed in config.yaml.
    """
    if not cfg.resume_variants:
        return None
    title = job.title.lower()
    body = job.description.lower()
    best, best_hits = None, 0
    for name, words in cfg.resume_variants.items():
        hits = 0
        for w in words:
            pat = rf"(?<![\w.#+]){re.escape(w.lower())}(?![\w#+])"
            hits += 3 * len(re.findall(pat, title)) + len(re.findall(pat, body))
        if hits > best_hits:
            best, best_hits = name, hits
    return best or next(iter(cfg.resume_variants))
