"""The one job shape every source adapter produces."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(UTC)


class Job(BaseModel):
    """A single job posting, normalised across sources."""

    source: str  # e.g. "greenhouse", "adzuna"
    source_job_id: str
    company: str
    title: str
    location_raw: str = ""
    cities: list[str] = Field(default_factory=list)  # normalised, lower-case
    remote: bool = False
    url: str
    apply_url: str | None = None
    description: str = ""  # plain text
    jd_complete: bool = True  # False when the source only gives a snippet
    verified: bool = False  # the company's own page was read; its text replaces a blog's
    posted_at: datetime | None = None
    updated_at: datetime | None = None
    employment_type: str | None = None
    salary_min: float | None = None  # INR per year, when the source states it
    salary_max: float | None = None
    fetched_at: datetime = Field(default_factory=utcnow)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_job_id}"
