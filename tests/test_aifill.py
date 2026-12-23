"""The app's AI step for questions autofill left empty (radar/aifill.py): what the AI may see,
and which of its answers are kept. The AI itself is played by a stub here."""

import json

import pytest

from radar import ai, aifill
from radar import applykit as kit

ANSWERS = {"first_name": "Ravi", "email": "ravi.test@example.com", "phone": "9876543210",
           "city": "Karwar", "pg_year": "2025", "tenth_year": "2018", "expected_ctc": "6",
           "skills_line": "python, java, mysql"}


@pytest.fixture()
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBRADAR_HOME", str(tmp_path))
    k = kit.ApplyKit(answers=ANSWERS, bank=[kit.BankItem(
        id="tongue", match=["mother tongue"], answer="Kannada", source="typed")])
    return k, kit.values(k, None)


def q(i, text, kind="text", options=(), mx=0):
    return {"id": f"q{i}", "q": text, "kind": kind, "options": list(options), "max": mx}


def check(setup, question, **ans):
    k, vals = setup
    return aifill.check(question, aifill.AIAnswer(id=question["id"], **ans), k, vals, "")


def test_same_gives_your_own_answer(setup):
    assert check(setup, q(0, "Your hometown"), how="same", known="k:city")["answer"] == "Karwar"
    got = check(setup, q(1, "Native language"), how="same", known="b:tongue")
    assert got["answer"] == "Kannada" and got["from"] == "mother tongue"


def test_same_is_refused_when_it_would_be_wrong(setup):
    # another person's details never get yours
    assert check(setup, q(0, "Father's email"), how="same", known="k:email") is None
    # 10th / 12th / UG / PG are never mixed
    assert check(setup, q(1, "Year of passing 10th"), how="same", known="k:pg_year") is None
    tenth = check(setup, q(2, "Year of passing 10th"), how="same", known="k:tenth_year")
    assert tenth["answer"] == "2018"
    # an alternate email is not your main email; an unknown id is nothing
    assert check(setup, q(3, "Alternate email"), how="same", known="k:email") is None
    assert check(setup, q(4, "Hobbies"), how="same", known="k:nope") is None


def test_pick_only_from_the_options_and_never_for_facts(setup):
    opts = ["Java", "Python", "Go"]
    got = check(setup, q(0, "Which language do you enjoy most?", "select", opts), how="pick",
                options=["python"])
    assert got["answer"] == "Python"
    assert check(setup, q(1, "Which language?", "select", opts), how="pick",
                 options=["Rust"]) is None
    both = check(setup, q(2, "Which have you used?", "checkbox", opts), how="pick",
                 options=["Java", "Python"])
    assert both["answer"] == "Java, Python"
    # facts about you are never picked by the AI
    assert check(setup, q(3, "Gender", "radio", ["Male", "Female"]), how="pick",
                 options=["Male"]) is None
    assert check(setup, q(4, "Expected CTC", "select", ["3-5 LPA", "5-8 LPA"]), how="pick",
                 options=["5-8 LPA"]) is None


def test_write_only_for_open_questions_and_only_clean_text(setup):
    long_q = q(0, "Tell us about a project you are proud of", "long")
    text = "I built a job tracker in Python with tests and a small React front end."
    assert check(setup, long_q, how="write", text=text)["answer"] == text
    # placeholders, invented contact details and links are refused
    for bad in ("I am [Your Name] and I love coding at your company.",
                "Write to me at someone@example.com any time you like.",
                "See my work at https://example.com/portfolio for details."):
        assert check(setup, long_q, how="write", text=bad) is None
    # a short box for a fact is never written by the AI
    assert check(setup, q(1, "Current company"), how="write", text="Acme Software Pvt Ltd") is None
    assert check(setup, q(2, "Why do you want to join us?"), how="write",
                 text="I like building payment software and I want to learn from your team.")
    # a box with a length limit gets a shorter answer, cut at a sentence
    capped = check(setup, q(3, "Describe yourself", "long", mx=60), how="write",
                   text="I am a fresher who loves Python. I build small tools. I learn fast.")
    assert len(capped["answer"]) <= 60 and capped["answer"].endswith(".")


def test_unknown_and_other_people_stay_empty(setup):
    assert check(setup, q(0, "Notice period"), how="unknown") is None
    assert check(setup, q(1, "Describe your father's job", "long"), how="write",
                 text="My father works as a teacher in a government school.") is None


def test_the_ai_never_sees_your_answers(setup, monkeypatch):
    k, vals = setup
    seen = {}

    def fake_chat(system, user, schema, **kw):
        seen["user"] = user
        return {"answers": [{"id": "q0", "how": "same", "known": "k:city"},
                            {"id": "q1", "how": "write",
                             "text": "I enjoy building APIs in Python and I want to grow here."}]}

    monkeypatch.setattr(ai, "api_key", lambda: "test-key")
    monkeypatch.setattr(ai, "chat_json", fake_chat)
    out = aifill.answer([q(0, "Hometown"), q(1, "Why this role?", "long")], "Example Co",
                        "Software Engineer", "Mail jobs@example.com or call +91 98765 43210. "
                        "We use Python.", "", k, vals, None)
    assert [a["answer"] for a in out["answers"]] == [
        "Karwar", "I enjoy building APIs in Python and I want to grow here."]
    payload = json.loads(seen["user"])
    dump = json.dumps(payload)
    for private in ("Karwar", "ravi.test@example.com", "9876543210", "Ravi", "2025"):
        assert private not in dump
    assert "jobs@example.com" not in dump and "98765" not in dump  # page text is scrubbed
    assert {"id": "k:city", "q": next(x.label for x in kit.APPLY_QUESTIONS if x.id == "city")} \
        in payload["known"]
    assert "python" in payload["candidate"]["skills"]


def test_daily_limit(setup, monkeypatch):
    k, vals = setup
    monkeypatch.setattr(aifill.quota, "remaining", lambda name, per_day: 0)
    with pytest.raises(ai.AIUnavailable):
        aifill.answer([q(0, "Why this role?", "long")], "", "", "", "", k, vals, None)


def test_endpoint_says_why_when_ai_is_off(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from radar import home as home_mod
    from webapp import api

    monkeypatch.setattr(api.Paths, "home", tmp_path)
    monkeypatch.setattr(api.Paths, "data", tmp_path)
    monkeypatch.setattr(api.Paths, "profile", tmp_path / "my_profile.json")
    monkeypatch.setattr(api, "_env", lambda: None)
    c = TestClient(api.app)
    body = {"questions": [q(0, "Why this role?", "long")], "company": "X", "title": "Y"}
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    assert "no OpenRouter key" in c.post("/api/apply/ai-fill", json=body).json()["error"]
    assert c.get("/api/apply/fill").json()["ai"] is False
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    home_mod.save_settings(tmp_path, {"apply_ai": False})
    assert "turned off in Settings" in c.post("/api/apply/ai-fill", json=body).json()["error"]
    assert c.get("/api/apply/fill").json()["ai"] is False
