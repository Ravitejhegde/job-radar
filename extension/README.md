# Job Radar Autofill (Chrome / Edge)

Fills job application forms from your Apply kit (in the Job Radar app) and attaches the right
resume. It never presses Submit and never ticks consent, terms or declaration boxes.

Install: start Job Radar, open `chrome://extensions` (or `edge://extensions`), turn on Developer
mode, click **Load unpacked**, choose this folder. After an update, press the reload arrow on the
extension card.

Use:
- Press **Apply** on a job in Job Radar. The page opens and fills by itself (also the next pages
  of multi-step forms such as Workday). Check everything, then press Submit yourself.
- On any other page: click the icon, or press Alt+Shift+F.
- Answers you type yourself on a page opened from Job Radar are saved to your answer bank, so
  they fill next time. IDs, bank details, passwords and consent boxes are never saved.

Privacy: it talks only to your own app at http://127.0.0.1:8000. When a page finishes loading it
asks your app whether you opened that page with Apply in the last 45 minutes; pages you did not
open from Job Radar are never read or changed (unless you click the icon or press the keys).
