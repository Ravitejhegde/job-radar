# Job Radar

A personal tool that collects fresher job postings every morning, keeps only the ones that fit,
and emails a ranked apply queue. Plan: see the "Job Radar: Implementation plan v2" doc.

Rules this project keeps: official public APIs and your own alert emails only; no scraping of
LinkedIn or Naukri pages, no logins to job sites, no auto-submit. Budget is ₹0 (no LLM).

## Status

| Phase | What | State |
| --- | --- | --- |
| 0 | Repo, `Job` model, config, tests | done |
| 0.5 | Yield spike + ATS discovery (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Adzuna) | done, needs a week of runs |
| 1a | SQLite store, dedupe across runs | next |

## Setup (local)

```bash
uv sync                       # Python 3.12+, installs deps into .venv
cp config.example.yaml config.yaml
cp .env.example .env          # optional: Adzuna keys from https://developer.adzuna.com
uv run pytest -q
uv run python -m radar --dry-run
```

## Find which ATS your target companies use

Edit `tools/companies.txt`, then either run the **Discover ATS boards** workflow in GitHub
Actions, or locally:

```bash
uv run python -m tools.discover_ats > out/discovered.yaml
```

Paste the `companies:` block into `config.yaml` (or leave it empty: the spike discovers boards
automatically on its first run and caches them).

## Yield spike (Phase 0.5)

Run daily for about 5 days. The **Yield spike** workflow does this at 06:47 IST and keeps
history on the `spike-data` branch; each run's table appears in the Actions run summary.

```bash
uv run python -m tools.spike
```

Funnel columns: `fetched → location_ok → role_ok → not_senior → fresher_signal → new_today`.
If `new_today` for TOTAL stays under about 10 a day, the alert-email parser (Phase 2) moves
earlier in the plan.

## GitHub secrets

| Secret | Needed for |
| --- | --- |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna source (optional; free signup) |

Gmail secrets come in Phase 1c. Never paste keys into chats or commit `.env`.

## Layout

```
radar/            config.py, models.py, normalize.py, text.py, prefilter.py, fetch.py, main.py
radar/sources/    one adapter per source (pure parse() + async fetch())
tools/            spike.py, discover_ats.py, companies.txt
tests/fixtures/   sample API payloads; tests never call the network
```
