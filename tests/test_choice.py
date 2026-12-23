"""Dropdowns, radio buttons and checkbox groups: autofill picks the option that fits your answer
(ranges such as "5 - 8 LPA" or "0-1 Years", "Fresher", "Immediate joiner", Bangalore for
Bengaluru, your skills), and picks nothing when it does not know.

The questions are in tests/choice_cases.py."""

import html
import os
import sys
from pathlib import Path

import pytest

from radar import applykit as kit

sys.path.insert(0, str(Path(__file__).parent))
import choice_cases as C  # noqa: E402
import qmatch_cases as Q  # noqa: E402

EXT = Path(__file__).parent.parent / "extension"

READ = """(n) => {
  const s = document.getElementById(n)
  if (s && s.tagName === 'SELECT') return s.value ? s.options[s.selectedIndex].text : null
  const b = [...document.querySelectorAll(`input[name="${n}"]`)].filter((x) => x.checked)
  return b.length ? b.map((x) => x.value) : null
}"""


def page():
    e = html.escape
    parts = []
    for i, (q, kind, options, _) in enumerate(C.CHOICES):
        if kind == "select":
            first = "" if options[0].lower().startswith("select") else \
                '<option value="">-- Select --</option>'
            opts = "".join(
                f'<option value="{"" if j == 0 and o.lower().startswith("select") else e(o)}">'
                f"{e(o)}</option>" for j, o in enumerate(options))
            parts.append(f'<p><label for="c{i}">{e(q)}</label> '
                         f'<select id="c{i}" name="c{i}">{first}{opts}</select></p>')
        else:
            boxes = "".join(f'<label><input type="{kind}" name="c{i}" value="{e(o)}"> {e(o)}'
                            f"</label> " for o in options)
            parts.append(f'<fieldset id="c{i}"><legend>{e(q)}</legend>{boxes}</fieldset>')
    return ("<!doctype html><html><body><form onsubmit='return false'>"
            + "\n".join(parts) + "</form></body></html>")


@pytest.fixture(scope="module")
def picked():
    sync = pytest.importorskip("playwright.sync_api")
    vals = kit.values(kit.ApplyKit(answers=Q.ANSWERS), None)
    data = {"values": vals, "rules": kit.RULES, "never": kit.NEVER, "bank": [], "ai": False,
            "labels": [{"key": q.id, "label": q.label} for q in kit.APPLY_QUESTIONS
                       if q.id not in kit.ENTRY_ONLY], "entries": {}}
    src = (EXT / "inject.js").read_text(encoding="utf-8")
    src = src.replace("export async function", "async function")
    src = src.replace("export function", "function")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser: {exc}")
        pg = b.new_page()
        pg.set_content(page())
        pg.add_script_tag(content=src + "\nwindow.fillPage = fillPage;")
        pg.evaluate("d => fillPage(d, {})", data)
        got = [pg.evaluate(READ, f"c{i}") for i in range(len(C.CHOICES))]
        b.close()
    return got


def test_choices_are_right_and_unknown_ones_stay_empty(picked):
    wrong, missed, right = [], [], 0
    for (q, kind, _, exp), got in zip(C.CHOICES, picked, strict=True):
        if kind == "checkbox":
            have = frozenset(got or [])
            if have == exp:
                right += 1
            else:
                (missed if not have else wrong).append((q, sorted(have)))
            continue
        have = got[0] if isinstance(got, list) else got
        if exp is None:
            if have is not None:
                wrong.append((q, have))
            continue
        if have in (exp if isinstance(exp, tuple) else (exp,)):
            right += 1
        else:
            (missed if have is None else wrong).append((q, have))
    should = sum(1 for c in C.CHOICES if c[3] is not None)
    assert not wrong, wrong
    assert right / should >= 0.95, missed
