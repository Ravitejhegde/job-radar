"""Phase 0.5 yield spike: how many relevant new fresher jobs do the free sources give per day?

Run once a day for about 5 days (GitHub Actions does this via spike.yml):

    python -m tools.spike --config config.yaml

Appends one row per source to out/spike_log.csv and prints a Markdown summary.
Gate: if relevant NEW jobs per day across all sources stay under ~10, the alert-email
parser (Phase 2) moves ahead of Phase 1b.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import yaml

from radar.config import AtsCompanies, Config, load_config
from radar.fetch import fetch_all, make_client
from radar.main import _load_dotenv
from radar.models import Job
from radar.prefilter import has_fresher_signal, is_senior, location_ok, role_ok
from radar.sources import smartrecruiters
from radar.sources.base import SourceError

STAGES = ["fetched", "location_ok", "role_ok", "not_senior", "fresher_signal", "new_today"]


def funnel(jobs: list[Job], cfg: Config, seen: set[str]) -> dict[str, list[Job]]:
    stages: dict[str, list[Job]] = {"fetched": jobs}
    stages["location_ok"] = [j for j in stages["fetched"] if location_ok(j, cfg)]
    stages["role_ok"] = [j for j in stages["location_ok"] if role_ok(j, cfg)]
    stages["not_senior"] = [j for j in stages["role_ok"] if not is_senior(j.title)]
    stages["fresher_signal"] = [j for j in stages["not_senior"] if has_fresher_signal(j)]
    stages["new_today"] = [j for j in stages["fresher_signal"] if j.key not in seen]
    return stages


async def enrich_smartrecruiters(jobs: list[Job], cfg: Config) -> list[Job]:
    """SmartRecruiters lists have no JD; fetch details only for shortlisted jobs."""
    targets = [
        j
        for j in jobs
        if j.source == smartrecruiters.NAME
        and location_ok(j, cfg)
        and role_ok(j, cfg)
        and not is_senior(j.title)
    ]
    if not targets:
        return jobs
    sem = asyncio.Semaphore(cfg.limits.concurrency)
    async with make_client(cfg) as client:

        async def one(job: Job) -> Job:
            slug = job.url.split("/")[3]
            async with sem:
                try:
                    return await smartrecruiters.fetch_details(client, slug, job)
                except SourceError:
                    return job

        enriched = {j.key: j for j in await asyncio.gather(*(one(j) for j in targets))}
    return [enriched.get(j.key, j) for j in jobs]


def ensure_boards(cfg: Config, out: Path, companies_file: Path) -> Config:
    """If config.yaml lists no ATS boards, discover them once and cache in out/discovered.yaml."""
    c = cfg.companies
    if any(getattr(c, f) for f in type(c).model_fields):
        return cfg
    cache = out / "discovered.yaml"
    if not cache.exists():
        from tools.discover_ats import discover, read_names, to_yaml

        found = asyncio.run(discover(read_names(companies_file)))
        cache.write_text(to_yaml(found) + "\n", encoding="utf-8")
    data = yaml.safe_load(cache.read_text(encoding="utf-8")) or {}
    boards = AtsCompanies.model_validate(data.get("companies") or {})
    return cfg.model_copy(update={"companies": boards})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--companies", default="tools/companies.txt")
    args = ap.parse_args(argv)

    _load_dotenv()
    cfg = load_config(args.config)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cfg = ensure_boards(cfg, out, Path(args.companies))
    seen_path = out / "spike_seen.json"
    seen: set[str] = set(json.loads(seen_path.read_text())) if seen_path.exists() else set()

    results = asyncio.run(fetch_all(cfg))
    jobs = [j for r in results for j in r.jobs]
    jobs = asyncio.run(enrich_smartrecruiters(jobs, cfg))

    by_source: dict[str, list[Job]] = defaultdict(list)
    for j in jobs:
        by_source[j.source].append(j)

    today = datetime.now(UTC).date().isoformat()
    log_path = out / "spike_log.csv"
    new_file = not log_path.exists()
    rows = []
    total_stages = funnel(jobs, cfg, seen)
    for source in sorted({r.source for r in results}):
        st = funnel(by_source.get(source, []), cfg, seen)
        failed = sum(1 for r in results if r.source == source and not r.ok)
        targets = sum(1 for r in results if r.source == source)
        rows.append([today, source, targets, failed, *(len(st[s]) for s in STAGES)])
    rows.append(
        [
            today,
            "TOTAL",
            len(results),
            sum(not r.ok for r in results),
            *(len(total_stages[s]) for s in STAGES),
        ]
    )
    with log_path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["date", "source", "targets", "failed", *STAGES])
        w.writerows(rows)

    shortlist = total_stages["fresher_signal"]
    (out / f"spike_jobs_{today}.json").write_text(
        json.dumps([j.model_dump(mode="json") for j in shortlist], ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    seen.update(j.key for j in shortlist)
    seen_path.write_text(json.dumps(sorted(seen)))

    md = [
        f"## Yield spike {today}",
        "",
        "| source | targets | failed | " + " | ".join(STAGES) + " |",
        "|---" * (len(STAGES) + 3) + "|",
    ]
    md += ["| " + " | ".join(str(x) for x in row[1:]) + " |" for row in rows]
    md += ["", "### Failed targets", ""]
    md += [f"- {r.source} `{r.target}`: {r.error}" for r in results if not r.ok] or ["- none"]
    md += ["", "### Today's shortlist (fresher signal, location and role OK)", ""]
    md += [
        f"- [{j.title}]({j.url}) - {j.company} - {', '.join(j.cities) or j.location_raw}"
        f"{' (remote)' if j.remote else ''} [{j.source}]"
        for j in shortlist[:60]
    ] or ["- none"]
    text = "\n".join(md)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
