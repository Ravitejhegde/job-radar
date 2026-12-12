"""Which ATS a job link belongs to, and where its application form lives."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from radar.tracking import manual_only


@dataclass(frozen=True)
class Target:
    ats: str  # greenhouse | lever | ashby | workable | smartrecruiters | other | manual
    form_url: str
    note: str = ""


_APPLY_BUTTON = re.compile(
    r"^\s*(apply( now| for this job| to this job)?|i'?m interested|start application|"
    r"submit your application)\s*$",
    re.I,
)


def apply_button_re() -> re.Pattern[str]:
    """Text of the button that opens the form on a job page (not the final Submit)."""
    return _APPLY_BUTTON


def _with_suffix(url: str, suffix: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    if not path.endswith("/" + suffix.strip("/")):
        path = f"{path}/{suffix.strip('/')}"
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def resolve(url: str) -> Target:
    """Map a job link to the page that holds the form. Unknown sites open as they are."""
    if manual_only(url):
        return Target(
            "manual",
            url,
            "LinkedIn, Naukri and similar sites forbid bots: apply by hand there.",
        )
    host = urlsplit(url).netloc.lower()
    path = urlsplit(url).path
    if "lever.co" in host:
        return Target("lever", _with_suffix(url, "apply"))
    if "ashbyhq.com" in host:
        return Target("ashby", _with_suffix(url, "application"))
    if "workable.com" in host:
        # apply.workable.com/{account}/j/{shortcode}/ -> .../apply/
        if re.search(r"/j/[A-Z0-9]+", path, re.I):
            return Target("workable", _with_suffix(url, "apply") + "/")
        return Target("workable", url)
    if "greenhouse.io" in host:
        # The form sits on the job page itself (boards. or job-boards.greenhouse.io).
        return Target("greenhouse", url)
    if "gh_jid=" in url:
        return Target("greenhouse", url, "Greenhouse form embedded on the company site")
    if "smartrecruiters.com" in host:
        return Target(
            "smartrecruiters",
            url,
            "SmartRecruiters opens the form after 'I'm interested'; support is best effort.",
        )
    return Target("other", url, "Unknown site: the assistant fills what it recognises.")
