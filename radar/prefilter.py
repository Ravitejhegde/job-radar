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
    # "Remote - Japan" stays out even when the company lists a Bengaluru office.
    if job.location_raw and mentions_foreign(job.location_raw) and not mentions_india(
        job.location_raw
    ):
        return False
    wanted = set(cfg.locations.preferred_cities) | set(cfg.locations.other_ok_cities)
    if wanted.intersection(job.cities):
        return True
    if cfg.locations.remote_india_ok and job.remote:
        loc = job.location_raw
        if mentions_india(loc):
            return True
        # Only a bare "Remote"/"Anywhere" counts; "Remote - San Francisco, CA" does not.
        leftover = _GENERIC_REMOTE_RE.sub(" ", loc)
        return not job.cities and not mentions_foreign(loc) and not re.search(r"\w", leftover)
    return False


_GENERIC_REMOTE_RE = re.compile(
    r"\b(remote|anywhere|work from home|wfh|global|worldwide)\b|"
    r"[\s,;/|()\-\u2013]+",
    re.I,
)

TECH_RE = re.compile(
    r"\b(engineer\w*|developer|programmer|sde|swe|software|backend|back[- ]end|frontend|"
    r"front[- ]end|full[- ]?stack|devops|sre|site reliability|data (?:engineer|analyst|scien\w*)|"
    r"machine learning|ml|ai|qa|test(?:ing)?|automation|cloud|platform|infrastructure|security|"
    r"web|mobile|android|ios|python|java|golang|react|node|database|it support|"
    r"technical support|application support|analyst programmer)\b",
    re.I,
)
NON_TECH_RE = re.compile(
    r"\b(recruit\w*|talent|sales|marketing|business development|account (?:manager|executive)|"
    r"accountant|finance|legal|counsel|hr|human resources|people partner|payroll|content writer|"
    r"copywriter|designer|customer (?:success|support|service)|operations executive|"
    r"procurement|admin(?:istrative)? assistant|office|teacher|tutor|faculty|nurse|driver|"
    r"delivery (?:executive|partner)|field|telecaller|collections?)\b",
    re.I,
)


# Placeholder postings companies leave on their boards ("Test Employee", "Test Jerin", "Dummy").
JUNK_TITLE_RE = re.compile(
    r"^\s*(test|testing|dummy|sample|demo)\b(?!\s*(engineer|automation|analyst|lead|architect|"
    r"manager|developer|specialist))|\bdo not apply\b|\bplaceholder\b|\bignore\b",
    re.I,
)


def is_junk_title(title: str) -> bool:
    return bool(JUNK_TITLE_RE.search(title or ""))


def role_ok(job: Job, cfg: Config) -> bool:
    """IT/software roles only: a tech word (or your skill/role) in the title, no non-tech word."""
    t = job.title
    if is_junk_title(t):
        return False
    if NON_TECH_RE.search(t):
        return False
    tl = t.lower()
    skills = cfg.profile.skills.must_have + cfg.profile.skills.nice_to_have
    return bool(
        TECH_RE.search(t)
        or any(r in tl for r in cfg.profile.target_roles if r not in {"trainee"})
        or any(re.search(rf"\b{re.escape(s)}\b", tl) for s in skills)
    )
