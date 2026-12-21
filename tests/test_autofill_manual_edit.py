"""Autofill fills a field once; after that you can change it by hand and it stays yours.

Watch mode (pages opened from Job Radar) used to re-run the whole fill on every page change.
Opening a custom dropdown changes the page, so the re-run closed it again (Escape) before you
could pick, and a field you cleared was filled back in.
"""

import os
from pathlib import Path

import pytest

EXT = Path(__file__).parent.parent / "extension"
PAGE = Path(__file__).parent / "fixtures" / "forms" / "dropdown_watch.html"

DATA = {
    "values": {"first_name": "Ravi", "last_name": "Hegde", "city": "Bengaluru",
               "shift": "Flexible"},
    "rules": [
        {"key": "first_name", "match": ["first name"]},
        {"key": "last_name", "match": ["last name"]},
        {"key": "city", "match": ["city"]},
        {"key": "shift", "match": ["preferred shift"]},  # no such option: you pick
    ],
    "never": [], "bank": [], "labels": [],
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


@pytest.fixture()
def page(browser):
    pg = browser.new_page()
    pg.goto(PAGE.as_uri())
    src = (EXT / "inject.js").read_text(encoding="utf-8").replace("export function", "function")
    src = src.replace("export async function", "async function")
    pg.add_script_tag(content=src + "\nwindow.fillPage = fillPage;")
    yield pg
    pg.close()


def fill(page, **opts):
    return page.evaluate("([d, o]) => fillPage(d, o)", [DATA, {"watch": True, **opts}])


def test_fills_once(page):
    r = fill(page)
    assert page.input_value("#fn") == "Ravi" and page.input_value("#city") == "Bengaluru"
    assert any("shift" in n for n in r["needs"])


def test_you_can_pick_in_a_custom_dropdown_after_autofill(page):
    fill(page)
    page.click("#shift")
    assert page.locator(".panel").count() == 1
    page.wait_for_timeout(6000)  # the watcher used to close the list here
    assert page.locator(".panel").count() == 1, "autofill closed the dropdown you opened"
    page.click("text=Night")
    page.wait_for_timeout(2500)
    assert page.text_content("#shift") == "Night"
    assert page.locator(".panel").count() == 0


def test_a_field_you_clear_or_change_stays_yours(page):
    fill(page)
    page.fill("#city", "")
    page.fill("#fn", "Raviteja")
    page.evaluate("addStep()")  # the next step of the form appears: the watcher fills it
    page.wait_for_timeout(4500)  # once you have stopped typing for 2 s
    assert page.input_value("#ln") == "Hegde"
    assert page.input_value("#city") == "" and page.input_value("#fn") == "Raviteja"
    # pressing Fill again in the popup still leaves your own edits alone
    fill(page, watch=False)
    assert page.input_value("#city") == "" and page.input_value("#fn") == "Raviteja"


def test_overwrite_still_refills_on_request(page):
    fill(page)
    page.fill("#city", "Mysuru")
    fill(page, watch=False, overwrite=True)
    assert page.input_value("#city") == "Bengaluru"
