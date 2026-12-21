"""Education / Experience blocks the extension adds on forms with "+ Add"."""

from radar import applykit as kit


def test_month_of_reads_common_spellings():
    assert kit.month_of("08/2023") == "2023-08"
    assert kit.month_of("8-2023") == "2023-08"
    assert kit.month_of("2023-08") == "2023-08"
    assert kit.month_of("Aug 2023") == "2023-08"
    assert kit.month_of("August, 2023") == "2023-08"
    assert kit.month_of("2023") == "2023"
    assert kit.month_of("Present") == "present"
    assert kit.month_of("13/2023") == ""
    assert kit.month_of("") == ""


def test_education_blocks_from_the_kit_with_guessed_months():
    v = {"pg_degree": "MCA", "pg_college": "PG College", "pg_year": "2025", "pg_score": "8.1",
         "ug_degree": "BCA", "ug_college": "UG College", "ug_start": "07/2020",
         "ug_end": "05/2023", "ug_specialization": "Computer Science"}
    pg, ug = kit.entries(v, None)["education"]
    assert pg == {"school": "PG College", "degree": "MCA", "field": "Computer Applications",
                  "score": "8.1", "start": "2023-08", "end": "2025-06", "year": "2025",
                  "guess": ["end", "start"]}
    assert ug["start"] == "2020-07" and ug["end"] == "2023-05" and ug["guess"] == []
    assert ug["field"] == "Computer Science"


def test_no_school_means_no_education_block():
    assert kit.entries({"ug_degree": "BCA", "ug_year": "2023"}, None)["education"] == []


def test_experience_lines_and_present():
    v = {"work_entries": "Web Developer Intern | Acme | 01/2025 | 04/2025 | Built REST APIs\n"
                         "| Nameless | 2024 | 2024 | no title: skipped\n"
                         "SDE | Beta | Jun 2025 | Present | APIs | and tests"}
    a, b = kit.entries(v, None)["experience"]
    assert a == {"title": "Web Developer Intern", "company": "Acme", "start": "2025-01",
                 "end": "2025-04", "current": False, "summary": "Built REST APIs", "guess": []}
    assert b["current"] is True and b["end"] == "" and b["summary"] == "APIs | and tests"


def test_a_fresher_without_internships_gets_no_experience_block():
    v = {"current_title": "", "total_exp": "0"}
    assert kit.entries(v, None)["experience"] == []


def test_fill_payload_has_entries_and_keeps_block_answers_out_of_matching():
    from fastapi.testclient import TestClient

    from webapp.api import app

    d = TestClient(app).get("/api/apply/fill").json()
    assert set(d["entries"]) == {"education", "experience"}
    assert not {lab["key"] for lab in d["labels"]} & kit.ENTRY_ONLY
