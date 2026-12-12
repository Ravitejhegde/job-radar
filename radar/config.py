"""Load and validate config.yaml. Every key has a default so old configs keep working."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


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
        default_factory=lambda: [
            "mysuru",
            "mangaluru",
            "hubballi",
            "dharwad",
            "belagavi",
            "hyderabad",
        ]
    )
    remote_india_ok: bool = True


class Board(_Strict):
    """One company's job board on an ATS. YAML accepts `slug` or `{slug: x, name: "X"}`."""

    slug: str
    name: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_str(cls, value):  # noqa: ANN001
        return {"slug": value} if isinstance(value, str) else value

    @property
    def display(self) -> str:
        return self.name or self.slug


class AtsCompanies(_Strict):
    """Boards per ATS. Fill with tools/discover_ats.py."""

    greenhouse: list[Board] = Field(default_factory=list)
    lever: list[Board] = Field(default_factory=list)
    ashby: list[Board] = Field(default_factory=list)
    smartrecruiters: list[Board] = Field(default_factory=list)
    workable: list[Board] = Field(default_factory=list)

    def count(self) -> int:
        return sum(len(getattr(self, f)) for f in type(self).model_fields)


class CompanyTiers(_Strict):
    """Companies known for strong fresher pay get a ranking boost. Names are matched after
    normalisation (case, Pvt Ltd etc. ignored). Edit freely; these are starting guesses."""

    tier1: list[str] = Field(
        default_factory=lambda: [
            "Google",
            "Microsoft",
            "Amazon",
            "Atlassian",
            "Uber",
            "Stripe",
            "Databricks",
            "Salesforce",
            "Adobe",
            "Intuit",
            "LinkedIn",
            "Nvidia",
            "Goldman Sachs",
            "Rubrik",
            "Cohesity",
            "Nutanix",
            "Flipkart",
            "PhonePe",
            "CRED",
            "Razorpay",
            "Zerodha",
            "Postman",
            "BrowserStack",
            "Sprinklr",
            "Coinbase",
            "Visa",
            "Oracle",
            "Cisco",
            "Walmart Global Tech",
            "Swiggy",
            "Meesho",
            "Groww",
            "Dream11",
            "Zepto",
            "Juspay",
        ]
    )
    tier2: list[str] = Field(
        default_factory=lambda: [
            "Freshworks",
            "Zoho",
            "Chargebee",
            "InMobi",
            "MindTickle",
            "Darwinbox",
            "Innovaccer",
            "Druva",
            "Whatfix",
            "Urban Company",
            "Myntra",
            "Nykaa",
            "Lenskart",
            "ShareChat",
            "Ola",
            "Rapido",
            "Delhivery",
            "Paytm",
            "Bosch",
            "Twilio",
            "MongoDB",
            "Okta",
            "GitLab",
            "Cloudflare",
            "Elastic",
            "Confluent",
            "Canva",
            "Grammarly",
            "Acko",
            "Smallcase",
            "Jupiter",
            "Atlan",
            "Setu",
            "Hasura",
            "Licious",
            "Udaan",
        ]
    )
    good_salary_inr: int = 800_000  # a stated salary at or above this counts as tier 1


class AdzunaConfig(_Strict):
    enabled: bool = True
    country: str = "in"
    where: list[str] = Field(default_factory=lambda: ["Bangalore", "Hyderabad"])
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


class AlertsConfig(_Strict):
    """LinkedIn / Naukri alert emails read from your Gmail (needs the Gmail app password)."""

    enabled: bool = True
    days: int = 2
    max_messages_per_site: int = 60


class EmailConfig(_Strict):
    enabled: bool = True
    max_jobs_in_body: int = 25


class LimitsConfig(_Strict):
    concurrency: int = 5
    timeout_seconds: float = 20.0
    retries: int = 2
    user_agent: str = "job-radar/0.1 (personal job search tool)"


class Config(_Strict):
    profile: ProfileConfig = Field(default_factory=ProfileConfig)
    locations: LocationConfig = Field(default_factory=LocationConfig)
    companies: AtsCompanies = Field(default_factory=AtsCompanies)
    company_tiers: CompanyTiers = Field(default_factory=CompanyTiers)
    company_aliases: dict[str, str] = Field(default_factory=dict)  # "razorpaysoftware": "Razorpay"
    adzuna: AdzunaConfig = Field(default_factory=AdzunaConfig)
    alerts: AlertsConfig = Field(default_factory=AlertsConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)


def load_config(path: str | Path = "config.yaml") -> Config:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {p}. Copy config.example.yaml to start.")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)
