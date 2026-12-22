"""Read your .env file the forgiving way, and explain what is wrong when the AI key is not found.

Handles the usual Windows mistakes: the file saved as `.env.txt`, Notepad's BOM, PowerShell's
UTF-16 (`echo ... > .env`), quotes, spaces around `=`, `set` / `$env:` / `export` prefixes, a
lowercase or slightly wrong key name, and the .env sitting one folder up.
The key itself is never printed: only a masked hint like `sk-or-v1-…a1b2`.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

KEY = "OPENROUTER_API_KEY"
ALIASES = {"OPENROUTER_KEY", "OPEN_ROUTER_API_KEY", "OPENROUTERAPIKEY", "OPENROUTER_API",
           "OPENROUTER_APIKEY", "OPENROUTER_TOKEN", "OPENROUTER"}
MODEL_KEY = "OPENROUTER_MODELS"
MODEL_ALIASES = {"OPENROUTER_MODEL", "MODEL", "MODELS", "AI_MODEL", "OPENROUTER_MODEL_ID",
                 "LLM_MODEL"}
NAMES = (".env", ".env.txt", "env", "env.txt", ".env.env", ".env.example.txt")


@dataclass
class EnvRead:
    path: Path | None = None
    encoding: str = ""
    values: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def candidates(root: Path, data_home: Path | None = None) -> list[Path]:
    out = [root / n for n in NAMES]
    if data_home:
        out.append(data_home / ".env")  # survives app updates
    out += [root.parent / ".env", root.parent / ".env.txt"]  # zip unpacked one level too deep
    return out


def _decode(raw: bytes) -> tuple[str, str]:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")) or (len(raw) > 3 and raw[1:2] == b"\x00"):
        return raw.decode("utf-16"), "UTF-16 (PowerShell 'echo > .env' makes this)"
    try:
        enc = "UTF-8 with BOM (Notepad)" if raw.startswith(b"\xef\xbb\xbf") else "UTF-8"
        return raw.decode("utf-8-sig"), enc
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "Windows-1252"


_PREFIX = re.compile(r"^\s*(export\s+|set\s+|\$env:)", re.I)


def read_file(path: Path) -> EnvRead:
    r = EnvRead(path=path)
    text, r.encoding = _decode(path.read_bytes())
    if r.encoding.startswith("UTF-16"):
        r.problems.append("The file is saved as UTF-16; it was read anyway.")
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = _PREFIX.sub("", line)
        if "=" not in line and ":" in line and not line.lower().startswith("http"):
            r.problems.append(f"Line {n} uses ':' instead of '='; read anyway.")
            line = line.replace(":", "=", 1)
        if "=" not in line:
            if line.startswith("sk-or-"):
                r.values.setdefault(KEY, line)
                r.problems.append(f"Line {n} is only the key; it should be {KEY}=your-key.")
            continue
        name, _, value = line.partition("=")
        raw_name, raw_value = name, value
        name = name.strip().strip('"').upper().replace("-", "_").replace(" ", "_")
        value = value.strip().rstrip(";").strip().strip('"').strip("'").strip()
        if name != raw_name.strip():
            r.problems.append(f"Line {n}: name written as '{raw_name.strip()}'; read as {name}.")
        if raw_value != raw_value.strip() or raw_name != raw_name.rstrip():
            r.problems.append(f"Line {n}: spaces around '='; ignored.")
        if raw_value.strip()[:1] in "\"'":
            r.problems.append(f"Line {n}: quotes around the value; ignored.")
        if name in ALIASES or (name != KEY and value.startswith("sk-or-")):
            r.problems.append(f"Line {n}: '{name}' should be {KEY}; used anyway.")
            name = KEY
        if name in MODEL_ALIASES:
            r.problems.append(f"Line {n}: '{name}' should be {MODEL_KEY}; used anyway.")
            name = MODEL_KEY
        if value:
            r.values[name] = value
    return r


def load(root: Path, override: bool = True, data_home: Path | None = None) -> EnvRead:
    """Read every .env-like file found (the first one wins per setting) into os.environ.

    The file that holds the key is reported. override=True lets an edited .env take effect
    without restarting the app.
    """
    found = [read_file(p) for p in candidates(root, data_home) if p.is_file()]
    if not found:
        return EnvRead(problems=[f"No .env file in {root}. Paste your key in Settings instead."])
    merged: dict[str, str] = {}
    for r in reversed(found):
        merged.update(r.values)
    for k, v in merged.items():
        if override or not os.environ.get(k):
            os.environ[k] = v
    main = next((r for r in found if KEY in r.values), found[0])
    out = EnvRead(path=main.path, encoding=main.encoding, values=merged,
                  problems=list(main.problems))
    p = main.path
    if p and p.name != ".env" and p.parent == root:
        out.problems.append(f"Using '{p.name}' in {p.parent}. Rename it to '.env' "
                            "inside the job-radar folder.")
    return out


def mask(key: str) -> str:
    return f"{key[:9]}…{key[-4:]}" if len(key) > 16 else "(too short)"


def save_key(data_home: Path, key: str, models: str | None = None) -> Path:
    """Write the key (and models) into the data home .env, keeping its other lines."""
    key = key.strip().strip('"').strip("'")
    if not key.startswith("sk-or-") or re.search(r"\s", key):
        raise ValueError("An OpenRouter key starts with sk-or- and has no spaces.")
    path = data_home / ".env"
    lines = read_file(path).values if path.is_file() else {}
    lines[KEY] = key
    if models is not None:
        if models.strip():
            lines[MODEL_KEY] = models.strip()
        else:
            lines.pop(MODEL_KEY, None)
    path.write_text("".join(f"{k}={v}\n" for k, v in lines.items()), encoding="utf-8")
    os.environ[KEY] = key
    if models is not None:
        os.environ[MODEL_KEY] = models.strip()
    return path


MAIL_SLOTS = 4  # how many mailboxes Job Radar can read (slot 1 has no number suffix)
MAIL_KEYS = tuple(k + ("" if n == 1 else f"_{n}") for n in range(1, MAIL_SLOTS + 1)
                  for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"))
SOURCE_KEYS = ("BRAVE_API_KEY", "RAPIDAPI_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", *MAIL_KEYS)


def save_values(data_home: Path, values: dict[str, str]) -> Path:
    """Write job-source keys into the data home .env, keeping its other lines. An empty value
    removes that line."""
    path = data_home / ".env"
    lines = read_file(path).values if path.is_file() else {}
    for k, v in values.items():
        if k not in SOURCE_KEYS:
            raise ValueError(f"unknown setting {k}")
        v = (v or "").strip().strip('"').strip("'")
        if k.startswith("GMAIL_APP_PASSWORD"):
            v = v.replace(" ", "")
        if re.search(r"\s", v):
            raise ValueError(f"{k} must not contain spaces or line breaks")
        if v:
            lines[k] = v
            os.environ[k] = v
        else:
            lines.pop(k, None)
            os.environ.pop(k, None)
    path.write_text("".join(f"{k}={v}\n" for k, v in lines.items()), encoding="utf-8")
    return path


def diagnose(root: Path, data_home: Path | None = None) -> dict[str, object]:
    before = os.environ.get(KEY, "")
    r = load(root, data_home=data_home)
    key = os.environ.get(KEY, "").strip()
    problems = list(r.problems)
    if key and not key.startswith("sk-or-"):
        problems.append("The key does not start with 'sk-or-'. Copy it again from "
                        "openrouter.ai → Keys.")
    if key and re.search(r"\s", key):
        problems.append("The key contains a space or line break.")
    if not key:
        problems.append(f"No {KEY} line found. Add one line: {KEY}=sk-or-v1-...")
    hidden = [p for p in candidates(root, data_home) if p.is_file() and p != r.path]
    return {
        "root": str(root),
        "file": str(r.path) if r.path else "",
        "encoding": r.encoding,
        "checked": [{"path": str(p), "exists": p.is_file()}
                    for p in candidates(root, data_home)],
        "other_files": [str(p) for p in hidden],
        "names": sorted(r.values),
        "key_found": bool(key),
        "key_hint": mask(key) if key else "",
        "from_windows_env": bool(before) and not r.values.get(KEY),
        "problems": problems,
    }
