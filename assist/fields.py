"""Decide what to type into each form field, from its label. Pure logic, no browser."""

from __future__ import annotations

import re
from dataclasses import dataclass

from assist.profile import Profile


@dataclass
class Field:
    index: int
    tag: str  # input | textarea | select
    type: str  # text, email, tel, file, checkbox, radio, url, number, select-one ...
    label: str
    name: str = ""
    required: bool = False
    options: list[str] | None = None
    value: str = ""


@dataclass
class Plan:
    field: Field
    action: str  # "fill" | "select" | "upload" | "skip" | "review"
    value: str = ""
    why: str = ""


# (pattern on label/name, profile attribute or lambda). First match wins; order matters.
_RULES: list[tuple[str, str]] = [
    (r"\bfirst[\s_-]*name|given name|\bfname\b", "first_name"),
    (r"\blast[\s_-]*name|surname|family name|\blname\b", "last_name"),
    (r"^(full\s*)?name\b|\byour name\b|^name\s*\*?$|candidate name", "full_name"),
    (r"e-?mail", "email"),
    (r"phone|mobile|contact number|whatsapp", "phone"),
    (r"linked\s*in", "linkedin"),
    (r"git\s*hub", "github"),
    (r"portfolio|website|personal (site|url)|other url", "portfolio"),
    (r"current (company|employer|organi[sz]ation)|^company$|\borg\b", "current_company"),
    (r"current (ctc|salary|compensation)|present ctc", "current_ctc"),
    (r"expected (ctc|salary|compensation)|salary expectation|desired (salary|pay)", "expected_ctc"),
    (r"notice period|when can you (start|join)|joining date|availability to join", "notice_period"),
    (
        r"years of (relevant |total )?experience|total experience|experience \(years\)",
        "years_of_experience",
    ),
    (r"graduation year|year of (graduation|passing)|passing year|batch", "graduation_year"),
    (r"highest (degree|qualification)|^degree|qualification", "degree"),
    (r"college|university|school|institute", "college"),
    (r"current (city|location)|^city$|^location|where are you (based|located)", "city"),
    (r"^country$|country of residence", "country"),
]

_NEVER_AUTO = re.compile(
    r"gender|race|ethnic|veteran|disabilit|sexual|religion|caste|date of birth|\bdob\b|"
    r"aadhaar|pan\b|passport|signature|i (agree|consent|certify)|terms|privacy",
    re.I,
)
_RESUME = re.compile(r"resume|\bcv\b|curriculum", re.I)
_COVER = re.compile(r"cover\s*letter", re.I)


def _profile_value(profile: Profile, attr: str) -> str:
    val = getattr(profile, attr)
    return "" if val is None else str(val)


def _answer_bank(profile: Profile, label: str) -> str | None:
    low = label.lower()
    for a in profile.answers:
        if any(m.lower() in low for m in a.match):
            return a.answer
    return None


def _best_option(options: list[str], wanted: str) -> str | None:
    w = wanted.lower().strip()
    if not w:
        return None
    for o in options:
        if o.lower().strip() == w:
            return o
    for o in options:
        if w in o.lower() or (o.strip() and o.lower().strip() in w):
            return o
    return None


def plan_field(f: Field, profile: Profile, resume_path: str | None) -> Plan:
    key = f"{f.label} {f.name}".strip()
    if f.type in {"hidden", "submit", "button", "image", "reset"}:
        return Plan(f, "skip", why="not a question")
    if f.value and f.type not in {"file"}:
        return Plan(f, "skip", why="already filled")
    if _NEVER_AUTO.search(key):
        return Plan(f, "review", why="personal or legal question: answer it yourself")
    if f.type == "file":
        if _RESUME.search(key) and resume_path:
            return Plan(f, "upload", resume_path, "resume")
        if _COVER.search(key):
            return Plan(f, "review", why="cover letter upload: attach if you have one")
        return Plan(f, "review", why="file upload")
    if f.type in {"checkbox", "radio"}:
        return Plan(f, "review", why="choice: pick it yourself")
    if _COVER.search(key) and f.tag == "textarea" and profile.cover_letter:
        return Plan(f, "fill", profile.cover_letter, "cover letter")

    value: str | None = None
    why = ""
    for pattern, attr in _RULES:
        if re.search(pattern, f.label, re.I) or (f.name and re.search(pattern, f.name, re.I)):
            value, why = _profile_value(profile, attr), attr
            break
    if not value:
        bank = _answer_bank(profile, key)
        if bank is not None:
            value, why = bank, "answer bank"
    if not value:
        return Plan(f, "review", why="no saved answer: fill it yourself")
    if f.tag == "select" and f.options is not None:
        opt = _best_option(f.options, value)
        if opt is None:
            return Plan(f, "review", why=f"no option matches '{value}'")
        return Plan(f, "select", opt, why)
    return Plan(f, "fill", value, why)
