"""Autofill presses a form's own Education / Experience "+ Add" and fills one block per item.

Workable (careers.apna.co): "+ Add" opens a block with School, Field of study, Degree and Start /
End month calendars that ignore typing, and an Update button. Workday: "Add" puts a block into
the form, with no Save of its own. Radar never presses Submit, and never adds an item twice.
"""

import os
from pathlib import Path

import pytest

EXT = Path(__file__).parent.parent / "extension"
FORMS = Path(__file__).parent / "fixtures" / "forms"

PG = {"school": "Test PG College", "degree": "MCA", "field": "Computer Applications",
      "score": "8.1", "start": "2023-08", "end": "2025-06", "year": "2025",
      "guess": ["end", "start"]}
UG = {"school": "Test UG College", "degree": "BCA", "field": "Computer Applications",
      "score": "", "start": "2020-08", "end": "2023-06", "year": "2023", "guess": []}
JOB = {"title": "Web Developer Intern", "company": "Acme Labs", "start": "2025-01",
       "end": "2025-04", "current": False, "summary": "Built REST APIs", "guess": []}
DATA = {
    "values": {"first_name": "Ravi", "summary": "Main summary text", "start_date": "Immediate",
               "pg_college": "Wrong College"},
    "rules": [
        {"key": "first_name", "match": ["first name"]},
        {"key": "summary", "match": ["summary"]},
        {"key": "start_date", "match": ["start\\s*date", "earliest start"]},
        {"key": "pg_college", "match": ["college|school|university"]},
    ],
    "never": [], "bank": [], "labels": [],
    "entries": {"education": [PG, UG], "experience": [JOB]},
}


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH") or None
        try:
            b = p.chromium.launch(executable_path=exe)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser: {exc}")
        yield b
        b.close()


def open_page(browser, name):
    pg = browser.new_page()
    pg.goto((FORMS / name).as_uri())
    src = (EXT / "inject.js").read_text(encoding="utf-8").replace("export function", "function")
    src = src.replace("export async function", "async function")
    pg.add_script_tag(content=src + "\nwindow.fillPage = fillPage;")
    return pg


@pytest.fixture()
def workable(browser):
    pg = open_page(browser, "workable_sections.html")
    yield pg
    pg.close()


def fill(page, data=DATA, **opts):
    return page.evaluate("([d, o]) => fillPage(d, o)", [data, {"watch": True, **opts}])


def items(page, kind):
    return page.eval_on_selector_all(f"[data-ui={kind}] .items li",
                                     "els => els.map(e => e.innerText)")


def test_adds_each_education_and_experience_block(workable):
    r = fill(workable)
    edu = items(workable, "education")
    assert len(edu) == 2
    assert all(w in edu[0] for w in ("Test PG College", "MCA", "Computer Applications",
                                     "08/2023", "06/2025"))
    assert all(w in edu[1] for w in ("Test UG College", "BCA", "08/2020", "06/2023"))
    exp = items(workable, "experience")
    assert len(exp) == 1
    assert all(w in exp[0] for w in ("Web Developer Intern", "Acme Labs", "Built REST APIs",
                                     "01/2025", "04/2025"))
    assert workable.locator(".editor").count() == 0  # every block saved with Update
    # single questions still get the kit answers; the blocks never did
    assert workable.input_value("#firstname") == "Ravi"
    assert workable.input_value("form > div > #summary") == "Main summary text"
    assert "Wrong College" not in " ".join(edu) and "Immediate" not in " ".join(edu + exp)
    assert any(f["key"] == "education" for f in r["filled"])
    assert any("start date" in g for g in r["guessed"])  # PG months were guessed: outlined blue
    assert not workable.evaluate("window.submitted || false")


def test_nothing_is_added_twice(workable):
    fill(workable)
    fill(workable, auto=True)
    workable.wait_for_timeout(1500)
    assert len(items(workable, "education")) == 2
    assert len(items(workable, "experience")) == 1


def test_a_block_you_add_yourself_later_stays_yours(workable):
    fill(workable)
    workable.click("[aria-label='Add Education']")
    workable.wait_for_timeout(4000)  # the watcher runs after the page changes
    assert workable.locator(".editor").count() == 1
    assert workable.input_value(".editor #school") == ""
    assert workable.input_value(".editor #start_date") == ""


def test_a_block_already_open_is_filled_first(workable):
    workable.click("[aria-label='Add Education']")
    fill(workable)
    edu = items(workable, "education")
    assert len(edu) == 2 and "Test PG College" in edu[0] and "Test UG College" in edu[1]


def test_an_item_without_a_job_title_is_not_added(workable):
    data = {**DATA, "entries": {"education": [], "experience": [{**JOB, "title": ""}]}}
    fill(workable, data=data)
    assert workable.locator(".editor").count() == 0
    assert items(workable, "experience") == []


def test_a_required_box_left_empty_stops_there(browser):
    pg = open_page(browser, "workday_sections.html")
    try:
        first = {**JOB, "company": ""}  # the form needs a company: left for you
        data = {**DATA, "entries": {"education": [], "experience": [first, JOB]}}
        r = fill(pg, data=data)
        assert pg.locator(".block").count() == 1  # the second job waits until you finish
        assert pg.input_value("#jt1") == "Web Developer Intern"
        assert any("company" in n.lower() for n in r["needs"])
    finally:
        pg.close()


def test_workday_style_blocks_without_save(browser):
    pg = open_page(browser, "workday_sections.html")
    try:
        job = {"title": "Software Engineer", "company": "Beta Corp", "start": "2025-06",
               "end": "", "current": True, "summary": "Backend services", "guess": []}
        data = {**DATA, "entries": {"education": [PG], "experience": [job]}}
        fill(pg, data=data)
        assert pg.locator(".block").count() == 1
        assert pg.input_value("#jt1") == "Software Engineer"
        assert pg.input_value("#co1") == "Beta Corp"
        assert pg.input_value("#fr1") == "2025-06"
        assert pg.input_value("#to1") == ""
        assert pg.is_checked("[name=currentlyWorkHere]")
        assert pg.input_value("#rd1") == "Backend services"
        assert not pg.evaluate("window.websiteAdded || false")
        assert pg.input_value("#start") == "Immediate"  # the real "earliest start date" question
    finally:
        pg.close()
