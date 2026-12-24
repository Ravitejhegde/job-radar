"""Autofill on many kinds of application forms, with answers made by the real Apply kit code.

Each form copies how a real site works: Lever (a location box that suggests places), an Indian
company's own form (tables, "Add More" rows, Aadhaar / PAN / captcha it must leave alone),
Workday (dropdown buttons, Month / Year boxes that take only typed keys, "Add" sections),
SmartRecruiters (boxes inside web components), Greenhouse classic (select2 over real selects),
Greenhouse's newer react-select lists and Ashby's Yes / No buttons. Nothing is ever submitted.
"""

import json
import os
from pathlib import Path

import pytest

from radar import applykit as kit

EXT = Path(__file__).parent.parent / "extension"
FORMS = Path(__file__).parent / "fixtures" / "forms"

ANSWERS = {
    "first_name": "Ravi", "last_name": "Kumar", "father_name": "Suresh Kumar", "gender": "Male",
    "email": "ravi.test@example.com", "phone_code": "+91", "phone": "9876543210",
    "address": "12 MG Road", "city": "Karwar", "state": "Karnataka", "pincode": "581301",
    "country": "India", "dob": "2001-05-14", "linkedin": "https://www.linkedin.com/in/ravi-test",
    "github": "https://github.com/ravi-test", "portfolio": "https://ravi-test.dev",
    "pg_degree": "MCA", "pg_specialization": "Computer Applications",
    "pg_college": "Test Institute of Technology", "pg_university": "Test University",
    "pg_year": "2025", "pg_score": "8.2",
    "ug_degree": "BCA", "ug_college": "Test Degree College", "ug_year": "2023", "ug_score": "78",
    "twelfth_score": "82", "twelfth_year": "2020", "tenth_score": "88", "tenth_year": "2018",
    "backlogs": "0", "total_exp": "0", "expected_ctc": "6", "notice_period": "Immediate",
    "start_date": "Immediate", "relocate": "Yes", "work_mode_ok": "Yes", "work_auth": "Yes",
    "sponsorship": "No", "source": "LinkedIn", "preferred_locations": "Bengaluru, Hyderabad",
    "skills_line": "python, java, javascript, angular, node.js, mysql, git",
    "work_entries": ("Web Developer Intern | Acme Labs | 01/2025 | 04/2025 | "
                     "Built REST APIs with Node.js"),
}


def payload():
    vals = kit.values(kit.ApplyKit(answers=ANSWERS), None)
    return {"values": vals, "rules": kit.RULES, "never": kit.NEVER, "bank": [], "ai": False,
            "labels": [{"key": q.id, "label": q.label} for q in kit.APPLY_QUESTIONS
                       if q.id not in kit.ENTRY_ONLY],
            "entries": kit.entries(vals, None)}


# what each box must hold afterwards ("js:" = an expression on the page)
WD_EDU = "[data-automation-id=educationSection] .block:nth-of-type({}) "
WD_SCHOOL = "[data-automation-id=formField-schoolItem] [data-automation-id=selectedItem]"
SAVED = "window.saved.{}.map(e => [{}].join('|')).join(' ; ')"
EDU_DONE = ("Test Institute of Technology|MCA|Computer Applications|08/2023|06/2025 ; "
            "Test Degree College|BCA|Computer Applications|08/2020|06/2023")
EXPECT = {
    "lab_lever.html": {
        "[name=name]": "Ravi Kumar", "[name=email]": "ravi.test@example.com",
        "[name=phone]": "9876543210",
        # the place picked from the suggestions, so Lever keeps it
        "#location-input": "Karwar, Karnataka, India",
        "#selected-location": json.dumps({"name": "Karwar, Karnataka, India"},
                                         separators=(",", ":")),
        "[name=org]": "", "[name='urls[GitHub]']": "https://github.com/ravi-test",
        "[name='cards[c1][field0]'][value=Yes]": "checked",  # office 5 days a week
        "[name='cards[c1][field1]']": "0-1 years",  # total years of professional experience
        "[name='cards[c1][field2]'][value=Java]": "checked",
        "[name='cards[c1][field2]'][value=Angular]": "checked",
        "[name='cards[c1][field2]'][value=Kubernetes]": "",
        "[name='cards[c1][field3]']": "6", "[name='eeo[gender]']": "Male",
        "[name='eeo[veteran]']": "", "[name='consent[store]']": "",
    },
    "lab_indian_company.html": {
        "#fullName": "Ravi Kumar", "#fatherName": "Suresh Kumar", "#dob": "2001-05-14",
        "#gM": "checked", "#altMobile": "", "#aadhaar": "", "#pan": "",
        "#addr": "12 MG Road",  # Permanent Address: same as your address
        "#state": "KA", "#pin": "581301",
        "#sslcYear": "2018", "#pucYear": "2020",  # "Year of Passing" next to SSLC / PUC
        "[name=qual_1]": "Post Graduation", "[name=college_1]": "Test Institute of Technology",
        "[name=univ_1]": "Test University", "[name=spec_1]": "Computer Applications",
        "[name=year_1]": "2025", "[name=pct_1]": "8.2",
        "[name=qual_2]": "Graduation", "[name=college_2]": "Test Degree College",
        "[name=univ_2]": "", "[name=year_2]": "2023", "[name=qual_3]": "<missing>",
        "#expN": "checked",  # Do you have work experience? No
        "#ectc": "600000", "#notice": "Immediate", "[name=loc][value=PUN]": "",
        "#captcha": "", "#decl": "",
    },
    "lab_workday.html": {
        "[data-automation-id=phone-device-type]": "Mobile", "#ph": "9876543210",
        "#jt1": "Web Developer Intern", "#co1": "Acme Labs",
        "#frm1": "01", "#fry1": "2025", "#tom1": "04", "#toy1": "2025",  # typed Month / Year
        "#rd1": "Built REST APIs with Node.js", "#jt2": "<missing>",
        WD_EDU.format(1) + "[data-automation-id=degree]": "Master of Computer Applications (MCA)",
        "#efy1": "2023", "#ety1": "2025",
        WD_EDU.format(2) + WD_SCHOOL: "Test Degree College",
        WD_EDU.format(2) + "[data-automation-id=degree]": "Bachelor of Computer Applications (BCA)",
        "#efy2": "2020", "#ety2": "2023", "#terms": "",
        "js:window.addedSections.filter(s => !/workExperience|education/.test(s)).join(',')": "",
        "js:String(window.next || false)": "false",
    },
    "lab_smartrecruiters.html": {
        "spl-input[formcontrolname=firstName] >>> input": "Ravi",
        "spl-input[formcontrolname=confirmEmail] >>> input": "ravi.test@example.com",
        "spl-input[formcontrolname=phoneNumber] >>> input": "9876543210",
        "spl-select[formcontrolname=q1] >>> select": "Yes",
        "spl-select[formcontrolname=q2] >>> select": "Master's degree",
        "js:" + SAVED.format("experience", "e.title, e.company, e.startDate, e.endDate"):
            "Web Developer Intern|Acme Labs|01/2025|04/2025",
        "js:" + SAVED.format("education", "e.institution, e.degree, e.major, e.startDate, "
                                          "e.endDate"): EDU_DONE,
        "[name=privacy]": "",
    },
    "lab_select2.html": {
        "#first_name": "Ravi", "#q_relocate": "1", "#q_disability": "",
        "#education_school_name_0": "2", "#education_degree_0": "3",
        "#education_discipline_0": "1",  # no "Computer Applications": the closest, outlined blue
        ".education:nth-of-type(1) .start-month": "08",
        ".education:nth-of-type(1) .start-year": "2023",
        ".education:nth-of-type(1) .end-month": "06", ".education:nth-of-type(1) .end-year": "2025",
        "#education_school_name_1": "3", "#education_degree_1": "2",
        "js:document.querySelectorAll('.education').length": 2,
    },
    "lab_reactselect.html": {
        "#first_name": "Ravi", "input[name=question_303]": "Yes",
        "input[name=question_305]": "LinkedIn",
        "input[name=school--0]": "Test Institute of Technology",
        "input[name=degree--0]": "Master's Degree",
        "input[name=discipline--0]": "Computer Science", "input[name=start-month--0]": "August",
        "#start-year--0": "2023", "input[name=end-month--0]": "June", "#end-year--0": "2025",
        "input[name=school--1]": "Test Degree College",
        "input[name=degree--1]": "Bachelor's Degree",
        "#start-year--1": "2020", "#end-year--1": "2023", "input[name=school--2]": "<missing>",
    },
    "lab_oracle.html": {
        "#lastName-1": "Kumar", "#firstName-2": "Ravi", "#email-3": "ravi.test@example.com",
        "#phone-4": "9876543210",
        "js:JSON.stringify(window.kept)": json.dumps({  # clicked in the list, not only typed
            "country-5": "India", "region2-6": "Karnataka", "degree-7": "Master's Degree",
            "source-8": "LinkedIn"}, separators=(",", ":")),
        "#reloc [aria-pressed=true]": "Yes", "#visa [aria-pressed=true]": "No",
        "#terms [aria-pressed=true]": "<missing>", "js:String(window.nav || false)": "false",
    },
    "lab_dob.html": {
        "#dobD": "14", "#dobM": "05", "#dobY": "2001", "#dob2": "14/05/2001", "#dob3": "2001-05-14",
    },
    "lab_yesno.html": {
        "#name": "Ravi Kumar", "[data-answer=relocate_q]": "Yes", "[data-answer=sponsor_q]": "No",
        "[data-answer=pet_q]": "", "[name=consent]": "",
        "js:window.clicks.join(',')": "Yes,No",  # never the group with "Delete my application"
    },
}

READ = """(sel) => {
  const el = document.querySelector(sel)
  if (!el) return '<missing>'
  if (el.type === 'checkbox' || el.type === 'radio') return el.checked ? 'checked' : ''
  if ('value' in el && el.tagName !== 'BUTTON' && el.tagName !== 'LI') return el.value
  return (el.innerText || el.textContent || '').trim()
}"""


READ_SHADOW = """([h, i]) => {
  const e = document.querySelector(h)?.shadowRoot?.querySelector(i)
  if (!e) return '<missing>'
  return e.tagName === 'SELECT' ? (e.options[e.selectedIndex]?.text || '') : e.value
}"""


def read(page, key):
    if key.startswith("js:"):
        return page.evaluate(key[3:])
    if " >>> " in key:
        host, inner = key.split(" >>> ")
        return page.evaluate(READ_SHADOW, [host, inner])
    return page.evaluate(READ, key)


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


@pytest.fixture(scope="module")
def data():
    return payload()


@pytest.mark.parametrize("form", sorted(EXPECT))
def test_form_is_filled_and_never_submitted(browser, data, form):
    pg = browser.new_page()
    try:
        pg.goto((FORMS / form).as_uri())
        src = (EXT / "inject.js").read_text(encoding="utf-8").replace("export function", "function")
        src = src.replace("export async function", "async function")
        pg.add_script_tag(content=src + "\nwindow.fillPage = fillPage;")
        opts = {"watch": True, "company": "Example Co", "title": "Software Engineer"}
        ms = pg.evaluate("async ([d, o]) => { const t = performance.now(); await fillPage(d, o);"
                         " return performance.now() - t }", [data, opts])
        pg.wait_for_timeout(300)
        wrong = {k: (read(pg, k), want) for k, want in EXPECT[form].items() if read(pg, k) != want}
        assert not wrong, wrong
        assert not pg.evaluate("window.submitted || false")
        # it waits for the page, not fixed pauses: seconds per form (was up to 30 s in 1.9.0)
        assert ms < 12000, f"{form} took {ms:.0f} ms"
    finally:
        pg.close()


def test_field_of_study_from_a_close_choice_is_marked_for_checking(browser, data):
    pg = browser.new_page()
    try:
        pg.goto((FORMS / "lab_select2.html").as_uri())
        src = (EXT / "inject.js").read_text(encoding="utf-8").replace("export function", "function")
        pg.add_script_tag(content=src.replace("export async function", "async function")
                          + "\nwindow.fillPage = fillPage;")
        pg.evaluate("([d, o]) => fillPage(d, o)", [data, {"watch": False}])
        style = pg.eval_on_selector("#education_discipline_0", "e => e.style.outline")
        assert "dashed" in style  # blue dashed: "please check"
        assert "dashed" not in pg.eval_on_selector("#education_degree_0", "e => e.style.outline")
    finally:
        pg.close()
