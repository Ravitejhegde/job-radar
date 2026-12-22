"""Autofill learns from what you fill in yourself, and a close match it is not sure about is
only suggested on the Job Radar card (with "Use"), never filled by itself.

The page's chrome.runtime is a stub here that keeps what the extension would send to the app.
"""

import os
from pathlib import Path

import pytest

from radar import applykit as kit

EXT = Path(__file__).parent.parent / "extension"

PAGE = """<!doctype html><html><body><form id="f" onsubmit="window.submitted = true; return false">
<p><label for="fn">First name</label> <input id="fn" name="first_name"></p>
<p><label for="hrs">How many hours a week are you available?</label> <input id="hrs" name="hrs"></p>
<p><label for="proud">Tell us about a project you are proud of</label>
 <textarea id="proud"></textarea></p>
<fieldset><legend>Are you comfortable with night shifts?</legend>
 <label><input type="radio" name="night" value="y"> Yes</label>
 <label><input type="radio" name="night" value="n"> No</label></fieldset>
<p><label for="team">Preferred team size</label>
 <select id="team"><option value="">Select</option><option>Small</option><option>Large</option>
 </select></p>
<fieldset><legend>Which databases have you used?</legend>
 <label><input type="checkbox" name="db" value="mysql"> MySQL</label>
 <label><input type="checkbox" name="db" value="pg"> PostgreSQL</label>
 <label><input type="checkbox" name="db" value="mongo"> MongoDB</label></fieldset>
<div class="q"><p>Do you own a laptop with a webcam?</p>
 <div class="btns"><button type="button" id="lap-yes">Yes</button><button type="button"
 id="lap-no">No</button></div></div>
<fieldset><legend>Do you have a bike?</legend>
 <label><input type="radio" name="bike" value="Yes" id="bike-yes"> Yes</label>
 <label><input type="radio" name="bike" value="No"> No</label></fieldset>
<p><label><input type="checkbox" id="agree"> I agree to the terms and conditions</label></p>
<button type="submit">Submit</button>
</form></body></html>"""

DATA = {
    "values": {"first_name": "Ravi"},
    "rules": [{"key": "first_name", "match": ["first name"]}],
    "never": kit.NEVER,
    "bank": [
        {"id": "hours", "match": ["how many hours per week can you commit"], "answer": "40",
         "site": "", "source": "typed"},
        {"id": "bike", "match": ["do you have a two wheeler with a valid driving license"],
         "answer": "Yes", "site": "", "source": "typed"},
    ],
    "labels": [], "ai": False,
}

STUB = """
window.__sent = [];
window.chrome = { runtime: {
  sendMessage(msg, cb) {
    window.__sent.push(msg)
    if (cb) setTimeout(() => cb({ added: (msg.items || []).length }), 0)
  },
  lastError: undefined,
} };
// the card's shadow root is closed in real use; open here so the test can press its buttons
const attach = Element.prototype.attachShadow;
Element.prototype.attachShadow = function (o) { return attach.call(this, { ...o, mode: 'open' }) };
"""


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
    pg.set_content(PAGE)
    src = (EXT / "inject.js").read_text(encoding="utf-8")
    src = src.replace("export async function", "async function")
    src = src.replace("export function", "function")
    pg.add_script_tag(content=STUB + src + "\nwindow.fillPage = fillPage;")
    yield pg
    assert not pg.evaluate("window.submitted || false")
    pg.close()


def fill(page):
    return page.evaluate("d => fillPage(d, { watch: true })", DATA)


def learned(page):
    page.wait_for_timeout(2200)  # answers go to the app 1.5 s after your last change
    sent = page.evaluate("window.__sent")
    items = [i for m in sent if m.get("type") == "jr-learn" for i in m["items"]]
    return {i["question"]: i for i in items}


def test_a_close_match_is_only_suggested_and_use_fills_it(page):
    r = fill(page)
    assert not page.is_checked("#bike-yes")  # not sure enough to tick by itself
    got = [(s["label"].lower(), s["want"]) for s in r["suggested"]]
    assert got == [("do you have a bike?", "Yes")]
    card = page.locator("[data-jr-ui] .c")
    text = card.text_content()
    assert "1 suggested" in text and "Do you have a bike?" in text
    assert "do you have a two wheeler" in text.lower()  # says where it came from
    card.locator("button", has_text="Use").click()
    page.wait_for_timeout(200)
    assert page.is_checked("#bike-yes")
    got = {q.lower(): i for q, i in learned(page).items()}["do you have a bike?"]
    assert got["answer"] == "Yes" and got["source"] == "picked"


def test_the_card_gets_small_once_you_work_on_the_form(page):
    fill(page)
    card = page.locator("[data-jr-ui] .c")
    assert "Suggestions" in card.text_content()
    box = card.bounding_box()
    page.mouse.click(900, 60)  # you click on the page, away from the card
    page.wait_for_timeout(100)
    assert "Suggestions" not in card.text_content() and "1 suggested" in card.text_content()
    small = card.bounding_box()
    assert small["height"] < 60
    assert small["height"] * small["width"] < box["height"] * box["width"] / 3
    card.locator(".h").click()  # the small bar opens it again
    assert "Suggestions" in card.text_content()


def test_learns_what_you_fill_yourself(page):
    fill(page)
    page.fill("#proud", "A job tracker in Python")
    page.keyboard.press("Tab")
    page.check("input[name=night][value=y]")
    page.focus("#team")
    page.keyboard.press("ArrowDown")  # a real key: the select changes like a person's pick
    page.check("input[name=db][value=mysql]")
    page.check("input[name=db][value=mongo]")
    page.click("#lap-yes")
    page.check("#agree")
    got = learned(page)
    want = {
        "tell us about a project you are proud of": ("A job tracker in Python", "text"),
        "are you comfortable with night shifts?": ("Yes", "radio"),
        "preferred team size": ("Small", "select"),
        "which databases have you used?": ("MySQL, MongoDB", "checkbox"),
        "do you own a laptop with a webcam?": ("Yes", "buttons"),
    }
    by_q = {q.lower().strip(): i for q, i in got.items()}
    for q, (answer, kind) in want.items():
        assert q in by_q, (q, list(by_q))
        assert (by_q[q]["answer"], by_q[q]["kind"], by_q[q]["source"]) == (answer, kind, "typed")
    assert not any("agree" in q for q in by_q)  # a consent box is never learned


def test_a_changed_fill_is_learned_for_the_site_or_everywhere(page):
    fill(page)
    assert page.input_value("#fn") == "Ravi"
    assert page.input_value("#hrs") == "40"  # from your answer to a similar question
    assert "dashed" in page.eval_on_selector("#hrs", "e => e.style.outline")  # blue: please check
    page.fill("#fn", "Raviteja")
    page.keyboard.press("Tab")
    page.fill("#hrs", "30")
    page.keyboard.press("Tab")
    got = {q.lower(): i for q, i in learned(page).items()}
    # a box filled from your own kit: your change is kept for this site
    assert got["first name"]["answer"] == "Raviteja" and got["first name"]["source"] == "corrected"
    # a box filled from a similarly worded question: this wording gets its own answer everywhere
    hrs = got["how many hours a week are you available?"]
    assert hrs["answer"] == "30" and hrs["source"] == "typed"
