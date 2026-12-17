# Job Radar on Windows / ವಿಂಡೋಸ್‌ನಲ್ಲಿ Job Radar

Version 4: a web app in your browser (React frontend + Python API) plus a Chrome/Edge extension
that autofills job application forms. No Streamlit and no Node.js needed.

## v4: ಹೊಸದು ಏನು (What's new)

- **4. Apply kit** ಟ್ಯಾಬ್: ಅರ್ಜಿ ಫಾರ್ಮ್‌ಗಳಲ್ಲಿ ಕೇಳುವ ~65 ಸಾಮಾನ್ಯ ಉತ್ತರಗಳು (ಹೆಸರು, ಫೋನ್, CTC, notice period,
  relocation, ಪದವಿ ವರ್ಷ, ಲಿಂಗ, "How did you hear" ...), ಉತ್ತರ ಬ್ಯಾಂಕ್, cover letter template.
  ನಿಮ್ಮ ಪ್ರೊಫೈಲ್‌ನಿಂದ ಸಲಹೆಗಳು ಬೂದು ಬಣ್ಣದಲ್ಲಿ ಬರುತ್ತವೆ. ಎಲ್ಲವೂ ನಿಮ್ಮ PC ಯ `data/` ನಲ್ಲಿ ಮಾತ್ರ.
- **My resumes**: ಹಲವು resume ಗಳು (Backend, Frontend, Data ...), ಪ್ರತಿಯೊಂದಕ್ಕೂ keywords. ಕಂಪನಿಗೆ
  ತಕ್ಕ resume ಅನ್ನು extension ತಾನಾಗಿ ಸೂಚಿಸುತ್ತದೆ ಮತ್ತು ಆ ಕಂಪನಿಗೆ ನೀವು ಬಳಸಿದ್ದನ್ನು ನೆನಪಿಟ್ಟುಕೊಳ್ಳುತ್ತದೆ.
- **Job Radar Autofill extension** (`extension` ಫೋಲ್ಡರ್): text, dropdown, radio button, checkbox
  ತುಂಬುತ್ತದೆ ಮತ್ತು resume ಅನ್ನು attach ಮಾಡುತ್ತದೆ. ಹಸಿರು = ತುಂಬಿದೆ, ಕಿತ್ತಳೆ = ನೀವೇ ತುಂಬಿ.
  **Submit ಅನ್ನು ಎಂದಿಗೂ ಒತ್ತುವುದಿಲ್ಲ**; consent/terms/declaration, captcha, password, Aadhaar, PAN,
  bank ಎಂದಿಗೂ ತುಂಬುವುದಿಲ್ಲ.
- AI on ಇದ್ದರೆ, ದೊಡ್ಡ ಪ್ರಶ್ನೆಗಳಿಗೆ ("Why do you want to join?") ಕರಡು ಉತ್ತರ (ನೀಲಿ). ನಿಮ್ಮ ಹೆಸರು, ಫೋನ್,
  email AI ಗೆ ಹೋಗುವುದಿಲ್ಲ.
- Extension ನಲ್ಲಿ **I submitted it: mark as applied** → My applications ಗೆ ಸೇರುತ್ತದೆ.

### ಕನ್ನಡ: Extension ಸ್ಥಾಪನೆ (ಒಮ್ಮೆ ಮಾತ್ರ)

1. Job Radar ಆಪ್ ಆನ್ ಮಾಡಿ (`Start Job Radar.bat`).
2. Chrome ನಲ್ಲಿ `chrome://extensions` ತೆರೆಯಿರಿ (Edge ನಲ್ಲಿ `edge://extensions`).
3. ಮೇಲೆ ಬಲಭಾಗದಲ್ಲಿ **Developer mode** ಆನ್ ಮಾಡಿ (Edge: ಎಡಭಾಗದಲ್ಲಿ).
4. **Load unpacked** ಒತ್ತಿ, job-radar ಒಳಗಿನ `extension` ಫೋಲ್ಡರ್ ಆಯ್ಕೆ ಮಾಡಿ.
5. Puzzle ಐಕಾನ್ ಒತ್ತಿ **Job Radar Autofill** ಅನ್ನು pin ಮಾಡಿ.
6. ಬಳಕೆ: ಉದ್ಯೋಗದ ಅರ್ಜಿ ಪುಟ ತೆರೆಯಿರಿ → Job Radar ಐಕಾನ್ → resume ಪರಿಶೀಲಿಸಿ → **Autofill this page**
   (ಅಥವಾ `Alt+Shift+F`). ಎಲ್ಲಾ ಫೀಲ್ಡ್ ಪರಿಶೀಲಿಸಿ, ಕಿತ್ತಳೆ ಫೀಲ್ಡ್ ತುಂಬಿ, ನಂತರ **ನೀವೇ Submit** ಒತ್ತಿ.
7. ಫಾರ್ಮ್ ಹಲವು ಪುಟಗಳಲ್ಲಿದ್ದರೆ (Workday), ಪ್ರತಿ ಪುಟದಲ್ಲೂ ಮತ್ತೆ Autofill ಒತ್ತಿ.

### ಕನ್ನಡ: "AI off" ತೋರಿಸಿದರೆ

1. `notepad .env` ತೆರೆಯಿರಿ. ಒಂದು ಸಾಲು ಹೀಗೆ ಇರಬೇಕು (ಸ್ಪೇಸ್ ಅಥವಾ quotes ಇಲ್ಲದೆ):
   `OPENROUTER_API_KEY=sk-or-v1-...`
2. ಫೈಲ್ ಹೆಸರು `.env` ಆಗಿರಬೇಕು, `.env.txt` ಅಲ್ಲ. ಪರಿಶೀಲಿಸಲು: `Get-ChildItem -Force .env*`
3. ಉಳಿಸಿ, ಆಪ್ ವಿಂಡೋದಲ್ಲಿ Ctrl+C ಒತ್ತಿ ನಿಲ್ಲಿಸಿ, ಮತ್ತೆ `Start Job Radar.bat` ತೆರೆಯಿರಿ.

### English: install the extension (once)

1. Start the app. 2. Open `chrome://extensions` (or `edge://extensions`). 3. Turn on
**Developer mode**. 4. **Load unpacked** and pick the `extension` folder inside job-radar.
5. Pin **Job Radar Autofill**. On a job form click the icon (or Alt+Shift+F), check the resume,
press **Autofill this page**, review everything, then press Submit yourself.

"AI off": the `.env` line must be `OPENROUTER_API_KEY=...` with no spaces or quotes, the file must
be `.env` (not `.env.txt`), and the app must be restarted after editing it.

## Upgrading from v3 / v3 ನಿಂದ ಅಪ್‌ಗ್ರೇಡ್

Copy `.env`, `status.csv` and the `data` folder from the old folder into the new one, then
`uv sync`. ಹಳೆಯ ಫೋಲ್ಡರ್‌ನಿಂದ `.env`, `status.csv`, `data` ಅನ್ನು ಹೊಸದಕ್ಕೆ ನಕಲಿಸಿ, ನಂತರ `uv sync`.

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
| Fill an application form | Use the browser extension (above) |
| Probe new company career APIs | `uv run python -m tools.probe_sources --out out/probe` |
| Change the frontend (needs Node.js) | `cd frontend`, `npm install`, `npm run build` |

Your files: `data/apply_kit.json` (form answers), `data/resumes/` (resumes), `data/my_profile.json` (profile), `data/jobs.db` (private jobs), `data/govt.db`
(government notices), `status.csv` (your applications). `data/` and `.env` are git-ignored.

The plan behind all this is in `docs/official-sources-plan.md`.
