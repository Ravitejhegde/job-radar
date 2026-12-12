import pytest

from radar.config import Config
from radar.models import Job
from radar.screen import batch_years, check_education, parse_experience, screen

LONG = " Our team builds payment APIs used by millions of merchants across India." * 12


def _job(title="Software Engineer", description="", **kw):
    base = dict(
        source="t",
        source_job_id="1",
        company="Acme",
        title=title,
        url="https://x",
        cities=["bengaluru"],
        description=description,
    )
    base.update(kw)
    return Job(**base)


@pytest.mark.parametrize(
    ("text", "lo", "hi", "fresher"),
    [
        ("Experience: 0-2 years", 0, 2, True),
        ("Minimum 3 years of experience in Python", 3, None, False),
        ("2+ years experience with Django", 2, None, False),
        ("Freshers welcome! 0-1 years", 0, 1, True),
        ("Founded 20 years ago. 1 year of experience in SQL", 1, None, False),
        ("Looking for 5 yrs exp", 5, None, False),
        ("Nothing about tenure here", None, None, False),
        ("1 to 3 years of experience; 5+ years preferred", 1, 3, False),
    ],
)
def test_parse_experience(text, lo, hi, fresher):
    exp = parse_experience(text)
    assert (exp.min_years, exp.max_years, exp.fresher_ok) == (lo, hi, fresher)


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("B.E/B.Tech in Computer Science", "check"),
        ("BE/BTech or MCA", "ok"),
        ("Bachelor's degree in computer science or related field", "ok"),
        ("Any graduate can apply", "ok"),
        ("Strong problem solving", "unknown"),
    ],
)
def test_check_education(text, status):
    assert check_education(text).status == status


def test_batch_years():
    assert batch_years("Open for 2024/2025 batch only")[0] == [2024, 2025]
    assert batch_years("2025 passouts")[0] == [2025]
    assert batch_years("no batch")[0] == []


def test_apply_verdict_for_good_fresher_job():
    s = screen(_job(description="Freshers welcome. Python and SQL. MCA or B.E." + LONG), Config())
    assert s.verdict == "apply"
    assert s.must_found == ["python", "sql"]
    assert "experience" in s.evidence


def test_skip_reasons_are_explicit():
    cfg = Config.model_validate({"profile": {"graduation_year": 2025}})
    s = screen(
        _job(title="Senior Backend Engineer", description="Minimum 4 years of experience"), cfg
    )
    assert s.verdict == "skip"
    assert any("senior" in r for r in s.reasons)
    assert any("needs 4+ years" in r for r in s.reasons)
    s2 = screen(_job(description="Only 2023 batch graduates. Python SQL" + LONG), cfg)
    assert s2.verdict == "skip" and "batch 2023 only" in s2.reasons[0]


def test_scam_and_location_skips():
    s = screen(_job(description="Pay a registration fee of Rs 2000 to join"), Config())
    assert s.verdict == "skip" and "possible scam" in s.flags
    s2 = screen(_job(cities=["pune"]), Config())
    assert s2.verdict == "skip" and "location" in s2.reasons[0]


def test_hyderabad_is_allowed():
    assert screen(_job(cities=["hyderabad"]), Config()).verdict != "skip"


def test_btech_only_and_short_jd_are_maybe():
    s = screen(_job(description="B.Tech in CS required. Python SQL" + LONG), Config())
    assert s.verdict == "maybe" and "check eligibility" in s.flags
    s2 = screen(_job(description="Python SQL role", jd_complete=False), Config())
    assert s2.verdict == "maybe" and "JD incomplete" in s2.flags
    s3 = screen(_job(title="Python Developer Fresher", jd_complete=False), Config())
    assert s3.verdict == "apply" and s3.must_missing == []
    s4 = screen(_job(description="Acme | 0-2 Yrs | Bengaluru", jd_complete=False), Config())
    assert s4.verdict == "apply" and s4.exp_min == 0


def test_skill_matching_avoids_false_hits():
    cfg = Config.model_validate(
        {"profile": {"skills": {"must_have": ["java", "go"], "nice_to_have": []}}}
    )
    s = screen(_job(description="We use JavaScript and good tooling, let's go!" + LONG), cfg)
    assert s.must_found == []
    s2 = screen(_job(description="Java and Go services" + LONG), cfg)
    assert s2.must_found == ["java", "go"]
