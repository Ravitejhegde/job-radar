# Job Radar: Windows setup / ವಿಂಡೋಸ್ ಸೆಟಪ್

This folder is the latest Job Radar code (branch `build-finish`: Phases 0 to 4 done), plus:

- `docs/official-sources-plan.md`: the plan for private + government tracks and the OpenRouter AI layer
- `tools/probe_sources.py`: checks which company career APIs answer (run before building new adapters)

The `.git` folder is included, so the full history and branches are here.

## New: profile, private search and government jobs (17 Dec 2026)

**Updating from the first zip:** unzip this one into the same folder and choose "Replace the
files". Your `.env` and `data` folder are kept (they are not in the zip). Then:

```powershell
uv sync
notepad .env
```

Add this line to `.env` (your key from https://openrouter.ai/keys; never paste it in a chat):

```
OPENROUTER_API_KEY=your-key-here
```

Open the dashboard:

```powershell
uv run streamlit run dashboard/app.py
```

1. **1. My profile**: answer the questions and press **Save my profile**. The AI turns your
   answers into `data/my_profile.json`. Answers marked 🔒 (name, phone, date of birth,
   category...) stay on your PC and are never sent to the AI.
2. **2. Private jobs**: press **Fetch new private jobs now**, then use the filters (city,
   level, role area, job type, work mode, skills, company tier, posted within, keyword).
   Best match with your skills is first. **AI fit check** scores one job against you.
3. **3. Government jobs**: press **Check government sites now**. Every notification you are
   eligible for is listed (no relevance filter), with last date and days left. "check" means
   the notice could not be read fully: open it. If a site fails, fix its address in
   `govt_sources.yaml` (see "Site status").

The daily command line run also uses your profile now: `uv run python -m radar --no-email --db data/jobs.db`.

### ಕನ್ನಡ: ಹೊಸ ವೈಶಿಷ್ಟ್ಯಗಳು

1. ಹೊಸ zip ಅನ್ನು ಅದೇ ಫೋಲ್ಡರ್‌ಗೆ ಬಿಚ್ಚಿ, "Replace the files" ಆಯ್ಕೆ ಮಾಡಿ. ನಿಮ್ಮ `.env` ಮತ್ತು `data` ಫೋಲ್ಡರ್ ಉಳಿಯುತ್ತವೆ.
2. `uv sync` ಓಡಿಸಿ. `notepad .env` ತೆರೆದು `OPENROUTER_API_KEY=ನಿಮ್ಮ-key` ಸಾಲು ಸೇರಿಸಿ. key ಅನ್ನು ಚಾಟ್‌ನಲ್ಲಿ ಹಾಕಬೇಡಿ.
3. `uv run streamlit run dashboard/app.py` ಓಡಿಸಿ.
4. **1. My profile**: ಎಲ್ಲಾ ಪ್ರಶ್ನೆಗಳಿಗೆ ಉತ್ತರಿಸಿ **Save my profile** ಒತ್ತಿ. AI ನಿಮ್ಮ ಉತ್ತರಗಳನ್ನು `data/my_profile.json` ಆಗಿ ಉಳಿಸುತ್ತದೆ. 🔒 ಗುರುತಿನ ಉತ್ತರಗಳು (ಹೆಸರು, ಫೋನ್, ಜನ್ಮ ದಿನಾಂಕ, ವರ್ಗ) ನಿಮ್ಮ PC ಯಲ್ಲೇ ಇರುತ್ತವೆ, AI ಗೆ ಹೋಗುವುದಿಲ್ಲ.
5. **2. Private jobs**: **Fetch new private jobs now** ಒತ್ತಿ, ನಂತರ ಫಿಲ್ಟರ್‌ಗಳನ್ನು ಬಳಸಿ (ನಗರ, ಅನುಭವ ಮಟ್ಟ, ಪಾತ್ರ, ಉದ್ಯೋಗ ಪ್ರಕಾರ, ಕೆಲಸದ ವಿಧಾನ, ಕೌಶಲ್ಯ, ಕಂಪನಿ ಶ್ರೇಣಿ, ದಿನಗಳು, ಪದ). ನಿಮ್ಮ ಕೌಶಲ್ಯಕ್ಕೆ ಹೆಚ್ಚು ಹೊಂದುವ ಉದ್ಯೋಗ ಮೊದಲು ಬರುತ್ತದೆ.
6. **3. Government jobs**: **Check government sites now** ಒತ್ತಿ. ನೀವು ಅರ್ಹರಾಗಿರುವ ಎಲ್ಲಾ ಅಧಿಸೂಚನೆಗಳು ಕೊನೆಯ ದಿನಾಂಕದೊಂದಿಗೆ ಕಾಣುತ್ತವೆ. "check" ಎಂದರೆ ನೀವೇ PDF ತೆರೆದು ನೋಡಬೇಕು. ಯಾವುದಾದರೂ ಸೈಟ್ FAILED ಆದರೆ `govt_sources.yaml` ನಲ್ಲಿ ಅದರ ವಿಳಾಸ ಸರಿಪಡಿಸಿ.

## English (first-time setup)

1. Install Git: https://git-scm.com/download/win (default options are fine).
2. Install uv (it installs Python 3.12 for you). Open **PowerShell** and run:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   Close and reopen PowerShell.
3. Unzip this file, for example to `C:\Projects\job-radar`, then:
   ```powershell
   cd C:\Projects\job-radar
   uv sync
   uv run pytest -q
   ```
4. Secrets for local runs: copy the example file and fill it in with Notepad.
   ```powershell
   copy .env.example .env
   notepad .env
   ```
   Add lines such as `GMAIL_ADDRESS=`, `GMAIL_APP_PASSWORD=`, `ADZUNA_APP_ID=`, `ADZUNA_APP_KEY=`,
   `OPENROUTER_API_KEY=` as you need them. `.env` is in `.gitignore`: never commit it and never paste
   keys in a chat. For GitHub Actions, add the same names as repository secrets instead.
5. Check the config, then do a full run without sending email (results in `out/apply_queue.xlsx`):
   ```powershell
   uv run python -m radar --dry-run
   uv run python -m radar --no-email
   ```
6. Dashboard (opens in your browser):
   ```powershell
   uv run streamlit run dashboard/app.py
   ```
7. Apply assistant (fills Greenhouse / Lever / Ashby / Workable forms; you press Submit):
   ```powershell
   uv run playwright install chromium
   uv run python -m assist list
   uv run python -m assist apply 123
   ```
8. Connect to your GitHub repo (already set as `origin`):
   ```powershell
   git status
   git push -u origin build-finish
   ```
   Develop on a new branch for each step of the plan, e.g. `git checkout -b workday-adapter`.

The company career sites (Workday, Amazon, Microsoft, Oracle) work from your home internet, so you can
run `uv run python -m tools.probe_sources --out out/probe` locally and read the results in `out/probe`.
The probe has not been run yet: some Workday company addresses in it are guesses, and the output shows which ones need fixing.

## ಕನ್ನಡ

1. Git ಅನ್ನು ಇನ್‌ಸ್ಟಾಲ್ ಮಾಡಿ: https://git-scm.com/download/win
2. uv ಇನ್‌ಸ್ಟಾಲ್ ಮಾಡಿ (ಇದು Python 3.12 ಅನ್ನು ತಾನೇ ಹಾಕುತ್ತದೆ). **PowerShell** ತೆರೆದು ಮೇಲಿನ ಹಂತ 2 ರ ಆಜ್ಞೆಯನ್ನು ಓಡಿಸಿ, ನಂತರ PowerShell ಮುಚ್ಚಿ ಮತ್ತೆ ತೆರೆಯಿರಿ.
3. ಈ zip ಅನ್ನು ಬಿಚ್ಚಿ (ಉದಾ: `C:\Projects\job-radar`), ಆ ಫೋಲ್ಡರ್‌ಗೆ `cd` ಮಾಡಿ, `uv sync` ಮತ್ತು `uv run pytest -q` ಓಡಿಸಿ.
4. `copy .env.example .env` ಮಾಡಿ, `notepad .env` ನಲ್ಲಿ ನಿಮ್ಮ keys ಹಾಕಿ (Gmail app password, Adzuna, `OPENROUTER_API_KEY`). `.env` ಅನ್ನು ಎಂದಿಗೂ GitHub ಗೆ ಕಳುಹಿಸಬೇಡಿ, ಚಾಟ್‌ನಲ್ಲಿ keys ಹಾಕಬೇಡಿ.
5. config ಪರಿಶೀಲನೆ: `uv run python -m radar --dry-run`. ಇಮೇಲ್ ಕಳುಹಿಸದೆ ಪೂರ್ಣ ಓಟ: `uv run python -m radar --no-email` (ಫಲಿತಾಂಶ `out/apply_queue.xlsx` ನಲ್ಲಿ).
6. ಡ್ಯಾಶ್‌ಬೋರ್ಡ್: `uv run streamlit run dashboard/app.py`
7. ಅರ್ಜಿ ಸಹಾಯಕ: `uv run playwright install chromium`, ನಂತರ `uv run python -m assist list` ಮತ್ತು `uv run python -m assist apply 123`. ಫಾರ್ಮ್ ತುಂಬಿದ ಮೇಲೆ Submit ಅನ್ನು ನೀವೇ ಒತ್ತಿ.
8. GitHub ಗೆ ಕಳುಹಿಸಲು: `git push -u origin build-finish`. ಯೋಜನೆಯ ಪ್ರತಿ ಹಂತಕ್ಕೆ ಹೊಸ branch ಮಾಡಿ, ಉದಾ: `git checkout -b workday-adapter`.

ಮುಂದಿನ ಕೆಲಸದ ಯೋಜನೆ `docs/official-sources-plan.md` ನಲ್ಲಿದೆ.
