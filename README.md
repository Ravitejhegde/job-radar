# Job Radar

[![CI](https://github.com/Ravitejhegde/job-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/Ravitejhegde/job-radar/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-32%20passing-2EA44F)
![Lint](https://img.shields.io/badge/lint-ruff-D7FF64)

**[Project page](https://ravitejhegde.github.io/job-radar/)** · [Yield results](#what-the-first-12-days-showed) · [Setup](#setup-local) · [Layout](#layout)

A personal tool that collects fresher job postings every morning from official public job-board APIs, keeps only the ones that fit, and (planned) emails a ranked apply queue.

**Rules this project keeps:** official public APIs and your own alert emails only; no scraping of LinkedIn or Naukri pages, no logins to job sites, no auto-submit. Budget is ₹0 (no LLM).

## How it works

```mermaid
flowchart LR
    A[Greenhouse<br>Lever · Ashby<br>SmartRecruiters<br>Workable · Adzuna] --> B[Normalise<br>one Job model]
    B --> C[Prefilter<br>city · role · not senior<br>fresher signal]
    C --> D[(SQLite store<br>dedupe across runs)]
    D --> E[Rank]
    E --> F[Morning email]
    classDef next stroke-dasharray:5 5
    class D,E,F next
```

Solid boxes are built. Dashed boxes are the next phases. Each source is a small adapter with a pure `parse()` function and an async `fetch()`, so one API's quirks stay in one file.

## What the first 12 days showed

Before building the store, ranking and email, only the fetch and the prefilter ran once a day (the **Yield spike** workflow, 06:47 IST) and wrote a funnel to a log. Each column only counts jobs that passed the one before it.

Run of 23 Dec 2026:

| Source | Targets | fetched | location_ok | role_ok | not_senior | fresher_signal | new_today |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Greenhouse | 17 | 4,210 | 657 | 93 | 12 | 1 | 0 |
| Lever | 5 | 286 | 124 | 2 | 0 | 0 | 0 |
| SmartRecruiters | 6 | 167 | 52 | 3 | 1 | 0 | 0 |
| Ashby | 2 | 16 | 5 | 1 | 0 | 0 | 0 |
| Adzuna | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| **All sources** | 31 | **4,679** | **838** | **99** | **13** | **1** | **0** |

New matching jobs per day, 12 to 23 December: `4, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0`.

- The rule set at the start was: if `new_today` stays under about 10 a day, the alert-email parser (Phase 2) moves earlier in the plan. Every one of the 12 days was under 10 (the highest was 4, on the first run).
- Adzuna reported a failure on every run. The code reports that when `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are not set, so these numbers cover company boards only.

## Status

| Phase | What | State |
| --- | --- | --- |
| 0 | Repo, `Job` model, config, tests | done |
| 0.5 | Yield spike + ATS discovery (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Adzuna) | done, 12 daily runs logged |
| 1a | SQLite store, dedupe across runs | next |
| 1b | Full ranking | planned |
| 1c | Gmail access (secrets) | planned |
| 2 | Alert-email parser | planned |

## Setup (local)

```bash
uv sync                       # Python 3.12+, installs deps into .venv
cp config.example.yaml config.yaml
cp .env.example .env          # optional: Adzuna keys from https://developer.adzuna.com
uv run pytest -q
uv run python -m radar --dry-run
```

The 32 tests run against saved sample payloads in `tests/fixtures/` and never call the network.

## Find which ATS your target companies use

Edit `tools/companies.txt`, then either run the **Discover ATS boards** workflow in GitHub
Actions, or locally:

```bash
uv run python -m tools.discover_ats > out/discovered.yaml
```

Paste the `companies:` block into `config.yaml` (or leave it empty: the spike discovers boards
automatically on its first run and caches them).

## Yield spike (Phase 0.5)

The **Yield spike** workflow runs daily at 06:47 IST and keeps history on the `spike-data` branch
as one force-pushed commit (so the main branch never grows); each run's table appears in the Actions
run summary. Locally:

```bash
uv run python -m tools.spike
```

Funnel columns: `fetched → location_ok → role_ok → not_senior → fresher_signal → new_today`.

| Column | Meaning |
| --- | --- |
| `fetched` | postings downloaded |
| `location_ok` | in a preferred or acceptable city, or remote India |
| `role_ok` | a target role or one of your skills appears in the title |
| `not_senior` | no senior-level word in the title |
| `fresher_signal` | fresher, intern or graduate wording in the title or the first 4,000 characters of the description |
| `new_today` | not seen on earlier runs |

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
docs/             the project page (index.html)
```

Adzuna's terms require a visible "Jobs by Adzuna" credit wherever its results are shown.
