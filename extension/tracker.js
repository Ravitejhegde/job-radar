// Job Radar: remember the jobs you apply to on ANY job site (v1.7.0).
//
// Runs on every page, but stays quiet unless the page is a job posting or an application form:
// 1. On a job page it reads the job (title, company, location, salary, experience, JD) from the
//    page you are looking at. That stays in this browser (the extension's memory for this tab).
// 2. When you press Submit / Submit application / Apply (one-click sites like Naukri), it
//    watches for the "application sent" / "thank you for applying" message.
// 3. Then it saves the job in Job Radar > Applications as Applied, and shows a small note with
//    Undo. It never presses anything and never fills anything by itself.
// Pages opened with Apply in Job Radar are handled by the autofill flow, not here.
(() => {
  if (window.__jrTrack) return
  window.__jrTrack = true
  const hasChrome = typeof chrome !== 'undefined' && !!chrome.runtime?.id
  const TOP = window === window.top
  const host = location.hostname.replace(/^www\./, '')
  const clean = (s) => String(s || '').replace(/\s+/g, ' ').trim()
  const txt = (el) => clean(el ? (el.innerText || el.textContent || '') : '')
  const meta = (n) => document.querySelector(`meta[property="${n}"],meta[name="${n}"]`)?.content || ''
  // cookie banners, consent pop-ups and site chrome are never the job
  const NOISE = '[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[id*="onetrust" i],[class*="gdpr" i],[aria-modal="true"],nav,footer'
  const JUNK = /cookie|consent|privacy|we use|javascript|sign ?in|log ?in|page not found|access denied|just a moment|^loading|^untitled$|^(home|careers?|jobs?|apply|search)$/i
  const isUrl = (t) => /^\s*(https?:\/\/|www\.)\S+$/.test(t) || (t.length > 40 && !/\s/.test(t))
  const good = (t) => !!t && !JUNK.test(t) && !isUrl(t)
  const first = (sels) => {
    for (const s of sels || []) {
      try {
        for (const el of document.querySelectorAll(s)) {
          const nz = el.closest(NOISE)
          if (nz && nz !== document.body && nz !== document.documentElement) continue
          const t = txt(el)
          if (good(t)) return t
        }
      } catch (e) { /* bad selector on this browser */ }
    }
    return ''
  }
  const longest = (sels) => {
    let best = ''
    for (const s of sels || []) {
      try { for (const el of document.querySelectorAll(s)) { const t = txt(el); if (t.length > best.length) best = t } } catch (e) {}
    }
    return best
  }
  const htmlText = (h) => {
    try { return clean(new DOMParser().parseFromString(String(h || ''), 'text/html').body.textContent) } catch (e) { return '' }
  }

  // ------------------------------------------------------------ 1. schema.org JobPosting
  // Most career sites (and Google for Jobs listings) put the whole job in the page as JSON-LD.
  function ldJob() {
    for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
      let d
      try { d = JSON.parse(s.textContent) } catch (e) { continue }
      const stack = [d]
      while (stack.length) {
        const x = stack.pop()
        if (!x || typeof x !== 'object') continue
        if (Array.isArray(x)) { stack.push(...x); continue }
        const t = x['@type']
        if (t === 'JobPosting' || (Array.isArray(t) && t.includes('JobPosting'))) return x
        if (x['@graph']) stack.push(x['@graph'])
        if (x.mainEntity) stack.push(x.mainEntity)
      }
    }
    return null
  }
  function fromLd(j) {
    const org = j.hiringOrganization
    const company = typeof org === 'string' ? org : (org?.name || '')
    const locs = [].concat(j.jobLocation || []).map((l) => {
      const a = l?.address || l || {}
      if (typeof a === 'string') return a
      const c = a.addressCountry
      return [a.addressLocality, a.addressRegion, typeof c === 'string' ? c : c?.name]
        .filter((x) => typeof x === 'string' && x).join(', ')
    }).filter(Boolean)
    const remote = /TELECOMMUTE/i.test(JSON.stringify(j.jobLocationType || ''))
    let salary = ''
    const bs = j.baseSalary || j.estimatedSalary
    const b = Array.isArray(bs) ? bs[0] : bs
    if (b && typeof b === 'object') {
      const v = (typeof b.value === 'object' ? b.value : { value: b.value }) || {}
      const lo = v.minValue ?? v.value, hi = v.maxValue
      if (lo) salary = clean(`${b.currency || v.currency || ''} ${lo}${hi && hi !== lo ? ' - ' + hi : ''} ${v.unitText ? '/ ' + String(v.unitText).toLowerCase() : ''}`)
    } else if (typeof bs === 'string' || typeof bs === 'number') salary = String(bs)
    const ex = j.experienceRequirements
    const months = ex && typeof ex === 'object' ? ex.monthsOfExperience : null
    const experience = months != null && months !== '' ? `${Math.round((Number(months) / 12) * 10) / 10}+ years`
      : (typeof ex === 'string' ? clean(ex).slice(0, 80) : '')
    return {
      title: clean(j.title || j.name), company: clean(company),
      location: locs.join(' | ') || (remote ? 'Remote' : ''), salary, experience,
      work_mode: remote ? 'Remote' : '', jd: htmlText(j.description).slice(0, 30000),
      posted: String(j.datePosted || '').slice(0, 10),
    }
  }

  // ------------------------------------------------------------ 2. known job sites
  // Selectors change often; each list is tried in order and the generic reader fills the rest.
  const SITES = [
    { re: /(^|\.)linkedin\.com$/, site: 'LinkedIn',
      title: ['.job-details-jobs-unified-top-card__job-title', '.jobs-unified-top-card__job-title', '.top-card-layout__title', '.jobs-details-top-card__job-title'],
      company: ['.job-details-jobs-unified-top-card__company-name a', '.job-details-jobs-unified-top-card__company-name', '.jobs-unified-top-card__company-name', '.topcard__org-name-link', '.jobs-details-top-card__company-url'],
      location: ['.job-details-jobs-unified-top-card__primary-description-container .tvm__text', '.job-details-jobs-unified-top-card__bullet', '.jobs-unified-top-card__bullet', '.topcard__flavor--bullet'],
      jd: ['#job-details', '.jobs-description__content', '.jobs-box__html-content', '.show-more-less-html__markup'] },
    { re: /(^|\.)naukri\.com$/, site: 'Naukri', oneClick: true,
      title: ['[class*="jd-header-title"]', '.jd-header-title', 'h1'],
      company: ['[class*="jd-header-comp-name"] a', '[class*="jd-header-comp-name"]', '.jd-header-comp-name a'],
      location: ['[class*="jhc__location"]', '.location .loc'],
      experience: ['[class*="jhc__exp"]', '.exp'],
      salary: ['[class*="jhc__salary"]', '.salary'],
      jd: ['[class*="dang-inner-html"]', '[class*="job-desc"]', '.job-desc'] },
    { re: /(^|\.)indeed\.(com|co\.in|in)$/, site: 'Indeed',
      title: ['[data-testid="jobsearch-JobInfoHeader-title"]', '.jobsearch-JobInfoHeader-title', 'h1'],
      company: ['[data-testid="inlineHeader-companyName"]', '[data-company-name="true"]', '.jobsearch-CompanyInfoContainer a'],
      location: ['[data-testid="inlineHeader-companyLocation"]', '[data-testid="job-location"]', '[data-testid="jobsearch-JobInfoHeader-companyLocation"]'],
      salary: ['#salaryInfoAndJobType', '[data-testid="jobsearch-OtherJobDetailsContainer"] [class*="salary"]'],
      jd: ['#jobDescriptionText'] },
    { re: /(^|\.)glassdoor\.(com|co\.in)$/, site: 'Glassdoor',
      title: ['[data-test="job-title"]', '[class*="JobDetails_jobTitle"]', 'h1'],
      company: ['[data-test="employer-name"]', '[class*="EmployerProfile_employerName"]'],
      location: ['[data-test="location"]'], salary: ['[data-test="detailSalary"]'],
      jd: ['[class*="JobDetails_jobDescription"]', '.jobDescriptionContent'] },
    { re: /(^|\.)foundit\.(in|com)$|(^|\.)monsterindia\.com$/, site: 'foundit', oneClick: true,
      title: ['.jd-header h1', '.job-tittle h1', 'h1'], company: ['.jd-header .company-name', '.job-tittle .company-name a', '.company-name'],
      location: ['.jd-header .details .loc', '.job-tittle .details .loc', '[class*="location"]'], experience: ['.exp', '[class*="experience"]'],
      jd: ['.jd-description', '.job-description-content', '[class*="jobDescription"]'] },
    { re: /(^|\.)internshala\.com$/, site: 'Internshala',
      title: ['.profile_on_detail_page', '.heading_4_5.profile', '.profile'], company: ['.company_name a', '.company_name', '.link_display_like_text'],
      location: ['#location_names', '.location_link'], salary: ['.stipend', '.salary'],
      jd: ['.internship_details', '.text-container'] },
    { re: /(^|\.)instahyre\.com$/, site: 'Instahyre', oneClick: true,
      title: ['.job-title', 'h1'], company: ['.company-name', '[class*="company"] h2'], location: ['.job-locations', '[class*="location"]'], jd: ['.job-description', '[class*="description"]'] },
    { re: /(^|\.)(iimjobs|hirist)\.(com|tech)$/, site: 'Hirist/iimjobs', oneClick: true, title: ['h1'], jd: ['.jobDesc', '[class*="job-description"]'] },
    { re: /(^|\.)cutshort\.io$/, site: 'Cutshort', oneClick: true, title: ['h1'], company: ['[class*="companyName"]'], jd: ['[class*="jobDescription"]'] },
    { re: /(^|\.)wellfound\.com$|(^|\.)angel\.co$/, site: 'Wellfound', title: ['h1', '[class*="jobTitle"]'], company: ['[class*="companyName"]', 'h2 a'], jd: ['[class*="description"]'] },
    { re: /(^|\.)apna\.co$/, site: 'apna', oneClick: true, title: ['h1'], company: ['[class*="CompanyName"]', '[class*="company"]'], jd: ['[class*="JobDescription"]', '[class*="description"]'] },
    { re: /(^|\.)shine\.com$/, site: 'Shine', oneClick: true, title: ['h1'], company: ['[class*="jobCard_companyName"]', '[class*="company"]'], jd: ['[class*="jobDetail"]', '[class*="description"]'] },
    { re: /(^|\.)timesjobs\.com$/, site: 'TimesJobs', oneClick: true, title: ['h1'], company: ['.jd-header h2', '[class*="company"]'], jd: ['.jd-desc', '[class*="job-description"]'] },
    { re: /myworkdayjobs\.com$|myworkdaysite\.com$/, site: 'Workday',
      title: ['[data-automation-id="jobPostingHeader"]', 'h2[data-automation-id]'], location: ['[data-automation-id="locations"] dd', '[data-automation-id="locations"]'],
      jd: ['[data-automation-id="jobPostingDescription"]'], companyFromHost: (h) => h.split('.')[0] },
    { re: /greenhouse\.io$/, site: 'Greenhouse',
      title: ['.app-title', '.job__title h1', 'h1.section-header', 'h1'], company: ['.company-name', '.job__header .company'], location: ['.location', '.job__location'],
      jd: ['#content', '.job__description', '#app_body'], companyFromPath: true },
    { re: /lever\.co$/, site: 'Lever',
      title: ['.posting-headline h2', 'h2'], location: ['.posting-categories .location', '.location'], work_mode: ['.posting-categories .workplaceTypes'],
      jd: ['[data-qa="job-description"]', '.section-wrapper.page-full-width', '.content'], companyFromPath: true },
    { re: /ashbyhq\.com$/, site: 'Ashby', title: ['h1'], location: ['[class*="_location"]'], jd: ['[class*="_descriptionText"]', '[class*="description"]'], companyFromPath: true },
    { re: /smartrecruiters\.com$/, site: 'SmartRecruiters', title: ['h1.job-title', 'h1'], company: ['[itemprop="hiringOrganization"] [itemprop="name"]'], location: ['.job-detail-location', '[itemprop="jobLocation"]'], jd: ['[itemprop="description"]', '.job-sections'], companyFromPath: true },
    { re: /workable\.com$/, site: 'Workable', title: ['h1'], location: ['[data-ui="job-location"]'], jd: ['[data-ui="job-description"]', 'section'], companyFromPath: true },
    { re: /icims\.com$/, site: 'iCIMS', title: ['.iCIMS_Header h1', 'h1'], location: ['.iCIMS_JobHeaderTag .iCIMS_JobHeaderData', '[class*="header-location"]'], jd: ['.iCIMS_JobContent', '.iCIMS_InfoMsg_Job'] },
    { re: /successfactors\.(com|eu)$|jobs\.sap\.com$/, site: 'SuccessFactors', title: ['[data-careersite-propertyid="title"]', '#job-title', 'h1'], location: ['[data-careersite-propertyid="city"]', '[data-careersite-propertyid="location"]'], jd: ['[data-careersite-propertyid="description"]', '.jobdescription'] },
    { re: /taleo\.net$/, site: 'Taleo', title: ['.titlepage', 'h1'], jd: ['.editablesection', '#requisitionDescriptionInterface'] },
    { re: /oraclecloud\.com$/, site: 'Oracle', title: ['.job-details__title', 'h1'], location: ['.job-details__subtitle', '[class*="location"]'], jd: ['.job-details__description-content', '[class*="description"]'] },
    { re: /darwinbox\.(com|in)$/, site: 'Darwinbox', title: ['h1', '.job-title', '[class*="jobTitle"]'], location: ['[class*="location"]'], jd: ['[class*="description"]'], companyFromHost: (h) => h.split('.')[0].replace(/(global|careers|jobs)$/, '') },
    { re: /keka\.com$/, site: 'Keka', title: ['h1', '.job-title'], location: ['[class*="location"]'], jd: ['.job-description', '[class*="description"]'], companyFromHost: (h) => h.split('.')[0] },
    { re: /zohorecruit\.(com|in)$/, site: 'Zoho Recruit', title: ['h1', '.job-title'], jd: ['#jobdescription', '[class*="description"]'], companyFromHost: (h) => h.split('.')[0] },
    { re: /freshteam\.com$/, site: 'Freshteam', title: ['h1', '.job-title'], jd: ['.job-details', '[class*="description"]'], companyFromHost: (h) => h.split('.')[0] },
    { re: /amazon\.jobs$/, site: 'Amazon', title: ['h1.title', 'h1'], location: ['.location-icon + *', '.association-content .location'], jd: ['#job-detail-body', '.section.description'], fixedCompany: 'Amazon' },
    { re: /careers\.google\.com$|google\.com$/, site: 'Google Careers', title: ['h2.p1N2lc', 'h1'], jd: ['.DkhPwc', '[class*="description"]'], fixedCompany: 'Google', pathRe: /\/(jobs|careers)\// },
  ]
  const rule = SITES.find((s) => s.re.test(location.hostname))

  // The job's own link (LinkedIn and Indeed list pages show one job by an id in the URL).
  function jobUrl() {
    const u = new URL(location.href)
    if (/linkedin\.com$/.test(u.hostname)) {
      const id = u.searchParams.get('currentJobId') || (u.pathname.match(/\/jobs\/view\/(?:[^/]*?-)?(\d{6,})/) || [])[1]
      if (id) return `https://www.linkedin.com/jobs/view/${id}/`
    }
    if (/indeed\./.test(u.hostname)) {
      const jk = u.searchParams.get('vjk') || u.searchParams.get('jk')
      if (jk) return `https://${u.hostname}/viewjob?jk=${jk}`
    }
    const can = document.querySelector('link[rel="canonical"]')?.href
    if (can && /^https?:/.test(can)) {
      try { if (new URL(can).hostname.replace(/^www\./, '') === host && new URL(can).pathname.length > 1) return can.split('#')[0] } catch (e) {}
    }
    u.hash = ''
    return u.href
  }

  const SITE_SUFFIX = /\s*[|\-–—·:]\s*(linkedin|indeed(\.com)?|naukri(\.com)?|glassdoor|foundit|monster|internshala|instahyre|wellfound|careers?|jobs?|job portal|apply now)\b.*$/i
  function tidyTitle(t, company) {
    let x = clean(t).replace(SITE_SUFFIX, '')
    if (company) x = x.replace(new RegExp(`\\s*(at|@|[-|–—])\\s*${company.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}.*$`, 'i'), '')
    x = x.replace(/^(job (application|details) for|apply for|apply to|job:)\s*/i, '').replace(/\s*\(job id[^)]*\)\s*$/i, '')
    return x.slice(0, 200)
  }
  const companyFromHost = () => {
    const parts = host.split('.')
    const skip = /^(careers?|jobs?|apply|join|hiring|talent|work|recruit(ing|ment)?)$/
    const p = parts.find((x) => !skip.test(x)) || parts[0]
    return /^[\d.]+$|^localhost$/.test(host) ? '' : p
  }

  // ------------------------------------------------------------ 3. read the job on this page
  function extract() {
    const ld = ldJob()
    const out = ld ? fromLd(ld) : { title: '', company: '', location: '', salary: '', experience: '', work_mode: '', jd: '', posted: '' }
    let how = ld ? 'schema' : ''
    if (rule && (!rule.pathRe || rule.pathRe.test(location.pathname))) {
      const site = {
        title: first(rule.title), company: first(rule.company), location: first(rule.location),
        salary: first(rule.salary), experience: first(rule.experience), work_mode: first(rule.work_mode),
        jd: longest(rule.jd),
      }
      // on list pages (LinkedIn, Naukri, Indeed) the site's own panel is the job you are on
      for (const k of Object.keys(site)) if (site[k] && (!out[k] || ['title', 'company', 'location'].includes(k))) out[k] = site[k]
      if (site.jd && site.jd.length > (out.jd || '').length) out.jd = site.jd
      if (site.title) how = how ? how + '+site' : 'site'
      const path = location.pathname.split('/').filter(Boolean)
      if (!out.company && rule.fixedCompany) out.company = rule.fixedCompany
      if (!out.company && rule.companyFromPath && path[0] && !/^(embed|jobs?|j|o|en|en-us|v\d)$/i.test(path[0])) out.company = decodeURIComponent(path[0]).replace(/[-_]+/g, ' ')
      if (!out.company && rule.companyFromHost) out.company = rule.companyFromHost(location.hostname)
    }
    const body = (document.body?.innerText || '').slice(0, 60000)
    // a title cut short ("AI/ML Trainee...") is swapped for a fuller one that starts the same
    const cands = [out.title, first(['h1']), first(['h2']), meta('og:title'), meta('twitter:title'), document.title]
      .map(clean).filter(good)
    if (!good(out.title)) out.title = cands[0] || ''
    if (/(\.\.\.|…)$/.test(out.title)) {
      const stem = out.title.replace(/(\.\.\.|…)$/, '').trim().toLowerCase()
      out.title = cands.find((c) => c.toLowerCase().startsWith(stem) && !/(\.\.\.|…)$/.test(c)) || out.title
    }
    if (!good(out.company)) out.company = ''
    if (!out.company) {
      try { // ?company=acmeP on SuccessFactors and similar portals
        const qc = new URL(location.href).searchParams.get('company')
        if (qc && /[a-z]{3}/i.test(qc)) out.company = qc.replace(/(?<=[a-z])(P\d*|T\d+)$/, '').replace(/[-_]+/g, ' ')
      } catch (e) {}
    }
    if (!out.company) out.company = clean(meta('og:site_name')).replace(/\s*(careers?|jobs?)$/i, '')
    if (!out.company) { // the company's logo in the page header ("Yash Technologies logo")
      const img = [...document.querySelectorAll('header img[alt], [class*="logo" i] img[alt], img[class*="logo" i][alt], img[id*="logo" i][alt]')]
        .map((i) => clean(i.alt).replace(/\s*(company\s+)?logo\s*$/i, '').replace(/^logo\s*(of\s*)?/i, '')).find((a) => a.length > 1 && a.length < 60 && good(a))
      out.company = img || companyFromHost()
    }
    if (!out.location) {
      const m = body.match(/(?:^|\n)\s*(?:job\s+)?locations?\s*[:\-]?\s*\n?\s*([^\n]{2,80})/i)
      if (m) out.location = clean(m[1])
    }
    if (!out.experience) {
      const m = (out.jd + '\n' + body).match(/(\d{1,2}\s*(?:-|to|–)\s*\d{1,2}|\d{1,2}\s*\+?)\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+(?:relevant|work|professional))?\s*(?:experience|exp)?/i)
      if (m) out.experience = clean(m[0]).slice(0, 40)
      else if (/\bfreshers?\b|\b0\s*(?:-|to)\s*\d\s*(?:years?|yrs)/i.test(out.jd + ' ' + body)) out.experience = 'Fresher'
    }
    if (!out.work_mode) {
      if (/\bhybrid\b/i.test(out.location + ' ' + body.slice(0, 3000))) out.work_mode = 'Hybrid'
      else if (/\b(remote|work from home|wfh)\b/i.test(out.location + ' ' + body.slice(0, 3000))) out.work_mode = 'Remote'
    }
    if (!out.jd || out.jd.length < 200) {
      const g = longest(['[class*="job-description" i]', '[class*="jobdescription" i]', '[id*="job-description" i]', '[id*="jobdescription" i]', '[class*="description" i]', '[itemprop="description"]', 'article', 'main'])
      if (g.length > (out.jd || '').length) out.jd = g
    }
    if (!out.salary) {
      const m = (out.jd + '\n' + body.slice(0, 5000)).match(/(₹|\brs\.?|\binr)\s?\d[\d,.]*\s*(l|lpa|lakhs?|k)?(\s*(?:-|to)\s*(₹|rs\.?|inr)?\s?[\d,.]+\s*(l|lpa|lakhs?|k)?)?(\s*(per annum|p\.a\.|\/yr|\/month|per month|lpa))?|\b\d{1,2}(\.\d)?\s*(?:-|to)\s*\d{1,2}(\.\d)?\s*(lpa|lakhs? per annum)\b/i)
      if (m) out.salary = clean(m[0]).slice(0, 60)
    }
    out.company = clean(out.company).slice(0, 120)
    out.title = tidyTitle(out.title, out.company)
    out.location = clean(out.location).slice(0, 200)
    out.jd = clean(out.jd).slice(0, 30000)
    const jobby = /job|career|position|opening|vacanc|posting|requisition|apply|internship|hiring|recruit/i
    const score = (ld ? 3 : 0) + (how.includes('site') ? 2 : 0) + (out.jd.length > 400 ? 1 : 0) +
      (jobby.test(location.href) ? 1 : 0) + (/\bapply\b/i.test(body.slice(0, 20000)) ? 1 : 0)
    return { ...out, url: jobUrl(), page: location.href, site: rule?.site || host, how: how || 'page', score }
  }
  window.__jrExtract = extract // for the popup's "Mark applied" button

  if (!hasChrome) return // loaded outside the extension (tests): reading only
  if (/^(127\.0\.0\.1|localhost)$/.test(location.hostname)) return
  const send = (msg) => { try { return chrome.runtime.sendMessage(msg) } catch (e) { return Promise.resolve(null) } }

  // ------------------------------------------------------------ 4. notice the job you look at
  let lastSeen = ''
  function lookAtJob() {
    if (!TOP) return
    const j = extract()
    if (j.score < 3 || !j.title) return
    const key = j.url + '|' + j.title
    if (key === lastSeen) return
    lastSeen = key
    send({ type: 'jr-t-seen', job: j })
  }

  // ------------------------------------------------------------ 5. Submit and "application sent"
  const THANKS = /thank you for (applying|your application|submitting)|thanks for (applying|your application)|application (has been |was )?(successfully )?(received|submitted|sent|completed)|your application (was|has been) (sent|submitted|received)|we('ve| have) received your application|successfully (applied|submitted)|applied successfully|you (have )?(successfully )?applied|your application is (complete|on its way|in)|application sent|you've applied|you have already applied|we got your application/i
  const visible = (e) => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length))
  const fields = () => [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=search]), textarea, select')].filter(visible)
  const STRONG = /^(submit|submit (my |your |the )?application|send (my )?application|confirm and submit|review and submit|submit now|complete (my )?application|finish application|submit and apply|apply and submit)$/i
  const WEAK = /^(apply|apply now|quick apply|apply for (this )?job|apply to (this )?job|i'?m interested|send|finish|complete|confirm|done|submit profile)$/i
  const NOT = /company('?s)? (site|website)|external|easy apply|apply with|apply via|save|share|login|sign ?in|sign ?up|register/i
  let watching = 0
  let enabled = true
  let lastClick = 0
  function watchThanks(before, strong) {
    const started = Date.now()
    const my = ++watching
    const tick = () => {
      if (my !== watching) return
      const text = (document.body?.innerText || '').slice(0, 30000)
      // Naukri / foundit and friends turn the Apply button into "Applied"
      const appliedBtn = [...document.querySelectorAll('button, [role=button], a, span, div[id*="apply" i]')]
        .some((b) => visible(b) && /^applied\b/i.test(txt(b)) && txt(b).length < 30)
      if ((THANKS.test(text) && !before.thanks) || (appliedBtn && !before.applied)) {
        watching++
        send({ type: 'jr-t-done', page: location.href, confirmed: true, job: TOP ? extract() : null })
        return
      }
      const age = Date.now() - started
      // Submit pressed, the form went away, but no message: saved with "please check"
      if (strong && age > 25000 && fields().length < 2) {
        watching++
        send({ type: 'jr-t-done', page: location.href, confirmed: false, job: null })
        return
      }
      if (age < 90000) setTimeout(tick, 1500)
    }
    setTimeout(tick, 1200)
  }
  function snapshot() {
    return {
      thanks: THANKS.test((document.body?.innerText || '').slice(0, 30000)),
      applied: [...document.querySelectorAll('button, [role=button], a')].some((b) => visible(b) && /^applied\b/i.test(txt(b)) && txt(b).length < 30),
    }
  }

  // What you typed on the form (kept with the application; never passwords, IDs or bank data)
  const NEVER = /password|aadhaa?r|\bpan\b|otp|captcha|bank|ifsc|account number|ssn|cvv|card number|passport/i
  const qOf = (el) => clean(el.labels?.[0]?.innerText || el.getAttribute('aria-label') ||
    (el.getAttribute('aria-labelledby') || '').split(' ').map((id) => document.getElementById(id)?.innerText || '').join(' ') ||
    el.closest('fieldset')?.querySelector('legend')?.innerText ||
    el.closest('[data-automation-id^=formField], .form-group, .field, .application-question, .question, li')?.querySelector('label, legend, [class*=label]')?.innerText ||
    el.placeholder || el.name || '').replace(/\s*\*\s*$/, '').slice(0, 300)
  function answers() {
    const out = [], seen = new Set()
    for (const el of fields()) {
      if (el.type === 'password' || el.type === 'file') continue
      const q = qOf(el)
      if (!q || NEVER.test(q)) continue
      let a = ''
      if (el.type === 'radio' || el.type === 'checkbox') { if (!el.checked) continue; a = clean(el.labels?.[0]?.innerText || el.value || 'Yes') }
      else if (el.tagName === 'SELECT') a = el.selectedIndex > 0 ? clean(el.options[el.selectedIndex].text) : ''
      else a = clean(el.value)
      if (!a || NEVER.test(a) || seen.has(q + '|' + a)) continue
      seen.add(q + '|' + a)
      out.push({ q, a: a.slice(0, 4000), how: howOf(el, a) })
    }
    return out.slice(0, 150)
  }
  // who gave this answer (Job Radar autofill marks the boxes it fills): radar, ai, guess or you
  function howOf(el, a) {
    const f = el.dataset.jrFilled
    if (!f || el.dataset.jrMine === '1') return 'you'
    if (el.type !== 'radio' && el.type !== 'checkbox' && clean(f) !== a) return 'you'
    const h = el.dataset.jrHow || ''
    return /^ai-(write|pick)/.test(h) ? 'ai' : /meaning$|^skills/.test(h) ? 'guess' : 'radar'
  }
  const resumeFile = () => {
    for (const el of document.querySelectorAll('input[type=file]')) {
      const f = el.files?.[0]
      if (f && /resume|cv|upload|attach|file/i.test((qOf(el) || '') + ' ' + el.name + ' ' + el.id + ' ' + f.name)) return f.name
    }
    return ''
  }
  // Next / Continue on multi-step forms: keep that step's answers for the final Submit
  const NEXT = /^(next|continue|save (and|&) continue|review|review application|proceed|next step)$/i
  document.addEventListener('click', (ev) => {
    if (!ev.isTrusted || !enabled) return
    const btn = ev.target.closest?.('button, input[type=submit], input[type=button], [role=button], a')
    if (!btn || !NEXT.test(clean(btn.innerText || btn.value || '').slice(0, 40))) return
    const a = answers(), rf = resumeFile()
    if (a.length || rf) send({ type: 'jr-t-answers', answers: a, resume_file: rf })
  }, true)

  document.addEventListener('click', (ev) => {
    if (!ev.isTrusted || !enabled) return
    const btn = ev.target.closest?.('button, input[type=submit], input[type=button], [role=button], a')
    if (!btn) return
    const label = clean(btn.innerText || btn.value || btn.getAttribute('aria-label') || '').slice(0, 60)
    if (!label || NOT.test(label)) return
    const strong = STRONG.test(label) || /submit (your )?application/i.test(label)
    const weak = !strong && WEAK.test(label)
    if (!strong && !weak) return
    const nf = fields().length
    if (weak && nf < 2 && !rule?.oneClick) return // an "Apply" that only opens a form
    lastClick = Date.now()
    const before = snapshot()
    send({ type: 'jr-t-submit', page: location.href, strong, job: TOP ? extract() : null, answers: answers(), resume_file: resumeFile() })
    watchThanks(before, strong)
  }, true)
  document.addEventListener('submit', (ev) => {
    if (!ev.isTrusted || !enabled || fields().length < 3 || Date.now() - lastClick < 1500) return
    const before = snapshot()
    send({ type: 'jr-t-submit', page: location.href, strong: false, job: TOP ? extract() : null, answers: answers(), resume_file: resumeFile() })
    watchThanks(before, false)
  }, true)

  // the page after Submit (often another page or another site): look for the message there
  send({ type: 'jr-t-state' }).then((st) => {
    if (st?.pending) watchThanks({ thanks: false, applied: false }, !!st.strong)
  }).catch(() => {})

  // ------------------------------------------------------------ 6. the "Saved" note with Undo
  if (hasChrome) chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type !== 'jr-t-saved' || !TOP) return
    const old = document.getElementById('jr-saved-note')
    if (old) old.remove()
    const el = document.createElement('div')
    el.id = 'jr-saved-note'
    const sh = el.attachShadow({ mode: 'open' })
    sh.innerHTML = `<style>
      .n{position:fixed;right:18px;bottom:18px;z-index:2147483647;background:#fff;color:#1b1f24;font:13px system-ui,sans-serif;
         border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.25);padding:12px 14px;max-width:340px;border-left:4px solid #1f8a4c}
      .t{font-weight:600;margin-bottom:3px} .s{color:#555} .r{display:flex;gap:8px;margin-top:8px;justify-content:flex-end}
      button,a{font:inherit;padding:4px 10px;border-radius:6px;border:1px solid #c9ced6;background:#fff;color:#1b1f24;cursor:pointer;text-decoration:none}
      .warn{border-left-color:#d97706}</style>
      <div class="n"><div class="t"></div><div class="s"></div><div class="r"><button class="u">Undo</button><a class="o" target="_blank" href="http://127.0.0.1:8000/#/apps">Open</a><button class="x">✕</button></div></div>`
    const n = sh.querySelector('.n')
    if (!msg.confirmed || msg.queued) n.classList.add('warn')
    sh.querySelector('.t').textContent = msg.queued ? 'Job Radar is not running: kept, will save when it starts'
      : msg.already ? 'Already in Job Radar as Applied' : 'Saved to Job Radar: Applied ✓'
    sh.querySelector('.s').textContent = [msg.title, msg.company].filter(Boolean).join(' at ') +
      (msg.confirmed ? '' : ' (no "application sent" message seen: please check)') +
      (msg.match_pct != null ? ` · skills match ${msg.match_pct}%` : '') +
      (msg.missing?.length ? ` · missing: ${msg.missing.join(', ')}` : '')
    const u = sh.querySelector('.u')
    if (msg.already || msg.queued || !msg.app_id) u.remove()
    else u.onclick = async () => {
      u.disabled = true
      const r = await send({ type: 'jr-t-undo', app_id: msg.app_id, created: msg.created, before: msg.before })
      sh.querySelector('.t').textContent = r?.ok ? 'Removed from Job Radar' : 'Could not undo: open Job Radar > Applications'
      u.remove()
    }
    sh.querySelector('.x').onclick = () => el.remove()
    document.documentElement.appendChild(el)
    setTimeout(() => el.remove(), 15000)
  })

  // ------------------------------------------------------------ start
  chrome.storage.local.get('trackAny').then((o) => {
    if (o.trackAny === false) { enabled = false; return }
    setTimeout(lookAtJob, 1500)
    // single-page sites (LinkedIn, Naukri, Indeed) change jobs without loading a new page
    let href = location.href
    setInterval(() => { if (location.href !== href) { href = location.href; setTimeout(lookAtJob, 1500) } }, 1000)
  }).catch(() => {})
})()
