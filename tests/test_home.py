"""Data home: first-run import, upgrades, backups and restore."""

import base64
import sqlite3

from fastapi.testclient import TestClient

from radar import home
from webapp import api


def _old_app(tmp_path):
    app = tmp_path / "Downloads" / "job-radar-v4" / "job-radar"
    (app / "data" / "resumes").mkdir(parents=True)
    with sqlite3.connect(app / "data" / "jobs.db") as c:
        c.execute("create table t(x)")
        c.execute("insert into t values (42)")
    (app / "data" / "my_profile.json").write_text('{"v": 1}')
    (app / "data" / "resumes" / "cv.pdf").write_bytes(b"%PDF")
    (app / "status.csv").write_text("date,company\n")
    (app / ".env").write_text("OPENROUTER_API_KEY=sk-or-v1-x\n")
    return app


def test_import_migrate_backup_restore(tmp_path, monkeypatch):
    monkeypatch.setattr(home.Path, "home", lambda: tmp_path)
    new_app = tmp_path / "Downloads" / "job-radar-v6" / "job-radar"
    new_app.mkdir(parents=True)
    _old_app(tmp_path)
    base = tmp_path / "JobRadar"
    base.mkdir()
    src = home.import_old(base, new_app)
    assert src.endswith("job-radar") and "v4" in src
    assert (base / "jobs.db").exists() and (base / "resumes" / "cv.pdf").exists()
    assert (base / ".env").exists() and (base / "status.csv").exists()
    assert home.import_old(base, new_app) == ""  # only once
    assert home.migrate(base) == home.SCHEMA
    assert any("before-upgrade" in b["name"] for b in home.backups(base))

    b = home.backup(base, reason="manual")
    import zipfile
    names = zipfile.ZipFile(b).namelist()
    assert "jobs.db" in names and "resumes/cv.pdf" in names and ".env" not in names
    assert home.backup_if_due(base) is None  # just backed up

    (base / "my_profile.json").write_text('{"v": 2}')
    with sqlite3.connect(base / "jobs.db") as c:
        c.execute("delete from t")
    safety = home.restore(base, b.name)
    assert (base / "my_profile.json").read_text() == '{"v": 1}'
    with sqlite3.connect(base / "jobs.db") as c:
        assert c.execute("select x from t").fetchone() == (42,)
    assert safety.exists()


def test_backups_are_trimmed(tmp_path, monkeypatch):
    monkeypatch.setattr(home, "KEEP", 3)
    (tmp_path / "status.csv").write_text("x")
    import time
    for i in range(5):
        home.backup(tmp_path, reason=f"n{i}")
        time.sleep(1.01)
    assert len(home.backups(tmp_path)) == 3


def test_api(tmp_path, monkeypatch):
    for k, v in {"root": tmp_path, "home": tmp_path / "h", "data": tmp_path / "h",
                 "status": tmp_path / "h" / "status.csv"}.items():
        monkeypatch.setattr(api.Paths, k, v)
    (tmp_path / "h").mkdir()
    (tmp_path / "h" / "status.csv").write_text("date\n")
    c = TestClient(api.app)
    name = c.post("/api/data/backup").json()["name"]
    info = c.get("/api/data").json()
    assert info["home"] == str(tmp_path / "h") and info["backups"][0]["name"] == name
    assert c.get(f"/api/data/backups/{name}").content[:2] == b"PK"
    assert c.post("/api/data/restore", json={"name": name}).json()["ok"]
    assert c.post("/api/data/restore", json={"name": "../../etc"}).status_code == 404
    zipped = (tmp_path / "h" / "backups" / name).read_bytes()
    up = c.post("/api/data/upload", json={"filename": "b.zip",
                                          "data": base64.b64encode(zipped).decode()})
    assert up.json()["name"].endswith("uploaded.zip")
    bad = c.post("/api/data/upload",
                 json={"filename": "x", "data": base64.b64encode(b"no").decode()})
    assert bad.status_code == 400
    assert c.post("/api/settings", json={"backup_copy_dir": "/nope/nope"}).status_code == 400
    assert c.post("/api/settings", json={"start_with_windows": False}).json()[
        "start_with_windows"] is False
    r = c.post("/api/ai/key", json={"key": "sk-or-v1-" + "z" * 30, "models": "a/b:free"})
    assert r.json()["ok"] and "sk-or-v1-" in (tmp_path / "h" / ".env").read_text()
    assert c.post("/api/ai/key", json={"key": "bad key"}).status_code == 400
    st = c.get("/api/ai/status").json()
    assert st["key_found"] and st["models"][0] == "a/b:free"


def test_import_skips_empty_new_folder_and_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(home.Path, "home", lambda: tmp_path)
    new_app = tmp_path / "Downloads" / "job-radar-v6.2" / "job-radar"
    new_app.mkdir(parents=True)
    (new_app / "status.csv").write_text("date,company\n")  # template from the zip
    base = tmp_path / "JobRadar"
    base.mkdir()
    home.save_meta(base, {"imported_from": ""})  # an earlier version found nothing
    _old_app(tmp_path)
    src = home.import_old(base, new_app)
    assert "v4" in src and (base / "my_profile.json").exists()
