"""v6.31: the answers kept with each application say who gave them (autofill, its AI, a guess
or you), can be searched across applications, and AI answers you submitted unchanged are
learned so the next form fills them without asking the AI again."""

import sqlite3

from radar import applications as apps_mod
from tests.test_webapp import client  # noqa: F401 - fixture


def test_who_gave_each_answer(tmp_path):
    con = apps_mod.connect(tmp_path / "apps.db")
    row = apps_mod.record(con, "https://x.com/1", "applied", company="Acme")
    apps_mod.save_answers(con, row["id"], [
        {"q": "Notice period", "a": "Immediate", "how": "radar"},
        {"q": "Why Acme?", "a": "I like what Acme builds.", "how": "ai"},
        {"q": "Hobbies", "a": "Chess", "how": "you"},
        {"q": "City", "a": "Karwar", "how": "something else"}])
    got = {a["question"]: a["how"] for a in apps_mod.answers_for(con, row["id"])}
    assert got == {"Notice period": "radar", "Why Acme?": "ai", "Hobbies": "you", "City": ""}


def test_old_database_gets_the_new_column(tmp_path):
    path = tmp_path / "apps.db"
    old = sqlite3.connect(path)
    old.executescript("""
      CREATE TABLE apps (id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, url TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
      CREATE TABLE answers (id INTEGER PRIMARY KEY, app_id INTEGER NOT NULL, at TEXT NOT NULL,
        page TEXT DEFAULT '', question TEXT NOT NULL, answer TEXT DEFAULT '');
      INSERT INTO apps VALUES (1, 'k', 'https://x.com/1', '2026-12-01', '2026-12-01');
      INSERT INTO answers (app_id, at, question, answer) VALUES (1, '2026-12-01', 'Q', 'A');""")
    old.commit()
    old.close()
    con = apps_mod.connect(path)
    assert apps_mod.answers_for(con, 1) == [
        {"at": "2026-12-01", "page": "", "question": "Q", "answer": "A", "how": ""}]


def test_search_past_answers_and_listing(tmp_path):
    con = apps_mod.connect(tmp_path / "apps.db")
    a = apps_mod.record(con, "https://x.com/1", "applied", company="Acme", title="SDE")
    b = apps_mod.record(con, "https://y.com/2", "applied", company="Zeta", title="Backend")
    apps_mod.save_answers(con, a["id"], [
        {"q": "Why do you want to join us?", "a": "Payments interest me.", "how": "you"},
        {"q": "Notice period", "a": "Immediate"}])
    apps_mod.save_answers(con, b["id"], [
        {"q": "Why do you want to join Zeta?", "a": "Payments interest me.", "how": "ai"},
        {"q": "Why do you want this role", "a": "I enjoy backend work.", "how": "you"}])
    found = apps_mod.search_answers(con, "why join")
    assert {f["answer"] for f in found} == {"Payments interest me."}
    assert {f["company"] for f in found} == {"Acme", "Zeta"}
    assert len(apps_mod.search_answers(con, "why want")) == 3
    assert apps_mod.search_answers(con, "x") == []  # too short: nothing
    # the Applications search also finds an application by what you answered on it
    assert [r["company"] for r in apps_mod.listing(con, q="backend work")] == ["Zeta"]


def test_kept_ai_answers_are_learned(client, tmp_path, monkeypatch):  # noqa: F811
    from webapp import api

    monkeypatch.setattr(api.Paths, "apps_db", tmp_path / "own-apps.db")  # not shared
    (tmp_path / "data").mkdir(exist_ok=True)
    client.post("/api/apply/learn", json={"items": [
        {"question": "Your hobbies", "answer": "Chess and cricket", "source": "typed"}]})
    body = {"url": "https://careers.acme.dev/jobs/7", "company": "Acme Software",
            "title": "Backend Engineer", "confirmed": True, "answers": [
                {"q": "Why do you want to join Acme Software?",
                 "a": "I want to build payment systems at Acme Software as a Backend Engineer.",
                 "how": "ai"},
                {"q": "Notice period", "a": "Immediate", "how": "radar"},
                {"q": "Your hobbies", "a": "Reading tech blogs", "how": "ai"},
                {"q": "Current city", "a": "Karwar", "how": "you"}]}
    r = client.post("/api/apply/track", json=body).json()
    assert r["ok"]
    rows = client.get("/api/apply/learned").json()["rows"]
    kept = [x for x in rows if x["source"] == "kept"]
    assert [x["answer"] for x in kept] == [
        "I want to build payment systems at {company} as a {title}."]
    assert kept[0]["match"] == ["why do you want to join"]  # fits the next company too
    # an AI answer never replaces one you typed yourself
    hob = next(x for x in rows if x["match"] == ["your hobbies"])
    assert hob["answer"] == "Chess and cricket" and hob["source"] == "typed"
    # saved with who gave each answer, and searchable
    ans = client.get(f"/api/applications/{r['app_id']}/answers").json()["answers"]
    assert {a["question"]: a["how"] for a in ans}["Notice period"] == "radar"
    hits = client.get("/api/answers/search", params={"q": "payment systems"}).json()["answers"]
    assert hits and hits[0]["company"] == "Acme Software" and hits[0]["how"] == "ai"
