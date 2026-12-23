"""Autofill opens collapsed parts of a form, fills boxes that appear after one of its answers,
and asks the AI (through the app) only about what is still empty. AI answers are purple for
you to read and edit; questions about other people are never sent.

The page's chrome.runtime is a stub here: it plays the app's /api/apply/ai-fill answer.
"""

import os
from pathlib import Path

import pytest

from radar import applykit as kit

EXT = Path(__file__).parent.parent / "extension"
PAGE = Path(__file__).parent / "fixtures" / "forms" / "ai_open.html"

DATA = {
    "values": {"first_name": "Ravi", "city": "Karwar", "relocate": "Yes",
               "preferred_locations": "Bengaluru, Hyderabad", "skills_line": "python, mysql"},
    "rules": kit.RULES, "never": kit.NEVER, "bank": [], "labels": [], "entries": {},
}

STUB = """
window.__sent = [];
window.__aiReply = null;
window.chrome = { runtime: {
  sendMessage(msg, cb) {
    window.__sent.push(msg)
    if (!cb) return
    if (msg.type === 'jr-ai-fill') {
      setTimeout(() => cb(window.__aiReply ? window.__aiReply(msg) : { answers: [] }), 50)
    }
    else setTimeout(() => cb({ added: (msg.items || []).length }), 0)
  },
  lastError: undefined,
} };
// the card's shadow root is closed in real use; open here so the test can read it
const attach = Element.prototype.attachShadow;
Element.prototype.attachShadow = function (o) { return attach.call(this, { ...o, mode: 'open' }) };
"""

# what the app sends back for this page (radar/aifill.py has already checked each answer)
REPLY = """() => { window.__aiReply = (msg) => ({ answers: msg.questions.map((q) => {
  if (/project/.test(q.q)) return { id: q.id, how: 'write',
    answer: 'I built a job tracker in Python with a React front end and tests.' }
  if (/language/.test(q.q)) return { id: q.id, answer: 'Python', how: 'pick' }
  return null
}).filter(Boolean) }) }"""


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser: {exc}")
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    pg = browser.new_page()
    pg.goto(PAGE.as_uri())
    src = (EXT / "inject.js").read_text(encoding="utf-8")
    src = src.replace("export async function", "async function")
    src = src.replace("export function", "function")
    pg.add_script_tag(content=STUB + src
                      + "\nwindow.fillPage = fillPage; window.guardPage = guardPage;")
    yield pg
    assert not pg.evaluate("window.submitted || false")
    pg.close()


def fill(page, ai):
    return page.evaluate("([d, o]) => fillPage(d, o)",
                         [{**DATA, "ai": ai}, {"watch": True, "company": "Example Co",
                                               "title": "Software Engineer"}])


def ai_questions(page):
    return [q["q"] for m in page.evaluate("window.__sent") if m.get("type") == "jr-ai-fill"
            for q in m["questions"]]


def test_collapsed_parts_and_follow_up_questions_are_filled(page):
    r = fill(page, ai=False)
    assert r["expanded"] >= 2
    assert page.input_value("#fn") == "Ravi" and page.input_value("#city") == "Karwar"
    assert page.eval_on_selector("#more", "d => d.open")
    assert page.input_value("#reloc") == "Yes"
    # "Preferred locations" appears only after "Yes": the next pass fills it
    assert page.input_value("#locs") == "Bengaluru, Hyderabad"
    assert not ai_questions(page)  # AI off: nothing is sent


def test_ai_answers_only_what_is_left_and_marks_it_purple(page):
    page.evaluate(REPLY)
    r = fill(page, ai=True)
    assert r["aiPending"] == 4
    page.wait_for_function("document.getElementById('lang').selectedIndex > 0", timeout=5000)
    page.wait_for_timeout(200)
    asked = ai_questions(page)
    assert any("project" in q for q in asked) and any("docker" in q for q in asked)
    # filled by the rules ("Hometown" is your city): never sent; about another person: never sent
    assert not any("first name" in q or q in ("city", "hometown") for q in asked)
    assert not any("father" in q for q in asked)
    assert "Python" in page.input_value("#proud")
    assert page.eval_on_selector("#lang", "s => s.options[s.selectedIndex].text") == "Python"
    assert page.input_value("#home") == "Karwar"
    assert "dashed" not in page.eval_on_selector("#home", "e => e.style.outline")  # your kit: green
    assert "dashed" in page.eval_on_selector("#proud", "e => e.style.outline")
    color = page.eval_on_selector("#proud", "e => getComputedStyle(e).outlineColor")
    assert "124, 58, 237" in color
    assert not page.is_checked("input[name=docker][value=Yes]")  # the AI did not know
    assert not page.is_checked("input[name=docker][value=No]")
    assert page.input_value("#focc") == ""
    card = page.locator("[data-jr-ui] .c").text_content()
    assert "2 by AI" in card and "Written by AI" in card


def test_your_edit_of_an_ai_answer_is_learned_everywhere(page):
    page.evaluate(REPLY)
    fill(page, ai=True)
    page.wait_for_function("document.getElementById('proud').value !== ''", timeout=5000)
    page.fill("#proud", "My own words about the job tracker I built for Example Co.")
    page.keyboard.press("Tab")
    page.wait_for_timeout(2200)
    items = [i for m in page.evaluate("window.__sent") if m.get("type") == "jr-learn"
             for i in m["items"]]
    got = {i["question"]: i for i in items}["tell us about a project you are proud of"]
    assert got["source"] == "typed"
    # the company's name is kept as a placeholder, so the next company gets its own name
    assert got["answer"] == "My own words about the job tracker I built for {company}."
    # a question with the company's name in it is learned without it, for every company
    page.fill("#why", "Example Co builds tools that I use every day.")
    page.keyboard.press("Tab")
    page.wait_for_timeout(2200)
    items = {i["question"]: i for m in page.evaluate("window.__sent") if m.get("type") == "jr-learn"
             for i in m["items"]}
    want = "{company} builds tools that I use every day."
    assert items["why do you want to join"]["answer"] == want


def test_when_the_ai_cannot_help_the_boxes_stay_for_you(page):
    page.evaluate("() => { window.__aiReply = () => "
                  "({ answers: [], error: 'AI is off (no OpenRouter key)' }) }")
    fill(page, ai=True)
    page.wait_for_timeout(400)
    assert page.input_value("#proud") == ""
    card = page.locator("[data-jr-ui] .c")
    if "AI is off" not in card.text_content():
        card.locator(".h").click()  # the small bar opens the card
    assert "AI is off" in card.text_content()


def test_answers_kept_on_submit_say_who_gave_them(page):
    page.evaluate(REPLY)
    fill(page, ai=True)
    page.wait_for_function("document.getElementById('lang').selectedIndex > 0", timeout=5000)
    page.fill("#home", "Karwar town")  # you changed what autofill put there
    page.evaluate("v => guardPage(v, {})", DATA["values"])
    page.click("button[type=submit]")  # you press Submit (the test does, not autofill)
    page.wait_for_timeout(200)
    page.evaluate("window.submitted = false")
    sent = [m for m in page.evaluate("window.__sent") if m.get("type") == "jr-submit"]
    how = {a["q"].lower(): a["how"] for a in sent[-1]["answers"]}
    assert how["first name"] == "radar"
    assert how["tell us about a project you are proud of"] == "ai"
    assert how["which language do you enjoy most?"] == "ai"
    assert how["hometown"] == "you"
