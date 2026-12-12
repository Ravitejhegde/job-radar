"""Cheap title/location checks used by the yield spike (full ranking comes in Phase 1b)."""

from __future__ import annotations

import re

from radar.config import Config
from radar.models import Job
from radar.normalize import mentions_foreign, mentions_india

SENIOR_RE = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|manager|head|director|architect|vp|"
    r"vice president|chief|ii|iii|iv|l[3-9]|sde[- ]?(2|3|ii|iii))\b",
    re.I,
)

FRESHER_RE = re.compile(
    r"\b(fresher|freshers|entry[- ]level|graduate|new grad|campus|trainee|intern(ship)?|"
    r"junior|jr\.?|associate|0\s*(-|to|–)\s*[12]\s*(years?|yrs?)|"
    r"20(2[4-7])\s*(batch|pass ?out|graduates?)|no experience)\b",
    re.I,
)


def is_senior(title: str) -> bool:
    return bool(SENIOR_RE.search(title))


def has_fresher_signal(job: Job) -> bool:
    return bool(FRESHER_RE.search(job.title) or FRESHER_RE.search(job.description[:4000]))


def location_ok(job: Job, cfg: Config) -> bool:
    wanted = set(cfg.locations.preferred_cities) | set(cfg.locations.other_ok_cities)
    if wanted.intersection(job.cities):
        return True
    if cfg.locations.remote_india_ok and job.remote:
        loc = job.location_raw
        return mentions_india(loc) or (not job.cities and not mentions_foreign(loc))
    return False


def role_ok(job: Job, cfg: Config) -> bool:
    t = job.title.lower()
    roles = cfg.profile.target_roles
    skills = cfg.profile.skills.must_have + cfg.profile.skills.nice_to_have
    return any(r in t for r in roles) or any(re.search(rf"\b{re.escape(s)}\b", t) for s in skills)
