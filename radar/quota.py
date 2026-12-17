"""Daily call budgets for sources with a free-plan limit (JSearch, Adzuna).

The app fetches every hour, so a per-run cap alone would use up a monthly free plan in a day.
Calls are counted per day in quota.json in your data home.
"""

from __future__ import annotations

import json
from datetime import date

from radar.home import home


def _path():  # noqa: ANN202
    return home() / "quota.json"


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if data.get("day") == date.today().isoformat() else {}


def remaining(name: str, per_day: int) -> int:
    return max(0, per_day - int(_read().get(name, 0)))


def spend(name: str, calls: int) -> None:
    if calls <= 0:
        return
    data = _read() or {}
    data["day"] = date.today().isoformat()
    data[name] = int(data.get(name, 0)) + calls
    try:
        _path().write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass
