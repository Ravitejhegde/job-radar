"""Apply from the app: intents the extension asks about, and answers learned from forms."""

from tests.test_webapp import client  # noqa: F401
from webapp import api


def test_intent_flow(client):  # noqa: F811
    api.INTENTS.clear()
    none = client.get("/api/apply/intent", params={"url": "https://x.com/a"}).json()
    assert none["intent"] is None
    r = client.post("/api/apply/intent", json={"url": "https://boards.greenhouse.io/acme/jobs/1",
                                               "company": "Acme", "title": "Dev"}).json()
    assert r["ok"] and r["extension"]  # the GET above counts as the extension being seen
    # redirect to the company's own site right after the click: still matched, then bound
    hit = client.get("/api/apply/intent", params={
        "url": "https://careers.acme.com/apply?id=1", "version": "1.2.0"}).json()
    assert hit["intent"]["company"] == "Acme"
    # next step of the same form (same host) keeps filling
    assert client.get("/api/apply/intent",
                      params={"url": "https://careers.acme.com/apply/step2"}).json()["intent"]
    # an unrelated site later: not touched
    assert client.get("/api/apply/intent",
                      params={"url": "https://news.example.org/"}).json()["intent"] is None
    assert client.get("/api/apply/extension").json()["version"] == "1.2.0"


def test_learn(client):  # noqa: F811
    items = [{"question": "Why do you want to join us? *", "answer": "I like the product."},
             {"question": "Aadhaar number", "answer": "1234 5678 9012"},
             {"question": "I agree to the terms", "answer": "yes"},
             {"question": "Alternate mobile", "answer": "+91 98765 43210"},
             {"question": "Preferred shift", "answer": "Day"}]
    assert client.post("/api/apply/learn", json={"items": items}).json() == {"added": 2,
                                                                              "updated": 0}
    r = client.post("/api/apply/learn", json={"items": [
        {"question": "preferred shift", "answer": "Night"}]}).json()
    assert r == {"added": 0, "updated": 1}
    bank = client.get("/api/apply/kit").json()["bank"]
    assert any(b["match"] == ["preferred shift"] and b["answer"] == "Night" for b in bank)
    assert not any("aadhaar" in b["match"][0] for b in bank)


def test_learning_v2(client):  # noqa: F811
    r = client.post("/api/apply/learn", json={"items": [
        {"question": "Notice Period", "answer": "15 Days", "site": "www.ada.darwinbox.com",
         "field": "np_1", "kind": "combo", "source": "corrected"},
        {"question": "PAN", "answer": "ABCDE1234F", "source": "typed"},
        {"question": "Hobbies", "answer": "Chess", "source": "typed"}]}).json()
    assert r == {"added": 2, "updated": 0}
    rows = client.get("/api/apply/learned").json()["rows"]
    corr = next(b for b in rows if b["source"] == "corrected")
    assert corr["site"] == "ada.darwinbox.com" and corr["field"] == "np_1"
    hob = next(b for b in rows if b["match"] == ["hobbies"])
    assert hob["site"] == "" and hob["id"]
    # same field on the same site, different wording: updates, not duplicates
    r = client.post("/api/apply/learn", json={"items": [
        {"question": "Notice period (days)", "answer": "30 Days", "site": "ada.darwinbox.com",
         "field": "np_1", "kind": "combo", "source": "corrected"}]}).json()
    assert r == {"added": 0, "updated": 1}
    client.post("/api/apply/used", json={"ids": [hob["id"]]})
    hob = next(b for b in client.get("/api/apply/learned").json()["rows"]
               if b["id"] == hob["id"])
    assert hob["uses"] == 1 and hob["last_used"]
    # saving the Apply kit keeps the learned answers
    client.post("/api/apply/kit", json={"answers": {"notice_period": "Immediate"}})
    assert len(client.get("/api/apply/learned").json()["rows"]) == len(rows)
    e = client.patch(f"/api/apply/learned/{hob['id']}", json={"answer": "Chess, cricket"}).json()
    assert e["answer"] == "Chess, cricket"
    m = client.post("/api/apply/learned", json={"match": ["Favourite language"],
                                                "answer": "Python"}).json()
    assert m["source"] == "manual"
    client.delete(f"/api/apply/learned/{m['id']}")
    assert all(b["id"] != m["id"] for b in client.get("/api/apply/learned").json()["rows"])
    assert any(x["key"] == "notice_period" for x in client.get("/api/apply/fill").json()["labels"])
