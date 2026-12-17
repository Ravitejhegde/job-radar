"""Apply kit, resume manager and the extension's API."""

import base64
import re

import pytest
from fastapi.testclient import TestClient

from radar import applykit as k
from webapp import api

PDF = base64.b64encode(b"%PDF-1.4 fake resume").decode()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(api.Paths, "root", tmp_path)
    monkeypatch.setattr(api.Paths, "status", tmp_path / "status.csv")
    monkeypatch.setattr(api.Paths, "profile", tmp_path / "data" / "my_profile.json")
    monkeypatch.setattr(api.Paths, "data", tmp_path / "data")
    return TestClient(api.app)


def key_for(label: str) -> str | None:
    if any(re.search(p, label, re.I) for p in k.NEVER):
        return "NEVER"
    for r in k.RULES:
        if any(re.search(m, label, re.I) for m in r["match"]) and not any(
                re.search(a, label, re.I) for a in r.get("avoid", [])):
            return r["key"]
    return None


@pytest.mark.parametrize("label,key", [
    ("First Name *", "first_name"), ("Last name", "last_name"), ("Email address", "email"),
    ("Mobile Number", "phone"), ("Country code", "phone_code"), ("LinkedIn Profile", "linkedin"),
    ("Current CTC (LPA)", "current_ctc"), ("Expected salary", "expected_ctc"),
    ("Notice period", "notice_period"), ("Are you willing to relocate?", "relocate"),
    ("Will you require visa sponsorship?", "sponsorship"), ("Gender", "gender"),
    ("Year of passing", "pg_year"), ("How did you hear about us?", "source"),
    ("Date of Birth", "dob"), ("Cover Letter", "cover_letter"),
    ("12th percentage", "twelfth_score"), ("Total years of experience", "total_exp"),
    ("I agree to the terms and privacy policy", "NEVER"), ("Aadhaar number", "NEVER"),
    ("Referrer email", None), ("Open source contributions", None),
])
def test_rules(label, key):
    assert key_for(label) == key


def test_values_merge_and_template():
    kit = k.ApplyKit(answers={"first_name": "Ravi", "last_name": "Hegde", "phone": "9876543210"},
                     cover_letter="Hello {company}")
    v = k.values(kit, None)
    assert v["full_name"] == "Ravi Hegde" and v["phone_full"] == "+91 9876543210"
    assert v["cover_letter"] == "Hello {company}"


def test_resumes_and_suggest(tmp_path):
    a = k.add_resume("Backend", "Ravi Backend.pdf", PDF, ["java", "spring"], tmp_path)
    b = k.add_resume("Frontend", "front.docx", PDF, ["react", "javascript"], tmp_path)
    assert a.default and not b.default and (k.resume_dir(tmp_path) / a.filename).exists()
    assert k.suggest_resume("Acme", "We use React and JavaScript", tmp_path)["resume"]["id"] == b.id
    assert k.suggest_resume("Acme", "nothing here", tmp_path)["resume"]["id"] == a.id
    k.remember_resume("Acme Inc", a.id, tmp_path)
    s = k.suggest_resume("acme", "React React", tmp_path)
    assert s["resume"]["id"] == a.id and "before" in s["why"]
    with pytest.raises(ValueError):
        k.add_resume("Bad", "virus.exe", PDF, [], tmp_path)
    with pytest.raises(ValueError):
        k.add_resume("../x", "../../evil.pdf", "not base64!!", [], tmp_path)


def test_api_kit_resumes_fill(client):
    kit = client.get("/api/apply/kit").json()
    assert any(q["id"] == "notice_period" for q in kit["questions"])
    bank = [{"match": ["shift"], "answer": "Yes"}, {"match": [], "answer": "x"}]
    assert client.post("/api/apply/kit", json={"answers": {"first_name": "Ravi"}, "bank": bank,
                                               "cover_letter": "Hi"}).json()["ok"]
    r = client.post("/api/resumes", json={"name": "Backend", "filename": "cv.pdf", "data": PDF,
                                          "keywords": ["java"]}).json()
    fill = client.get("/api/apply/fill").json()
    assert fill["values"]["first_name"] == "Ravi" and len(fill["bank"]) == 1 and fill["rules"]
    assert client.get(f"/api/resumes/{r['id']}/file").content.startswith(b"%PDF")
    s = client.post("/api/resumes/suggest", json={"company": "X", "text": "java"}).json()
    assert s["resume"]["id"] == r["id"]
    assert client.patch(f"/api/resumes/{r['id']}", json={"name": "BE"}).json()["name"] == "BE"
    assert client.delete(f"/api/resumes/{r['id']}").json()["ok"]
    assert client.get("/api/resumes").json()["resumes"] == []
    assert client.post("/api/apply/draft", json={"questions": ["Why us?"]}).status_code == 503


def test_only_local_hosts_and_extension_origin(client):
    assert client.get("/api/meta", headers={"host": "evil.example"}).status_code == 400
    ok = client.get("/api/apply/fill", headers={"origin": "chrome-extension://abcdefghijklmnop"})
    assert ok.headers.get("access-control-allow-origin") == "chrome-extension://abcdefghijklmnop"
    bad = client.get("/api/apply/fill", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
