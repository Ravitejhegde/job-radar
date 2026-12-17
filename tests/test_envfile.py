"""Forgiving .env reading and the AI self-test."""

import httpx
import pytest

from radar import ai, envfile

KEY = "sk-or-v1-" + "a" * 40 + "b1c2"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


@pytest.mark.parametrize("content,encoding", [
    (f"OPENROUTER_API_KEY={KEY}\n", "utf-8"),
    (f"OPENROUTER_API_KEY={KEY}\n", "utf-8-sig"),
    (f"OPENROUTER_API_KEY={KEY}\r\n", "utf-16"),
    (f'OPENROUTER_API_KEY = "{KEY}"\n', "utf-8"),
    (f"openrouter_api_key={KEY}\n", "utf-8"),
    (f"$env:OPENROUTER_API_KEY='{KEY}';\n", "utf-8"),
    (f"set OPENROUTER_API_KEY={KEY}\n", "utf-8"),
    (f"OPENROUTER_KEY={KEY}\n", "utf-8"),
    (f"{KEY}\n", "utf-8"),
])
def test_reads_common_mistakes(tmp_path, content, encoding):
    (tmp_path / ".env").write_bytes(content.encode(encoding))
    d = envfile.diagnose(tmp_path)
    assert d["key_found"] and d["key_hint"] == "sk-or-v1-…b1c2"
    assert KEY not in str(d)


def test_env_txt_and_parent_folder(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / ".env.txt").write_text(f"OPENROUTER_API_KEY={KEY}")
    d = envfile.diagnose(tmp_path / "app")
    assert d["key_found"] and any(".env.txt" in p for p in d["problems"])
    (tmp_path / "app" / ".env.txt").unlink()
    (tmp_path / ".env").write_text(f"OPENROUTER_API_KEY={KEY}")
    assert envfile.diagnose(tmp_path / "app")["key_found"]


def test_missing_and_edited(tmp_path):
    d = envfile.diagnose(tmp_path)
    assert not d["key_found"] and any("No .env" in p for p in d["problems"])
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=wrong-key-1234567890")
    d = envfile.diagnose(tmp_path)
    assert any("sk-or-" in p for p in d["problems"])
    (tmp_path / ".env").write_text(f"OPENROUTER_API_KEY={KEY}")
    assert envfile.diagnose(tmp_path)["key_hint"].endswith("b1c2")  # edit seen without restart


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_self_test(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)

    def ok(req):
        if req.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {"is_free_tier": True,
                                  "free_model_daily_requests": {"remaining": 49, "limit": 50}}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    r = ai.self_test(_client(ok))
    assert r["ok"] and r["key"]["free_left_today"] == 49
    r = ai.self_test(_client(lambda req: httpx.Response(401, json={})))
    assert not r["ok"] and r["step"] == "key"

    def no_model(req):
        if req.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        return httpx.Response(429, json={"error": "rate"})

    assert ai.self_test(_client(no_model))["step"] == "model"


def test_model_names_and_odd_key_names(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_MODELS", raising=False)
    (tmp_path / ".env").write_text(f"API_KEY={KEY}\nOPENROUTER_MODEL=deepseek/deepseek-chat:free\n")
    d = envfile.diagnose(tmp_path)
    assert d["key_found"]
    assert ai.models()[0] == "deepseek/deepseek-chat:free" and ai.DEFAULT_MODELS[0] in ai.models()
    (tmp_path / ".env").write_text(f"OPENROUTER_API_KEY: {KEY}\n")
    assert envfile.diagnose(tmp_path)["key_found"]


def test_empty_app_env_does_not_hide_saved_key(tmp_path):
    app, data = tmp_path / "app", tmp_path / "data"
    app.mkdir()
    data.mkdir()
    (app / ".env").write_text("OPENROUTER_API_KEY=\nGMAIL_ADDRESS=a@b.c\n")
    envfile.save_key(data, KEY)
    d = envfile.diagnose(app, data_home=data)
    assert d["key_found"] and d["file"] == str(data / ".env")
