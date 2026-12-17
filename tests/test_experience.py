"""Experience level rules against the labelled cases, with precision and recall for fresher."""

import pytest

from radar.experience import classify, correct_word, normalise
from tests.level_blind import BLIND
from tests.level_cases import CASES
from tests.level_holdout import HOLDOUT

ALL = CASES + HOLDOUT + BLIND


@pytest.mark.parametrize(("title", "text", "want"), ALL)
def test_case(title, text, want):
    got = classify(title, text)
    assert got.level == want, f"{title!r} / {text!r}: got {got.level} ({got.reason})"


def scores():
    tp = fp = fn = right = 0
    for title, text, want in ALL:
        got = classify(title, text).level
        right += got == want
        if want == "fresher" and got == "fresher":
            tp += 1
        elif got == "fresher":
            fp += 1
        elif want == "fresher":
            fn += 1
    return {"cases": len(ALL), "accuracy": right / len(ALL),
            "fresher_precision": tp / max(tp + fp, 1), "fresher_recall": tp / max(tp + fn, 1)}


def test_fresher_recall_and_precision():
    s = scores()
    assert s["fresher_recall"] >= 0.97 and s["fresher_precision"] >= 0.95, s


def test_spelling():
    assert correct_word("fresers") == "freshers"
    assert correct_word("experiance") == "experience"
    assert correct_word("refresher") == "refresher"
    assert correct_word("internal") == "internal"
    assert "0-1 years" in normalise("Experience: 0–1 Yrs")


def test_reason_and_confidence():
    r = classify("Developer", "Experience: 0-1 years")
    assert r.level == "fresher" and r.confidence == "high" and "0-1 years" in r.reason
    assert "0-1 years" in r.evidence
    r = classify("Developer", "Freshers welcome. 3+ years required.")
    assert r.level == "fresher" and r.confidence == "medium"
    assert classify("Developer", "Build things").confidence == "low"


def _job(i, title, text, verdict="apply", reasons=()):
    from radar.store import StoredJob

    return StoredJob(i, title, "X", ["bengaluru"], False, "Bengaluru", f"https://x/{i}", None,
                     verdict, 50, list(reasons), [], {}, [], None, None, "2026-12-17", ["lever"],
                     None, description=text)


def test_search_uses_new_levels_and_unskips_freshers():
    from radar.search import Filters, effective_verdict, search

    jobs = [
        _job(1, "Developer", "Fresers can apply. " * 30),
        _job(2, "Developer", "Experience: 0 to 1 yrs. " * 30, "skip", ["needs 3+ years"]),
        _job(3, "Developer", "Minimum 4 years experience. " * 30, "skip", ["needs 4+ years"]),
        _job(4, "Internal Tools Engineer", "Build dashboards. " * 30),
    ]
    assert effective_verdict(jobs[1], "fresher") == "maybe"
    hits = search(jobs, Filters(levels=["fresher"], verdicts=["apply", "maybe"]))
    assert {h.job.id for h in hits} == {1, 2}
    assert all(h.level_info.reason for h in hits)
    other = search(jobs, Filters(levels=["unclear"], verdicts=[]))
    assert [h.job.id for h in other] == [4] and other[0].job_type == "Full time"


def test_screen_does_not_skip_fresher_with_years_elsewhere():
    from radar.config import Config
    from radar.models import Job
    from radar.screen import screen

    j = Job(source="lever", source_job_id="1", company="X", title="Software Engineer",
            url="https://x/1", cities=["bengaluru"],
            description="2025 passouts can apply. Our team has engineers with 5+ years. " * 20)
    s = screen(j, Config())
    assert not any("needs" in r for r in s.reasons) and s.exp_min == 0


def test_ai_check_only_unclear_once_and_capped(tmp_path):
    from radar import experience as ex

    db = tmp_path / "jobs.db"
    jobs = [_job(1, "Developer", "Build payment systems for banks. " * 20),
            _job(2, "Developer", "Freshers welcome. " * 30),
            _job(3, "Developer", "Work on search ranking and relevance. " * 20)]
    sent = []

    def chat(system, user, schema, name=""):
        import json

        ids = [j["id"] for j in json.loads(user)["jobs"]]
        sent.append(ids)
        return {"jobs": [{"id": 1, "level": "fresher", "min_years": 0, "reason": "trainees"},
                         {"id": 3, "level": "unclear", "min_years": None, "reason": ""}]}

    assert ex.ai_check_unclear(db, jobs, chat=chat, today="2026-12-17") == 2
    assert sent == [[1, 3]]  # the fresher job is decided by rules, never sent
    assert ex.ai_check_unclear(db, jobs, chat=chat, today="2026-12-17") == 0  # asked once
    got = ex.load_ai_levels(db)
    assert got[1].level == "fresher" and 3 not in got
    more = [_job(10 + i, "Developer", "Build things for users. " * 20) for i in range(100)]
    for _ in range(8):
        ex.ai_check_unclear(db, more, chat=chat, today="2026-12-17")
    assert len(sent) == ex.AI_DAILY_CALLS
