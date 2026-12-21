"""Autofill leaves a site's hidden helper boxes alone.

On Workable forms (careers.apna.co) the Address box keeps hidden city/postcode/country boxes.
Autofill used to type the first name into them (it read "First name" from the text nearby), the
site added that to the Address, redrew the boxes, and the watcher filled them again: the Address
became "Karwar, India, Ravitej, Ravitej, ...".
"""

import os
from pathlib import Path

import pytest

EXT = Path(__file__).parent.parent / "extension"
PAGE = Path(__file__).parent / "fixtures" / "forms" / "workable_address.html"

DATA = {
    "values": {"first_name": "Ravitej", "last_name": "Hegde", "city": "Karwar",
               "pincode": "581301", "country": "India"},
    "rules": [
        {"key": "first_name", "match": ["first name"]},
        {"key": "last_name", "match": ["last name"]},
        {"key": "city", "match": ["city"]},
        {"key": "pincode", "match": ["pin ?code", "postcode"]},
        {"key": "country", "match": ["country"]},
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


def test_hidden_helper_boxes_are_not_filled(page):
    page.evaluate("([d, o]) => fillPage(d, o)", [DATA, {"watch": True}])
    page.wait_for_timeout(4000)  # the watcher runs again after the page changes
    assert page.input_value("#firstname") == "Ravitej"
    assert page.input_value("#lastname") == "Hegde"
    assert page.input_value("#address") == "Karwar, India"
    for box in ("#city", "#postcode", "#country"):
        assert page.input_value(box) == ""
