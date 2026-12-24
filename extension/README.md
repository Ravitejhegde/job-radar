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

## New in 1.12.0 (Job Radar v6.33): Oracle career sites

- Dropdowns whose rows are a grid (Oracle: country, state, degree) are now picked from the list,
  and Yes / No buttons that sit in a list are pressed. Tested on a copy of the form, not yet on a
  live Oracle site.

## New in 1.11.0 (Job Radar v6.31): fills every field, AI for the rest

- **Opens hidden parts of the form.** Closed sections ("Additional questions", accordions,
  "Show more") are opened and filled. Questions that appear only after an answer ("If yes,
  which cities?") are filled too, in a second pass.
- **Smarter dropdowns and radio buttons.** Ranges are understood: "0-1 Years" or "Fresher" for
  0 years, "5 - 8 LPA" or "₹3,00,000 - ₹6,00,000" for 6 LPA, "Immediate joiner" or "Within 15
  days" for notice, "22-25" for your age, "8 - 9" for CGPA 8.2. Bangalore = Bengaluru (and
  Mysore, Mangalore, Gurgaon, Bombay...). "Do you have experience in Java and SQL?" gets Yes only
  when both are in your skills (outlined blue). Tested on 66 choice questions: 100% right, none
  wrong.
- **AI for what is left (purple).** When the Job Radar app has your OpenRouter key, the
  questions autofill could not answer go to the AI: it finds the same question in your kit
  ("Hometown" = your city), picks from the options using your skills, or writes a short answer
  to open questions ("Tell us about a project"). Its answers are outlined **purple dashed**:
  read and edit them. Facts about you that are not in your kit (marks, dates, IDs, salary,
  family) are never guessed: they stay orange for you. The AI sees only the questions, the job
  description, your skills/projects and the wording of your kit questions: never your
  contact details, IDs, marks or answers. Turn it off in Settings > "AI on application forms".
- **Learns by itself.** An AI answer you send without changing it becomes your learned answer
  ("AI answer you sent"), so the next form fills it without AI. Company names in what you
  type become {company}, so "Why do you want to join Acme?" fits the next company too.
- **Better history.** Each answer kept with an application says who gave it: Autofill, AI
  (kept by you), a guess or You. Search box on Applications also finds your past answers, with
  a Copy button to reuse them.

## New in 1.10.0 (Job Radar v6.28)

- **Clean application history.** Jobs saved from any site get a real role name and company: no
  links, cookie-banner text or server names like "career5" as titles; "(37847)", "| LinkedIn",
  "- Apna" and "..." are removed; places read "Bengaluru, Karnataka, India".
- **Your skills are kept with each application.** What you typed on the form (on every step of a
  multi-page form) and the resume file you attached are saved, and their skills are compared
  with the skills the job description asks for. The "Saved" note shows your match and what is
  missing. Passwords, OTPs, Aadhaar, PAN and bank details are never kept.
- **The same question in other words gets your answer.** "Native language" gets your "Mother
  tongue" answer, "How many hours a week are you available?" your "hours per week" answer.
  Checked on 309 questions as forms really ask them (tests/qmatch_cases.py): wrong fills went
  from 17 to 0 and found answers from 87% to 99%; 39 new wordings written afterwards had 0 wrong.
- **No wrong fills.** Someone else's details (emergency contact, referee, father, recruiter,
  hiring manager) never get yours; 10th / 12th / UG / PG years are never mixed up; "Passport
  number" never gets "Yes"; 3 months is not 6 months; a question with "not" is not answered
  from one without it. When Radar is not sure, the box stays empty for you.
- **Close matches are only suggested.** They wait on the Job Radar card (bottom left) with the
  question they came from: press **Use** to fill, **Dismiss** to drop. Nothing is ticked or typed
  until you press Use, and what you Use is learned.
- **The Job Radar card** shows what was filled, what to check (blue), what only you can fill
  (orange) and the suggestions; click a line to jump to its box. As soon as you click or type on
  the form it shrinks to a small bar, so it never covers a box; click the bar to open it.
- **Learns more from you:** what you type, pick in lists, tick in checkbox groups ("MySQL,
  MongoDB"), press on Yes / No buttons, and suggestions you Use. Change an answer Radar took from
  your Apply kit and the change is kept for that site; change one it took from a similar
  question and your wording gets its own answer everywhere. Consent boxes, passwords, Aadhaar,
  PAN and bank details are never learned.
- **Faster:** Radar waits for each list to show its options instead of fixed pauses. The
  Greenhouse test form went from 30 s to about 2 s, Workday from 11 s to 1.5 s.

## New in 1.9.0 (Job Radar v6.27): tested on many more kinds of forms

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

Tested on copies of Greenhouse (old and new), Lever, Ashby, SmartRecruiters, Workday and an
Indian company's own form (tests/test_autofill_formlab.py). What changed:

- Greenhouse (old style): dropdowns drawn by select2 are filled again (1.7.2 and 1.8.0 skipped them).
- Degree lists: "MCA" picks "Master's Degree", "Post Graduation" or "Master of Computer
  Applications (MCA)", whichever the list has. Field of study: when the list has no "Computer
  Applications", the closest choice ("Computer Science") is picked and outlined blue.
- Date boxes: month-only and year-only boxes ("MM" / "YYYY", "Start date year", month lists),
  Workday's Month / Year boxes that take only typed keys, and Date of birth as Day / Month /
  Year lists or a DD/MM/YYYY box.
- A second Education block is now added on Greenhouse and Workday too (dropdown-type School).
- Yes / No questions drawn as two buttons (Ashby) are answered. Only groups whose every button
  is an answer word, never cookie, feedback or consent questions.
- SmartRecruiters-style forms whose boxes live inside web components are filled.
- Indian forms: "Add More" rows of Graduation / Post Graduation tables (Qualification, College,
  University, Specialization, Year, Percentage), "Year of passing" next to SSLC / PUC,
  Permanent address (same as your address unless you set it), "Do you have work experience?".
- Lever's location box: the matching place is picked from its suggestions, so it is kept.
- New answers matched: Expected annual CTC, "Total years of professional experience", "work
  from our office 5 days a week", Phone device type (Mobile), "Which of these have you used?"
  (only skills you listed, exactly: "Java" is not "JavaScript").

## New in 1.8.0 (Job Radar v6.26): Education and Experience "+ Add"

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

- On forms with Education / Experience sections and an "+ Add" button (Workable sites such as
  careers.apna.co, Workday, SmartRecruiters...), autofill presses "+ Add" once per item, fills
  the block and presses the block's own Update / Save. It never presses Submit or Delete.
- Education: your PG and UG from the Apply kit (college, degree, field of study, start and end
  month). If you leave "PG start month" / "PG end month" empty, the months are guessed from your
  graduation year (August to June) and outlined blue so you check them. Month calendars that
  do not accept typing (Workable) are picked by clicking the year and month.
- Experience: Apply kit "Internships and jobs" (one per line:
  `Title | Company | Start MM/YYYY | End MM/YYYY or Present | What you did`), else the
  internships in My profile. A fresher with none gets no Experience block.
- An item the section already shows is never added again, and a block you add yourself later
  is left for you. A block's "Start date" is never filled with your "earliest start date".

## New in 1.7.2 (Job Radar v6.25): Address box no longer fills up with your name

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

- Some sites (Workable, e.g. careers.apna.co) keep hidden city/postcode/country boxes behind the
  Address box. Autofill used to type into them, the site copied that text into the Address, and
  the Address became "Karwar, India, Ravitej, Ravitej, ...". Hidden boxes are now left alone.
- A box without its own label no longer borrows the label of the box next to it ("First name").
- A box the site keeps redrawing is filled at most twice, so nothing can grow in a loop.

## New in 1.7.1 (Job Radar v6.24): fills once, then the form is yours

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

- Autofill fills each field once. After that you can change any field by hand: a field you type
  in, clear, or pick in stays as you left it. Only the popup's "Overwrite" box fills it again.
- A dropdown you open stays open until you pick. Before, the page watcher re-ran the fill every
  time the page changed, so it closed the list and put its own answer back.
- The next step of a multi-page form still fills by itself, about 2 seconds after you stop typing.

## New in 1.7.0 (Job Radar v6.23): saves jobs you apply to on any site

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

- **Any job site, no Job Radar needed.** Apply on LinkedIn, Naukri, Indeed, foundit, Internshala,
  Instahyre, Glassdoor, Wellfound or any company careers page (Workday, Greenhouse, Lever,
  SuccessFactors, iCIMS, Darwinbox...). When you press Submit (or one-click Apply on Naukri-style
  sites) and the site says "application sent" / "thank you for applying", the job is saved in
  Job Radar > **Applications** as Applied.
- **What is saved:** job title, company, location, salary, experience, work mode, posted date,
  the full job description (kept even after the posting is removed), skills it asks for and the
  ones you have, the site name, the job link, and a follow-up date 7 days later. Read from the
  page itself (schema.org JobPosting data first, then the site's own layout, then the page text).
- **Apply button opens another tab or site?** The job you were looking at is remembered for that
  tab and for tabs it opens for 3 hours, so LinkedIn -> company site still saves the LinkedIn job.
- **A note appears** bottom-right: "Saved to Job Radar: Applied ✓" with **Undo**. If Submit was
  pressed and the form went away but no thank-you message showed, it is saved with "please check".
- **Job Radar not running?** The job is kept in the browser and saved when the app is next open.
- **Turn it off** in the extension popup: "Save jobs I apply to on any site".
- Privacy: it reads only the page you are on, keeps the job in this browser until you submit,
  and sends it only to your own app at 127.0.0.1:8000. It never clicks or fills anything by itself.

## New in 1.6.0 (Job Radar v6.20)

After updating, open `chrome://extensions` and press the reload arrow on Job Radar Autofill.

- **Next / Continue for you.** When every required field on a page is filled, the extension
  presses Next, Continue or Save and Continue and fills the next page. It never presses
  Submit, Apply, Send or Finish. You can turn this off in the extension popup.
- **Check before Submit.** When you press Submit, the extension checks the form first: required
  fields that are still empty, no resume attached, or an email, phone or first name that is not
  yours. If it finds something, you see a list with "Go back and fix" and "Submit anyway".
- **Your answers are kept** with the application in Job Radar (Applications, open one,
  "Show your answers"). Passwords, OTPs, Aadhaar, PAN and bank details are never kept.
- **The thank-you page marks it applied.** After you submit, the company's "thank you for
  applying" page marks the job applied in Job Radar. With "Keep going" on the Today page,
  the same tab then opens your next job.
- **Open next 5 in tabs** on the Today page opens five jobs at once. Each fills by itself, and
  you check and submit tab by tab.
- **Better field matching**: Workday, SuccessFactors, iCIMS and Taleo field names, the browser's
  autocomplete hints, and different words for the same question ("CTC", "compensation" and
  "salary"; "mobile" and "phone"; "CGPA" and "percentage").
