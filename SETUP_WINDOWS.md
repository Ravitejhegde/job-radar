# Job Radar on Windows / ವಿಂಡೋಸ್‌ನಲ್ಲಿ Job Radar

Version 3: a web app in your browser (React frontend + Python API). No Streamlit and no Node.js
needed: the frontend is already built inside `webapp/static`.

## ಕನ್ನಡ: ಹಂತಗಳು

1. **ಹಳೆಯ ಫೋಲ್ಡರ್‌ನಿಂದ ಉಳಿಸಿಕೊಳ್ಳಿ:** ಹಳೆಯ `job-radar` ಫೋಲ್ಡರ್‌ನಲ್ಲಿರುವ `.env`, `status.csv` ಫೈಲ್‌ಗಳು ಮತ್ತು `data` ಫೋಲ್ಡರ್ ಅನ್ನು ಬೇರೆಡೆ ನಕಲು ಮಾಡಿ.
2. ಈ zip ಅನ್ನು ಹೊಸ ಫೋಲ್ಡರ್‌ಗೆ ಬಿಚ್ಚಿ (ಉದಾ: `C:\Users\raviteja\job-radar`). ನಂತರ ಅವುಗಳನ್ನು ಅದರೊಳಗೆ ಹಾಕಿ (ಹೊಸ `status.csv` ಅನ್ನು ಬದಲಾಯಿಸಿ).
3. PowerShell ನಲ್ಲಿ ಆ ಫೋಲ್ಡರ್‌ಗೆ ಹೋಗಿ ಒಮ್ಮೆ ಓಡಿಸಿ:
   ```powershell
   uv sync
   ```
4. `notepad .env` ತೆರೆದು ಈ ಸಾಲು ಇದೆಯೇ ನೋಡಿ (ಇಲ್ಲದಿದ್ದರೆ ಸೇರಿಸಿ). key ಅನ್ನು ಚಾಟ್‌ನಲ್ಲಿ ಹಾಕಬೇಡಿ:
   ```
   OPENROUTER_API_KEY=ನಿಮ್ಮ-key
   ```
5. **ಆಪ್ ತೆರೆಯಲು:** `Start Job Radar.bat` ಮೇಲೆ ಡಬಲ್-ಕ್ಲಿಕ್ ಮಾಡಿ. ಅಥವಾ PowerShell ನಲ್ಲಿ:
   ```powershell
   uv run python -m webapp
   ```
   ಬ್ರೌಸರ್ ತಾನಾಗಿಯೇ http://127.0.0.1:8000 ನಲ್ಲಿ ತೆರೆಯುತ್ತದೆ. ನಿಲ್ಲಿಸಲು ಆ ಕಪ್ಪು ವಿಂಡೋದಲ್ಲಿ Ctrl+C ಒತ್ತಿ.
6. **ಪ್ರತಿದಿನ ಬಳಕೆ:**
   - **1. My profile**: ಮೊದಲ ಬಾರಿ ಮಾತ್ರ ಎಲ್ಲಾ ಪ್ರಶ್ನೆಗಳಿಗೆ ಉತ್ತರಿಸಿ **Save my profile** ಒತ್ತಿ. 🔒 ಉತ್ತರಗಳು ನಿಮ್ಮ PC ಯಲ್ಲೇ ಇರುತ್ತವೆ.
   - **2. Private jobs**: **Fetch new jobs** ಒತ್ತಿ (1 ರಿಂದ 3 ನಿಮಿಷ). ಎಡಭಾಗದ ಫಿಲ್ಟರ್‌ಗಳನ್ನು ಬಳಸಿ. ಉದ್ಯೋಗದ ಮೇಲೆ ಕ್ಲಿಕ್ ಮಾಡಿದರೆ ವಿವರ, **AI fit check**, **Mark applied** ಬಟನ್‌ಗಳು ಬರುತ್ತವೆ. ಇಂದು ಹೊಸದಾಗಿ ಬಂದ ಉದ್ಯೋಗಗಳಿಗೆ **NEW** ಗುರುತು ಇರುತ್ತದೆ.
   - **3. Government jobs**: **Check government sites now** ಒತ್ತಿ. ನೀವು ಅರ್ಹರಾಗಿರುವ ಎಲ್ಲಾ ಅಧಿಸೂಚನೆಗಳು ಕೊನೆಯ ದಿನಾಂಕದ ಕ್ರಮದಲ್ಲಿ ಕಾಣುತ್ತವೆ. ಸಾಲಿನ ಮೇಲೆ ಕ್ಲಿಕ್ ಮಾಡಿದರೆ ಕನ್ನಡ ಸಾರಾಂಶ ಮತ್ತು PDF ಲಿಂಕ್ ಸಿಗುತ್ತದೆ.
   - **My applications** ಮತ್ತು **Numbers**: ನೀವು ಅರ್ಜಿ ಹಾಕಿದ ಉದ್ಯೋಗಗಳು, ಸ್ಥಿತಿ ಬದಲಾವಣೆ, ವಾರದ ಅಂಕಿಅಂಶಗಳು.
7. ಸರ್ಕಾರಿ ಸೈಟ್ ಒಂದು FAILED ಆದರೆ: ಎಡಭಾಗದ **Site status** ತೆರೆಯಿರಿ, ಆ ಸೈಟ್‌ನ "Recruitment" ಪುಟದ ವಿಳಾಸವನ್ನು `govt_sources.yaml` ನಲ್ಲಿ ಬದಲಾಯಿಸಿ.

## English: steps

1. **Keep from your old folder:** copy your `.env`, `status.csv` and `data` folder somewhere safe.
2. Unzip this into a new folder and put them back inside it (replace the new `status.csv`).
3. In PowerShell, in that folder, run once: `uv sync`
4. Check `.env` has `OPENROUTER_API_KEY=your-key` (never paste the key in a chat).
   Other optional lines: `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`.
5. **Start:** double-click `Start Job Radar.bat`, or run `uv run python -m webapp`.
   Your browser opens http://127.0.0.1:8000. Only your own PC can reach it. Ctrl+C stops it.
6. **Daily use:** Private jobs, then **Fetch new jobs**; Government jobs, then **Check
   government sites now**. Mark jobs as applied so they leave the list and show in My applications.
7. A government site shows FAILED under **Site status**: put the site's recruitment page address
   in `govt_sources.yaml`.

## Other commands

| What | Command |
| --- | --- |
| Run tests | `uv run pytest -q` |
| Fetch private jobs from the command line | `uv run python -m radar --no-email --db data/jobs.db` |
| Check government sites from the command line | `uv run python -m radar.govt` |
| Fill an application form (you press Submit) | `uv run playwright install chromium` once, then `uv run python -m assist apply 123` |
| Probe new company career APIs | `uv run python -m tools.probe_sources --out out/probe` |
| Change the frontend (needs Node.js) | `cd frontend`, `npm install`, `npm run build` |

Your files: `data/my_profile.json` (profile), `data/jobs.db` (private jobs), `data/govt.db`
(government notices), `status.csv` (your applications). `data/` and `.env` are git-ignored.

The plan behind all this is in `docs/official-sources-plan.md`.
