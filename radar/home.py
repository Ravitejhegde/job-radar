"""Your data home: one folder outside the app, so installing a new version never touches it.

Windows: %LOCALAPPDATA%\\JobRadar      Linux/macOS: ~/.local/share/jobradar
Override with the JOBRADAR_HOME environment variable.

    JobRadar/
      .env                 your keys (never put in backups)
      jobs.db  govt.db     jobs and government notices
      status.csv           your applications
      my_profile.json  apply_kit.json  settings.json  meta.json
      resumes/             your resume files
      backups/             daily zip backups, last 30 kept

On first start the app imports your data from the old app folder (or an older unzipped
version in Downloads), once.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA = 1  # bump with a migration in MIGRATIONS when the data layout changes
KEEP = 30
FILES = ("status.csv", "my_profile.json", "apply_kit.json", "settings.json", "meta.json",
         "drives.json", "announced.json", "announced_marks.json")
DBS = ("jobs.db", "govt.db", "apps.db", "inbox.db")


def home() -> Path:
    env = os.environ.get("JOBRADAR_HOME", "").strip()
    if env:
        p = Path(env)
    elif os.name == "nt":
        p = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "JobRadar"
    else:
        p = Path.home() / ".local" / "share" / "jobradar"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- settings and meta


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)  # atomic: a crash never leaves half a file


def settings(base: Path) -> dict:
    return {"backup_copy_dir": "", "start_with_windows": True, "fetch_every_minutes": 60,
            "govt_every_hours": 6, "inbox_every_minutes": 60, "inbox_ai": True, "apply_ai": True,
            "notify": True, **_read_json(base / "settings.json")}


def save_settings(base: Path, changes: dict) -> dict:
    s = settings(base)
    s.update(changes)
    _write_json(base / "settings.json", s)
    return s


def meta(base: Path) -> dict:
    return _read_json(base / "meta.json")


def save_meta(base: Path, changes: dict) -> None:
    _write_json(base / "meta.json", {**meta(base), **changes})


# ---------------------------------------------------------------- first-run import


def _has_data(folder: Path) -> bool:
    """Real user data: a profile, jobs or Apply kit, or a status.csv with applications in it."""
    data = folder / "data"
    if any((data / n).is_file() for n in ("my_profile.json", "jobs.db", "apply_kit.json")):
        return True
    st = folder / "status.csv"
    try:
        return st.is_file() and len(st.read_text(encoding="utf-8").strip().splitlines()) > 1
    except OSError:
        return False


def old_installs(app_root: Path) -> list[Path]:
    """App folders that may hold your old data, newest first."""
    seen: list[Path] = []
    pool = [app_root]
    for base in (Path.home() / "Downloads", Path.home() / "Desktop", Path.home(),
                 Path.home() / "Documents"):
        if base.is_dir():
            pool += [p for p in base.glob("job-radar*") if p.is_dir()]
            pool += [p for p in base.glob("job-radar*/job-radar") if p.is_dir()]
    for p in pool:
        p = p.resolve()
        if p not in seen and _has_data(p):
            seen.append(p)

    def newest(p: Path) -> float:
        files = [f for f in (p / "data").glob("*") if f.is_file()] + [p / "status.csv"]
        return max((f.stat().st_mtime for f in files if f.exists()), default=0)

    return sorted(seen, key=newest, reverse=True)


def _has_rows(path: Path) -> bool:
    try:
        return len(path.read_text(encoding="utf-8").strip().splitlines()) > 1
    except OSError:
        return False


def import_old(base: Path, app_root: Path) -> str:
    """Copy data from the newest old app folder into the data home. Runs once."""
    m = meta(base)
    mine = any((base / n).exists() for n in ("my_profile.json", "jobs.db", "apply_kit.json"))
    if m.get("imported_from") is not None and (mine or m.get("imported_from")):
        return ""  # done before (an earlier version may have found nothing: then retry)
    found = old_installs(app_root)
    src = found[0] if found else None
    if src:
        data = src / "data"
        for name in ("jobs.db", "govt.db", "my_profile.json", "apply_kit.json"):
            if (data / name).is_file() and not (base / name).exists():
                shutil.copy2(data / name, base / name)
        if (data / "resumes").is_dir() and not (base / "resumes").exists():
            shutil.copytree(data / "resumes", base / "resumes")
        if (src / "status.csv").is_file() and not _has_rows(base / "status.csv"):
            shutil.copy2(src / "status.csv", base / "status.csv")
        for env in (src / ".env", src / ".env.txt"):
            if env.is_file() and not (base / ".env").exists():
                shutil.copy2(env, base / ".env")
    m.update(imported_from=str(src) if src else "", imported_at=_now())
    _write_json(base / "meta.json", m)
    return str(src) if src else ""


# ---------------------------------------------------------------- upgrades


def _m1(base: Path) -> None:
    (base / "resumes").mkdir(exist_ok=True)
    (base / "backups").mkdir(exist_ok=True)


MIGRATIONS = {1: _m1}


def migrate(base: Path) -> int:
    m = meta(base)
    v = int(m.get("schema", 0))
    if v < SCHEMA and any((base / n).exists() for n in FILES + DBS):
        backup(base, reason=f"before-upgrade-{v}-to-{SCHEMA}")
    while v < SCHEMA:
        v += 1
        MIGRATIONS[v](base)
        m["schema"] = v
        _write_json(base / "meta.json", m)
    return v


def prepare(app_root: Path, base: Path | None = None) -> Path:
    """Call at start: data home exists, old data imported once, schema current."""
    base = base or home()
    import_old(base, app_root)
    migrate(base)
    return base


# ---------------------------------------------------------------- backups


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def backups(base: Path) -> list[dict]:
    d = base / "backups"
    if not d.is_dir():
        return []
    out = [{"name": p.name, "size": p.stat().st_size,
            "time": datetime.fromtimestamp(p.stat().st_mtime, UTC).isoformat(timespec="seconds")}
           for p in d.glob("jobradar-*.zip")]
    return sorted(out, key=lambda b: b["name"], reverse=True)


def backup(base: Path, reason: str = "daily") -> Path:
    """Zip everything except .env. Databases are copied with SQLite's online backup."""
    d = base / "backups"
    d.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = "".join(c for c in reason if c.isalnum() or c in "-_")[:40]
    target = d / f"jobradar-{stamp}-{safe}.zip"
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(
            target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in DBS:
            src = base / name
            if src.is_file():
                copy = Path(tmp) / name
                # closing(): on Windows an open connection would lock the temp file
                with contextlib.closing(sqlite3.connect(src)) as a, \
                        contextlib.closing(sqlite3.connect(copy)) as b:
                    a.backup(b)
                z.write(copy, name)
        for name in FILES:
            if (base / name).is_file():
                z.write(base / name, name)
        for f in sorted((base / "resumes").glob("*")) if (base / "resumes").is_dir() else []:
            if f.is_file():
                z.write(f, f"resumes/{f.name}")
    for old in backups(base)[KEEP:]:
        (d / old["name"]).unlink(missing_ok=True)
    m = meta(base)
    m["last_backup"] = _now()
    _write_json(base / "meta.json", m)
    copy_dir = settings(base).get("backup_copy_dir", "")
    if copy_dir and Path(copy_dir).is_dir():
        with contextlib.suppress(OSError):  # a cloud folder may be offline
            shutil.copy2(target, Path(copy_dir) / target.name)
    return target


def backup_if_due(base: Path, every: timedelta = timedelta(hours=24)) -> Path | None:
    last = meta(base).get("last_backup")
    if last:
        try:
            if datetime.now(UTC) - datetime.fromisoformat(last) < every:
                return None
        except ValueError:
            pass
    return backup(base)


def restore(base: Path, name: str) -> Path:
    """Put a backup back. Your current data is backed up first, so this can be undone."""
    src = base / "backups" / Path(name).name
    if not src.is_file():
        raise FileNotFoundError(name)
    safety = backup(base, reason="before-restore")
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            target = (base / info.filename).resolve()
            if base.resolve() not in target.parents or info.filename.startswith(".env"):
                continue  # ignore anything that would land outside the data home
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix == ".db":  # stale WAL files would not match the restored database
                for extra in (target.with_name(target.name + "-wal"),
                              target.with_name(target.name + "-shm")):
                    with contextlib.suppress(OSError):
                        extra.unlink()
            with z.open(info) as fsrc, open(target, "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst)
    return safety


def add_backup_file(base: Path, filename: str, data: bytes) -> str:
    """Save an uploaded backup zip into backups/ so it can be restored."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
    except zipfile.BadZipFile as exc:
        raise ValueError("Not a zip file") from exc
    if not names & set(FILES + DBS):
        raise ValueError("This zip is not a Job Radar backup")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"jobradar-{stamp}-uploaded.zip"
    (base / "backups").mkdir(exist_ok=True)
    (base / "backups" / name).write_bytes(data)
    return name
