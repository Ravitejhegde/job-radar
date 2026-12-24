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
            "machine learning engineer",
            "ml engineer",
            "ai engineer",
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
    workday: list[Board] = Field(default_factory=list)  # "host/tenant/site"
    oracle: list[Board] = Field(default_factory=list)  # "host/site", e.g. eeho.fa.us2/CX_45001
    amazon: list[Board] = Field(default_factory=list)  # "india" (or an amazon.jobs category)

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
            "associate software engineer",
            "trainee software developer",
            "junior developer",
        ]
    )
    max_days_old: int = 2
    results_per_page: int = 50
    max_pages_per_query: int = 2
    max_calls_per_run: int = 25
    max_calls_per_day: int = 200  # Adzuna's free plan allows 250 a day


class AlertsConfig(_Strict):
    """LinkedIn / Naukri alert emails read from your Gmail (needs the Gmail app password)."""

    enabled: bool = True
    days: int = 2
    max_messages_per_site: int = 60
    # "All Mail" also finds alerts a Gmail filter archived or labelled. Falls back to INBOX.
    folder: str = "[Gmail]/All Mail"


class JSearchConfig(_Strict):
    """JSearch on RapidAPI (free plan: 200 requests a month). Needs RAPIDAPI_KEY."""

    enabled: bool = True
    queries: list[str] = Field(
        default_factory=lambda: [
            "software engineer fresher jobs in Bengaluru",
            "python developer fresher in India",
            "graduate engineer trainee IT in India",
            "associate software engineer fresher in Hyderabad",
            "entry level full stack developer 0 years in India",
            "trainee software developer fresher in Karnataka",
        ]
    )
    date_posted: str = "today"  # all | today | 3days | week | month
    max_calls_per_run: int = 6
    max_calls_per_day: int = 6  # the app fetches hourly; 6 a day stays under the free 200 a month


class BlogsConfig(_Strict):
    """Fresher job blogs read from their RSS feeds. A feed that fails shows in the health lines."""

    enabled: bool = True
    feeds: list[str] = Field(default_factory=lambda: [
        "https://www.offcampusjobs4u.com/feed/",
        "https://www.freshersnow.com/feed/",
        "https://fresherstech.com/feed/",
        "https://www.enggwave.com/feed/",
    ])
    # Pages that list many open jobs with the company's apply link (freshershunt.in asks
    # programs not to read its feed, so its daily list page is read instead).
    lists: list[str] = Field(default_factory=lambda: [
        "https://freshershunt.in/off-campus-drive-jobs/",
    ])
    follow_per_run: int = 90  # new announced links opened per run (0 = never open them)


class TelegramConfig(_Strict):
    """Public fresher-job Telegram channels, read from t.me/s/<channel> (no account needed)."""

    enabled: bool = True
    channels: list[str] = Field(default_factory=lambda: [
        "freshersdunia", "campusdrivejobs", "FreshersHunt", "computer_engineering_data",
        "offcampusjobs4u", "freshersnow", "fresherjobinfo",
    ])


class BraveConfig(_Strict):
    """Brave Search API (BRAVE_API_KEY): ATS job pages posted in the last day."""

    enabled: bool = True
    freshness: str = "pd"  # pd = past day, pw = past week
    queries: list[str] = Field(default_factory=lambda: [
        'site:jobs.lever.co India (fresher OR "new grad" OR "0-1 years" OR graduate)',
        'site:boards.greenhouse.io OR site:job-boards.greenhouse.io (Bengaluru OR Bangalore OR Hyderabad) (graduate OR fresher OR "entry level")',
        'site:myworkdayjobs.com India (graduate OR fresher OR trainee OR "0-1 years")',
        'site:jobs.ashbyhq.com India ("new grad" OR fresher OR graduate)',
        'site:apply.workable.com India (fresher OR graduate OR trainee)',
        'site:jobs.smartrecruiters.com India (fresher OR graduate OR trainee)',
        'site:darwinbox.in (fresher OR "0-1 years" OR trainee) software',
        'site:keka.com careers (fresher OR "0-1 years") developer',
        'site:myworkdayjobs.com (Bengaluru OR Hyderabad) "associate software engineer"',
        'site:jobs.lever.co (Bengaluru OR Bangalore) (associate OR junior) engineer',
    ])
    max_calls_per_run: int = 3
    max_calls_per_day: int = 30  # the free monthly credit is about 1,000 searches


class EmailConfig(_Strict):
    enabled: bool = True
    max_jobs_in_body: int = 25


class ScreeningConfig(_Strict):
    """Verdict rules you can tune without touching code."""

    # True: a job missing a must-have skill is skipped instead of shown as "maybe".
    skip_if_must_missing: bool = False
    # Extra title words that always mean skip, e.g. ["sap", "mainframe"].
    skip_title_words: list[str] = Field(default_factory=list)
    # Extra phrases that mark a posting as a possible scam (fee, deposit ...).
    scam_phrases: list[str] = Field(default_factory=list)


class TrackingConfig(_Strict):
    """status.csv: your Applied / Interview / Rejected marks. The daily run only reads it."""

    status_file: str = "status.csv"
    follow_up_after_days: int = 7


class HealthConfig(_Strict):
    warn_after_empty_runs: int = 3  # warn when a source returns nothing this many runs in a row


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
    jsearch: JSearchConfig = Field(default_factory=JSearchConfig)
    alerts: AlertsConfig = Field(default_factory=AlertsConfig)
    blogs: BlogsConfig = Field(default_factory=BlogsConfig)
    brave: BraveConfig = Field(default_factory=BraveConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    screening: ScreeningConfig = Field(default_factory=ScreeningConfig)
    tracking: TrackingConfig = Field(default_factory=TrackingConfig)
    health: HealthConfig = Field(default_factory=HealthConfig)
    # Resume versions and the JD words that pick each one. The email names the best fit;
    # profile.yaml on your PC maps the same names to files for the apply assistant.
    resume_variants: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "backend": ["python", "fastapi", "django", "flask", "sql", "postgresql", "api"],
            "fullstack": ["react", "typescript", "javascript", "angular", "node", "frontend"],
            "ml": [
                "machine learning",
                "deep learning",
                "ai",
                "computer vision",
                "pytorch",
                "tensorflow",
                "opencv",
                "data science",
                "nlp",
            ],
        }
    )
    limits: LimitsConfig = Field(default_factory=LimitsConfig)


def load_config(path: str | Path = "config.yaml") -> Config:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {p}. Copy config.example.yaml to start.")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)
