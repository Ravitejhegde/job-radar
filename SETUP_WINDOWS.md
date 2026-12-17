# Job Radar on Windows / ವಿಂಡೋಸ್‌ನಲ್ಲಿ Job Radar

Version 6, step 1: your data now lives in `%LOCALAPPDATA%\JobRadar` (outside the app folder),
with automatic daily backups. Updating = unzip the new version and run setup; nothing to copy.

## v6 ಹಂತ 1: ಹೊಸದು ಏನು

- ನಿಮ್ಮ ಎಲ್ಲಾ ಡೇಟಾ (profile, Apply kit, resumes, applications, jobs, AI key) ಈಗ
  `C:\Users\<ನೀವು>\AppData\Local\JobRadar` ನಲ್ಲಿ ಇರುತ್ತದೆ. ಹೊಸ zip ಹಾಕಿದಾಗ ಏನೂ ಕಳೆದುಹೋಗುವುದಿಲ್ಲ.
  ಮೊದಲ ಬಾರಿ ಆಪ್ ತೆರೆದಾಗ ಹಳೆಯ ಫೋಲ್ಡರ್‌ನಿಂದ (Downloads\job-radar-v5 ಇತ್ಯಾದಿ) ಡೇಟಾವನ್ನು ತಾನಾಗಿ ನಕಲಿಸುತ್ತದೆ.
- ಪ್ರತಿದಿನ ತಾನಾಗಿ backup (ಕೊನೆಯ 30 ಉಳಿಯುತ್ತವೆ). **Settings → Your data and backups** ನಲ್ಲಿ
  Back up now, Restore, Download, Upload, ಮತ್ತು OneDrive ಫೋಲ್ಡರ್‌ಗೆ ಪ್ರತಿ ಇಡುವ ಆಯ್ಕೆ.
- AI key ಅನ್ನು ಈಗ **Settings** ಪುಟದಲ್ಲೇ paste ಮಾಡಿ **Save key** ಒತ್ತಬಹುದು. `.env` ಫೈಲ್ ಬೇಕಿಲ್ಲ.

## ಕನ್ನಡ: v6 ಹಾಕುವುದು (v5 ಇದ್ದರೆ)

1. ಹಳೆಯ Job Radar ವಿಂಡೋ ಮುಚ್ಚಿ. zip ಅನ್ನು Extract All ಮಾಡಿ.
2. PowerShell ನಲ್ಲಿ (path ಬದಲಿಸಿ):
   ```powershell
   cd "$env:USERPROFILE\Downloads\job-radar-v6\job-radar"
   Get-ChildItem -Recurse | Unblock-File
   uv sync
   uv run python -m tools.setup_windows
   ```
   ಇದು ಡೆಸ್ಕ್‌ಟಾಪ್ ಐಕಾನ್ ಅನ್ನು ಹೊಸ ಫೋಲ್ಡರ್‌ಗೆ ಬದಲಿಸುತ್ತದೆ ಮತ್ತು ಹಳೆಯ ಡೇಟಾವನ್ನು AppData ಗೆ ನಕಲಿಸುತ್ತದೆ.
3. ಐಕಾನ್ ಒತ್ತಿ ಆಪ್ ತೆರೆಯಿರಿ → **Settings**: ನಿಮ್ಮ ಡೇಟಾ ಬಂದಿದೆಯೇ, AI on ಇದೆಯೇ ನೋಡಿ.
4. Extension ಅನ್ನು ಹೊಸ `extension` ಫೋಲ್ಡರ್‌ನಿಂದ ಮತ್ತೆ ಲೋಡ್ ಮಾಡಿ.

Older notes (v5 and before) follow.

## ಕನ್ನಡ: ಈ zip ಅನ್ನು ಹೇಗೆ ಹಾಕುವುದು (ಒಮ್ಮೆ ಮಾತ್ರ)

1. ಹಳೆಯ Job Radar ವಿಂಡೋ ತೆರೆದಿದ್ದರೆ ಅದನ್ನು ಮುಚ್ಚಿ.
2. zip ಮೇಲೆ ರೈಟ್-ಕ್ಲಿಕ್ ಮಾಡಿ → **Extract All** → `C:\Users\<ನಿಮ್ಮ ಹೆಸರು>\job-radar-v5` ಗೆ ಬಿಚ್ಚಿ.
   ಒಳಗೆ `job-radar` ಎಂಬ ಫೋಲ್ಡರ್ ಇರುತ್ತದೆ. ಅದೇ ಆಪ್ ಫೋಲ್ಡರ್.
3. ಹಳೆಯ ಆಪ್ ಫೋಲ್ಡರ್‌ನಿಂದ (ಉದಾ: `Downloads\job-radar-v4\job-radar`) ಈ ಮೂರನ್ನು ಹೊಸ `job-radar`
   ಫೋಲ್ಡರ್‌ಗೆ ನಕಲಿಸಿ: `.env`, `status.csv`, `data` ಫೋಲ್ಡರ್ (ಕೇಳಿದರೆ Replace ಒತ್ತಿ).
4. ಹೊಸ `job-radar` ಫೋಲ್ಡರ್‌ನಲ್ಲಿ **`Setup Job Radar (run once).bat`** ಮೇಲೆ ಡಬಲ್-ಕ್ಲಿಕ್ ಮಾಡಿ.
   ಇದು `uv sync` ಮಾಡುತ್ತದೆ, ಡೆಸ್ಕ್‌ಟಾಪ್ ಮತ್ತು Start menu ನಲ್ಲಿ **Job Radar** ಐಕಾನ್ ಮಾಡುತ್ತದೆ, ಮತ್ತು AI key
   ಸಿಕ್ಕಿದೆಯೇ ಎಂದು ತೋರಿಸುತ್ತದೆ. Windows "protected your PC" ಎಂದು ತೋರಿಸಿದರೆ: **More info → Run anyway**.
5. ಇನ್ನು ಮುಂದೆ: ಡೆಸ್ಕ್‌ಟಾಪ್‌ನಲ್ಲಿರುವ **Job Radar** ಐಕಾನ್ ಮೇಲೆ ಡಬಲ್-ಕ್ಲಿಕ್ ಮಾಡಿದರೆ ಸಾಕು. ಬ್ರೌಸರ್ ತಾನಾಗಿ
   ತೆರೆಯುತ್ತದೆ. ಟಾಸ್ಕ್‌ಬಾರ್‌ನಲ್ಲಿ ಒಂದು ಸಣ್ಣ ಕಪ್ಪು ವಿಂಡೋ ಇರುತ್ತದೆ: ಅದನ್ನು ಮುಚ್ಚಿದರೆ ಆಪ್ ನಿಲ್ಲುತ್ತದೆ.
6. Chrome extension ಅನ್ನು ಹೊಸ ಫೋಲ್ಡರ್‌ನಿಂದ ಮತ್ತೆ ಲೋಡ್ ಮಾಡಿ: `chrome://extensions` → ಹಳೆಯ Job Radar
   Autofill **Remove** → **Load unpacked** → ಹೊಸ `job-radar\extension` ಫೋಲ್ಡರ್.
7. **AI off ಇದ್ದರೆ:** ಆಪ್‌ನಲ್ಲಿ **AI off** ಬಟನ್ (ಅಥವಾ **Settings** ಟ್ಯಾಬ್) ಒತ್ತಿ. ಅದು ಯಾವ ಫೈಲ್ ಓದಿದೆ, key
   ಸಿಕ್ಕಿದೆಯೇ, ಏನು ತಪ್ಪಿದೆ ಎಂದು ತೋರಿಸುತ್ತದೆ. **Test AI now** ಒತ್ತಿ ಪರೀಕ್ಷಿಸಿ.
8. **4. Apply kit** ನಲ್ಲಿ ಹೊಸ ವಿಭಾಗಗಳು ಇವೆ: Screening questions (Yes/No) ಮತ್ತು Long answers (Why us,
   strengths, 5 years ...). ಒಮ್ಮೆ ತುಂಬಿ Save ಒತ್ತಿ. ಖಾಲಿ ಬಿಟ್ಟ ದೊಡ್ಡ ಪ್ರಶ್ನೆಗಳಿಗೆ AI ಕರಡು ಬರೆಯುತ್ತದೆ.

## English: install this zip (once)

1. Close the old Job Radar window. 2. Extract the zip (right-click → Extract All).
3. Copy `.env`, `status.csv` and the `data` folder from your old `job-radar` folder into the new one.
4. Double-click **`Setup Job Radar (run once).bat`** in the new folder. It runs `uv sync`, creates a
   **Job Radar** icon on the Desktop and in the Start menu, and checks the AI key.
5. From now on just double-click the **Job Radar** icon. Closing its small window stops the app.
6. Re-load the extension from the new `extension` folder.
7. AI off? Click **AI off** (or the **Settings** tab): it shows the file it read, whether the key was
   found, what is wrong, and has a **Test AI now** button. Editing `.env` needs no restart.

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
7. v6.6 ರಿಂದ: Job Radar ನಲ್ಲಿ **Apply** ಒತ್ತಿದರೆ ಪುಟ ತೆರೆದು ತಾನಾಗಿಯೇ ತುಂಬುತ್ತದೆ. ಫಾರ್ಮ್ ಹಲವು
   ಪುಟಗಳಲ್ಲಿದ್ದರೆ (Workday) ಮುಂದಿನ ಪುಟಗಳೂ ತಾನಾಗಿ ತುಂಬುತ್ತವೆ. ನೀವು ಕೈಯಿಂದ ಬರೆದ ಉತ್ತರಗಳು answer bank ಗೆ
   ಸೇರುತ್ತವೆ, ಮುಂದಿನ ಬಾರಿ ತಾನಾಗಿ ತುಂಬುತ್ತವೆ (ID, bank, password, consent ಎಂದಿಗೂ ಉಳಿಸುವುದಿಲ್ಲ).
8. Extension ಅಪ್‌ಡೇಟ್ ಆದಾಗ: `chrome://extensions` ನಲ್ಲಿ Job Radar Autofill ಕಾರ್ಡ್‌ನ reload ಬಾಣ ಒತ್ತಿ.
   v1.2.0 ಹೊಸ ಅನುಮತಿ ಕೇಳುತ್ತದೆ ("read and change data on websites"): ನೀವು Job Radar ನಿಂದ ತೆರೆದ ಪುಟಗಳನ್ನು
   ತಾನಾಗಿ ತುಂಬಲು ಇದು ಬೇಕು. ಉಳಿದ ಪುಟಗಳನ್ನು ಅದು ಮುಟ್ಟುವುದಿಲ್ಲ, ಮತ್ತು ನಿಮ್ಮ PC ಯ ಆಪ್ ಬಿಟ್ಟು ಬೇರೆಲ್ಲಿಗೂ ಏನನ್ನೂ ಕಳುಹಿಸುವುದಿಲ್ಲ.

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

## v6.7: ಹೆಚ್ಚು ಕಂಪನಿಗಳು (More companies)

- `tools/companies.txt` ನಲ್ಲಿ ಈಗ ~375 ಕಂಪನಿಗಳು (ಭಾರತದ startup ಗಳು, product ಕಂಪನಿಗಳು, IT ಸೇವಾ ಕಂಪನಿಗಳು).
  ಪ್ರತಿ ಗಂಟೆಯ ಹುಡುಕಾಟದಲ್ಲಿ 40 ಹೆಸರುಗಳ job board ಹುಡುಕುತ್ತದೆ, ಹೀಗಾಗಿ ಸುಮಾರು 10 ಗಂಟೆಗಳಲ್ಲಿ ಎಲ್ಲವೂ ಸೇರುತ್ತವೆ.
- `official_boards.yaml`: NVIDIA, Walmart, Intel, Adobe, Salesforce, Cisco ಸೇರಿ 40 ಕಂಪನಿಗಳ ಸ್ವಂತ Workday
  career site ಗಳು ಮತ್ತು amazon.jobs (ಭಾರತದ ಕೆಲಸಗಳು ಮಾತ್ರ, ಕಳೆದ 7 ದಿನಗಳದ್ದು).
- ಯಾವುದಾದರೂ site ವಿಳಾಸ ಬದಲಾಗಿದ್ದರೆ ಹುಡುಕಾಟದ output ನಲ್ಲಿ "failed" ಎಂದು ಕಾಣುತ್ತದೆ. ಆ ಸಾಲನ್ನು
  `official_boards.yaml` ನಲ್ಲಿ ಸರಿಪಡಿಸಿ ಅಥವಾ ಅಳಿಸಿ.

## v6.8: "Search and Select" dropdowns

- Extension 1.3.0 ಈಗ Darwinbox ಮತ್ತು ಇತರ ಸೈಟ್‌ಗಳ "Search and Select" ರೀತಿಯ dropdown ಗಳನ್ನೂ ತುಂಬುತ್ತದೆ
  (ತೆರೆದು, ಉತ್ತರ ಟೈಪ್ ಮಾಡಿ, ಸರಿಯಾದ ಆಯ್ಕೆ ಒತ್ತುತ್ತದೆ). Expected salary ಗೆ Apply kit ನ "Expected CTC" ಬೇಕು.
- ಅಪ್‌ಡೇಟ್ ನಂತರ `chrome://extensions` ನಲ್ಲಿ reload ಬಾಣ ಒತ್ತಿ.

## v6.11: ಅನುಭವ ಮಟ್ಟ (experience level) ನಿಖರ ಗುರುತಿಸುವಿಕೆ

- ಹೊಸ `radar/experience.py`: ಒಂದೇ ಅರ್ಥದ ಹಲವು ರೂಪಗಳನ್ನು ಗುರುತಿಸುತ್ತದೆ: "0-1 yrs", "0 to 2 years", "upto 1 year", "6 months", "fresher", "entry level", "new grad", "recent graduates", "2025 batch", "pass outs", "no experience required", "any graduate", "campus hiring", "start your career" ಇತ್ಯಾದಿ.
- ಕಾಗುಣಿತ ತಪ್ಪುಗಳು: "fresers", "frehsers", "experiance", "entery level", "yeras" ಇತ್ಯಾದಿಗಳನ್ನು ಸರಿಪಡಿಸಿ ಓದುತ್ತದೆ. "refresher", "internal" ಮುಂತಾದ ಸರಿಯಾದ ಪದಗಳನ್ನು ಬದಲಿಸುವುದಿಲ್ಲ.
- ಅನುಭವವಲ್ಲದ ವರ್ಷಗಳನ್ನು ಬಿಡುತ್ತದೆ: "2 year bond", "company with 25 years", "4 year degree", "age 21-26 years".
- "Not for freshers", "freshers need not apply" ಇದ್ದರೆ fresher ಎಂದು ತೋರಿಸುವುದಿಲ್ಲ.
- ಪ್ರತಿ ಉದ್ಯೋಗದ Level ಕೆಳಗೆ ಕಾರಣ ಮತ್ತು ಖಚಿತತೆ (ಹಸಿರು = ಖಚಿತ, ಕಿತ್ತಳೆ = ಸ್ವಲ್ಪ ಖಚಿತ, ಬೂದು = ಖಚಿತವಿಲ್ಲ) ಕಾಣುತ್ತದೆ.
- ಹಳೆಯ ವಿಧಾನ "needs 3+ years" ಎಂದು skip ಮಾಡಿದ್ದ fresher ಉದ್ಯೋಗಗಳು ಈಗ ಮತ್ತೆ ಕಾಣುತ್ತವೆ.
- AI: ನಿಯಮಗಳಿಂದ ತಿಳಿಯದ ("unclear") ಉದ್ಯೋಗಗಳನ್ನು ಮಾತ್ರ, ಒಂದು call ನಲ್ಲಿ 12 ರವರೆಗೆ, ದಿನಕ್ಕೆ ಗರಿಷ್ಠ 3 calls. ಉದ್ಯೋಗದ ಪಠ್ಯ ಮಾತ್ರ ಹೋಗುತ್ತದೆ, ನಿಮ್ಮ ವಿವರಗಳಲ್ಲ.
- ಪರೀಕ್ಷೆ: 258 labelled ಉದಾಹರಣೆಗಳು (`tests/level_cases.py`, `level_holdout.py`, `level_blind.py`).

## v6.10: ಎಲ್ಲಾ IT ಉದ್ಯೋಗಗಳು (All IT jobs) ಮತ್ತು 24 ಗಂಟೆ ಎಣಿಕೆ ಸರಿಪಡಿಕೆ

- ಹೊಸ ಪುಟ **All IT jobs** (ಎಡಗಡೆ Find ವಿಭಾಗದಲ್ಲಿ): ನಿಮ್ಮ profile ಗೆ ಸೀಮಿತವಲ್ಲ. ಭಾರತದ ಎಲ್ಲಾ IT ಪಾತ್ರಗಳು (Software, Data, QA, DevOps, Networking, SAP/ERP, Embedded, Business analyst, UX ಇತ್ಯಾದಿ), ಎಲ್ಲಾ ಹಂತಗಳು (intern ರಿಂದ senior).
- ಮೇಲ್ಭಾಗದಲ್ಲಿ **Most relevant / Newest first** ಬಟನ್: ಸಂಬಂಧ ಅಥವಾ ಹೊಸತನದ ಕ್ರಮದಲ್ಲಿ ಪಟ್ಟಿ. Private jobs ಪುಟದಲ್ಲೂ ಇದೇ ಬಟನ್ ಇದೆ.
- ಫಿಲ್ಟರ್‌ಗಳು: posted within (24h, 48h, 3 days, 7 days...), role area, city, level, job type, work mode, company tier, source, hide companies.
- ಸರಿಪಡಿಕೆ: Dashboard ಹಿಂದೆ "ಕಳೆದ 24 ಗಂಟೆಯಲ್ಲಿ ಆಪ್ ಕಂಡುಕೊಂಡ ಎಲ್ಲಾ ಉದ್ಯೋಗಗಳನ್ನು" ಎಣಿಸುತ್ತಿತ್ತು (ಎಲ್ಲಾ ನಗರ, ಎಲ್ಲಾ ಪಾತ್ರ, ಹಳೆಯ posting ಸೇರಿ). Private jobs ಪುಟ posting ದಿನಾಂಕ ಮತ್ತು ನಿಮ್ಮ profile ಫಿಲ್ಟರ್ ಬಳಸುತ್ತದೆ. ಈಗ ಎರಡೂ ಒಂದೇ ಲೆಕ್ಕ: **New for you (24h)** ಒತ್ತಿದರೆ Private jobs 24 ಗಂಟೆ ಫಿಲ್ಟರ್‌ನೊಂದಿಗೆ ತೆರೆಯುತ್ತದೆ ಮತ್ತು ಅದೇ ಸಂಖ್ಯೆ ಕಾಣುತ್ತದೆ. **All IT jobs (24h)** ಒತ್ತಿದರೆ ಹೊಸ ಪುಟ ತೆರೆಯುತ್ತದೆ.
- ಸೂಚನೆ: New for you (24h) ಒತ್ತಿದಾಗ Private jobs ಫಿಲ್ಟರ್‌ಗಳು profile ನ default ಗೆ ಮರಳುತ್ತವೆ. ನೀವು ಉಳಿಸಿದ presets ಹಾಗೆಯೇ ಇರುತ್ತವೆ.

## v6.9: ಇನ್ನಷ್ಟು ಬುದ್ಧಿವಂತ ಕಲಿಕೆ (Smarter learning)

- Extension 1.4.0 ನೀವು **ಟೈಪ್ ಮಾಡಿದ**, **ತಿದ್ದಿದ** (ಆ ಸೈಟ್‌ಗೆ ಮಾತ್ರ) ಮತ್ತು **dropdown ನಲ್ಲಿ ಆರಿಸಿದ** ಉತ್ತರಗಳನ್ನು ಕಲಿಯುತ್ತದೆ.
- ಕ್ರಮ: ಆ ಸೈಟ್‌ನಲ್ಲಿ ನೀವು ತಿದ್ದಿದ ಉತ್ತರ → Apply kit → ನೀವು ಹಿಂದೆ ಬರೆದ ಉತ್ತರ → ಹೋಲುವ ಪದಗಳ ಪ್ರಶ್ನೆ
  (ನೀಲಿ ಗೆರೆ = ಊಹೆ, ದಯವಿಟ್ಟು ಪರಿಶೀಲಿಸಿ). AI ಬಳಸುವುದಿಲ್ಲ.
- Apply kit ಪುಟದಲ್ಲಿ **Learned answers**: ಕಲಿತ ಎಲ್ಲಾ ಉತ್ತರಗಳನ್ನು ನೋಡಿ, ತಿದ್ದಿ, ಅಳಿಸಿ, ಅಥವಾ ಹೊಸದು ಸೇರಿಸಿ.
- ID, bank, password, consent ಎಂದಿಗೂ ಕಲಿಯುವುದಿಲ್ಲ. ಅಪ್‌ಡೇಟ್ ನಂತರ extension ನ reload ಬಾಣ ಒತ್ತಿ.
