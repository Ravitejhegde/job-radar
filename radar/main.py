"""Command line entry point: python -m radar [--dry-run] [--config PATH]."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from radar.config import load_config
from radar.fetch import fetch_all


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal .env loader so local runs need no extra dependency."""
    import os

    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="Job Radar daily run")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="validate config and exit")
    parser.add_argument("--out", default="out/jobs.json", help="where to write fetched jobs")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _load_dotenv()
    cfg = load_config(args.config)
    c = cfg.companies
    n_boards = sum(len(getattr(c, f)) for f in type(c).model_fields)
    print(f"Config OK: {n_boards} ATS boards, Adzuna {'on' if cfg.adzuna.enabled else 'off'}")
    if args.dry_run:
        return 0

    results = asyncio.run(fetch_all(cfg))
    jobs = [j for r in results for j in r.jobs]
    for r in results:
        status = "ok" if r.ok else f"FAILED ({r.error})"
        print(f"  {r.source:16} {r.target:40} {len(r.jobs):5} jobs  {status}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps([j.model_dump(mode="json") for j in jobs], ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"Fetched {len(jobs)} jobs from {len(results)} targets -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
