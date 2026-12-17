# Job Radar: official sources plan

Dec 17, 2026 · @Ravitej

## Summary

Job Radar should run two tracks from one daily job: a private track that reads company career APIs, and a government track that watches official recruitment pages and feeds and reads each notification PDF. Each track gets filters that match how its sector writes vacancies, and both land in one daily email with two sections. An optional AI layer on OpenRouter’s free models scores job fit and reads government PDFs, with the rules as a fallback. Everything stays at ₹0, with no login and no LinkedIn or Naukri pages.

| Track | What it watches | How jobs arrive | Main filters | What you get |
| --- | --- | --- | --- | --- |
| A. Private sector | Company career sites (Workday, Amazon Jobs, Eightfold, Oracle Cloud, Greenhouse, Lever, Ashby, SmartRecruiters), your LinkedIn and Naukri alert emails | Many a day, open 2 to 4 weeks | City, level, role, skills, company tier, pay, freshness, work mode | A ranked apply queue; apply within 3 days |
| B. Government sector | UPSC, SSC, KPSC, KEA, TGPSC, research labs and PSUs, banks, Employment News, National Career Service | A few a month, open 3 to 6 weeks | Qualification, age with category relaxation, last date, domicile and language, pay level, selection mode | A list of open notifications sorted by last date, with reminders |

## ಕನ್ನಡ ಸಾರಾಂಶ

- ಎರಡು ವಿಭಾಗಗಳು: ಖಾಸಗಿ ವಲಯ ಮತ್ತು ಸರ್ಕಾರಿ ವಲಯ. ಎರಡೂ ಒಂದೇ ದೈನಂದಿನ ಇಮೇಲ್‌ನಲ್ಲಿ ಬರುತ್ತವೆ.
- ಖಾಸಗಿ ವಲಯ: ಈಗ ದಿನಕ್ಕೆ 4 ಉದ್ಯೋಗಗಳು ಮಾತ್ರ ಸಿಗುತ್ತಿವೆ, ಏಕೆಂದರೆ ನಾವು ಹೆಚ್ಚಾಗಿ ಅಮೆರಿಕದ ಕಂಪನಿಗಳನ್ನು ನೋಡುತ್ತಿದ್ದೇವೆ. ಬೆಂಗಳೂರು ಮತ್ತು ಹೈದರಾಬಾದ್‌ನಲ್ಲಿ ಹೆಚ್ಚು ಫ್ರೆಶರ್‌ಗಳನ್ನು ನೇಮಿಸುವ Walmart, Intel, NVIDIA, Microsoft, Amazon, Oracle ಮುಂತಾದ ಕಂಪನಿಗಳ ಅಧಿಕೃತ ಕೆರಿಯರ್ ಸೈಟ್‌ಗಳಿಂದ ನೇರವಾಗಿ ಉದ್ಯೋಗಗಳನ್ನು ಸಂಗ್ರಹಿಸಬೇಕು.
- ಸರ್ಕಾರಿ ವಲಯ: UPSC, SSC, KPSC, KEA, TGPSC, ISRO, DRDO, BEL, C-DAC, NIELIT, IBPS, SBI, RBI ಮುಂತಾದ ಅಧಿಕೃತ ನೇಮಕಾತಿ ಪುಟಗಳನ್ನು ಪ್ರತಿದಿನ ಪರಿಶೀಲಿಸಿ, ಹೊಸ ಅಧಿಸೂಚನೆಯ PDF ಓದಿ, ನಿಮಗೆ ಅರ್ಹತೆ ಇದೆಯೇ ಎಂದು ಪರಿಶೀಲಿಸುತ್ತದೆ.
- ಫಿಲ್ಟರ್‌ಗಳು: ಖಾಸಗಿಗೆ ನಗರ, ಅನುಭವ ಮಟ್ಟ, ಕೌಶಲ್ಯ, ಕಂಪನಿ ಶ್ರೇಣಿ, ಸಂಬಳ. ಸರ್ಕಾರಿಗೆ ವಿದ್ಯಾರ್ಹತೆ (MCA), ವಯೋಮಿತಿ ಮತ್ತು ಮೀಸಲಾತಿ ಸಡಿಲಿಕೆ, ಕೊನೆಯ ದಿನಾಂಕ, ಕನ್ನಡ ಭಾಷೆಯ ಅಗತ್ಯ, ವೇತನ ಮಟ್ಟ, ಆಯ್ಕೆ ವಿಧಾನ.
- ವೆಚ್ಚ ₹0. ಲಾಗಿನ್ ಇಲ್ಲ. LinkedIn ಮತ್ತು Naukri ಪುಟಗಳನ್ನು ಸ್ಕ್ರೇಪ್ ಮಾಡುವುದಿಲ್ಲ.
- ನೀವು ಮಾಡಬೇಕಾದ್ದು: ಸರ್ಕಾರಿ ಫಿಲ್ಟರ್‌ಗಳಿಗಾಗಿ ನಿಮ್ಮ ಜನ್ಮ ದಿನಾಂಕ, ಮೀಸಲಾತಿ ವರ್ಗ ಮತ್ತು ಪದವಿ ಅಂಕಗಳನ್ನು ನಿಮ್ಮ ಖಾಸಗಿ repo ಯ config ಫೈಲ್‌ನಲ್ಲಿ ಹಾಕಿ.
- ಹೊಸದು, AI ವಿಭಾಗ (OpenRouter): ಉಚಿತ AI ಮಾದರಿಗಳು ಪ್ರತಿ ಉದ್ಯೋಗ ನಿಮಗೆ ಎಷ್ಟು ಹೊಂದುತ್ತದೆ ಎಂದು 0 ರಿಂದ 100 ಅಂಕ ನೀಡುತ್ತವೆ, ಮತ್ತು ಸರ್ಕಾರಿ ಅಧಿಸೂಚನೆ PDF ಗಳಿಂದ ವಿದ್ಯಾರ್ಹತೆ, ವಯೋಮಿತಿ, ಕೊನೆಯ ದಿನಾಂಕ, ವೇತನ ಮಟ್ಟವನ್ನು ಓದುತ್ತವೆ.
- ದಿನಕ್ಕೆ ಸುಮಾರು 10 ರಿಂದ 25 AI ಕರೆಗಳು ಮಾತ್ರ, ಉಚಿತ ಮಿತಿ 50 ರ ಒಳಗೆ. ಆದ್ದರಿಂದ ವೆಚ್ಚ ₹0 ಆಗಿಯೇ ಇರುತ್ತದೆ.
- AI ವಿಫಲವಾದರೆ ಅಥವಾ ಮಿತಿ ಮುಗಿದರೆ, ಈಗಿರುವ ನಿಯಮ ಆಧಾರಿತ ಫಿಲ್ಟರ್ ಕೆಲಸ ಮುಂದುವರಿಸುತ್ತದೆ.
- ಸುರಕ್ಷತೆ: API key ಅನ್ನು GitHub secret `OPENROUTER_API_KEY` ಆಗಿ ಮಾತ್ರ ಇಡಿ, ಚಾಟ್‌ನಲ್ಲಿ ಹಾಕಬೇಡಿ. ನಿಮ್ಮ ಹೆಸರು, ಜನ್ಮ ದಿನಾಂಕ, ವರ್ಗದಂತಹ ವೈಯಕ್ತಿಕ ಮಾಹಿತಿ AI ಗೆ ಕಳುಹಿಸುವುದಿಲ್ಲ.

## Track A: Private sector

### Why the current radar finds so little

*Chart: Only 4 of 4,769 fetched jobs survive the filters (spike\_log.csv on the spike-data branch, 6 daily runs 12 to 17 Dec 2026)*

The losses are at the first two steps: 82% of fetched jobs are outside India, and 88% of the India jobs are not software roles. Of the 4 that pass, only 2 are real fits (Stripe “Software Engineer, New Grad” and Rubrik “Software Engineer (UI) - Winter Intern”, both Bengaluru); the others are a San Francisco internship and a recruitment trainee. After day 1 the count of new jobs was 0 every day, so these 31 boards add almost nothing new. Adzuna failed every day because its keys are not set.

### Private sources, in build order

Each source below is the same JSON that the company’s own careers page loads in your browser. None needs a login or a key. The Workday, Eightfold and Amazon endpoints are not documented contracts, so each adapter must fail softly and the daily health warning (already in the radar) must flag a source that returns zero jobs.

| Order | Source | How the radar asks for India jobs | Companies to start with | Why it matters |
| --- | --- | --- | --- | --- |
| 1 | Workday career sites | `POST https://{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs`, 20 per page. First call reads the location facets, then pages only the Bengaluru, Hyderabad and India facet values. Job text from the per-job GET, only for jobs that pass the title filter. ([write-up](https://dev.to/udaninn/workday-job-boards-have-a-json-api-too-its-just-better-hidden-23fl)) | Walmart Global Tech, Intel, NVIDIA, Salesforce, Adobe (also its university site), PayPal, Mastercard, Target, Dell, HP, Autodesk, Workday, Broadcom, Analog Devices, Micron, KLA, Thomson Reuters, Wells Fargo, Fidelity, Accenture | The biggest gap. Most large GCCs in Bengaluru and Hyderabad hire freshers through Workday. |
| 2 | Amazon Jobs | `GET https://www.amazon.jobs/en/search.json` with country India, city, `sort=recent`, 100 per page. Description and qualifications come in the list, so no second call. | Amazon, AWS | Amazon posts hundreds of India SDE I and support roles; one call covers it. |
| 3 | Eightfold career sites | `GET https://{host}/api/apply/v2/jobs?domain={domain}&location=Bengaluru&start=0&num=10`, the call behind the careers search page. ([Eightfold sites](https://apify.com/joesimo/eightfold-jobs.md)) | Microsoft, Qualcomm, American Express | Microsoft and Qualcomm are top fresher payers in both cities. |
| 4 | Oracle Cloud Recruiting | `GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?finder=findReqs;siteNumber=...,location=India,sortBy=POSTING_DATES_DESC`. This is Oracle’s [documented REST resource](https://docs.oracle.com/en/cloud/saas/human-resources/farws/op-recruitingcejobrequisitions-get.html). | Oracle, JPMorgan Chase, Texas Instruments | Oracle and JPMorgan run large Bengaluru and Hyderabad fresher intakes. |
| 5 | More boards on the ATSs we already read | Run the existing discovery tool on a longer list of India product companies and GCCs. Add Visa, ServiceNow, Bosch on SmartRecruiters. | About 40 more names | Cheap: no new code. |
| 6 | Off-campus programme page watcher | Fetch a fixed list of programme pages once a day, store a hash of the main text, email when it changes. | TCS NQT, Infosys, Wipro Elite NTH, Accenture, Cognizant GenC, Capgemini, HCLTech, IBM | These open a few times a year and are the biggest fresher intakes in India. They are not posted as normal jobs. |
| 7 | LinkedIn and Naukri alert emails (already built) | Reads your own alert emails from Gmail. | Everyone else, including Google, Flipkart, PhonePe, Razorpay, Zoho | Covers companies with no public API. Needs the Gmail secret. |

Google’s careers site has no public JSON, so Google stays on alert emails.

### Private search filters

Every filter is a line in `config.yaml`. A filter marked Hard drops the job; Soft only moves it up or down the ranking, so you never lose a good job to one missing word.

| Filter | Choices | Hard or Soft | Where the radar reads it |
| --- | --- | --- | --- |
| City | Bengaluru first, then other Karnataka cities, Hyderabad, remote India | Hard | Location field; Workday and Oracle location facets; Amazon city |
| Experience level | Fresher, clear entry level (SDE I, Engineer I, Associate, Graduate, New Grad, Campus, Early Career, Trainee, Apprentice), unclear (shown as Maybe), senior (dropped) | Hard for senior, Soft for the rest | Title words, then “0-2 years” in the job text or Amazon basic qualifications |
| Maximum years asked | 0, 1 or 2 | Hard | Job text |
| Role family | Backend, full stack, frontend, data, ML and AI, QA and SDET, DevOps and cloud, IT support (each on or off) | Hard | Title and job category |
| Skills | Must have (Python, SQL), nice to have (React, FastAPI, Docker and others) | Soft | Job text, with synonyms |
| Degree and batch | MCA accepted; drop “B.E./B.Tech only”; match your graduation year when a batch is named | Hard | Job text |
| Company tier | Tier 1, tier 2, others, plus a never-show list | Soft (never-show is Hard) | Company name after alias cleanup |
| Pay | Minimum stated pay in lakh a year, when the job states it | Soft | Job text; Adzuna salary |
| Freshness | Posted in the last 1, 3 or 7 days | Hard | Posted date; Workday “Posted 3 Days Ago” converted |
| Work mode | Onsite, hybrid, remote | Soft | Location text and workplace field |
| Job type | Full time, internship, apprenticeship, contract (each on or off) | Hard | Employment type field and title |
| Service bond | Flag jobs that ask for a bond or service agreement | Soft (shown as a warning) | Job text |
| Apply route | Direct company form, email, or third-party site | Soft (direct ranks higher) | Apply URL |
| JD fit score | Minimum score from the rule-based screen | Hard | Existing screen module |

### Private collection rules

1. Ask each source for India only, so the run downloads hundreds of jobs, not thousands. Total load stays near 150 to 300 requests a day.
2. Fetch full job text only for jobs that pass the title, city and level filters.
3. Remove duplicates across sources by company alias, cleaned title and city, keeping the official copy.
4. A board with no relevant job in 30 days moves from daily to weekly checks.
5. Each source fails softly, and the daily health line warns when a source returns zero jobs.

## Track B: Government sector

Government vacancies come as notifications, not job posts: one PDF per recruitment, open for 3 to 6 weeks, with eligibility rules on qualification, age, category and domicile. So this track watches each official recruitment page once a day, spots new notification links, downloads only the IT-related PDFs, and reads the rules out of them. None of these sites offer an API; UPSC is the one with an [RSS feed of recruitment advertisements](https://www.upsc.gov.in/rss-feed/).

### Government sources

| Group | Official sources to watch | How the radar collects | Posts that often fit an MCA graduate |
| --- | --- | --- | --- |
| Central commissions | UPSC, SSC | UPSC RSS feed; SSC notice page watcher | UPSC ads for Assistant Programmer, System Analyst and similar; SSC CGL (any graduate) |
| Karnataka | KPSC, KEA (it runs many state department and board recruitments), Centre for e-Governance Karnataka | Notice page watcher | Assistant Programmer, Computer Programmer, IT posts in state boards and corporations |
| Telangana | TGPSC, Telangana state boards | Notice page watcher | Programmer and IT posts in state departments |
| IT and research bodies | NIELIT (runs NIC and MeitY recruitment), C-DAC, ISRO, DRDO, CSIR labs, IISc and IIIT Bangalore staff posts | Careers page watcher | Scientist B, Scientific Assistant, Project Engineer, Project Associate |
| PSUs in Bengaluru and Hyderabad | BEL, HAL, BEML, ECIL, BHEL, NMDC | Careers page watcher | Trainee Engineer, Project Engineer (many need B.E.; the parser checks) |
| Banks and finance | IBPS, SBI, RBI, NABARD, Canara Bank, Union Bank | Recruitment page watcher | Specialist Officer (IT), Assistant Manager (IT), Probationary Officer (any graduate) |
| Official catch-alls | Employment News (weekly, Ministry of Information and Broadcasting), National Career Service portal | Weekly fetch; NCS public search if it stays open without login | Anything the list above misses |

The exact page address for each body is checked during the build, because several of these sites move pages every year.

### How government collection works

1. Fetch each watched page once a day and pull every notification link with its title.
2. A link not seen before is a new notification. This is more reliable than hashing the whole page, which changes for unrelated reasons.
3. Keep the notification only if its title has IT words: programmer, computer, IT, software, system analyst, data, scientist, engineer, technical assistant, MCA. Titles that only say “Recruitment 2026” are kept and judged from the PDF.
4. Download the PDF and extract its text with a free Python library. Pull out: post names, number of vacancies, qualification, age limit and cut-off date, relaxations, pay level, fee, selection steps, start and last date, and posting location.
5. Check each post against your profile and the filters below. Posts that pass go to the email; posts the parser could not read fully go to a “check yourself” list with the PDF link.
6. Remind you 7 days and 2 days before the last date of anything you marked as “will apply”.
7. Be polite to slow government servers: one request per page per day, long timeouts, at most one retry, and respect each site’s robots rules.

### Government search filters

Your profile (date of birth, category, degree and marks, home state, languages) goes in your private config, so the radar can judge eligibility the way the notification does.

| Filter | Choices | Hard or Soft | Where the radar reads it |
| --- | --- | --- | --- |
| Qualification | MCA; any graduate; BCA or B.Sc computer science; drop “B.E./B.Tech only” and “M.Tech only” | Hard | Eligibility section of the PDF |
| Minimum marks | Your percentage against the stated minimum | Hard | Eligibility section |
| Age | Your age on the notification’s cut-off date, after relaxation for your category (central rules give OBC 3 years, SC and ST 5, PwBD 10; state rules differ and are read from the PDF) | Hard | Age limit section |
| Category vacancies | Show only posts with seats open to your category | Soft | Vacancy table |
| Domicile and language | Karnataka domicile or Kannada knowledge for KPSC and KEA; Telangana local cadre for TGPSC | Hard | Eligibility section |
| Organisation type | Central government, state government, PSU, bank, research or education body, autonomous body (each on or off) | Hard | Source list |
| Post family | Programmer and IT officer, scientist and engineer, technical assistant, clerk and data entry, teaching (each on or off) | Hard | Post name |
| Pay | Minimum pay level (7th Pay Commission level, for example Level 6 and above) or minimum monthly pay | Soft | Pay section |
| Job tenure | Permanent, contract, project-based (each on or off) | Hard | Post description |
| Selection mode | Written exam, GATE score, interview only, walk-in | Soft | Selection section |
| Experience asked | 0 years only, or up to 2 | Hard | Eligibility section |
| Last date | Still open; closing within 7, 14 or 30 days | Hard for closed | Important dates section |
| Posting location | Bengaluru, anywhere in Karnataka, Hyderabad, all-India transferable | Soft | Post description |
| Application fee | Show fee and whether your category is exempt | Soft (shown only) | Fee section |
| Service bond | Flag a bond or minimum service period | Soft (shown as a warning) | Terms section |

Expected volume, as an estimate: 3 to 10 relevant government notifications a month, most of them from Karnataka bodies, NIELIT, C-DAC and banks.

## AI layer with OpenRouter (optional)

OpenRouter’s free models can do the two jobs rules do badly: judging how well a job description fits you, and reading messy government notification PDFs into clean fields. The AI only reads and scores; your code still decides eligibility and what reaches the email. If the key is missing, the daily limit is used up, or a reply is malformed, the radar falls back to the rule-based screen, so a run never fails because of the AI.

### What the AI does

| Use | Input sent to the model | What comes back (checked JSON) | Calls a day (estimate) |
| --- | --- | --- | --- |
| Job fit score (private) | Job title and text plus your skills list, 5 jobs per call, only jobs that passed the Hard filters | Fit score 0 to 100, matched skills, missing skills, years asked, fresher OK, MCA accepted, bond, red flags, one-line reason | 4 to 8 |
| Level check for Maybe jobs | Job text of jobs with no stated level | Fresher, entry, mid or senior, with the sentence that shows it | 1 to 2 |
| Notification reader (government) | Text of one notification PDF, in parts if long | Each post with vacancies, qualification, minimum marks, age limit and cut-off date, relaxations, domicile and language rules, pay level, fee, selection steps, start and last date | 1 to 3 |
| Kannada line per government notification | The extracted fields | One short Kannada sentence for the email | 0 (done in the same call as the reader) |
| Apply helper drafts | Job text and your resume points | Draft answers to free-text form questions, for you to edit before you press Submit | 0 to 10, only when you ask |

Total stays near 10 to 25 calls a day, inside the free limit.

### Limits and cost

- Free models (names ending in `:free`) allow 20 requests a minute and 50 a day. A one-time purchase of 10 credits (about US$10) raises this to 1,000 a day ([OpenRouter limits](https://openrouter.ai/docs/api/reference/limits.md)). The plan fits in 50, so ₹0 still holds; the top-up is optional.
- The radar checks remaining free calls at the start of each run with the key endpoint, and spends them in priority order: government notifications first (rare, high value), then job fit scores for tier 1 companies, then the rest.
- Every result is cached by a hash of the job text, so a job is never scored twice.

### Models

- The model list lives in config, because the free line-up changes often. Start with `openai/gpt-oss-120b:free`, then `meta-llama/llama-3.3-70b-instruct:free` as the fallback ([free models named by OpenRouter](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/)).
- Ask for structured output (`response_format` with a strict JSON schema) and route only to providers that support it ([structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs.md)). Pydantic validates each reply; anything that fails validation counts as no answer and the rules take over.
- A weekly health line reports how often each model answered, failed or disagreed with the rules, so a weak model is easy to swap.

### Privacy and safety

- The key is stored only as the `OPENROUTER_API_KEY` GitHub secret and is never printed in logs. Do not paste it in any chat.
- Free model providers may keep prompts. So the radar sends job text and your skills list only, never your name, date of birth, category, marks or contact details. Age and category checks run in your own code.
- Text inside a job post or PDF is treated as data. The prompt tells the model to ignore any instructions written in it, and the fixed JSON schema limits what a reply can contain.

## Build plan

Build the private track first because it already has a working pipeline; the government track adds a new kind of source beside it. Each step is one pull request on top of the build-finish branch.

| Step | Track | What gets built | Done when |
| --- | --- | --- | --- |
| 1 | Private | Probe run in GitHub Actions; script saved in project files | Each Workday, Eightfold, Oracle and Amazon address is confirmed or corrected |
| 2 | Private | Workday adapter with India location facets, 20 companies in config | Spike shows Workday jobs passing the filters |
| 3 | Private | Amazon, Eightfold and Oracle adapters, tests from saved replies | All four sources in the daily run |
| 4 | Private | Filter table above in config, Maybe tier, posted-date parsing, cross-source duplicates | Spike shows 15 or more relevant jobs on day 1 (estimate) |
| 5 | Government | Source list file (body, page address, link pattern), page watcher, UPSC RSS reader | New notifications detected for a week with no false alarms |
| 6 | Government | PDF reader for dates, age, qualification, pay, vacancies; IT keyword gate | Fields read correctly on 20 saved real notifications |
| 7 | Government | Eligibility check against your profile, government filter table in config | Ineligible posts drop out; unreadable ones go to “check yourself” |
| 8 | Both | Email with two sections (private queue, government notifications by last date), deadline reminders, dashboard tab for government | One email a day with both tracks |
| 9 | Private | Off-campus programme watcher (TCS NQT, Infosys, Wipro, Accenture, Cognizant GenC), reusing the step 5 page watcher | Programme openings show in the private section |

AI steps, after step 8:

| Step | Track | What gets built | Done when |
| --- | --- | --- | --- |
| 10 | Both | OpenRouter client: model list from config, strict JSON schema, daily budget check, cache, fallback to rules | Runs with and without the key give the same email shape |
| 11 | Private | AI job fit score and level check, merged into ranking | On 50 hand-labelled jobs, AI plus rules beats rules alone |
| 12 | Government | AI notification reader feeding the eligibility check, plus the Kannada line | Fields correct on the same 20 saved notifications as step 6 |
| 13 | Private | Apply helper drafts for free-text questions | Drafts appear in the apply assistant for you to edit |

Expected result, as an estimate until the spike runs: 15 to 40 relevant private jobs in the first week, then 5 to 15 new ones a day, plus 3 to 10 government notifications a month.

## What you need to do

- [ ] Add the `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD` repository secrets, and turn on LinkedIn and Naukri job alerts for Bengaluru and Hyderabad fresher software roles.
- [ ] Optional: add `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` from [developer.adzuna.com](https://developer.adzuna.com). Adzuna has failed on every spike run because these are missing.
- [ ] For the government track, put your date of birth, category, degree marks, home state and languages in the private config. Never put them in a chat or a public file.
- [ ] Tick the organisation types and post families you want in each filter table, and add or remove companies and government bodies.
- [ ] Add your OpenRouter key as the `OPENROUTER_API_KEY` repository secret (repo Settings, then Secrets and variables, then Actions). Do not paste it in a chat.

## Sources

- [Workday career sites JSON write-up](https://dev.to/udaninn/workday-job-boards-have-a-json-api-too-its-just-better-hidden-23fl)
- [Oracle Cloud Recruiting job requisitions REST resource](https://docs.oracle.com/en/cloud/saas/human-resources/farws/op-recruitingcejobrequisitions-get.html)
- [Eightfold career sites (Microsoft, Qualcomm)](https://apify.com/joesimo/eightfold-jobs.md)
- [Amazon Jobs search JSON](https://apify.com/automation-lab/amazon-jobs-scraper.md)
- Spike data: `spike_log.csv` on the `spike-data` branch of job-radar
- [UPSC RSS feed of recruitment advertisements](https://www.upsc.gov.in/rss-feed/)
- [National Career Service vacancy report (Telangana Today)](https://telanganatoday.com/over-1-million-vacancies-active-on-national-career-service-portal-says-labour-ministry)
- [OpenRouter rate limits](https://openrouter.ai/docs/api/reference/limits.md)
- [OpenRouter structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs.md)
- [OpenRouter free models compared](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/)
