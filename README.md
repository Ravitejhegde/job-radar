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
| 1a | SQLite store, dedupe across sources and days, closed-job detection | done |
| 1b + 1d | Rule-based JD screening (degree, experience, batch, skills, scam words), ranking with company tiers, Excel apply queue | done |
| 1c | HTML email + daily schedule | next |

## New in v6.34

- **IT or not** (`radar/itrole.py`): the title decides, then the job text. Titles that say neither
  ("Analyst", "Graduate Engineer Trainee") go to "jobs to check first" with the reason, not to the
  main list. Labelled real titles are in `tests/it_titles.py`.
- **One row per job** on Today, also when two sources name it differently but link to one page. When
  the company's page asks for years, a list that calls the job "fresher" no longer wins.
- **Hide** removes the job (it used to show "Applied"). Hide and Mark applied have Undo. Undo and
  deleting an application also clear it from Today and the daily count.
- **Open next 5** and the queue skip jobs already opened (12 hours) and keep your Today filters.

## New in v6.33

- **Mass hiring from posts** (`radar/hiring.py`): every search reads the drives that channels
  announce (TCS NQT, Infosys, Wipro Elite, Cognizant, Capgemini, walk-ins...) with last date, test
  or walk-in days, and says if your degree and batch fit. See Top picks > Hiring drives and Last
  dates; reminders come 3 days, 1 day and on the day. "I registered" adds it to Applications.
- **Interview prep** (`radar/prep.py`, questions in `radar/interview_bank.yaml`): one page per
  application with the emails about it, what the company says about its rounds, questions on the
  skills the job asks for, your projects, and your own answers. Ticks and notes are kept.
- **What gets replies** (Numbers): tests and interviews by source, resume, skill match and how fast
  you applied. Groups under 10 finished applications are never compared.
- Extension 1.12.0: Oracle career site forms. Reload it once in chrome://extensions.

## New in v6.32

- **Posts are followed to the real job.** Telegram and blog posts mostly link to the channel's own
  blog. `radar/follow.py` opens each post once, takes the company's official apply link, reads the
  company's own job text (that text decides the experience level) and drops closed jobs. Results are
  kept in `links.db` in your data home. robots.txt is respected; LinkedIn, Naukri and other job
  portals are never opened. `blogs.follow_per_run` in config.yaml sets the limit (0 = off).
- **One post, many jobs.** A roundup post gives one job per link (before: only the first).
- **Live drive list** (`radar/sources/livelist.py`): one daily page with direct company apply links.
- **Oracle career sites** (`radar/sources/oracle.py`): Oracle, Honeywell, Texas Instruments, BNY,
  American Express, KPMG Global Services, Cummins, Hexaware, Vertiv. See `official_boards.yaml`.
- **Boards are learnt.** A followed job on a company's Workday, Oracle, Greenhouse, Lever, Ashby or
  SmartRecruiters board adds that whole board to later searches (`found_boards.json`).
- **Today** puts jobs for other batches in a closed list, and the desktop notice after a search
  counts only new 0-year jobs.
- Workday: a company's campus site is read as well as its main site (Adobe, Genpact).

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

## Daily run (Phase 1)

```bash
uv run python -m radar            # fetch, screen, rank, store in jobs.db, write out/apply_queue.xlsx
```

The **Daily radar** workflow does the same at 06:17 IST, keeps `jobs.db` on the `data` branch
and attaches the Excel apply queue to the run (Actions → Daily radar → latest run → Artifacts).

Each job gets a verdict with the JD lines that decided it:

| Verdict | Meaning |
| --- | --- |
| apply | IT/software role in your cities, fresher-friendly, MCA OK, all must-have skills found |
| maybe | Looks right but something needs a glance: B.E./B.Tech-only wording, a short JD, a missing must-have, or 1-2 years asked |
| skip | Senior title, more than 2 years minimum, wrong city, batch year mismatch, or fee/deposit wording |

Score (100) = skills 40 + experience 20 + location 15 (Bengaluru 15, rest of Karnataka 12,
Hyderabad 10) + company 15 (tier lists in `config.yaml` → `company_tiers`) + recency 10.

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
