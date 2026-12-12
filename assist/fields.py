"""Decide what to type into each form field, from its label. Pure logic, no browser."""

from __future__ import annotations

import re
from dataclasses import dataclass

from assist.profile import Profile


@dataclass
class Field:
    index: int
    tag: str  # input | textarea | select | combobox | radio
    type: str  # text, email, tel, file, checkbox, radio, url, number, select-one, combobox ...
    label: str
    name: str = ""
    required: bool = False
    options: list[str] | None = None
    value: str = ""
    frame: int = 0  # which page frame holds the field (forms are often in an iframe)


@dataclass
class Plan:
    field: Field
    action: str  # "fill" | "select" | "check" | "combo" | "upload" | "skip" | "review"
    value: str = ""
    why: str = ""

    @property
    def needs_you(self) -> bool:
        return self.action == "review" and (self.field.required or self.why != "already filled")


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


def _answer_bank(profile: Profile, label: str, context: dict[str, str] | None = None) -> str | None:
    low = label.lower()
    for a in profile.answers:
        if any(m.lower() in low for m in a.match):
            return fill_template(a.answer, context or {})
    return None


def fill_template(text: str, context: dict[str, str]) -> str:
    """Replace {company} and {title} in an answer; unknown placeholders stay as written."""
    out = text
    for key, val in context.items():
        out = out.replace("{" + key + "}", val)
    return out


_PLACEHOLDER_OPT = re.compile(r"^(select|choose|please select|--|-)\b|^\s*$", re.I)


def _best_option(options: list[str], wanted: str) -> str | None:
    """Exact match, then a whole-word match either way. Placeholder options never match."""
    w = wanted.lower().strip()
    if not w:
        return None
    real = [o for o in options if not _PLACEHOLDER_OPT.search(o)]
    for o in real:
        if o.lower().strip() == w:
            return o
    for o in real:
        ol = o.lower().strip()
        if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", ol) or re.search(
            rf"(?<!\w){re.escape(ol)}(?!\w)", w
        ):
            return o
    return None


def plan_field(
    f: Field,
    profile: Profile,
    resume_path: str | None,
    context: dict[str, str] | None = None,
) -> Plan:
    """Decide one field. `context` fills {company} / {title} in answer-bank text."""
    key = f"{f.label} {f.name}".strip()
    if f.type in {"hidden", "submit", "button", "image", "reset"}:
        return Plan(f, "skip", why="not a question")
    if f.value and f.type not in {"file", "radio", "checkbox"}:
        return Plan(f, "skip", why="already filled")
    if _NEVER_AUTO.search(key):
        return Plan(f, "review", why="personal or legal question: answer it yourself")
    if f.type == "file":
        if _RESUME.search(key) and resume_path:
            return Plan(f, "upload", resume_path, "resume")
        if _COVER.search(key):
            return Plan(f, "review", why="cover letter upload: attach if you have one")
        if resume_path and not key.strip():
            return Plan(f, "review", why="unlabelled file upload")
        return Plan(f, "review", why="file upload")
    if f.type == "checkbox":
        return Plan(f, "review", why="tick box: decide yourself")
    if _COVER.search(key) and f.tag == "textarea" and profile.cover_letter:
        return Plan(f, "fill", fill_template(profile.cover_letter, context or {}), "cover letter")

    value: str | None = None
    why = ""
    for pattern, attr in _RULES:
        if re.search(pattern, f.label, re.I) or (f.name and re.search(pattern, f.name, re.I)):
            value, why = _profile_value(profile, attr), attr
            break
    # The answer bank is checked first for questions, so "Expected CTC" text you saved wins
    # over a bare profile value when both match.
    bank = _answer_bank(profile, key, context)
    if bank is not None and (not value or f.tag in {"radio", "select", "combobox"}):
        value, why = bank, "answer bank"
    if not value:
        return Plan(f, "review", why="no saved answer: fill it yourself")
    if f.options is not None and f.tag in {"select", "radio"}:
        opt = _best_option(f.options, value)
        if opt is None:
            return Plan(f, "review", why=f"no option matches '{value}'")
        return Plan(f, "select" if f.tag == "select" else "check", opt, why)
    if f.tag == "combobox":
        return Plan(f, "combo", value, why)
    return Plan(f, "fill", value, why)
