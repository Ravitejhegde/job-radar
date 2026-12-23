"""Question matching: the same question asked in other words gets your answer, and a question
Radar is not sure about is left empty (or only suggested), never filled wrong.

The questions are in tests/qmatch_cases.py: CASES were used while building the matcher;
HOLDOUT and HOLDOUT2 are other wordings written separately to check it.
"""

import os
import sys
from pathlib import Path

import pytest

from radar import applykit as kit

sys.path.insert(0, str(Path(__file__).parent))
import qmatch_cases as C  # noqa: E402

EXT = Path(__file__).parent.parent / "extension"


@pytest.fixture(scope="module")
def explain():
    sync = pytest.importorskip("playwright.sync_api")
    vals = kit.values(kit.ApplyKit(answers=C.ANSWERS), None)
    data = {"values": vals, "rules": kit.RULES, "never": kit.NEVER, "bank": C.BANK, "ai": False,
            "labels": [{"key": q.id, "label": q.label} for q in kit.APPLY_QUESTIONS
                       if q.id not in kit.ENTRY_ONLY],
            "entries": kit.entries(vals, None)}
    src = (EXT / "inject.js").read_text(encoding="utf-8")
    src = src.replace("export async function", "async function")
    src = src.replace("export function", "function")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser: {exc}")
        pg = b.new_page()
        pg.set_content("<html><body></body></html>")
        pg.add_script_tag(content=src + "\nwindow.fillPage = fillPage;")

        def run(cases):
            qs = [q for q, _ in cases]
            return pg.evaluate("([d, qs]) => fillPage(d, { explain: qs })", [data, qs])

        yield vals, run
        b.close()


def score(vals, cases, out):
    bank = {b["id"]: b["answer"] for b in C.BANK}
    wrong, missed, right = [], [], 0
    for (q, exp), r in zip(cases, out, strict=True):
        want, conf = r["want"], r.get("conf", "")
        if exp is None:
            good = set()
        elif isinstance(exp, str) and exp.startswith("bank:"):
            good = {bank[exp[5:]]}
        elif isinstance(exp, str) and exp.startswith("="):
            good = {exp[1:]}
        else:
            good = {vals.get(k, "") for k in (exp if isinstance(exp, tuple) else (exp,))} - {""}
        if conf == "suggest" or want is None:
            if good and conf != "suggest":
                missed.append(q)
            continue  # a suggestion is never filled by itself
        if want in good:
            right += 1
        else:
            wrong.append((q, want, r.get("key"), r.get("how")))
    should = sum(1 for _, e in cases if e is not None)
    return wrong, missed, right / should


@pytest.mark.parametrize("name,recall", [("CASES", 0.97), ("HOLDOUT", 0.95), ("HOLDOUT2", 0.9)])
def test_no_wrong_fills_and_other_wordings_found(explain, name, recall):
    vals, run = explain
    cases = getattr(C, name)
    wrong, missed, got = score(vals, cases, run(cases))
    assert not wrong, wrong
    assert got >= recall, (got, missed)


def test_someone_elses_details_are_never_yours(explain):
    vals, run = explain
    cases = [("Emergency contact phone number", None), ("Reference's email address", None),
             ("Father's mobile number", None), ("Referrer email", None),
             ("Hiring manager's name", None), ("Phone number", "phone")]
    out = run(cases)
    assert [r["want"] for r in out[:5]] == [None] * 5
    assert out[5]["want"] == vals["phone"]
