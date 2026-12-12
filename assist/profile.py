"""profile.yaml: your details, resumes and answer bank. Lives only on your PC (git-ignored)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Resume(_Strict):
    path: str
    keywords: list[str] = Field(default_factory=list)  # pick this resume when JD/title has these


class Answer(_Strict):
    match: list[str]  # keywords/phrases found in the question label (any one matches)
    answer: str


class Profile(_Strict):
    first_name: str
    last_name: str
    email: str
    phone: str
    city: str = "Bengaluru"
    country: str = "India"
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    degree: str = "MCA"
    college: str = ""
    graduation_year: int | None = None
    current_company: str = ""
    current_ctc: str = "0"
    expected_ctc: str = ""
    notice_period: str = "Immediate"
    years_of_experience: str = "0"
    gender: str = ""  # left blank = never auto-filled
    resumes: dict[str, Resume] = Field(default_factory=dict)
    cover_letter: str = ""
    answers: list[Answer] = Field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def pick_resume(self, text: str, preferred: str | None = None) -> tuple[str, Path] | None:
        """The daily run's suggestion if you have that file, else the best keyword match."""
        if not self.resumes:
            return None
        if preferred and preferred in self.resumes:
            return preferred, Path(self.resumes[preferred].path).expanduser()
        low = text.lower()
        best = max(
            self.resumes.items(),
            key=lambda kv: (
                sum(len(re.findall(rf"\b{re.escape(k.lower())}\b", low)) for k in kv[1].keywords),
                kv[0] == "default",
            ),
        )
        return best[0], Path(best[1].path).expanduser()


def load_profile(path: str | Path = "profile.yaml") -> Profile:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"{p} not found. Copy profile.example.yaml to {p} and fill it in.")
    return Profile.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")) or {})
