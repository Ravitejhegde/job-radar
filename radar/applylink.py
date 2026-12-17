"""Links that open the job itself (the role and its Apply button or form), not a careers home page.

Some sources hand out links to a company's careers home, or a careers page that only shows the
role if its script reads a "gh_jid" parameter. These helpers pick or build a link that shows the
one role and its application form, so Apply in Job Radar lands where you can apply at once.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

# Last path parts that mean "the careers home", not one job.
_HOME_PARTS = {
    "", "careers", "career", "jobs", "job", "join-us", "joinus", "join", "openings",
    "job-openings", "current-openings", "opportunities", "work-with-us", "vacancies",
    "en", "en-us", "en-in", "in", "home", "index.html", "search", "search-jobs", "all-jobs",
    "life", "students", "university", "early-careers", "campus", "apply",
}
# Query keys that name one job (the page shows that role).
_JOB_KEYS = {"gh_jid", "jid", "jobid", "job_id", "id", "jk", "reqid", "requisitionid", "job",
             "postingid", "pid", "jobreqid", "lever-via"}
_ID_IN_PATH = re.compile(r"\d{3,}|[0-9a-f]{8}-[0-9a-f]{4}|_R?\d{4,}|/j/[A-Za-z0-9]+|/jobs?/[^/]+")

# ATS hosts where the role page also holds (or leads straight to) the application form.
ATS_HOSTS = (
    "greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com",
    "myworkdayjobs.com", "amazon.jobs", "darwinbox.in", "keka.com", "zohorecruit",
    "freshteam.com", "icims.com", "taleo.net", "successfactors", "oraclecloud.com",
    "eightfold.ai", "phenompeople.com", "recruitee.com", "breezy.hr", "jobvite.com",
    "bamboohr.com", "teamtailor.com", "personio", "turbohire.co", "superset.com",
)


def is_generic(url: str) -> bool:
    """True when a link looks like a careers home page rather than one job."""
    if not url:
        return True
    p = urlsplit(url)
    q = {k.lower() for k in parse_qs(p.query)}
    if q & _JOB_KEYS:
        return False
    path = p.path.rstrip("/")
    if _ID_IN_PATH.search(path) and path.rsplit("/", 1)[-1].lower() not in _HOME_PARTS:
        return False
    parts = [x.lower() for x in path.split("/") if x]
    return not parts or all(x in _HOME_PARTS for x in parts) or len(parts) <= 1


def is_ats(url: str) -> bool:
    host = urlsplit(url or "").netloc.lower()
    return any(h in host for h in ATS_HOSTS)


def greenhouse_job_url(slug: str, job_id: str | int) -> str:
    """Greenhouse's own page for one job: the role on top, the application form below."""
    return f"https://job-boards.greenhouse.io/{slug}/jobs/{job_id}"


def lever_apply_url(hosted_url: str) -> str:
    u = (hosted_url or "").rstrip("/")
    return u if not u or u.endswith("/apply") else f"{u}/apply"


def ashby_apply_url(job_url: str) -> str:
    u = (job_url or "").rstrip("/")
    return u if not u or u.endswith("/application") else f"{u}/application"


def pick(links: list[str]) -> str:
    """Best link from several: an ATS role page, then any one-job page, then the first link."""
    links = [u for u in dict.fromkeys(links) if u]
    for u in links:
        if is_ats(u) and not is_generic(u):
            return u
    for u in links:
        if not is_generic(u):
            return u
    return links[0] if links else ""


def apply_kind(url: str) -> str:
    """How Apply works on this link: autofill (ATS form), manual (site forbids bots), or page."""
    from radar.tracking import manual_only

    if manual_only(url):
        return "manual"
    if is_ats(url):
        return "autofill"
    return "page"
