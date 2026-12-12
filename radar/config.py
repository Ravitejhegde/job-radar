"""Load and validate config.yaml. Every key has a default so old configs keep working."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SkillsConfig(_Strict):
    must_have: list[str] = Field(default_factory=lambda: ["python", "sql"])
    nice_to_have: list[str] = Field(
        default_factory=lambda: [
            "fastapi",
            "react",
            "typescript",
            "postgresql",
            "docker",
            "git",
            "linux",
        ]
    )
    # Extra spellings: canonical skill -> list of synonyms.
    synonyms: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "postgresql": ["postgres", "psql"],
            "javascript": ["js", "ecmascript"],
            "typescript": ["ts"],
            "react": ["react.js", "reactjs"],
        }
    )


class ProfileConfig(_Strict):
    degree: str = "MCA"
    graduation_year: int | None = None
    max_min_experience_years: float = 2.0  # drop jobs whose minimum exceeds this
    target_roles: list[str] = Field(
        default_factory=lambda: [
            "software engineer",
            "software developer",
            "backend",
            "python developer",
            "full stack",
            "fullstack",
            "web developer",
            "sde",
            "associate engineer",
            "graduate engineer",
            "trainee",
        ]
    )
    skills: SkillsConfig = Field(default_factory=SkillsConfig)


class LocationConfig(_Strict):
    preferred_cities: list[str] = Field(default_factory=lambda: ["bengaluru"])
    other_ok_cities: list[str] = Field(
        default_factory=lambda: ["mysuru", "mangaluru", "hubballi", "dharwad", "belagavi"]
    )
    remote_india_ok: bool = True


class AtsCompanies(_Strict):
    """Board slugs per ATS. Fill with tools/discover_ats.py."""

    greenhouse: list[str] = Field(default_factory=list)
    lever: list[str] = Field(default_factory=list)
    ashby: list[str] = Field(default_factory=list)
    smartrecruiters: list[str] = Field(default_factory=list)
    workable: list[str] = Field(default_factory=list)


class AdzunaConfig(_Strict):
    enabled: bool = True
    country: str = "in"
    where: list[str] = Field(default_factory=lambda: ["Bangalore"])
    queries: list[str] = Field(
        default_factory=lambda: [
            "python fresher",
            "software engineer fresher",
            "graduate engineer trainee",
            "entry level developer",
            "python developer",
        ]
    )
    max_days_old: int = 3
    results_per_page: int = 50
    max_pages_per_query: int = 2
    max_calls_per_run: int = 25


class LimitsConfig(_Strict):
    concurrency: int = 5
    timeout_seconds: float = 20.0
    retries: int = 2
    user_agent: str = "job-radar/0.1 (personal job search tool)"


class Config(_Strict):
    profile: ProfileConfig = Field(default_factory=ProfileConfig)
    locations: LocationConfig = Field(default_factory=LocationConfig)
    companies: AtsCompanies = Field(default_factory=AtsCompanies)
    adzuna: AdzunaConfig = Field(default_factory=AdzunaConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)


def load_config(path: str | Path = "config.yaml") -> Config:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {p}. Copy config.example.yaml to start.")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)
