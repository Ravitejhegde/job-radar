"""Rule-based JD screening: decides Apply / Maybe / Skip and keeps the lines that decided it.

No LLM: every decision comes from a pattern you can read below and a JD line you can check.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from radar.config import Config
from radar.experience import classify as classify_level
from radar.models import Job
from radar.prefilter import is_senior, location_ok, role_ok

# ---------------------------------------------------------------- experience

_NUM = r"(\d{1,2}(?:\.\d)?)"
_YRS = r"(?:\+\s*)?(?:years?|yrs?)"
_EXP_CONTEXT = re.compile(r"experience|exp\b|work(?:ing)? in|hands[- ]on|professional", re.I)

_RANGE_RE = re.compile(rf"{_NUM}\s*(?:-|–|to)\s*{_NUM}\s*\+?\s*{_YRS}", re.I)
_PLUS_RE = re.compile(rf"{_NUM}\s*\+\s*{_YRS}|{_NUM}\s*{_YRS}\s*(?:\+|or more|and above)", re.I)
_MIN_RE = re.compile(
    rf"(?:minimum(?: of)?|min\.?|at least|atleast){{1}}\s*{_NUM}\s*\+?\s*{_YRS}", re.I
)
_PLAIN_RE = re.compile(
    rf"{_NUM}\s*{_YRS}\s*(?:of\s+)?(?:relevant\s+|professional\s+|work\s+)?"
    r"(?:experience|exp\b)",
    re.I,
)
_FRESHER_RE = re.compile(
    r"\b(freshers?(?: are)? (?:welcome|can apply|eligible)|fresh graduates?|freshers?|"
    r"no (?:prior )?experience (?:required|needed)|0\s*(?:-|–|to)\s*[12]\s*(?:years?|yrs?)|"
    r"entry[- ]level|new grad(?:uate)?s?)\b",
    re.I,
)


@dataclass
class Experience:
    min_years: float | None = None
    max_years: float | None = None
    evidence: str | None = None
    fresher_ok: bool = False


def _sentence_around(text: str, start: int, end: int, width: int = 90) -> str:
    a = max(0, start - width)
    b = min(len(text), end + width)
    snippet = text[a:b].replace("\n", " ").strip()
    return ("…" if a else "") + snippet + ("…" if b < len(text) else "")


def parse_experience(text: str) -> Experience:
    """Find the smallest stated minimum experience. Fresher wording wins ties."""
    exp = Experience()
    fm = _FRESHER_RE.search(text)
    if fm:
        exp.fresher_ok = True
        exp.min_years = 0.0
        exp.evidence = _sentence_around(text, fm.start(), fm.end())

    candidates: list[tuple[float, float | None, int, int]] = []
    for m in _RANGE_RE.finditer(text):
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo <= hi <= 30:
            candidates.append((lo, hi, m.start(), m.end()))
    for rx in (_MIN_RE, _PLUS_RE, _PLAIN_RE):
        for m in rx.finditer(text):
            val = next(g for g in m.groups() if g is not None)
            near = text[max(0, m.start() - 60) : m.end() + 60]
            if rx is _PLAIN_RE or _EXP_CONTEXT.search(near) or rx is _MIN_RE:
                candidates.append((float(val), None, m.start(), m.end()))
    candidates = [c for c in candidates if c[0] <= 30]
    if exp.fresher_ok:
        zero_ranges = [c for c in candidates if c[0] == 0 and c[1] is not None]
        if zero_ranges:
            exp.max_years = zero_ranges[0][1]
    elif candidates:
        lo, hi, s, e = min(candidates, key=lambda c: (c[0], c[2]))
        exp.min_years, exp.max_years = lo, hi
        exp.evidence = _sentence_around(text, s, e)
    return exp


# ---------------------------------------------------------------- education

_MCA_OK_RE = re.compile(
    r"\b(MCA|M\.C\.A|master(?:'s)? (?:of|in) computer applications?|any (?:graduate|degree)|"
    r"graduates? in any|bachelor'?s? or master'?s?|master'?s? degree|post[- ]?graduat\w*|"
    r"or equivalent|equivalent (?:degree|qualification|experience)|"
    r"degree in computer science or (?:a )?related)\b",
    re.I,
)
_BTECH_RE = re.compile(
    r"\b(B\.?\s?E\b\.?|B\.?\s?Tech|BE/B\.?Tech|bachelor'?s? of engineering)", re.I
)
_DEGREE_ANY_RE = re.compile(r"\b(degree|graduat\w*|bachelor|master|B\.?Sc|BCA|M\.?Tech)\b", re.I)


@dataclass
class Education:
    status: str  # "ok" | "check" | "unknown"
    evidence: str | None = None


def check_education(text: str) -> Education:
    m = _MCA_OK_RE.search(text)
    if m:
        return Education("ok", _sentence_around(text, m.start(), m.end(), 60))
    b = _BTECH_RE.search(text)
    if b:
        return Education("check", _sentence_around(text, b.start(), b.end(), 60))
    if _DEGREE_ANY_RE.search(text):
        return Education("unknown")
    return Education("unknown")


# ---------------------------------------------------------------- batch years

_BATCH_RE = re.compile(
    r"((?:20\d{2}\s*(?:,|/|&|and|or|-)\s*)*20\d{2})\s*(?:batch|pass[- ]?outs?|passing out|"
    r"graduates?|graduating)",
    re.I,
)


def batch_years(text: str) -> tuple[list[int], str | None]:
    m = _BATCH_RE.search(text)
    if not m:
        return [], None
    years = sorted({int(y) for y in re.findall(r"20\d{2}", m.group(1))})
    return years, _sentence_around(text, m.start(), m.end(), 50)


# ---------------------------------------------------------------- skills

# Short names that are also English words or letters: match only their proper spelling.
_SHORT_AMBIGUOUS = {"go": ["Go", "Golang", "golang"], "r": ["R"], "c": ["C"]}


def _skill_patterns(cfg: Config) -> dict[str, re.Pattern[str]]:
    skills = cfg.profile.skills
    out: dict[str, re.Pattern[str]] = {}
    for skill in [*skills.must_have, *skills.nice_to_have]:
        names = [skill, *skills.synonyms.get(skill, [])]
        flags = re.I
        if skill.lower() in _SHORT_AMBIGUOUS:
            names, flags = _SHORT_AMBIGUOUS[skill.lower()], 0
        alts = "|".join(re.escape(n) for n in names)
        # (?<![\w.#+]) and (?![\w#+]) stop "java" matching "javascript" and "c" matching "c++".
        out[skill] = re.compile(rf"(?<![\w.#+])(?:{alts})(?![\w#+])", flags)
    return out


def match_skills(job: Job, cfg: Config) -> tuple[list[str], list[str], list[str]]:
    """Return (must_found, must_missing, nice_found)."""
    pats = _skill_patterns(cfg)
    text = f"{job.title}\n{job.description}"
    must = cfg.profile.skills.must_have
    found = {s for s, p in pats.items() if p.search(text)}
    return (
        [s for s in must if s in found],
        [s for s in must if s not in found],
        [s for s in cfg.profile.skills.nice_to_have if s in found],
    )


# ---------------------------------------------------------------- scam words

_SCAM_RE = re.compile(
    r"\b(registration fee|security deposit|refundable deposit|training fee|pay (?:a|the) fee|"
    r"processing fee|deposit of rs|placement fee|whatsapp only|"
    r"pay(?:ment)? for (?:the )?training)\b",
    re.I,
)

# ---------------------------------------------------------------- verdict


@dataclass
class Screen:
    verdict: str  # "apply" | "maybe" | "skip"
    flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)  # why skipped, or notes
    evidence: dict[str, str] = field(default_factory=dict)  # label -> JD snippet
    exp_min: float | None = None
    exp_max: float | None = None
    must_found: list[str] = field(default_factory=list)
    must_missing: list[str] = field(default_factory=list)
    nice_found: list[str] = field(default_factory=list)


MIN_COMPLETE_JD_CHARS = 600


def screen(job: Job, cfg: Config) -> Screen:
    text = job.description or ""
    s = Screen(verdict="maybe")
    skip: list[str] = []

    if is_senior(job.title) and not classify_level(job.title).fresher_ok:
        skip.append(f"senior title: {job.title}")
    for word in cfg.screening.skip_title_words:
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", job.title, re.I):
            skip.append(f"title word you skip: {word}")
            break
    if not location_ok(job, cfg):
        skip.append(f"location not in your list: {job.location_raw or 'unknown'}")
    if not role_ok(job, cfg):
        skip.append(f"not an IT/software role: {job.title}")

    exp = parse_experience(f"{job.title}\n{text}")
    lv = classify_level(job.title, text)
    if lv.fresher_ok:
        # Same meaning in other words (0-1 yrs, new grad, 2025 batch, fresers...): fresher.
        exp.fresher_ok, exp.min_years = True, 0.0
        exp.max_years = lv.max_years
        exp.evidence = lv.evidence or exp.evidence
    elif lv.min_years is not None and lv.confidence == "high":
        exp.min_years, exp.max_years = lv.min_years, lv.max_years
        exp.evidence = lv.evidence or exp.evidence
    s.exp_min, s.exp_max = exp.min_years, exp.max_years
    if exp.evidence:
        s.evidence["experience"] = exp.evidence
    limit = cfg.profile.max_min_experience_years
    if exp.min_years is not None and exp.min_years > limit:
        skip.append(f"needs {exp.min_years:g}+ years")
    elif exp.min_years is not None and exp.min_years >= 1:
        s.flags.append("stretch")

    edu = check_education(text)
    if edu.evidence:
        s.evidence["education"] = edu.evidence
    if edu.status == "check":
        s.flags.append("check eligibility")

    years, ev = batch_years(text)
    if ev:
        s.evidence["batch"] = ev
    grad = cfg.profile.graduation_year
    if years and grad and grad not in years:
        skip.append(f"batch {', '.join(map(str, years))} only (you: {grad})")

    sm = _SCAM_RE.search(text)
    if not sm and cfg.screening.scam_phrases:
        extra = "|".join(re.escape(x) for x in cfg.screening.scam_phrases)
        sm = re.search(rf"(?<!\w)(?:{extra})(?!\w)", text, re.I)
    if sm:
        skip.append("asks for a fee or deposit")
        s.flags.append("possible scam")
        s.evidence["scam"] = _sentence_around(text, sm.start(), sm.end(), 60)

    s.must_found, s.must_missing, s.nice_found = match_skills(job, cfg)

    if not job.jd_complete or len(text) < MIN_COMPLETE_JD_CHARS:
        s.flags.append("JD incomplete")

    incomplete = "JD incomplete" in s.flags
    if incomplete:
        # Alert emails and snippets rarely list skills: don't count that against the job.
        s.must_missing = []
    fresher = exp.fresher_ok or (exp.min_years is not None and exp.min_years < 1)

    if s.must_missing and cfg.screening.skip_if_must_missing:
        skip.append(f"missing must-have: {', '.join(s.must_missing)}")

    if skip:
        s.verdict, s.reasons = "skip", skip
    elif "check eligibility" in s.flags or s.must_missing:
        s.verdict = "maybe"
        if s.must_missing:
            s.reasons.append(f"missing must-have: {', '.join(s.must_missing)}")
    elif incomplete:
        # Short JD: a clear fresher signal is enough to queue it for applying.
        s.verdict = "apply" if fresher else "maybe"
    else:
        s.verdict = "apply"
    return s
