"""Which company job boards to read.

1. Boards you list in config.yaml win (nothing else is added to those ATSs).
2. Otherwise Job Radar finds boards itself from the names in tools/companies.txt, a few dozen
   names per run, so the first runs stay quick. Results are kept in your data home
   (discovered.yaml); names with no board are tried again after 30 days.
3. official_boards.yaml (shipped with the app) adds big companies' own career sites
   (Workday sites, amazon.jobs) that cannot be guessed from a name.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

from radar.config import AtsCompanies, Board, Config

PER_RUN = 40
RETRY_DAYS = 30
OFFICIAL = Path(__file__).resolve().parent.parent / "official_boards.yaml"


def _read_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    names = [ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines()]
    return list(dict.fromkeys(n for n in names if n))


def _seed_from_old_cache(cache: Path) -> dict[str, dict]:
    """Older versions wrote only discovered.yaml: keep what it found."""
    state: dict[str, dict] = {}
    if not cache.exists():
        return state
    data = yaml.safe_load(cache.read_text(encoding="utf-8")) or {}
    now = datetime.now(UTC).isoformat()
    for ats, boards in (data.get("companies") or {}).items():
        for b in boards or []:
            b = {"slug": b} if isinstance(b, str) else b
            name = b.get("name") or b["slug"]
            state.setdefault(name, {"at": now, "hits": []})["hits"].append([ats, b["slug"], 0])
    return state


def discover_some(companies_file: Path, out: Path, per_run: int | None = None,
                  discover=None) -> dict[str, dict]:  # noqa: ANN001
    """Probe the next batch of company names; returns the whole saved state."""
    state_path = out / "discovered_names.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = _seed_from_old_cache(out / "discovered.yaml")
    names = _read_names(companies_file)
    now = datetime.now(UTC)
    stale = (now - timedelta(days=RETRY_DAYS)).isoformat()
    todo = [n for n in names if n not in state
            or (not state[n]["hits"] and state[n]["at"] < stale)][:per_run or PER_RUN]
    if todo:
        if discover is None:
            from tools.discover_ats import discover
        found = asyncio.run(discover(todo))
        if len(todo) >= 5 and not any(found.get(n) for n in todo):
            return state  # nothing at all found: most likely offline, try these again next run
        for n in todo:
            state[n] = {"at": now.isoformat(), "hits": [list(h) for h in found.get(n, [])]}
        out.mkdir(parents=True, exist_ok=True)
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
        tmp.replace(state_path)
        from tools.discover_ats import to_yaml

        (out / "discovered.yaml").write_text(
            to_yaml({n: [tuple(h) for h in v["hits"]] for n, v in state.items()}) + "\n",
            encoding="utf-8")
    return state


def official_boards(path: Path = OFFICIAL) -> AtsCompanies:
    if not path.exists():
        return AtsCompanies()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return AtsCompanies.model_validate(data.get("companies") or {})


def ensure_boards(cfg: Config, out: Path, companies_file: Path, discover=None,  # noqa: ANN001
                  official: Path = OFFICIAL) -> Config:
    have = cfg.companies
    boards: dict[str, list[Board]] = {f: list(getattr(have, f)) for f in type(have).model_fields}
    if not have.count():
        state = discover_some(companies_file, out, discover=discover)
        seen: set[tuple[str, str]] = set()
        for name, v in state.items():
            for ats, slug, _n in v["hits"]:
                if ats in boards and (ats, slug) not in seen:
                    seen.add((ats, slug))
                    boards[ats].append(Board(slug=slug, name=name))
    # Boards seen in posts, or found by the Brave search (found_boards.json in your data home)
    try:
        from radar.fetch import found_boards_file

        extra = json.loads(found_boards_file().read_text(encoding="utf-8"))
    except (OSError, ValueError, ImportError):
        extra = {}
    for ats, slugs in (extra or {}).items():
        if ats in boards and not getattr(have, ats):
            known = {b.slug.lower() for b in boards[ats]}
            boards[ats] += [Board(slug=s, name=n) for s, n in slugs.items()
                            if s.lower() not in known]
    off = official_boards(official)
    for f in type(off).model_fields:
        if not getattr(have, f):  # your own list for this ATS wins
            known = {b.slug.lower() for b in boards[f]}
            boards[f] += [b for b in getattr(off, f) if b.slug.lower() not in known]
    return cfg.model_copy(update={"companies": AtsCompanies.model_validate(
        {k: [b.model_dump() for b in v] for k, v in boards.items()})})


def pending(companies_file: Path, out: Path) -> int:
    """How many company names have not been looked up yet."""
    try:
        state = json.loads((out / "discovered_names.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    return sum(1 for n in _read_names(companies_file) if n not in state)
