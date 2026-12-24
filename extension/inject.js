// Functions injected into the job page. Each must be self-contained (no outside variables):
// chrome.scripting.executeScript serialises them on their own.

// Company, job title and some page text, for the resume suggestion and AI drafts.
export function pageInfo() {
  const host = location.hostname
  const path = location.pathname.split('/').filter(Boolean)
  const meta = (n) => document.querySelector(`meta[property="${n}"],meta[name="${n}"]`)?.content || ''
  let company = ''
  if (/greenhouse\.io$/.test(host) && path[0]) company = path[0]
  else if (/lever\.co$/.test(host) && path[0]) company = path[0]
  else if (/ashbyhq\.com$/.test(host) && path[0]) company = path[0]
  else if (/smartrecruiters\.com$/.test(host) && path[0]) company = path[0]
  else if (/workable\.com$/.test(host) && path[0]) company = path[0]
  else if (/myworkdayjobs\.com$/.test(host)) company = host.split('.')[0]
  else if (/darwinbox\.(com|in)$/.test(host)) company = host.split('.')[0].replace(/(global|careers|jobs)$/, '')
  const isIp = /^[\d.]+$|^localhost$/.test(host)
  company = company || meta('og:site_name') || (isIp ? '' : host.replace(/^(www|careers|jobs|apply)\./, '').split('.')[0])
  company = decodeURIComponent(company).replace(/[-_]+/g, ' ').trim()
  const h1 = document.querySelector('h1, h2')?.innerText?.trim() || ''
  const title = (meta('og:title') || h1 || document.title).slice(0, 160)
  const text = (document.body?.innerText || '').replace(/\s+/g, ' ').slice(0, 8000)
  return { company, title, url: location.href, text }
}

// Fill every field we can. Never ticks consent boxes. The only buttons it presses are a form's
// own Education / Experience "+ Add" and that block's Save / Update (never Submit, Next, Delete).
export async function fillPage(data, opts) {
  const V = data.values || {}
  const norm = (s) => (s || '').replace(/[*:]/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase()
  const never = (data.never || []).map((p) => new RegExp(p, 'i'))
  const rules = (data.rules || []).map((r) => ({
    key: r.key,
    match: r.match.map((p) => new RegExp(p, 'i')),
    avoid: (r.avoid || []).map((p) => new RegExp(p, 'i')),
  }))
  const ctx = { company: opts.company || '', title: opts.title || '' }
  const tmpl = (s) => (s || '').replace(/\{company\}/g, ctx.company).replace(/\{title\}/g, ctx.title)
  const result = { filled: [], needs: [], skipped: [], long: [], resume: '', guessed: [], used: [], suggested: [] }
  const host = location.hostname.replace(/^www\./, '')
  let conf = 'sure' // how sure the answer being filled right now is: sure | guess

  // Boxes inside web components (open shadow roots, e.g. SmartRecruiters' spl-input) count too.
  const up = (n) => n.parentElement || (n.getRootNode?.() instanceof ShadowRoot ? n.getRootNode().host : null)
  function deepAll(sel, root = document) {
    const out = []
    const walk = (r) => {
      for (const el of r.querySelectorAll('*')) {
        if (el.matches(sel)) out.push(el)
        if (el.shadowRoot) walk(el.shadowRoot)
      }
    }
    walk(root)
    return out
  }
  const deepContains = (a, b) => { for (let n = b; n; n = up(n)) if (n === a) return true; return false }
  const closestDeep = (el, sel) => { for (let n = el; n; n = up(n)) if (n.matches?.(sel)) return n; return null }
  const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  // wait until fn() gives something (checked every `step` ms), at most `max` ms: as fast as the page
  const waitFor = async (fn, max, step = 25) => {
    const t0 = performance.now()
    let v = fn()
    while (!v && performance.now() - t0 < max) { await sleep(step); v = fn() }
    return v
  }
  const shown = (el) => { const r = el.getBoundingClientRect(); const st = getComputedStyle(el); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none' }
  const press = (el) => {
    for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
      el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window, composed: true }))
    }
  }

  const visible = (el) => {
    if (el.type === 'hidden' || el.disabled || el.readOnly) return false
    const r = el.getBoundingClientRect()
    const st = getComputedStyle(el)
    if (el.type === 'radio' || el.type === 'checkbox' || el.type === 'file') return st.display !== 'none'
    // A box the site hides from people (aria-hidden, or out of the Tab order with no label of
    // its own) is the site's own bookkeeping, e.g. Workable's city/postcode/country behind the
    // Address box: typing there makes the site add that text to the field you can see.
    // A <select> hidden that way is the real answer behind a select2 dropdown: it counts.
    if (el.tagName !== 'SELECT') {
      if (el.closest('[aria-hidden="true"]')) return false
      if (el.getAttribute('tabindex') === '-1' && !ownLabel(el) && !el.getAttribute('placeholder')) return false
    }
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'
  }
  const textOf = (el) => (el ? (el.innerText || el.textContent || '') : '')
  const byIds = (ids, ctx) => {
    const root = ctx?.getRootNode?.()
    const get = (id) => (root && root !== document && root.getElementById ? root.getElementById(id) : null) || document.getElementById(id)
    return (ids || '').split(/\s+/).filter(Boolean).map((id) => textOf(get(id))).join(' ')
  }
  // a block's text without the options of the dropdowns in it
  const plainText = (node) => {
    let t = textOf(node)
    for (const s of node.querySelectorAll('select, datalist')) { const x = textOf(s); if (x) t = t.replace(x, ' ') }
    return t
  }

  function ownLabel(el, asShown = false) {
    let t = ''
    if (el.labels && el.labels.length) t = [...el.labels].map(textOf).join(' ')
    if (!t && el.getAttribute('aria-labelledby')) t = byIds(el.getAttribute('aria-labelledby'), el)
    if (!t) t = el.getAttribute('aria-label') || ''
    if (!t && el.closest('label')) t = textOf(el.closest('label'))
    return asShown ? t.replace(/\*/g, ' ').replace(/\s+/g, ' ').trim() : norm(t) // asShown: as the page writes it
  }
  // The question a field belongs to: legend, group label, or nearby text.
  function question(el) {
    const fs = el.closest('fieldset')
    if (fs && fs.querySelector('legend')) return norm(textOf(fs.querySelector('legend')))
    const grp = el.closest('[role=radiogroup],[role=group]')
    if (grp) {
      const t = grp.getAttribute('aria-label') || byIds(grp.getAttribute('aria-labelledby'), grp)
      if (t) return norm(t)
    }
    let node = el.parentElement
    for (let i = 0; i < 6 && node; i++, node = node.parentElement) {
      const inputs = node.querySelectorAll('input,select,textarea')
      // text around another labelled box belongs to that box ("First name"), not to this one
      if ([...inputs].some((x) => x !== el && x.type !== 'radio' && x.type !== 'checkbox' && x.type !== 'hidden' && ownLabel(x))) break
      const all = norm(plainText(node))
      if (all && all.length < 400) {
        let q = all
        for (const x of inputs) {
          const l = ownLabel(x)
          if (!l || (x.type !== 'radio' && x.type !== 'checkbox')) continue
          const at = q.lastIndexOf(l) // the answers come after the question
          if (at >= 0) q = `${q.slice(0, at)} ${q.slice(at + l.length)}`
        }
        q = norm(q)
        if (q.length > 2) return q.slice(0, 250)
      }
      if (inputs.length > 12) break
    }
    return ''
  }
  // "Year of passing" / "Percentage" in a table row that starts with "SSLC / 10th": the row
  // says which one it is
  const LEVEL_WORD = /\b(10th|12th|sslc|ssc|hsc|puc|matric|intermediate|diploma|graduat\w*|post graduat\w*|\bug\b|\bpg\b|degree|bachelor|master)\b/
  const GENERIC = /^(year of (passing|completion)|passing year|completion year|percentage|percent|marks|cgpa|gpa|score|grade|board|school( name)?|college( name)?|institute( name)?|university|specializ\w*|specialis\w*|stream|branch)\b/
  function rowContext(el) {
    const tr = el.closest('tr')
    if (!tr) return ''
    for (const c of tr.children) {
      if (c.contains(el)) break
      if (c.querySelector('input, select, textarea')) continue
      const t = norm(plainText(c))
      if (LEVEL_WORD.test(t)) return t.slice(0, 60)
    }
    return ''
  }
  // "Month" / "Year" boxes of a date: the question is the date's own label ("From", "To")
  const DATE_PART = /^(month|year|day|mm|yyyy|yy|dd)$/
  const partName = (x) => norm(x.getAttribute('aria-label') || x.getAttribute('placeholder') || (x.labels?.[0] ? textOf(x.labels[0]) : ''))
  function groupLabel(el) {
    let node = up(el)
    for (let i = 0; i < 4 && node; i++, node = up(node)) {
      // only as far up as the date's own boxes go: never another question's label
      if ([...node.querySelectorAll('input, select, textarea')].some((x) => x.type !== 'hidden' && !DATE_PART.test(partName(x)))) break
      const lab = [...node.querySelectorAll('label, legend, [class*="label"]')].find((l) => !l.contains(el) && !l.control && !l.querySelector?.('input, select, textarea'))
      if (lab) { const t = norm(textOf(lab)); if (t && t.length < 80) return t }
    }
    return ''
  }
  const AC = {
    'given-name': 'first name', 'additional-name': 'middle name', 'family-name': 'last name',
    name: 'full name', email: 'email', tel: 'phone number', 'tel-national': 'phone number',
    'tel-country-code': 'phone country code', 'postal-code': 'pincode', 'address-level2': 'city',
    'address-level1': 'state', 'country-name': 'country', country: 'country', 'street-address': 'address',
    'address-line1': 'address', bday: 'date of birth', sex: 'gender', 'organization-title': 'current title',
    organization: 'current company', url: 'portfolio',
  }
  function describe(el) {
    let q = el.type === 'radio' || el.type === 'checkbox' ? question(el) : ownLabel(el)
    if (!q) q = ownLabel(el) || question(el)
    if (!q) q = norm(el.getAttribute('placeholder') || '')
    if (DATE_PART.test(q)) { const g = groupLabel(el); if (g) q = `${g} ${q}` }
    if (q.length < 40 && GENERIC.test(q) && !LEVEL_WORD.test(q)) { const c = rowContext(el); if (c) q = `${c} ${q}` }
    // Workday (data-automation-id), Angular forms (formcontrolname), test ids and the
    // browser's own autocomplete hints often name the field better than its label does.
    const host = el.getRootNode?.()?.host // a box inside a web component: the component's name
    const ATTRS = ['data-automation-id', 'formcontrolname', 'data-qa', 'data-testid', 'data-field', 'data-name']
    const extra = ATTRS.map((a) => `${el.getAttribute?.(a) || ''} ${host?.getAttribute?.(a) || ''}`).join(' ')
    const ac = AC[(el.getAttribute?.('autocomplete') || '').toLowerCase().split(/\s+/).pop()] || ''
    const hostName = host ? `${host.getAttribute('name') || ''} ${host.id || ''}` : ''
    const attrs = norm(`${el.name || ''} ${el.id || ''} ${hostName} ${extra} ${ac}`.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_\-[\]]+/g, ' '))
    return { q, attrs }
  }
  // someone else's details (an emergency contact, a referee, the recruiter, a parent): never yours
  const OTHER = /\b(emergency|references?|referee|referr\w*|recruiter\w*|hiring manager|manager'?s|supervisor\w*|guardian\w*|spouse\w*|husband\w*|wife'?s?|father\w*|mother\w*|parents?'?|nominee\w*|sibling\w*|brother\w*|sister\w*|friend\w*|colleague\w*|hr|interviewer\w*|contact person|employer'?s|company'?s)\b/
  const MINE = new Set(['first_name', 'middle_name', 'last_name', 'full_name', 'preferred_name', 'email', 'phone', 'phone_full',
    'phone_code', 'alt_phone', 'alt_email', 'address', 'address2', 'city', 'state', 'pincode', 'country', 'district', 'dob',
    'gender', 'linkedin', 'github', 'portfolio', 'leetcode', 'nationality', 'marital_status', 'permanent_address', 'age'])
  // a question about one level of study (10th / 12th / UG / PG) never gets another level's answer
  const LEVEL_Q = [['10', /\b(10th|tenth|sslc|ssc|matric\w*|class (x|10)|std (x|10))\b/], ['12', /\b(12th|twelfth|puc|hsc|intermediate|higher secondary|pre[- ]university|class (xii|12)|std (xii|12))\b/],
    ['pg', /\b(pg|post ?graduat\w*|master'?s?|mca|mba|m\.? ?tech|m\.? ?sc)\b/], ['ug', /\b(ug|under ?graduat\w*|bachelor'?s?|bca|b\.? ?tech|b\.? ?e|b\.? ?sc|b\.? ?com)\b/],
    ['dip', /\bdiploma\b/]]
  // "Alternate / secondary email": not your main one
  const ALT = /\b(alternat\w*|secondary|additional|another|other)\b/
  const MAIN = new Set(['email', 'phone', 'phone_full', 'address'])
  const keyLevel = (k) => (/^tenth_/.test(k) ? '10' : /^twelfth_/.test(k) ? '12' : /^pg_/.test(k) ? 'pg' : /^ug_/.test(k) ? 'ug' : '')
  function keyFor(q, attrs) {
    const hay = q || attrs
    if (!hay) return null
    if (never.some((r) => r.test(hay))) return 'NEVER'
    // also without brackets and punctuation: "Name (as per documents)" is "name as per documents"
    const bare = q ? q.replace(/[()[\]{}"?!.,;|]+/g, ' ').replace(/\b(class|std|standard)\s*(xii|12)\b/g, '12th')
      .replace(/\b(class|std|standard)\s*(x|10)\b/g, '10th').replace(/\s+/g, ' ').trim() : ''
    for (const text of [q, bare !== q ? bare : '', attrs]) {
      if (!text) continue
      const other = OTHER.test(text)
      const levels = LEVEL_Q.filter(([, re]) => re.test(text)).map(([l]) => l)
      for (const r of rules) {
        if (!r.match.some((m) => m.test(text)) || r.avoid.some((a) => a.test(text))) continue
        if (other && MINE.has(r.key)) continue
        if (MAIN.has(r.key) && ALT.test(text)) continue
        const kl = keyLevel(r.key)
        if (kl && levels.length && !levels.includes(kl)) continue
        return r.key
      }
    }
    return null
  }
  // ---- Understanding a question asked in other words, without ever filling a wrong answer.
  // A question becomes a set of meaning tokens: phrases first ("native language" is "mother
  // tongue"), then single words (CTC is salary), then word stems. Filler words count little.
  const STOP = new Set(('a an the of to in on for and or your you are is am do does did have has had what which how when '
    + 'where who whom whose please enter select provide our we us with as at by be been being if any this that these those '
    + 'will would can could should shall may might from yes no currently kindly mention specify share tell describe '
    + 'i me my mine it its there their them they was were also so such very just only than then into about other others '
    + 'etc answer response option options here below above following given each all some same too own possess hold '
    + 'before ever still yet many much').split(' '))
  const WEAK = new Set(('willing work job role position company environment time basis name detail information '
    + 'experience year number type kind early stage fast paced dynamic growing anywhere across need require '
    + 'available india period required requirement needed able ability').split(' '))
  const PHRASES = [
    [/\bmother tongue\b|\bnative (language|tongue)\b|\bfirst language\b/g, ' mothertongue '],
    [/\btwo[- ]?wheelers?\b|\bmotor ?(bike|cycle)s?\b|\bbikes?\b|\bscooty\b|\bscooters?\b/g, ' twowheeler '],
    [/\bdriv(ing|er'?s?) licen[cs]es?\b/g, ' drivinglicence '],
    [/\b(t[- ]?)?shirts?\b/g, ' tshirt '],
    [/\b(class|std|standard|grade)\.?\s*(xii|12)\b/g, ' 12th '],
    [/\b(class|std|standard|grade)\.?\s*(x|10)\b/g, ' 10th '],
    [/\bone\b/g, ' 1 '], [/\btwo\b/g, ' 2 '], [/\bthree\b/g, ' 3 '], [/\bfour\b/g, ' 4 '], [/\bfive\b/g, ' 5 '],
    [/\bsix\b/g, ' 6 '], [/\bseven\b/g, ' 7 '], [/\beight\b/g, ' 8 '], [/\bnine\b/g, ' 9 '], [/\bten\b/g, ' 10 '],
    [/\btwelve\b/g, ' 12 '], [/\beighteen\b/g, ' 18 '],
    [/\b(take|takes|taken|took|taking) part\b|\b(been|be|being|was|were) (a )?part of\b|\bparticipat\w*/g, ' participate '],
    [/\bservice (agreement|bond|contract)\b|\bbond\b/g, ' bond '],
    [/\bnotice period\b/g, ' notice '],
    [/\bhow (soon|early|quickly)\b|\bearliest\b|\bsoonest\b/g, ' soonest '],
    [/\b(work(ing)? )?from (the |our )?office\b|\bon[- ]?site\b|\bin[- ]office\b|\bwfo\b/g, ' wfo '],
    [/\bwork(ing)? from home\b|\bremote(ly)?\b|\bwfh\b/g, ' remote '],
    [/\bclient('?s)? (site|location|place|office|premise)s?\b/g, ' clientsite '],
    [/\bstart[- ]?ups?\b/g, ' startup '],
    [/\bper week\b|\ba week\b|\bweekly\b|\b(every|each) week\b/g, ' perweek '],
    [/\bper month\b|\ba month\b|\bmonthly\b|\b(every|each) month\b/g, ' permonth '],
    [/\bfavou?rite\b|\bmost preferred\b|\b(like|prefer|love|enjoy) (the )?most\b/g, ' favourite '],
    [/\b(programming|coding|scripting) languages?\b/g, ' proglang '],
    [/\bhands[- ]on\b|\bearly[- ]stage\b|\bfast[- ]paced\b/g, ' '],
    [/\b(worked|working) (with|on)\b|\bexperience (with|in|on)\b|\bexposure (to|in)\b|\bfamiliar(ity)? (with|in)\b|\bknowledge (of|in)\b|\bproficien\w* (in|with)\b|\b(used|using)\b/g, ' experience '],
    [/\b(how|where) did you (hear|find|learn|see|get to know|come (across|to know))\b|\bcome to know\b/g, ' source '],
    [/\b(willing|open|okay|ok|fine|comfortable|ready|happy|prepared|agreeable)( to| with)?\b/g, ' willing '],
    [/\b(\d+)\s*-\s*(month|year|day|week)s?\b/g, ' $1 $2 '],
  ]
  const SYN = {
    ctc: 'salary', compensation: 'salary', package: 'salary', pay: 'salary', remuneration: 'salary', lpa: 'salary', stipend: 'salary', wage: 'salary', salaries: 'salary',
    mobile: 'phone', cell: 'phone', cellphone: 'phone', telephone: 'phone', whatsapp: 'phone', contact: 'phone',
    cgpa: 'score', gpa: 'score', percentage: 'score', percent: 'score', marks: 'score', mark: 'score', grade: 'score', aggregate: 'score',
    joining: 'join', joined: 'join', onboard: 'join', onboarding: 'join',
    relocate: 'relocation', relocating: 'relocation', relocated: 'relocation', move: 'relocation', moving: 'relocation',
    college: 'university', institute: 'university', institution: 'university', school: 'university',
    surname: 'last', family: 'last', given: 'first', forename: 'first',
    referred: 'referral', referrer: 'referral', refer: 'referral',
    experienced: 'experience', exp: 'experience', know: 'experience', knowledge: 'experience', familiar: 'experience', exposure: 'experience', worked: 'experience',
    yrs: 'year', years: 'year', yr: 'year',
    visa: 'sponsorship', sponsor: 'sponsorship', sponsored: 'sponsorship',
    authorised: 'authorized', authorization: 'authorized', authorisation: 'authorized', eligible: 'authorized', permit: 'authorized', legally: 'authorized',
    hometown: 'city', town: 'city', residence: 'city', reside: 'city', located: 'city', location: 'city', locations: 'city', based: 'city',
    zip: 'pincode', postal: 'pincode', postcode: 'pincode', pin: 'pincode',
    website: 'portfolio',
    degree: 'qualification', education: 'qualification', highest: 'qualification', qualifications: 'qualification',
    laptops: 'laptop', pc: 'laptop',
    wifi: 'internet', broadband: 'internet', connectivity: 'internet',
    weekends: 'weekend', saturday: 'weekend', sunday: 'weekend', saturdays: 'weekend', sundays: 'weekend',
    travelling: 'travel', traveling: 'travel', travels: 'travel',
    contractual: 'contract', intern: 'internship', internships: 'internship',
    organisation: 'company', organization: 'company', firm: 'company', employer: 'company',
    staff: 'employee', employees: 'employee',
    relatives: 'relative', related: 'relative', relation: 'relative',
    convicted: 'criminal', conviction: 'criminal', offence: 'criminal', offense: 'criminal', arrested: 'criminal', arrest: 'criminal',
    difficult: 'challeng', tough: 'challeng', hard: 'challeng', challenge: 'challeng', challenges: 'challeng',
    disabled: 'disability', handicap: 'disability',
    hrs: 'hour', hours: 'hour',
    commit: 'available', dedicate: 'available', devote: 'available', availability: 'available', free: 'available',
    spoken: 'speak', fluent: 'speak', fluently: 'speak', languages: 'language',
    won: 'win', winning: 'win', winner: 'win', wins: 'win',
    shifts: 'shift', nights: 'night', license: 'licence', favorite: 'favourite',
    expectation: 'expected', expectations: 'expected', expect: 'expected', desired: 'expected',
    present: 'current', existing: 'current',
    past: 'previous', former: 'previous', prior: 'previous', earlier: 'previous',
    tenth: '10th', sslc: '10th', ssc: '10th', matric: '10th', matriculation: '10th',
    twelfth: '12th', puc: '12th', hsc: '12th', intermediate: '12th',
    undergraduate: 'ug', bachelor: 'ug', bachelors: 'ug', postgraduate: 'pg', master: 'pg', masters: 'pg',
    alternative: 'alternate', secondary: 'alternate', another: 'alternate', additional: 'alternate',
    husband: 'spouse', wife: 'spouse',
  }
  const stem = (w) => w.replace(/(ing|ed|es|s)$/, '').replace(/(.)\1$/, '$1')
  // words that change who or what is asked: "current" vs "expected" CTC, "father's" vs your name,
  // 10th vs 12th. Strict groups: a word on one side only is a different question too.
  const CONTRAST = [
    [true, [['current'], ['expected'], ['previous']]],
    [true, [['first'], ['last'], ['middle']]],
    [true, [['father'], ['mother'], ['spouse'], ['guardian'], ['emergency'], ['reference', 'referee']]],
    [true, [['10th'], ['12th'], ['ug'], ['pg'], ['diploma']]],
    [true, [['alternate'], ['primary']]],
    [true, [['permanent'], ['correspondence', 'temporary']]],
    [false, [['start', 'commence'], ['end', 'completion', 'till', 'until']]],
    [false, [['minimum', 'min', 'least'], ['maximum', 'max']]],
    [false, [['night'], ['day', 'morning', 'general']]],
    [false, [['win'], ['participate']]],
  ]
  const NEG = /\b(not|never|unwilling|unable|cannot|without|neither|nor)\b|n't\b|\bno longer\b/g
  function sigOf(text) {
    let t = ` ${norm(text).replace(/[’`]/g, "'")} `
    const neg = (t.match(NEG) || []).length % 2
    for (const [re, to] of PHRASES) t = t.replace(re, to)
    const nums = new Set(t.match(/\b\d+(\.\d+)?\b/g) || [])
    const toks = new Map()
    for (let w of t.replace(/[^a-z0-9' ]/g, ' ').split(/\s+/)) {
      w = w.replace(/'s?$/, '').replace(/^'+/, '')
      if (!w || (w.length < 2 && !/\d/.test(w)) || STOP.has(w) || /^\d+(\.\d+)?$/.test(w)) continue
      const k = SYN[w] || stem(w)
      if (!k || STOP.has(k)) continue
      toks.set(k, WEAK.has(k) || WEAK.has(w) ? 0.3 : 1)
    }
    return { toks, nums, neg }
  }
  const sigCache = new Map()
  const sig = (t) => { let s = sigCache.get(t); if (!s) { s = sigOf(t); sigCache.set(t, s) } return s }
  // a reason the two can never be the same question
  function clash(A, B) {
    if (A.neg !== B.neg) return true
    if (A.nums.size && B.nums.size && ![...A.nums].some((n) => B.nums.has(n))) return true
    for (const [strict, groups] of CONTRAST) {
      const ia = groups.map((g, i) => (g.some((w) => A.toks.has(w)) ? i : -1)).filter((i) => i >= 0)
      const ib = groups.map((g, i) => (g.some((w) => B.toks.has(w)) ? i : -1)).filter((i) => i >= 0)
      if (ia.length && ib.length && !ia.some((i) => ib.includes(i))) return true
      if (strict && (ia.length > 0) !== (ib.length > 0)) return true
    }
    return false
  }
  // how alike two questions are (0..1); exact = nothing that carries meaning is left over
  function meaning(A, B) {
    if (!A || !B || clash(A, B)) return null
    let inter = 0, wa = 0, wb = 0, shared = 0, onlyA = 0, onlyB = 0
    for (const [k, w] of A.toks) { wa += w; if (B.toks.has(k)) { inter += w; if (w === 1) shared++ } else if (w === 1) onlyA++ }
    for (const [k, w] of B.toks) { wb += w; if (!A.toks.has(k) && w === 1) onlyB++ }
    if (!shared) return null
    const score = 0.5 * inter / (wa + wb - inter) + 0.5 * inter / Math.min(wa, wb)
    return { score, exact: !onlyA && !onlyB, left: onlyA + onlyB }
  }
  const strongIn = (S) => { let n = 0; for (const w of S.toks.values()) if (w === 1) n++; return n }
  const onThisSite = (b) => b.site && (host === b.site || host.endsWith('.' + b.site))
  const labelOf = {}
  for (const l of data.labels || []) if (!labelOf[l.key]) labelOf[l.key] = l.label
  const YESNO = /^(yes|no)$/i
  // The answer to a question: what you corrected on this site first, then your Apply kit, then
  // answers you typed before for the same words, then the same question in other words (filled
  // and outlined blue only when nothing that carries meaning differs; else only suggested).
  let lastHow = '' // how the answer being filled right now was found (kept on the box)
  function answerFor(q, attrs, field, key) {
    const A = findAnswer(q, attrs, field, key)
    lastHow = A.want ? A.how || '' : ''
    return A
  }
  function findAnswer(q, attrs, field, key) {
    conf = 'sure'
    const ql = (q || '').toLowerCase()
    const Q = ql ? sig(ql) : null
    for (const b of data.bank || []) {
      if (!onThisSite(b)) continue
      if ((field && b.field && b.field === field) || b.match.some((m) => m && (ql === m
        || (ql.length > 3 && (ql.includes(m) || (m.length > 8 && m.includes(ql) && ql.length > 8)) && !clash(Q, sig(m)))))) {
        return { want: b.answer, id: b.id, how: 'site' }
      }
    }
    // what you typed for these very words beats a general rule ("favourite programming language")
    if (key && ql.length > 3) {
      for (const b of data.bank || []) {
        if (b.site) continue
        for (const m of b.match) if (m && (ql === m || (ql.includes(m) && strongIn(sig(m)) >= 2 && !clash(Q, sig(m))))) return { want: b.answer, id: b.id, how: 'learned' }
      }
    }
    // "Do you have experience in Java?": Yes when every technology it names is one of your
    // skills. One you do not list is left for you: never a "No", never the kit's general yes.
    const tech = techAsked(ql)
    let kitOk = true
    if (tech) {
      const have = skillSet()
      if (tech.every((t) => have.has(t))) { conf = 'guess'; return { want: 'Yes', id: '', how: 'skills', from: 'your skills' } }
      if (key === 'comfortable_skill') kitOk = false // only what you answered yourself about it
    }
    if (key && V[key] && kitOk) {
      // a negated question ("Do you not need a visa?") gets no yes / no from your kit
      if (YESNO.test(String(V[key]).trim()) && Q && Q.neg !== sig(labelOf[key] || '').neg) return { want: null, how: 'negated' }
      return { want: V[key], id: '', how: 'kit' }
    }
    if (!ql || ql.length < 3) return { want: null }
    for (const b of data.bank || []) {
      if (b.site) continue
      for (const m of b.match) {
        if (!m) continue
        if (ql === m) return { want: b.answer, id: b.id, how: 'learned' }
        if (ql.includes(m) && strongIn(sig(m)) && !clash(Q, sig(m))) return { want: b.answer, id: b.id, how: 'learned' }
      }
    }
    let best = null
    const consider = (S, want, id, how, from) => {
      const r = meaning(Q, S)
      if (r && (!best || r.score > best.score || (r.score === best.score && r.exact && !best.exact))) best = { ...r, want, id, how, from }
    }
    for (const b of data.bank || []) if (!b.site) for (const m of b.match) if (m) consider(sig(m), b.answer, b.id, 'learned-meaning', m)
    // the kit's own questions only when no rule knew this question (a known one with no answer
    // in your kit stays empty rather than borrowing another question's answer)
    const someoneElse = OTHER.test(ql)
    if (!key) for (const l of data.labels || []) if (V[l.key] && !(someoneElse && MINE.has(l.key))) consider(sig(l.label), V[l.key], '', 'kit-meaning', l.label)
    if (best) {
      if (best.exact && best.score >= 0.5) { conf = 'guess'; return best }
      // a near match is only suggested (never filled), and only from answers you gave yourself
      if (best.how === 'learned-meaning' && best.score >= 0.55 && best.left <= 2) { conf = 'suggest'; return best }
    }
    return { want: null }
  }
  // the technologies a yes / no question asks about ("Have you worked with React or Angular?")
  const skillKey = (x) => norm(x).replace(/[\s.\-_]/g, '').replace(/js$/, '')
  const TECHQ = /^(do|does|have|are|can|is|did)\b.*?\b(experience\w*|worked|work|knowledge|familiar\w*|proficien\w*|hands[- ]on|comfortable|expertise|skilled|know|used|exposure|certified)\b.{0,25}?\b(in|with|on|of|using)\s+(.+?)\s*\??$/
  const TECH_FILLER = /\b(the|a|an|any|technologies|technology|frameworks?|languages?|tools?|platforms?|development|developing|programming|concepts?|skills?|before|previously|professionally|projects?|environment|stack|tech|technical|based|applications?|apps?|basics?)\b/g
  function techAsked(ql) {
    const m = ql.match(TECHQ)
    if (!m) return null
    const parts = m[4].replace(TECH_FILLER, ' ').split(/,|\/|\bor\b|\band\b|&/).map(skillKey).filter(Boolean)
    if (!parts.length || parts.length > 4 || parts.some((x) => x.length > 20)) return null
    return parts
  }
  let skills = null
  const skillSet = () => skills || (skills = new Set(String(V.skills_line || '').split(/[,;\n|]/).map(skillKey).filter(Boolean)))
  // Does the answer fit the box? A yes / no never goes where a number, a name or a list is asked
  // ("Passport number", "Which locations...?"), and an email box only takes an email.
  const AUX = /^(are|am|is|do|does|did|have|has|had|will|would|can|could|should|shall|may|might)\b/
  const WH = /^(which|what|where|when|who|whom|whose|why|how (many|much|long|soon|often|far)|list|name|mention|describe|explain|specify|enter|provide|share|please (list|mention|describe|explain|specify|enter|provide|share))\b/
  const NUMQ = /\b(number|no\.|percentage|percent|cgpa|gpa|marks|ctc|salary|lpa|stipend|how many|how much|in years|in months|pin ?code|zip|postal code)\b/
  function fits(el, q, v) {
    const s = String(v ?? '').trim()
    if (!s) return false
    const t = (el?.type || '').toLowerCase()
    const choice = el && (el.tagName === 'SELECT' || t === 'radio' || t === 'checkbox')
    if (YESNO.test(s) && !choice && !AUX.test(q) && (WH.test(q) || NUMQ.test(q))) return false
    // "Are you serving notice period?" is a yes / no question: "Immediate" is no answer to it
    if (!choice && AUX.test(q) && !YESNO.test(s) && /^[a-z][a-z .'-]{0,24}$/i.test(s) && !/\b(yes|no)\b/i.test(s)) return false
    // a bare number in a box for writing ("Work experience" as a textarea) says nothing
    if (el?.tagName === 'TEXTAREA' && /^\d{1,3}(\.\d+)?$/.test(s) && !NUMQ.test(q) && !/\b(years?|days?|months?)\b/.test(q)) return false
    if (t === 'email' && !/@/.test(s)) return false
    if (t === 'url' && !/^(https?:\/\/|www\.)|^[\w-]+(\.[\w-]+)+(\/|$)/i.test(s)) return false
    if (t === 'number' && !/^-?\d+(\.\d+)?$/.test(s)) return false
    if (t === 'tel' && !/\d{2,}/.test(s)) return false
    if (t === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false
    if (t === 'month' && !/^\d{4}-\d{2}$/.test(s)) return false
    if (el && el.maxLength > 0 && s.length > el.maxLength) return false
    return true
  }
  // Dry run for tests and "why did it fill this?": what each question would get, touching nothing
  if (opts.explain) {
    return opts.explain.map((raw) => {
      const q = norm(raw)
      const key = keyFor(q, '')
      if (key === 'NEVER') return { q: raw, key, want: null, conf: 'never', how: 'never' }
      const A = answerFor(q, '', '', key)
      const ok = A.want && fits(null, q, A.want)
      return { q: raw, key, want: ok ? A.want : null, conf: ok ? conf : '', how: ok ? A.how || '' : A.want ? 'misfit' : A.how || '', from: A.from || '' }
    })
  }
  if (opts.explainSig) return opts.explainSig.map((t) => { const S = sigOf(t); return { toks: [...S.toks], nums: [...S.nums], neg: S.neg } })
  const fieldId = (el) => {
    if (!el) return ''
    const host = el.getRootNode?.()?.host // boxes in web components all have the same inner id
    const h = host ? (host.getAttribute('formcontrolname') || host.getAttribute('name') || host.id || host.tagName.toLowerCase()) : ''
    return (h ? `${h}/${el.name || el.id || ''}` : (el.name || el.id || '')).slice(0, 120)
  }
  function setValue(el, value) {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype
      : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set
    el.focus()
    setter.call(el, value)
    el.dispatchEvent(new Event('input', { bubbles: true, composed: true }))
    el.dispatchEvent(new Event('change', { bubbles: true, composed: true }))
    el.dispatchEvent(new Event('blur', { bubbles: true }))
  }
  // Type a few characters as key presses, for date boxes that take only typed keys (Workday's
  // Month / Year boxes ignore a value set directly).
  async function typeKeys(el, text) {
    el.focus()
    for (const ch of String(text)) {
      const o = { key: ch, code: /\d/.test(ch) ? `Digit${ch}` : '', bubbles: true, cancelable: true, composed: true }
      const taken = !el.dispatchEvent(new KeyboardEvent('keydown', o)) // the box handled it itself
      el.dispatchEvent(new KeyboardEvent('keypress', o))
      if (!taken) { try { document.execCommand('insertText', false, ch) } catch (e) {} }
      el.dispatchEvent(new KeyboardEvent('keyup', o))
      await sleep(15)
    }
    el.dispatchEvent(new Event('change', { bubbles: true, composed: true }))
    el.dispatchEvent(new Event('blur', { bubbles: true }))
  }
  function click(el) {
    el.click()
    el.dispatchEvent(new Event('change', { bubbles: true }))
  }
  const YES = /^(yes|y|true|i am|i do|i have|i will|willing|agree)\b/i
  const NO = /^(no|n|false|i am not|i do not|i don't|not)\b/i
  // ---- Choices with numbers: ranges ("1-3 years", "₹3,00,000 - ₹6,00,000", "80% - 90%"), open
  // ends ("5+ years", "Above 90%", "Less than 1 year", "Up to 3 LPA", "Within 15 days") and the
  // words for none ("Fresher", "Not applicable", "Immediate joiner", "No gap"), each read in the
  // answer's own unit: notice in days, experience in years, CTC in lakh per year.
  const DUR_KEYS = /^(notice_period|start_date)$/
  const EXP_KEYS = /^(total_exp|relevant_exp)$/
  const LAKH_KEYS = /^(expected_ctc|current_ctc)$/
  const unitOf = (key) => DUR_KEYS.test(key) ? 'days' : EXP_KEYS.test(key) ? 'years' : LAKH_KEYS.test(key) ? 'lakh'
    : /^(backlogs|gap_years)$/.test(key) ? 'count' : ''
  const unmark = (t) => t.replace(/(\d),(?=\d)/g, '$1')
  function wantNum(key, s) {
    s = norm(s)
    if (DUR_KEYS.test(key)) {
      if (/immediate|right away|asap|^now$|^0$/.test(s)) return 0
      const m = s.match(/(\d+(?:\.\d+)?)\s*(days?|weeks?|months?)?/)
      return m ? +m[1] * (/week/.test(m[2] || '') ? 7 : /month/.test(m[2] || '') ? 30 : 1) : null
    }
    const m = unmark(s).match(/^(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lpa|lakhs?|lacs?|months?|years?|yrs?|%)?\s*$/)
    if (!m) return null
    let n = +m[1]
    if (LAKH_KEYS.test(key) && n >= 1000) n /= 100000
    if (EXP_KEYS.test(key) && /month/.test(m[2] || '')) n /= 12
    return n
  }
  const NUM = '(?:₹|rs\\.?|inr)?\\s*(\\d+(?:\\.\\d+)?)\\s*(%|lpa|lakhs?|lacs?|l\\b|days?|weeks?|months?|years?|yrs?)?'
  const RANGE_RES = [
    [new RegExp(`${NUM}\\s*(?:-|–|to|and)\\s*${NUM}`), 'both'],
    [new RegExp(`(?:above|more than|over|greater than|>=?|at least|minimum|min\\.?)\\s*${NUM}`), 'lo'],
    [new RegExp(`${NUM}\\s*(?:\\+|or more|and above|& above|or above|plus|and more|or later|onwards|and later)`), 'lo='],
    [new RegExp(`(?:below|less than|under|<=?|up ?to|within|maximum|max\\.?|not more than)\\s*${NUM}`), 'hi'],
    [new RegExp(`${NUM}\\s*(?:or less|and below|or below|or earlier|and under|or under)`), 'hi='],
    [new RegExp(`^${NUM}$`), 'one'],
  ]
  // the numbers an option (or a question: "within 30 days?") speaks of, in the answer's unit
  function rangeIn(key, text) {
    const t = unmark(norm(text)), U = unitOf(key)
    const conv = (n, w) => {
      w = w || ''
      if (U === 'lakh' && n >= 1000) return n / 100000
      if (U === 'days') return n * (/week/.test(w) ? 7 : /month/.test(w) ? 30 : /year/.test(w) ? 365 : 1)
      if (U === 'years' && /month/.test(w)) return n / 12
      return n
    }
    for (const [re, how] of RANGE_RES) {
      const m = t.match(re)
      if (!m) continue
      if (how === 'both') { const w2 = m[4] || m[2]; return { lo: conv(+m[1], m[2] || w2), hi: conv(+m[3], w2), pct: /%/.test(t) } }
      const n = conv(+m[1], m[2]), pct = /%/.test(t)
      if (how === 'lo') return { lo: n, hi: Infinity, gt: !/at least|minimum|min\b|>=/.test(m[0]), pct }
      if (how === 'lo=') return { lo: n, hi: Infinity, pct }
      if (how === 'hi') return { lo: -Infinity, hi: n, lt: /below|less than|under|<(?!=)/.test(m[0]), pct }
      if (how === 'hi=') return { lo: -Infinity, hi: n, pct }
      return { lo: n, hi: n, pct }
    }
    return null
  }
  const inRange = (x, r) => (r.gt ? x > r.lo : x >= r.lo) && (r.lt ? x < r.hi : x <= r.hi)
  const NONE_WORDS = {
    years: /fresher|no (work |prior )?experience|entry[- ]level|^none$|^nil$|not applicable|^n\/?a$|^zero/,
    lakh: /fresher|not applicable|^n\/?a$|^nil$|^none$|no (salary|ctc|income)|^zero|not (working|employed)/,
    days: /immediate|right away|^0 days?$|no notice/,
    count: /^no\b|^none$|^nil$|^zero|no gap|no backlogs?/,
  }
  function numScore(a, b, key) {
    const x = wantNum(key, b)
    if (x === null || isNaN(x)) return 0
    const U = unitOf(key)
    if (x === 0 && U && NONE_WORDS[U].test(a)) return 88
    const r = rangeIn(key, a)
    if (!r) return 0
    // a CGPA (10 or less) is never read on a percentage list, nor a percentage on a CGPA list
    if (/_score$/.test(key)) {
      const optCg = (r.hi !== Infinity ? r.hi : r.lo) <= 10 && !r.pct
      if ((x <= 10) !== optCg) return 0
    }
    if (r.lo === r.hi) return x === r.lo ? 90 : 0
    if (!inRange(x, r)) return 0
    // on the top edge of a closed range ("3-6" for 6): the range that starts there wins
    return x === r.hi && r.lo !== -Infinity ? 80 : 85
  }
  // A Yes / No choice answered from a number or a wait: "Any active backlogs?" (0: No), "Can
  // you join within 30 days?" (Immediate: Yes), "Do you have 2+ years of experience?" (0: No)
  function yesNoFrom(a, b, ctx) {
    const key = ctx?.key || '', q = ctx?.q || ''
    const isY = /^(yes|y)\b/.test(a), isN = /^(no|n)\b/.test(a)
    if (!isY && !isN || !/^(backlogs|gap_years|total_exp|relevant_exp|notice_period|start_date)$/.test(key)) return 0
    const x = wantNum(key, b)
    if (x === null || isNaN(x)) return 0
    const r = rangeIn(key, q)
    let yes
    if (r) yes = inRange(x, r)
    else if (DUR_KEYS.test(key)) { if (!/immediate/.test(q)) return 0; yes = x === 0 }
    else yes = x > 0 // "Any backlogs?", "Do you have work experience?"
    return (yes ? isY : isN) ? 85 : 0
  }
  // Places written two ways ("Bangalore" / "Bengaluru")
  const CITY = [[/\bbangalore\b/g, 'bengaluru'], [/\bmysore\b/g, 'mysuru'], [/\bmangalore\b/g, 'mangaluru'],
    [/\bhubli\b/g, 'hubballi'], [/\bbelgaum\b/g, 'belagavi'], [/\bgulbarga\b/g, 'kalaburagi'], [/\bshimoga\b/g, 'shivamogga'],
    [/\btumkur\b/g, 'tumakuru'], [/\bbijapur\b/g, 'vijayapura'], [/\bbellary\b/g, 'ballari'], [/\bgurgaon\b/g, 'gurugram'],
    [/\bbombay\b/g, 'mumbai'], [/\bmadras\b/g, 'chennai'], [/\bcalcutta\b/g, 'kolkata'], [/\btrivandrum\b/g, 'thiruvananthapuram'],
    [/\bcochin\b/g, 'kochi'], [/\bbaroda\b/g, 'vadodara'], [/\bvizag\b/g, 'visakhapatnam'], [/\bpondicherry\b/g, 'puducherry'],
    [/\bpoona\b/g, 'pune'], [/\bnew delhi\b/g, 'delhi'], [/\bbengaluru urban\b/g, 'bengaluru']]
  const canon = (t) => { for (const [re, to] of CITY) t = t.replace(re, to); return t }
  function optionScore(label, want, ctx) {
    const a = canon(norm(label)), b = canon(norm(want))
    if (!a || !b) return 0
    if (a === b) return 100
    if (YES.test(b) && YES.test(a)) return 90
    if (NO.test(b) && NO.test(a)) return 90
    const key = ctx?.key || ''
    const yn = yesNoFrom(a, b, ctx)
    if (yn) return yn
    if (/immediate/.test(b)) {
      if (/immediate|right away|\basap\b/.test(a)) return 92
      if (/^0$|\b0\s*days?\b|less than 15|within 15|0\s*(-|to)\s*15/.test(a)) return 75
    }
    if (/\d/.test(b) && /\d|fresher|not applicable|^n\/?a$|^nil$|^none$|^no\b|^zero|entry|immediate/.test(a)) {
      const n = numScore(a, b, key)
      if (n) return n
      const na = parseFloat(a), nb = parseFloat(b)
      if (!key && !isNaN(na) && !isNaN(nb) && na === nb) return 80
      if (!key && /(less than|below|under|<)\s*1|fresher|0\s*year|no experience/.test(a) && nb < 1) return 80
      if (/^\d+(\.\d+)?$/.test(b) && /\d/.test(a)) return 0 // a number that fits no range is no answer
    }
    // a short answer ("BE", "MCA") must be a word of the option, not part of one ("Bengaluru")
    const short = b.length <= 3 && !wordIn(a, b)
    if ((a.startsWith(b) && !short) || b.startsWith(a)) return 70
    if ((a.includes(b) && !short) || (b.length > 3 && b.includes(a))) return 60
    if (/^(prefer not|decline|i don.t wish)/.test(b) && /prefer not|decline|don.t wish|not to/.test(a)) return 75
    return 0
  }
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  function wordIn(a, w) { return new RegExp(`(^|[^a-z0-9])${esc(w)}($|[^a-z0-9])`).test(a) }
  // Other ways forms write the same answer, tried after your own words: a degree's full name
  // and level ("MCA" -> "Master of Computer Applications", "Master's Degree", "Post Graduation"),
  // and close fields of study (a list without "Computer Applications" -> "Computer Science").
  const DEGREES = [
    [/^m\.?\s?c\.?\s?a\b|master of computer app/, 'Master of Computer Applications', 'master'],
    [/^b\.?\s?c\.?\s?a\b|bachelor of computer app/, 'Bachelor of Computer Applications', 'bachelor'],
    [/^m\.?\s?tech\b|master of tech/, 'Master of Technology', 'master'],
    [/^b\.?\s?tech\b|bachelor of tech/, 'Bachelor of Technology', 'bachelor'],
    [/^m\.?\s?e\b\.?|master of eng/, 'Master of Engineering', 'master'],
    [/^b\.?\s?e\b\.?|bachelor of eng/, 'Bachelor of Engineering', 'bachelor'],
    [/^m\.?\s?sc\b|^m\.?\s?s\b|master of sci/, 'Master of Science', 'master'],
    [/^b\.?\s?sc\b|bachelor of sci/, 'Bachelor of Science', 'bachelor'],
    [/^m\.?\s?com\b|master of com/, 'Master of Commerce', 'master'],
    [/^b\.?\s?com\b|bachelor of com/, 'Bachelor of Commerce', 'bachelor'],
    [/^m\.?\s?b\.?\s?a\b|^pgdm\b|master of bus/, 'Master of Business Administration', 'master'],
    [/^b\.?\s?b\.?\s?a\b|bachelor of bus/, 'Bachelor of Business Administration', 'bachelor'],
    [/^m\.?\s?a\b|master of arts/, 'Master of Arts', 'master'],
    [/^b\.?\s?a\b|bachelor of arts/, 'Bachelor of Arts', 'bachelor'],
    [/^ph\.?\s?d\b|doctor/, 'Doctor of Philosophy', 'doctor'],
    [/diploma|polytechnic/, '', 'diploma'],
    [/^master|post\s*grad|^pg\b/, '', 'master'],
    [/^bachelor|under\s*grad|^ug\b|^graduat/, '', 'bachelor'],
  ]
  const LEVELS = {
    master: ["Master's Degree", 'Masters', "Master's", 'Master Degree', 'Post Graduation', 'Post Graduate', 'Postgraduate', 'PG'],
    bachelor: ["Bachelor's Degree", 'Bachelors', "Bachelor's", 'Bachelor Degree', 'Graduation', 'Graduate', 'Undergraduate', 'Under Graduate', 'UG'],
    doctor: ['Doctorate', 'PhD', 'Doctoral Degree'],
    diploma: ['Diploma'],
  }
  const NOT_LEVEL = {
    master: /bachelor|under\s*grad|\bug\b|high school|secondary|diploma|associate|doctor|ph\.?\s?d/,
    bachelor: /master|post\s*grad|\bpg\b|high school|secondary|diploma|associate|doctor|ph\.?\s?d/,
    doctor: /bachelor|master|diploma/,
    diploma: /bachelor|master|doctor/,
  }
  function degreeWants(want, level) {
    const d = DEGREES.find(([re]) => re.test(norm(want)))
    const lv = d ? d[2] : level
    return { wants: [want, d?.[1], ...(LEVELS[lv] || [])].filter(Boolean), not: NOT_LEVEL[lv] || null }
  }
  const FIELD_ALTS = [
    [/computer app|^mca$|^bca$/, ['Computer Science', 'Computer Science and Engineering', 'Information Technology', 'Computer Engineering', 'Computers']],
    [/computer science|^cse?$/, ['Computer Science and Engineering', 'Computer Engineering', 'Information Technology', 'Computers']],
    [/information tech|^it$/, ['Information Technology', 'Computer Science', 'Computer Science and Engineering']],
    [/electronics|^ece$/, ['Electronics and Communication Engineering', 'Electronics', 'Electrical Engineering']],
  ]
  // guessFrom: answers from this place on are close, not the same: outlined blue, "please check"
  function fieldWants(want) {
    const f = FIELD_ALTS.find(([re]) => re.test(norm(want)))
    return { wants: [want, ...(f ? f[1] : [])].filter(Boolean), not: null, guessFrom: 1 }
  }
  // a list answer ("Bengaluru, Hyderabad") in a one-choice question: your first choice first
  const LIST_KEYS = /^(preferred_locations|languages_known|skills_line|hobbies)$/
  function wantsFor(key, want, level, q) {
    let W
    if (/^(highest_qualification|pg_degree|ug_degree)$/.test(key || '')) W = degreeWants(want, level || (key === 'ug_degree' ? 'bachelor' : ''))
    else if (/^(pg_specialization|ug_specialization)$/.test(key || '')) W = fieldWants(want)
    else if (LIST_KEYS.test(key || '') && /,/.test(String(want))) W = { wants: String(want).split(/\s*,\s*/).filter(Boolean).slice(0, 6), not: null, list: true }
    else W = { wants: [want], not: null }
    W.ctx = { key: key || '', q: norm(q || '') }
    return W
  }
  const flat = (s) => canon(norm(s)).replace(/['’.]/g, '').replace(/[-\s]+/g, ' ').trim()
  function altScore(label, w) {
    const a = flat(label), b = flat(w)
    if (!a || !b) return 0
    if (a === b) return 100
    return wordIn(a, b) ? (b.length <= 3 ? 70 : 80) : 0
  }
  // The option that answers best: your own words first, then each other way in order. The first
  // way any option fits wins. Returns { item, i } (i: which way matched) or null.
  function bestOption(items, W, label, min = 60) {
    for (let i = 0; i < W.wants.length; i++) {
      let best = null, score = 0
      for (const it of items) {
        const t = label(it)
        if (i > 0 && W.not && W.not.test(norm(t))) continue
        const s = i === 0 || W.list ? Math.max(optionScore(t, W.wants[i], W.ctx), altScore(t, W.wants[i])) : altScore(t, W.wants[i])
        if (s > score) { score = s; best = it }
      }
      if (best && score >= min) return { item: best, i }
    }
    return null
  }
  function fmtFor(el, key, value) {
    let v = String(value)
    if (el.type === 'date') {
      const m = v.match(/(\d{4})-(\d{2})-(\d{2})/)
      return m ? m[0] : ''
    }
    const q0 = describe(el).q
    if ((key === 'expected_ctc' || key === 'current_ctc') && /^\d+(\.\d+)?$/.test(v.trim()) && +v < 200 && !/lakh|lpa|\bl\b|in lacs?/.test(q0)) {
      // the kit keeps lakh per year; a form without "lakh"/"LPA" in the question wants rupees
      if (/month|per mon/.test(q0)) return String(Math.round(+v * 100000 / 12))
      return el.type === 'number' || /inr|rupee|₹|per annum|annual/.test(q0) ? String(Math.round(+v * 100000)) : `${v} LPA`
    }
    if (key === 'dob') { // a text box that says how to write the date: DD/MM/YYYY (Indian forms) or MM/DD/YYYY
      const m = v.match(/(\d{4})-(\d{2})-(\d{2})/)
      const hint = `${q0} ${el.getAttribute('placeholder') || ''}`.toLowerCase().replace(/\s+/g, '')
      const f = hint.match(/(dd|mm)([-/.])(dd|mm)\2yyyy/)
      if (m && f) return f[1] === 'dd' ? `${m[3]}${f[2]}${m[2]}${f[2]}${m[1]}` : `${m[2]}${f[2]}${m[3]}${f[2]}${m[1]}`
    }
    if (el.type === 'number') { const n = v.match(/\d+(\.\d+)?/); return n ? n[0] : '' }
    if (key === 'phone' && el.type === 'tel' && !/code/.test(describe(el).q)) {
      const ml = el.maxLength > 0 ? el.maxLength : 0
      const digits = v.replace(/\D/g, '')
      if (ml >= 13) return V.phone_full || v
      return ml && ml < 10 ? digits.slice(-ml) : digits.slice(-10)
    }
    return tmpl(v)
  }
  // ---- The Job Radar card on the page (bottom left): what was filled, what to check, what is
  // left for you, and suggestions you accept with one click. It sits in a closed shadow root, so
  // the page's styles never change it and the filling never sees it.
  const UI = window.__jrUI = window.__jrUI || { sugg: [], learned: [], need: new Set(), check: new Set(), filled: 0, closed: false, min: null }
  UI.ai = UI.ai || new Set() // boxes the AI answered (purple)
  UI.aiBusy = UI.aiBusy || 0
  const AI_COLOR = '#7c3aed'
  const labelFor = (el) => {
    if (el.dataset.jrLabel) return el.dataset.jrLabel
    try { return (el.matches('input, select, textarea') ? describe(el).q : '') || norm(el.getAttribute('aria-label') || textOf(el)).slice(0, 80) || 'a field' } catch (e) { return 'a field' }
  }
  const jump = (el) => {
    try {
      el.scrollIntoView({ block: 'center', behavior: 'smooth' })
      const f = el.matches('input, select, textarea') ? el : el.querySelector('input, select, textarea, button, [tabindex]')
      f?.focus?.({ preventScroll: true })
      const was = el.style.boxShadow
      el.style.boxShadow = '0 0 0 4px rgba(47,111,222,.45)'
      setTimeout(() => { el.style.boxShadow = was }, 1400)
    } catch (e) {}
  }
  function renderUI(learnedNow) {
    if (opts.explain || UI.closed || window.top !== window && !UI.sugg.length && !UI.need.size && !UI.filled) return
    try {
      if (!UI.host || !UI.host.isConnected) {
        UI.host = document.createElement('div')
        UI.host.dataset.jrUi = '1'
        UI.root = UI.host.attachShadow({ mode: 'closed' })
        document.documentElement.appendChild(UI.host)
        if (!UI.hooked) {
          UI.hooked = true
          // once you work on the form (click or type outside the card), the card shrinks to a
          // small bar so it never covers a box; click the bar to open it again
          const away = (e) => {
            if (!e.isTrusted || UI.min || !UI.host || e.composedPath().includes(UI.host)) return
            UI.min = true
            UI.userMin = true
            UI.render?.()
          }
          document.addEventListener('mousedown', away, true)
          document.addEventListener('keydown', away, true)
        }
      }
      UI.render = renderUI
      const need = [...UI.need].filter((el) => el.isConnected && el.dataset.jrNeed === '1')
      const check = [...UI.check].filter((el) => el.isConnected)
      const sugg = UI.sugg.filter((s) => !s.state)
      if (UI.min === null) UI.min = !sugg.length && !need.length && !UI.aiBusy
      const R = UI.root
      R.textContent = ''
      const st = document.createElement('style')
      st.textContent = `:host{all:initial}
.c{position:fixed;left:16px;bottom:16px;z-index:2147483646;width:340px;max-height:60vh;overflow:auto;background:#fff;color:#1d2433;
font:13px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;border:1px solid #dfe3ea;border-radius:12px;box-shadow:0 12px 32px rgba(16,24,40,.2)}
.h{display:flex;align-items:center;gap:8px;padding:9px 12px;cursor:pointer;position:sticky;top:0;background:#fff;border-bottom:1px solid #eef1f5}
.lg{width:20px;height:20px;border-radius:6px;background:#2f6fde;color:#fff;font-weight:700;font-size:10px;display:grid;place-items:center}
.t{font-weight:650;flex:1}.x{border:0;background:none;font-size:18px;line-height:1;cursor:pointer;color:#667085;padding:0 2px}
.ps{display:flex;gap:6px;flex-wrap:wrap;padding:8px 12px}.p{border-radius:999px;padding:2px 9px;font-size:12px;font-weight:650;white-space:nowrap}
.ok{background:#e7f6ee;color:#1f8a4c}.ck{background:#e8f0fe;color:#2f6fde}.nd{background:#fdf3e2;color:#a5670f}.sg{background:#f1e8ff;color:#6b35c4}
.ai{background:#efe7ff;color:#7c3aed}.busy{animation:jrp 1.2s ease-in-out infinite}@keyframes jrp{50%{opacity:.45}}.er{color:#b42318;font-size:12px;padding:0 12px 8px}
.s{padding:2px 12px 8px}.s h4{margin:6px 0;font-size:11px;color:#667085;text-transform:uppercase;letter-spacing:.05em}
.i{padding:7px 9px;border-radius:9px;background:#f7f8fb;margin-bottom:6px}.q{font-weight:600}.a{margin-top:2px;word-break:break-word}
.f{color:#667085;font-size:12px;margin-top:2px}.r{display:flex;gap:6px;margin-top:7px}
.b{border:1px solid #2f6fde;background:#2f6fde;color:#fff;border-radius:7px;padding:3px 11px;cursor:pointer;font:inherit;font-size:12px}
.b.g{background:#fff;color:#475467;border-color:#d0d5dd}.k{cursor:pointer;display:block;padding:4px 9px;border-radius:7px}.k:hover{background:#f2f4f7}
.l{padding:8px 12px;background:#f0f7ff;border-top:1px solid #e3edff;font-size:12px}.n{color:#667085;font-size:12px;padding:0 12px 10px}
.c.m{width:max-content;max-width:calc(100vw - 32px);border-radius:999px}.m .h{border-bottom:0;padding:6px 8px 6px 7px;gap:6px}.m .ps{padding:0;flex-wrap:nowrap}
.m .l{border-radius:0 0 12px 12px}`
      const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
      const cap = (t) => { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1) }
      const card = el('div', UI.min ? 'c m' : 'c')
      const head = el('div', 'h')
      head.title = UI.min ? 'Job Radar autofill: click to open' : 'Click to make small'
      head.append(el('span', 'lg', 'JR'))
      if (!UI.min) head.append(el('span', 't', 'Job Radar autofill'))
      const ps = el('div', 'ps')
      ps.append(el('span', 'p ok', `✓ ${UI.filled} filled`))
      if (check.length) ps.append(el('span', 'p ck', `${check.length} to check`))
      if (need.length) ps.append(el('span', 'p nd', `${need.length} for you`))
      if (sugg.length) ps.append(el('span', 'p sg', `${sugg.length} suggested`))
      const aiEls = [...UI.ai].filter((x) => x.isConnected)
      if (aiEls.length) ps.append(el('span', 'p ai', `${aiEls.length} by AI`))
      if (UI.aiBusy) ps.append(el('span', 'p ai busy', `AI answering ${UI.aiBusy}…`))
      if (UI.aiNote && UI.min) { const w = el('span', 'p nd', '⚠ AI'); w.title = UI.aiNote; ps.append(w) }
      if (UI.min) head.append(ps)
      const x = el('button', 'x', '×')
      x.title = 'Close'
      x.addEventListener('click', (e) => { e.stopPropagation(); UI.closed = true; UI.host.remove() })
      head.append(x)
      head.addEventListener('click', () => { UI.min = !UI.min; UI.userMin = UI.min; renderUI() })
      card.append(head)
      if (!UI.min) card.append(ps)
      if (!UI.min) {
        if (sugg.length) {
          const s = el('div', 's')
          s.append(el('h4', '', 'Suggestions: not filled, use them if right'))
          for (const g of sugg) {
            const it = el('div', 'i')
            it.append(el('div', 'q', cap(g.q)), el('div', 'a', g.want))
            if (g.from) it.append(el('div', 'f', `From your answer to “${g.from.slice(0, 90)}”`))
            const r = el('div', 'r')
            const use = el('button', 'b', 'Use')
            use.addEventListener('click', async () => {
              use.disabled = true
              let ok = false
              try { ok = await g.apply() } catch (e) { ok = false }
              g.state = ok ? 'used' : ''
              if (!ok) { use.disabled = false; use.textContent = 'Could not fill: do it yourself' }
              renderUI()
            })
            const no = el('button', 'b g', 'Dismiss')
            no.addEventListener('click', () => { g.state = 'dismissed'; renderUI() })
            r.append(use, no)
            it.append(r)
            s.append(it)
          }
          card.append(s)
        }
        if (need.length) {
          const s = el('div', 's')
          s.append(el('h4', '', 'Fill these yourself (orange)'))
          for (const n of need.slice(0, 15)) { const k = el('span', 'k', `→ ${cap(labelFor(n))}`); k.addEventListener('click', () => jump(n)); s.append(k) }
          card.append(s)
        }
        if (aiEls.length) {
          const s = el('div', 's')
          s.append(el('h4', '', 'Written by AI (purple): read and edit'))
          for (const n of aiEls.slice(0, 15)) { const k = el('span', 'k', `→ ${cap(labelFor(n))}`); k.addEventListener('click', () => jump(n)); s.append(k) }
          card.append(s)
        }
        if (UI.aiNote) card.append(el('div', 'er', UI.aiNote))
        if (check.length) {
          const s = el('div', 's')
          s.append(el('h4', '', 'Please check (blue, from similar wording)'))
          for (const n of check.slice(0, 15)) { const k = el('span', 'k', `→ ${cap(labelFor(n))}`); k.addEventListener('click', () => jump(n)); s.append(k) }
          card.append(s)
        }
        if (!sugg.length && !need.length && !check.length && !aiEls.length && !UI.aiBusy) card.append(el('div', 'n', 'Nothing left for you here. Check the page, then press Submit yourself.'))
      }
      if (UI.learned.length && (learnedNow || !UI.min)) {
        const l = el('div', 'l')
        const last = UI.learned[0]
        l.textContent = UI.learned.length === 1 ? `Learned from you: “${last.q.slice(0, 60)}” → ${last.a.slice(0, 40)}`
          : `Learned ${UI.learned.length} answers from you (latest: “${last.q.slice(0, 50)}” → ${last.a.slice(0, 30)}). They fill by themselves next time.`
        card.append(l)
      }
      R.append(st, card)
    } catch (e) {}
  }
  // Send what you filled to your app's answer bank; the card says what was learned.
  function sendLearn(items) {
    if (!items.length) return
    try {
      chrome.runtime.sendMessage({ type: 'jr-learn', items }, (r) => {
        try { void chrome.runtime.lastError } catch (e) {}
        if (r && (r.added || r.updated)) {
          UI.learned.unshift(...items.map((i) => ({ q: i.question, a: i.answer })))
          UI.learned.length = Math.min(UI.learned.length, 20)
          renderUI(true)
        }
      })
    } catch (e) {}
  }
  // Tick the choices of a radio / checkbox group that say the answer. True when one was ticked.
  // Fill one text box or <select> with an answer (a suggestion you accepted). True when filled.
  function fillBox(el, key, want, q, min) {
    if (el.tagName === 'SELECT') {
      const hit = bestOption([...el.options].filter((o) => o.value !== ''), wantsFor(key, want, null, q), (o) => o.text, min)
      if (!hit) return false
      setValue(el, hit.item.value); mark(el, '#1f8a4c', q.slice(0, 80)); return true
    }
    const v = fmtFor(el, key, want)
    if (!v || !fits(el, q, v)) return false
    setValue(el, v); counted(el); mark(el, '#1f8a4c', q.slice(0, 80)); return true
  }
  function tickGroup(group, type, key, want, q, min) {
    const wants = type === 'checkbox' ? String(want).split(',').map((x) => x.trim()).filter(Boolean) : [want]
    let any = false
    for (const w of wants) {
      const W = wantsFor(key, w, null, q)
      const hit = bestOption(group, W, (g) => ownLabel(g) || g.value, min)
      if (hit && !hit.item.checked) {
        if (W.guessFrom && hit.i >= W.guessFrom) conf = 'guess'
        click(hit.item); mark(hit.item, '#1f8a4c', q.slice(0, 80)); any = true
      } else if (hit) any = true
    }
    return any
  }
  // A group of 2 to 4 buttons that are all answer words (Yes / No / Maybe), never a submit
  const ANSWER_BTN = /^(yes|no|maybe|not sure|prefer not to say)$/i
  function answerGroup(b) {
    if (!ANSWER_BTN.test(textOf(b).trim()) || !shown(b)) return null
    let grp = b.parentElement
    if (!grp) return null
    const BTN = 'button, [role=button], [role=radio]'
    let kids = [...grp.children]
    // Oracle: a list with one button in each <li>
    if (grp.tagName === 'LI' && kids.length === 1 && grp.parentElement) {
      grp = grp.parentElement
      kids = [...grp.children].map((li) => (li.children.length === 1 ? li.children[0] : li))
    }
    const btns = kids.filter((x) => x.matches(BTN) && shown(x))
    if (btns.length < 2 || btns.length > 4 || !btns.every((x) => ANSWER_BTN.test(textOf(x).trim()) && (x.type || '').toLowerCase() !== 'submit')) return null
    return { grp, btns }
  }
  // the question such a group answers: its label, else the text around it without the buttons;
  // never cookies, "was this helpful?", newsletters or consent
  function btnQuestion(grp, btns) {
    let q = stripQ(grp.getAttribute('aria-label')) || stripQ(byIds(grp.getAttribute('aria-labelledby'), grp))
    if (!q) {
      for (let n = grp.parentElement, i = 0; n && i < 3 && !q; n = n.parentElement, i++) {
        let t = norm(plainText(n))
        for (const x of btns) { const l = norm(textOf(x)); const at = t.lastIndexOf(l); if (at >= 0) t = `${t.slice(0, at)} ${t.slice(at + l.length)}` }
        t = stripQ(t)
        if (/[a-z]{3}/.test(t) && t.length < 300) q = t
      }
    }
    if (!q || /cookie|consent|agree|accept|privacy|terms|newsletter|marketing|subscribe|notification|helpful|feedback/.test(q)) return ''
    return q
  }
  // A close match that is not sure enough to fill by itself: it goes on the card with "Use".
  function suggest(q, A, apply, field, kind) {
    const key = `${norm(q)}|${A.want}`
    if (!q || UI.sugg.some((s) => s.key === key)) return
    UI.sugg.push({
      key, q: q.slice(0, 140), want: String(A.want).slice(0, 220), from: A.from || '', state: '',
      apply: async () => {
        // a box ticked by script still fires a "trusted" change: this is not you typing
        window.__jrFilling = true
        let ok = false
        try { ok = await apply() } finally { window.__jrFilling = false }
        if (ok) sendLearn([{ question: q, answer: String(A.want), site: host, field: field || '', kind: kind || 'text', source: 'picked' }])
        return ok
      },
    })
    result.suggested.push({ label: q.slice(0, 80), want: String(A.want).slice(0, 80) })
  }
  const mark = (el, color, label) => {
    try {
      if (label) el.dataset.jrLabel = String(label).slice(0, 120)
      if (color === '#b7791f') { el.dataset.jrNeed = '1'; UI.need.add(el) } else { delete el.dataset.jrNeed; UI.need.delete(el) }
      if (color === '#1f8a4c' && conf === 'guess') {
        color = '#2f6fde'
        el.style.outlineStyle = 'dashed'
        el.title = 'Job Radar guessed this from similar wording: please check'
        if (label && !result.guessed.includes(label)) result.guessed.push(label)
      }
      if (color === '#1f8a4c' && conf === 'ai') {
        color = AI_COLOR
        el.title = 'Written by Job Radar AI: please read and edit'
        UI.ai.add(el)
      } else UI.ai.delete(el)
      el.style.outline = `2px ${(conf === 'guess' && color === '#2f6fde') || color === AI_COLOR ? 'dashed' : 'solid'} ${color}`; el.style.outlineOffset = '1px'
      if (color === '#2f6fde') UI.check.add(el)
      else UI.check.delete(el)
      const ok = color === '#1f8a4c' || color === '#2f6fde' || color === AI_COLOR
      if (ok && lastHow) el.dataset.jrHow = lastHow
      if (ok) {
        el.dataset.jrFilled = el.type === 'radio' || el.type === 'checkbox' ? '1'
          : el.tagName === 'SELECT' ? (el.options[el.selectedIndex]?.text || '1').trim() : (el.value || '1')
      }
    } catch (e) {}
  }
  // A location box that suggests places as you type (Lever, Google Places): click the place
  // that starts with your city, so the form keeps it (a typed city alone is often not saved).
  async function pickPlace(el, want) {
    const w = norm(want)
    if (!w) return false
    // around this box: its parents up to the first one that holds another question's box
    let around = el.parentElement
    for (let i = 0; i < 4 && around?.parentElement && around.parentElement !== document.body; i++) {
      const others = [...around.parentElement.querySelectorAll('input, select, textarea')].filter((x) => x !== el && x.type !== 'hidden')
      if (others.length) break
      around = around.parentElement
    }
    // the places come from the site's server: wait for them, not longer than needed
    let changed = 0
    const mo = new MutationObserver(() => { changed++ })
    mo.observe(document.body, { childList: true, subtree: true })
    const placesShown = () => [...(around?.querySelectorAll('[role=option], li') || []), ...document.querySelectorAll('.pac-container .pac-item, [role=listbox] [role=option]')]
      .some((o) => !o.contains(el) && shown(o) && norm(textOf(o)).startsWith(w))
    const t0 = performance.now()
    while (performance.now() - t0 < 900 && !placesShown()) {
      await sleep(30)
      if (!changed && performance.now() - t0 > 300) break // nothing appears: not a place list
    }
    mo.disconnect()
    const roots = [around, ...[...document.querySelectorAll('.pac-container, [role=listbox]')].filter(shown)]
    const cands = []
    for (const root of roots) {
      if (!root) continue
      for (const o of root.querySelectorAll('[role=option], li, div, span, a')) {
        if (o.contains(el) || o.querySelector('input, select, textarea, label') || !shown(o)) continue
        const t = norm(textOf(o))
        if (t && t.length <= 120 && t.startsWith(w) && !cands.some((c) => c.o === o)) cands.push({ o, t })
      }
    }
    // the places themselves, not the list that holds them
    let best = null, score = 0
    for (const { o, t } of cands) {
      if (cands.some((c) => c.o !== o && o.contains(c.o))) continue
      const rest = t.slice(w.length)
      const sc = !rest ? 100 : rest.startsWith(',') ? 90 : rest.startsWith(' ') ? 80 : 60
      if (sc > score) { score = sc; best = o }
    }
    if (!best || score < 80) return false
    press(best)
    await waitFor(() => !best.isConnected || !shown(best), 250)
    return true
  }
  const isRequired = (el) => el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(textOf(el.labels?.[0] || null))

  const stripQ = (t) => norm((t || '').replace(/search and select|please select|select an option|type to search|\brequired\b|[^\p{L}\p{N}?.,()/'&\- ]+/giu, ' '))
  function ctrlQuestion(ctrl, inp) {
    let q = stripQ(inp ? ownLabel(inp) : '') || stripQ(ctrl.getAttribute('aria-label')) || stripQ(byIds(ctrl.getAttribute('aria-labelledby')))
    if (/[a-z]{3}/.test(q)) return q
    // walk up to the block that holds the question text, skipping placeholder-only text
    let node = ctrl.parentElement
    const noOptions = (n) => {
      // the question block without any open option list in it
      const c = n.cloneNode(true)
      c.querySelectorAll('[role=listbox], [role=option], ul, ol, .ng-dropdown-panel, [class*="menu"], [class*="option"], [class*="dropdown-list"], script, style').forEach((x) => x.remove())
      return c.textContent || ''
    }
    for (let i = 0; i < 7 && node; i++, node = node.parentElement) {
      const t = stripQ(noOptions(node))
      if (/[a-z]{3}/.test(t) && t.length < 400) return t
      if (node.querySelectorAll('input,select,textarea').length > 6) break
    }
    return ''
  }
  // ---- Education / Experience sections ("+ Add")
  const KIND_WORD = {
    education: /\b(education|school|degree|qualifications?|academics?)\b/,
    experience: /\b(experience|employment|job|position|work history|internships?)\b/,
  }
  const KIND_HEAD = {
    education: /^(education(al)?|academic|qualifications?|schooling|graduation|post graduation|degree details)\b/,
    experience: /^(work experience|experience|employment|work history|professional experience|internships?)\b/,
  }
  const ADD_RE = /^\+?\s*add(\s+(another|more|new))?\b/i
  const NOT_SECTION = /file|attach|resume|\bcv\b|cover|link|photo|document|skill|language|certif|award|publication|reference|social/i
  const shownBox = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 }
  const headOf = (el) => norm(textOf(el).replace(/[+*]/g, ' '))
  function sectionKind(btn) {
    const own = norm(`${textOf(btn)} ${btn.getAttribute('aria-label') || ''}`.replace(/\+/g, ' '))
    if (NOT_SECTION.test(own)) return ''
    for (const k in KIND_WORD) if (KIND_WORD[k].test(own)) return k
    let node = btn.parentElement
    for (let i = 0; i < 4 && node && node !== document.body; i++, node = node.parentElement) {
      const head = headOf(node)
      if (NOT_SECTION.test(head.slice(0, 30))) return ''
      for (const k in KIND_HEAD) if (KIND_HEAD[k].test(head)) return k
    }
    return ''
  }
  const isAdd = (b) => ADD_RE.test(textOf(b).trim()) || /^add\b/i.test(b.getAttribute('aria-label') || '')
  function findSections() {
    const found = []
    for (const btn of document.querySelectorAll('button, [role=button], a')) {
      if (!isAdd(btn) || !shownBox(btn) || (btn.type || '').toLowerCase() === 'submit') continue
      const kind = sectionKind(btn)
      if (!kind) continue
      // the block that holds the heading, the button and the items, and nothing of other sections
      let box = btn.parentElement
      while (box.parentElement && box.parentElement !== document.body) {
        const up = box.parentElement
        if (up.tagName === 'FORM' || !KIND_HEAD[kind].test(headOf(up))) break
        if ([...up.querySelectorAll('button, [role=button], a')].some((b) => b !== btn && isAdd(b) && sectionKind(b) && sectionKind(b) !== kind)) break
        box = up
      }
      if (found.some((f) => f.box === box)) continue
      box.dataset.jrEntryBox = kind
      found.push({ kind, btn, box })
    }
    return found
  }
  // Fill once, then the field is yours: a field you type in, clear or pick in is never filled
  // again (only "Overwrite" in the popup does that), and later runs leave the page alone while
  // you are using it, so a dropdown you opened stays open.
  const OPEN_LIST = '[role=listbox] [role=option], [role=grid][id*="listbox"] [role=gridcell], [class*="cx-select__list"] [role=gridcell], .ng-dropdown-panel .ng-option, .select2-results__option, [class*="select__option"], [class*="menu"] [class*="-option"], mat-option, .mat-option'
  const listOpen = () => [...document.querySelectorAll(OPEN_LIST)].some((o) => { const r = o.getBoundingClientRect(); return r.width > 0 && r.height > 0 })
  const touchKey = (el) => fieldId(el) || describe(el).q
  const mine = (el) => !!el && (el.dataset.jrMine === '1' || (window.__jrTouched && window.__jrTouched.has(touchKey(el))))
  if (!window.__jrUserHooks) {
    window.__jrUserHooks = true
    window.__jrTouched = new Set()
    window.__jrUserAt = 0
    const own = (e) => {
      if (!e.isTrusted || window.__jrFilling) return
      window.__jrUserAt = Date.now()
      const t = e.composedPath?.()[0] || e.target // the box itself, also inside a web component
      if (e.type !== 'mousedown' && e.type !== 'keydown' && t?.matches?.('input,select,textarea') && !['submit', 'button', 'reset', 'image'].includes((t.type || '').toLowerCase())) {
        const ctl = t.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root')
        if (!ctl) {
          t.dataset.jrMine = '1'
          const k = touchKey(t)
          if (k) window.__jrTouched.add(k)
          if (t.type === 'radio' && t.name) document.querySelectorAll(`input[type=radio][name="${CSS.escape(t.name)}"]`).forEach((r) => { r.dataset.jrMine = '1' })
        }
      }
      if (e.type === 'mousedown') {
        const c = t?.closest?.('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [role=combobox], [aria-haspopup=listbox], [data-automation-id="selectWidget"]')
        if (c) { c.dataset.jrMine = '1'; const outer = c.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root'); if (outer) outer.dataset.jrMine = '1' }
      }
    }
    for (const t of ['input', 'change', 'mousedown', 'keydown']) document.addEventListener(t, own, true)
  }
  // Watch mode (opened from Job Radar): fill the next steps of multi-page forms too, and learn
  // the answers you type yourself. Runs once per page; stops after 45 minutes.
  if (opts.watch && !window.__jrWatching) {
    window.__jrWatching = true
    const started = Date.now()
    let timer = null
    let busy = false
    const self = fillPage
    const later = () => {
      clearTimeout(timer)
      timer = setTimeout(run, 900)
    }
    const run = () => {
      if (window.__jrFilling) return // the first fill is still running
      // you are typing or have a dropdown open: wait until you are done
      if (Date.now() - (window.__jrUserAt || 0) < 2000 || listOpen()) { later(); return }
      const fresh = deepAll('input:not([type=hidden]), textarea, select').filter((el) => !el.dataset.jrSeen)
      if (!fresh.length) return
      busy = true
      self(data, { ...opts, watch: false, auto: true, overwrite: false, resume: result.resume ? null : opts.resume }).then((again) => {
          if (again.filled.length || again.resume) {
            try { chrome.runtime.sendMessage({ type: 'jr-filled', n: again.filled.length }) } catch (e) {}
          }
        if (again.resume) result.resume = again.resume
      }).catch(() => {}).finally(() => { busy = false })
    }
    const obs = new MutationObserver(() => {
      if (busy || Date.now() - started > 45 * 60 * 1000) { if (!busy) obs.disconnect(); return }
      later()
    })
    obs.observe(document.body, { childList: true, subtree: true })
    const pending = new Map()
    let flush = null
    const learnOne = (el) => {
      if (closestDeep(el, '[data-jr-entry-box]')) return // a block of Education / Experience, not a question
      const type = (el.type || '').toLowerCase()
      if (['password', 'file', 'hidden', 'submit', 'button', 'search'].includes(type)) return
      // a custom dropdown's search box: what counts is the option you pick (learned below)
      if (el.tagName === 'INPUT' && (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-autocomplete')
        || /^(search and select|select|select an option|choose|please select|--\s*select\s*--|search|type to search)\.*$/i.test((el.placeholder || '').trim())
        || el.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [aria-haspopup=listbox]'))) return
      const d = describe(el)
      // a question that says nothing by itself ("Other", "If yes, please specify") is never learned
      if (!d.q || d.q.length < 3 || never.some((r) => r.test(d.q)) || !strongIn(sig(d.q))) return
      let answer = ''
      let group = [el]
      if (type === 'radio' || type === 'checkbox') {
        group = el.name ? [...document.querySelectorAll(`input[type=${type}][name="${CSS.escape(el.name)}"]`)] : [el]
        // a lone checkbox is a consent or a declaration: never learned
        if (type === 'checkbox' && (group.length < 2 || group.some((g) => never.some((r) => r.test(ownLabel(g)))))) return
      }
      if (type === 'radio') { if (!el.checked) return; answer = ownLabel(el, true) || el.value }
      else if (type === 'checkbox') answer = group.filter((g) => g.checked).map((g) => ownLabel(g, true) || g.value).filter(Boolean).join(', ')
      else if (el.tagName === 'SELECT') answer = el.selectedIndex > 0 ? el.options[el.selectedIndex].text : ''
      else answer = el.value
      answer = (answer || '').trim()
      if (!answer || (type !== 'checkbox' && answer === el.dataset.jrFilled)) return
      const ours = group.some((g) => g.dataset.jrFilled)
      // you changed an answer Radar took from a similarly worded question: this wording gets its
      // own answer everywhere; any other change of a filled box is kept for this site only
      const fromOther = group.some((g) => /meaning$|^ai|^skills/.test(g.dataset.jrHow || ''))
      group.forEach((g) => { UI.check.delete(g); if (g.dataset.jrNeed) { delete g.dataset.jrNeed; UI.need.delete(g); g.style.outline = '' } })
      const kind = type === 'radio' || type === 'checkbox' ? type : el.tagName === 'SELECT' ? 'select' : 'text'
      // the company's name and the role in what you wrote become {company} / {title}, so the
      // next form gets its own company's name
      let question = d.q
      if (kind === 'text') {
        if (ctx.company.trim().length >= 3) answer = answer.replace(new RegExp(esc(ctx.company.trim()), 'gi'), '{company}')
        if (ctx.title.trim().length >= 4) answer = answer.replace(new RegExp(esc(ctx.title.trim()), 'gi'), '{title}')
        // "Why do you want to join Acme?" is learned as "why do you want to join": any company
        const c = ctx.company.trim()
        if (c.length >= 3 && question.toLowerCase().includes(c.toLowerCase())) {
          const left = question.replace(new RegExp(esc(c), 'gi'), ' ').replace(/\s+/g, ' ').replace(/[\s?.!,]+$/, '').trim()
          if (left.length >= 8) question = left
        }
      }
      queue({ question, answer, site: host, field: fieldId(el), kind, source: ours && !fromOther ? 'corrected' : 'typed' })
    }
    const queue = (item) => {
      pending.set(item.question, item)
      clearTimeout(flush)
      flush = setTimeout(() => {
        const items = [...pending.values()]
        pending.clear()
        sendLearn(items)
      }, 1500)
    }
    // custom dropdowns: remember which control you opened, then the option you picked in it
    let lastCtrl = null
    const CTRL_SEL = '.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [role=combobox], [aria-haspopup=listbox], [data-automation-id="selectWidget"]'
    document.addEventListener('mousedown', (e) => {
      if (!e.isTrusted) return // only your own clicks; ours are never "trusted"
      const t = e.composedPath?.()[0] || e.target
      const c = t.closest?.(CTRL_SEL) || (t.matches?.('input[placeholder]') && /search and select|^select|choose/i.test(t.placeholder || '') ? t : null)
      if (c) { lastCtrl = c.closest('[data-jr-entry-box]') ? null : c; return }
      const opt = t.closest?.('[role=option], [role=grid][id*="listbox"] [role=gridcell], [class*="cx-select__list"] [role=gridcell], .ng-option, .select2-results__option, [class*="select__option"], [class*="-option"], .dropdown-item, mat-option, li[class*="option"]')
      if (!opt || !lastCtrl) return
      const ctrl = lastCtrl.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root') || lastCtrl
      const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector('input:not([type=hidden])')
      const q = ctrlQuestion(ctrl, inp)
      const answer = norm(textOf(opt))
      if (!q || q.length < 3 || never.some((r) => r.test(q)) || !answer || answer === ctrl.dataset.jrFilled) return
      queue({ question: q, answer: textOf(opt).trim(), site: host, field: fieldId(inp) || ctrl.id || '', kind: 'combo', source: ctrl.dataset.jrFilled ? 'corrected' : 'picked' })
    }, true)
    document.addEventListener('change', (e) => {
      const t = e.composedPath?.()[0] || e.target
      if (!window.__jrFilling && e.isTrusted && t.matches?.('input,select,textarea')) learnOne(t)
    }, true)
    // a Yes / No question drawn as buttons: the button you press is your answer
    document.addEventListener('click', (e) => {
      if (!e.isTrusted || window.__jrFilling) return
      const b = (e.composedPath?.()[0] || e.target)?.closest?.('button, [role=button], [role=radio]')
      const g = b && answerGroup(b)
      if (!g || closestDeep(g.grp, '[data-jr-entry-box]')) return
      const q = btnQuestion(g.grp, g.btns)
      if (!q || !strongIn(sig(q)) || never.some((r) => r.test(q))) return
      const ours = g.btns.some((x) => x.dataset.jrFilled)
      queue({ question: q, answer: textOf(b).trim(), site: host, field: '', kind: 'buttons', source: ours && !g.btns.some((x) => /meaning$|^ai|^skills/.test(x.dataset.jrHow || '')) ? 'corrected' : 'typed' })
    }, true)
  }
  // Questions left empty: the AI is asked about them once the page is done (askAI, below)
  const open = opts._open || []
  const openQ = (o) => {
    const q = String(o.q || '')
    if (opts.explain || q.length < 3 || OTHER.test(q) || never.some((r) => r.test(q)) || open.some((x) => x.el === o.el)) return
    open.push({ ...o, q })
  }
  const choiceText = (t) => String(t || '').replace(/\s+/g, ' ').trim()
  // ---- Collapsed parts of the form (<details>, accordion sections like "Personal details ▸")
  // are opened so their boxes are filled too. Only inside the form, never menus or filters.
  const NAV_WORDS = /menu|navigation|filter|sort by|language|cookie|account|my profile|sign ?in|log ?in|help|faq|share|search|notification|cart|similar jobs|more jobs|benefits|about (us|the company)|privacy|terms|password/i
  const SECTION_WORDS = /details|information|info\b|section|education|experience|employment|questions?|profile|personal|contact|address|qualification|additional|optional|more about|skills|screening|application/i
  const FIELDS = 'input:not([type=hidden]), select, textarea'
  async function expandAll() {
    let opened = 0
    for (const dt of deepAll('details:not([open])')) {
      if (dt.closest('nav, header, footer, [role=navigation], [role=menu]') || !dt.querySelector(FIELDS)) continue
      dt.open = true
      opened++
    }
    for (const t of deepAll('[aria-expanded="false"]')) {
      if (opened >= 12) break
      if (!shown(t) || t.matches('input, select, textarea, [role=combobox], [aria-haspopup=listbox], [aria-haspopup=menu], [aria-haspopup=true]')) continue
      if (t.closest('nav, header, footer, [role=navigation], [role=menu], [role=menubar], [role=listbox], [role=tablist], [data-jr-ui], .ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [data-automation-id="selectWidget"]')) continue
      if (!t.closest('form, [role=form], main, [class*="application" i], [class*="apply" i], [id*="application" i], [class*="form" i]')) continue
      const txt = (textOf(t) || t.getAttribute('aria-label') || '').trim()
      if (!txt || txt.length > 80 || NAV_WORDS.test(txt)) continue
      const ctl = t.getAttribute('aria-controls')
      const target = (ctl && document.getElementById(ctl)) || t.nextElementSibling || t.parentElement?.nextElementSibling
      const hasFields = !!target?.querySelector?.(FIELDS)
      if (!hasFields && !(SECTION_WORDS.test(txt) && target)) continue
      press(t)
      opened++
    }
    if (opened) await sleep(250) // let the opened parts draw their boxes
    return opened
  }
  window.__jrFilling = true
  // the boxes this pass looks at: boxes that appear because of an answer ("If yes, which?")
  // are new for the next pass
  let passBoxes = null
  try {
  if (!opts.explain) result.expanded = await expandAll()
  passBoxes = new Set(deepAll('input, textarea, select'))
  // Education / Experience sections with their own "+ Add" button (Workable, Workday,
  // SmartRecruiters, Greenhouse...). Their boxes are filled one block per item of your Apply
  // kit (fillSections, below), never by the single-question rules: a block's "Start date" is
  // when your course began, not when you can join.
  const sections = findSections()
  const fields = deepAll('input, textarea, select').filter(visible)
  const doneGroups = new Set()
  // a later run (next step of the form, page change) only looks at fields it has not seen yet
  // a site that redraws its form makes new boxes; one filled twice already is not filled again,
  // so a site that copies what we type into another box can never grow it in a loop
  const fillCount = window.__jrFillCount = window.__jrFillCount || new Map()
  const tooOften = (el) => (fillCount.get(touchKey(el)) || 0) >= 2
  const counted = (el) => { const k = touchKey(el); if (k) fillCount.set(k, (fillCount.get(k) || 0) + 1) }
  const skip = (el) => !opts.overwrite && ((opts.auto && el.dataset.jrSeen) || mine(el) || (opts.auto && tooOften(el)))
  for (const el of fields) {
    const type = (el.type || '').toLowerCase()
    if (['submit', 'button', 'reset', 'image', 'password', 'search'].includes(type)) continue
    if (closestDeep(el, '[data-jr-entry-box]')) continue // filled by fillSections
    if (type !== 'radio' && type !== 'checkbox' && skip(el)) continue
    if (type === 'file') {
      const d = describe(el)
      const isResume = /resume|\bcv\b|curriculum/.test(`${d.q} ${d.attrs}`) && !/cover/.test(`${d.q} ${d.attrs}`)
      const onlyFile = fields.filter((f) => f.type === 'file').length === 1
      if (opts.resume && (isResume || onlyFile) && !el.files?.length && !result.resume) {
        try {
          const bin = atob(opts.resume.data)
          const bytes = new Uint8Array(bin.length)
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
          const file = new File([bytes], opts.resume.filename, { type: opts.resume.mime || 'application/pdf' })
          const dt = new DataTransfer()
          dt.items.add(file)
          el.files = dt.files
          el.dispatchEvent(new Event('input', { bubbles: true }))
          el.dispatchEvent(new Event('change', { bubbles: true }))
          result.resume = opts.resume.filename
          conf = 'sure'
          mark(el, '#1f8a4c')
        } catch (e) { result.needs.push('Resume upload (attach it yourself)') }
      }
      continue
    }
    if (type === 'radio' || type === 'checkbox') {
      const gname = el.name ? `${type}:${el.name}` : null
      if (gname && doneGroups.has(gname)) continue
      if (gname) doneGroups.add(gname)
      const group = gname ? fields.filter((f) => f.type === type && f.name === el.name) : [el]
      if (group.some(skip)) continue
      const d = describe(el)
      // a lone checkbox is its own question ("I agree to…", "I am willing to relocate")
      if (group.length === 1 && ownLabel(el)) d.q = ownLabel(el)
      const own = group.map(ownLabel).join(' ')
      const key = never.some((r) => r.test(own)) ? 'NEVER' : keyFor(d.q, d.attrs)
      if (key === 'NEVER') { result.skipped.push((d.q || own).slice(0, 80)); group.forEach((g) => mark(g, '#b7791f')); continue }
      if (type === 'checkbox' && group.length === 1 && !key) conf = 'sure' // lone boxes: rules only
      const A = type === 'checkbox' && group.length === 1 && !key ? { want: null } : answerFor(d.q, d.attrs, fieldId(el), key)
      const want = A.want
      if (A.id) result.used.push(A.id)
      if (group.some((g) => g.checked) && !opts.overwrite) continue
      // not sure enough: suggested on the card, never ticked by itself
      if (want && conf === 'suggest' && (type === 'radio' || group.length > 1)) {
        const sa = A, sq = d.q, sk = key
        suggest(sq, sa, async () => { conf = 'sure'; const ok = tickGroup(group, type, sk, sa.want, sq, 60); if (ok) UI.filled++; return ok }, fieldId(el), type)
        conf = 'sure'
        if (group.some(isRequired)) { result.needs.push(d.q.slice(0, 80) || el.name); group.forEach((g) => mark(g, '#b7791f')) }
        continue
      }
      if (!want || conf === 'suggest') {
        conf = 'sure'
        if (group.some(isRequired)) { result.needs.push(d.q.slice(0, 80) || el.name); group.forEach((g) => mark(g, '#b7791f')) }
        if (!want && (type === 'radio' || group.length > 1)) {
          const gq = d.q
          openQ({ el: group[0], q: gq, kind: type, options: group.map((g) => choiceText(ownLabel(g, true) || g.value)), required: group.some(isRequired),
            isFilled: () => group.some((g) => g.checked), apply: async (ans) => tickGroup(group, type, null, ans, gq, 80) })
        }
        continue
      }
      if (type === 'radio' || group.length > 1) {
        // ticking skills from your list: only the ones you named exactly ("Java" is not "JavaScript");
        // an answer found from similar wording only ticks a choice that says it nearly word for word
        const min = type === 'checkbox' && key === 'skills_line' ? 100 : conf === 'guess' ? 80 : 60
        if (tickGroup(group, type, key, want, d.q, min)) result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
        else { conf = 'sure'; result.needs.push(d.q.slice(0, 80)); group.forEach((g) => mark(g, '#b7791f')) }
      } else {
        // a single yes/no checkbox, e.g. "I am willing to relocate"
        if (YES.test(String(want)) && !el.checked) { click(el); mark(el, '#1f8a4c'); result.filled.push({ label: d.q.slice(0, 80), key }) }
      }
      continue
    }
    // the search box of a custom dropdown is handled below, by picking an option
    if (el.tagName === 'INPUT' && (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-autocomplete')
      || /^(search and select|select|select an option|choose|please select|--\s*select\s*--)\.*$/i.test((el.placeholder || '').trim())
      || el.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [aria-haspopup=listbox]'))) continue
    const d = describe(el)
    const key = keyFor(d.q, d.attrs)
    if (key === 'NEVER') { result.skipped.push(d.q.slice(0, 80)); continue }
    const A = answerFor(d.q, d.attrs, fieldId(el), key)
    let want = A.want
    if (A.id) result.used.push(A.id)
    const current = el.tagName === 'SELECT' ? (el.selectedIndex > 0 ? el.value : '') : el.value
    if (current && !opts.overwrite) continue
    if (want && conf === 'suggest') {
      const sa = A, sq = d.q, sk = key
      suggest(sq, sa, async () => { conf = 'sure'; const ok = fillBox(el, sk, sa.want, sq, 60); if (ok) UI.filled++; return ok }, fieldId(el), el.tagName === 'SELECT' ? 'select' : 'text')
      conf = 'sure'
      if (isRequired(el)) { result.needs.push(d.q.slice(0, 80) || el.name); mark(el, '#b7791f') }
      continue
    }
    // date of birth as separate Day / Month / Year boxes: each gets its part
    let partW = null
    const dob = key === 'dob' && String(want || '').match(/(\d{4})-(\d{2})-(\d{2})/)
    const part = dob && (d.q.match(/\b(day|dd|month|mm|year|yyyy|yy)$/) || [])[1]
    if (part) {
      partW = /day|dd/.test(part) ? { wants: [String(+dob[3]), dob[3]] }
        : /month|mm/.test(part) ? { wants: [el.tagName === 'SELECT' ? MONTHS[+dob[2] - 1] : dob[2], String(+dob[2]), dob[2]] }
          : { wants: [part === 'yy' ? dob[1].slice(2) : dob[1]] }
      want = partW.wants[0]
    }
    if (!want) {
      if (el.tagName === 'TEXTAREA' && d.q.length > 8) result.long.push(d.q.slice(0, 300))
      if (isRequired(el)) { result.needs.push(d.q.slice(0, 80) || el.name); mark(el, '#b7791f') }
      if (!['file', 'password', 'date', 'month', 'week', 'time', 'datetime-local', 'color', 'range'].includes(type)) {
        const sel = el.tagName === 'SELECT', bq = d.q, box = el
        openQ({ el, q: bq, kind: sel ? 'select' : el.tagName === 'TEXTAREA' ? 'long' : 'text',
          options: sel ? [...el.options].filter((o) => o.value !== '' && !/^(-+\s*)?(select|choose|please select)\b/i.test(o.text.trim())).map((o) => choiceText(o.text)) : [],
          required: isRequired(el), max: el.maxLength > 0 ? el.maxLength : 0,
          isFilled: () => (sel ? box.selectedIndex > 0 : !!box.value.trim()),
          apply: async (ans) => {
            if (sel) return fillBox(box, null, ans, bq, 80)
            if (!fits(box, bq, ans)) return false
            setValue(box, ans); counted(box); mark(box, '#1f8a4c', bq.slice(0, 80)); return true
          } })
      }
      continue
    }
    if (el.tagName === 'SELECT') {
      const W = partW || wantsFor(key, want, null, d.q)
      const hit = bestOption([...el.options].filter((o) => o.value !== ''), W, (o) => o.text, conf === 'guess' ? 80 : 60)
      if (hit) {
        if (W.guessFrom && hit.i >= W.guessFrom) conf = 'guess'
        setValue(el, hit.item.value); mark(el, '#1f8a4c', d.q.slice(0, 80)); result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
      } else { conf = 'sure'; result.needs.push(d.q.slice(0, 80)); mark(el, '#b7791f') }
      continue
    }
    const v = partW ? want : fmtFor(el, key, want)
    if (!v) continue
    // an answer that does not fit the box (a yes / no where a number is asked) is never typed
    if (!fits(el, d.q, v)) { conf = 'sure'; if (isRequired(el)) { result.needs.push(d.q.slice(0, 80) || el.name); mark(el, '#b7791f') } continue }
    setValue(el, v)
    counted(el)
    mark(el, '#1f8a4c', d.q.slice(0, 80))
    result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
    if (key === 'city' && el.tagName === 'INPUT') await pickPlace(el, v)
  }

  // Yes / No questions drawn as two buttons (Ashby): press the button that answers. Only groups
  // whose every button is an answer word, so no other button on the page is ever pressed.
  const isPressed = (b) => b.getAttribute('aria-pressed') === 'true' || b.getAttribute('aria-checked') === 'true'
    || /(^|[\s_-])(active|selected|checked|is-selected|pressed)([\s_-]|$)/i.test(String(b.className || ''))
  const btnGroups = new Set()
  for (const b of deepAll('button, [role=button], [role=radio]')) {
    if (!ANSWER_BTN.test(textOf(b).trim()) || !shown(b) || btnGroups.has(b.parentElement)) continue
    const g = answerGroup(b)
    btnGroups.add(b.parentElement)
    if (!g) continue
    const { grp, btns } = g
    if (grp !== b.parentElement) {
      if (btnGroups.has(grp)) continue // the same list, reached from its next button
      btnGroups.add(grp)
    }
    if (btns.some(isPressed) || closestDeep(grp, '[data-jr-entry-box]') || (opts.auto && grp.dataset.jrSeen)) continue
    grp.dataset.jrSeen = '1'
    const q = btnQuestion(grp, btns)
    if (!q) continue
    const key = keyFor(q, '')
    if (key === 'NEVER') { result.skipped.push(q.slice(0, 80)); continue }
    const A = answerFor(q, '', '', key)
    if (A.id) result.used.push(A.id)
    if (A.want && conf === 'suggest') {
      const sa = A, sq = q
      suggest(sq, sa, async () => {
        conf = 'sure'
        const h = bestOption(btns, wantsFor(key, sa.want, null, sq), (x) => textOf(x))
        if (!h || !h.item.isConnected) return false
        press(h.item); mark(h.item, '#1f8a4c', sq.slice(0, 80)); UI.filled++
        return true
      }, '', 'buttons')
      conf = 'sure'
      continue
    }
    if (!A.want) {
      if (/\*/.test(textOf(grp.parentElement))) result.needs.push(q.slice(0, 80))
      openQ({ el: grp, q, kind: 'radio', options: btns.map((x) => choiceText(textOf(x))), required: false, isFilled: () => btns.some(isPressed),
        apply: async (ans) => {
          const h = bestOption(btns, { wants: [ans] }, (x) => textOf(x), 80)
          if (!h || !h.item.isConnected) return false
          press(h.item); mark(h.item, '#1f8a4c', q.slice(0, 80)); return true
        } })
      continue
    }
    const hit = bestOption(btns, wantsFor(key, A.want, null, q), (x) => textOf(x), conf === 'guess' ? 80 : 60)
    if (!hit) { result.needs.push(q.slice(0, 80)); continue }
    press(hit.item)
    mark(hit.item, '#1f8a4c', q.slice(0, 80))
    result.filled.push({ label: q.slice(0, 80), key: key || 'answer bank' })
  }

  // Custom "Search and Select" dropdowns (Darwinbox, ng-select, react-select, select2, MUI,
  // Workday): open, type the answer, click the best option. One at a time.
  const PLACEHOLDER = /^(search and select|select|select an option|select one|choose|choose an option|please select|--\s*select\s*--|search|type to search)\.*$/i
  const CONTROL = '.ng-select, .select2-container, .select2-selection, [class*="select__control"], [class*="Select-control"], .MuiAutocomplete-root, [data-automation-id="selectWidget"], [role=combobox], [aria-haspopup=listbox], [class*="dropdown"][class*="select"], [class*="searchable"], [class*="multiselect"]'
  const OPTION = '[role=option], [role=grid][id*="listbox"] [role=gridcell], [class*="cx-select__list"] [role=gridcell], .ng-option, .select2-results__option, [class*="select__option"], [class*="-option"]:not([class*="options"]), .dropdown-item, mat-option, li[class*="option"], [class*="list-item"][class*="option"], .mat-option'
  const PICKED = '[data-automation-id="selectedItem"], [class*="multiValue"], [class*="multi-value"], .select2-selection__choice, .ng-value, [class*="chip"], [class*="pill"]'
  const filledText = (ctrl) => {
    const v = ctrl.querySelector?.('.ng-value, [class*="singleValue"], [class*="single-value"], .select2-selection__rendered, [class*="selected-value"], [class*="selectedValue"]')
    const t = norm(v ? textOf(v) : '')
    if (t && !PLACEHOLDER.test(t)) return t
    if (ctrl.tagName === 'BUTTON') { const b = norm(textOf(ctrl)); if (b && !PLACEHOLDER.test(b)) return b } // Workday: "Select One"
    const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector?.('input:not([type=hidden])')
    if (inp && inp.value && !PLACEHOLDER.test(inp.value.trim())) return inp.value
    // a search box that adds what you pick as a pill next to it (Workday "School or University")
    const pill = (ctrl.tagName === 'INPUT' ? ctrl.parentElement : ctrl)?.querySelector?.(PICKED)
    return pill ? norm(textOf(pill)) || '1' : ''
  }
  const OUTER = '.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root'
  // the dropdowns in a part of the page, each once (its outer box, not the boxes inside it)
  function controlsIn(root) {
    const out = []
    const cand = [...root.querySelectorAll(CONTROL), ...[...root.querySelectorAll('input[placeholder]')].filter((i) => PLACEHOLDER.test((i.placeholder || '').trim()))]
    for (const el of cand) {
      if (el.closest('select') || el.tagName === 'SELECT' || el.type === 'hidden') continue
      const outer = el.closest(OUTER) || el
      if (out.some((c) => c === outer || c.contains(outer) || outer.contains(c))) continue
      if (!shown(outer)) continue
      // select2 over a real <select>: the <select> itself is answered (it holds the value)
      if (outer.matches('.select2-container') && outer.previousElementSibling?.tagName === 'SELECT' && visible(outer.previousElementSibling)) continue
      // the search box inside an open dropdown list is part of that list, not a question
      if (el.tagName === 'INPUT' && !el.closest(OUTER)) {
        let box = el.parentElement, inList = false
        for (let i = 0; i < 3 && box && box !== document.body; i++, box = box.parentElement) if (box.querySelector(OPTION)) { inList = true; break }
        if (inList) continue
      }
      out.push(outer)
    }
    return out
  }
  const controls = controlsIn(document)
  const isMulti = (ctrl) => /multi/i.test(String(ctrl.className || '')) || !!ctrl.querySelector('[class*="multi"], [aria-multiselectable=true]')
    || ctrl.getAttribute('aria-multiselectable') === 'true' || !!ctrl.closest('[data-automation-id="multiSelectContainer"]')
  let pickedWay = 0 // which of the wanted answers the last pick matched (0 = your own words)
  // Open a custom dropdown, type the start of the answer and click the best option.
  // want: your answer, or { wants: [...other ways to say it], not, guessFrom }.
  // Returns the picked option's text ('' when nothing fits: the list is closed again).
  async function choose(ctrl, inp, want, exact = false, min = null) {
    const W = typeof want === 'object' ? want : { wants: [want], not: null }
    ctrl.scrollIntoView({ block: 'center' })
    press(inp || ctrl)
    if (inp) inp.focus()
    await waitFor(() => optsShown().length || listNotice() || listOpen(), 400)
    // type only into this dropdown's own search box, never into another field of the form
    const act = document.activeElement
    const actOk = act && act.tagName === 'INPUT' && !act.readOnly && (act === inp || ctrl.contains(act) || (!fields.includes(act) && !act.dataset.jrEntry))
    const typeIn = actOk ? act : (inp && !inp.readOnly ? inp : null)
    const words = [...new Set(W.wants.map((w) => String(w).split(/[\s,]+/)[0].slice(0, 20)).filter(Boolean))]
    const setText = (t) => {
      if (!typeIn) return
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
      setter.call(typeIn, t)
      typeIn.dispatchEvent(new Event('input', { bubbles: true, composed: true }))
      typeIn.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: t.slice(-1) || 'a' }))
    }
    const pick = (list) => {
      const hit = bestOption(list, W, textOf, min ?? (exact ? 100 : 60))
      if (hit) pickedWay = hit.i
      return hit ? hit.item : null
    }
    let opt = null
    // your own first word, then the whole list, then the first words of the other ways
    const attempts = exact ? words.slice(0, 1) : [words[0], '', ...words.slice(1, 3)]
    for (const attempt of attempts) {
      if (typeIn) setText(attempt || '')
      opt = await settlePick(pick, exact ? 800 : 1500)
      if (opt || !typeIn) break
    }
    if (opt) {
      opt.scrollIntoView({ block: 'nearest' })
      const text = norm(textOf(opt)) || '1'
      press(opt)
      await waitFor(() => !opt.isConnected || !shown(opt) || filledText(ctrl), 300)
      return text
    }
    if (typeIn) setText('')
    const escTo = document.activeElement || document.body
    escTo.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await waitFor(() => !optsShown().length, 150)
    return ''
  }
  // the options a dropdown shows now; its "Loading..." / "No options" notes
  const optsShown = () => [...document.querySelectorAll(OPTION)].filter((o) => shown(o) && !o.closest('select') && o.getAttribute('aria-disabled') !== 'true')
  const NOTICE = '[class*="menu-notice"], [class*="noOptions"], [class*="no-options"], [class*="loading"], .select2-results__message, .ng-option-disabled, [class*="MuiAutocomplete-loading"]'
  const listNotice = () => [...document.querySelectorAll(NOTICE)].find((n) => shown(n)) || null
  const isLoading = () => { const n = listNotice(); return !!n && /loading|searching|please wait/i.test(textOf(n) + ' ' + n.className) }
  // after typing: take the best option as soon as the list has settled (unchanged twice in a
  // row, not loading); give up early when it says it has nothing
  async function settlePick(pick, max) {
    const t0 = performance.now()
    let last = '', same = 0
    while (performance.now() - t0 < max) {
      await sleep(25)
      const o = optsShown()
      const sig = `${o.length}|${o.slice(0, 3).map(textOf).join('|')}`
      if (sig === last) same++
      else { same = 0; last = sig }
      if (isLoading()) continue
      if (same >= 1 && o.length) { const hit = pick(o); if (hit) return hit }
      if (same >= 2 && !o.length && listNotice()) return null
    }
    return pick(optsShown())
  }
  // A dropdown that takes several answers (skills): pick each of your skills the list has,
  // matched exactly, up to 8.
  async function chooseMany(ctrl, inp, list) {
    // look at the whole list once, then pick only the skills it has
    press(inp || ctrl)
    if (inp) inp.focus()
    await waitFor(() => optsShown().length, 400)
    await sleep(50)
    const texts = [...document.querySelectorAll(OPTION)].filter((o) => shown(o) && !o.closest('select')).map((o) => textOf(o))
    ;(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await waitFor(() => !optsShown().length, 150)
    const todo = texts.length ? list.filter((w) => texts.some((t) => optionScore(t, w) >= 100)) : list.slice(0, 5)
    const picked = []
    for (const w of todo.slice(0, 8)) {
      const t = await choose(ctrl, inp, w, true)
      if (t) picked.push(t)
    }
    return picked.join(', ')
  }
  for (const ctrl of controls) {
    if (closestDeep(ctrl, '[data-jr-entry-box]')) continue // filled by fillSections
    if (filledText(ctrl)) continue
    const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector('input:not([type=hidden])')
    if (!opts.overwrite && (ctrl.dataset.jrMine === '1' || (inp && mine(inp)) || (opts.auto && (ctrl.dataset.jrSeen || inp?.dataset.jrSeen)))) continue
    if (opts.auto && listOpen()) break // a list is open (yours): leave it alone
    const d = describe(inp || ctrl)
    const q = ctrlQuestion(ctrl, inp)
    const key = keyFor(q, d.attrs)
    if (key === 'NEVER') { result.skipped.push(q.slice(0, 80)); continue }
    const A = answerFor(q, d.attrs, fieldId(inp) || ctrl.id || '', key)
    const want = A.want
    if (A.id) result.used.push(A.id)
    if (want && conf === 'suggest') {
      const sa = A, sq = q, sk = key
      suggest(sq, sa, async () => {
        conf = 'sure'
        const p = await choose(ctrl, inp, wantsFor(sk, sa.want, null, sq))
        if (!p) return false
        mark(ctrl, '#1f8a4c', sq.slice(0, 80)); ctrl.dataset.jrFilled = p; UI.filled++
        return true
      }, fieldId(inp) || ctrl.id || '', 'combo')
      conf = 'sure'
      if (q) { result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f') }
      continue
    }
    if (!want) {
      if (q) {
        result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f')
        const cq = q
        openQ({ el: ctrl, q: cq, kind: 'combo', options: [], required: true, isFilled: () => !!filledText(ctrl),
          apply: async (ans) => {
            const p = await choose(ctrl, inp, wantsFor(null, ans, null, cq), false, 80)
            if (!p) return false
            mark(ctrl, '#1f8a4c', cq.slice(0, 80)); ctrl.dataset.jrFilled = p; return true
          } })
      }
      continue
    }
    const guessing = conf === 'guess'
    const W = wantsFor(key, want, null, q)
    const many = key === 'skills_line' && /,/.test(String(want)) && isMulti(ctrl)
    pickedWay = 0
    const picked = many ? await chooseMany(ctrl, inp, String(want).split(',').map((x) => x.trim()).filter(Boolean)) : await choose(ctrl, inp, W, false, guessing ? 80 : null)
    if (guessing) conf = 'guess'
    if (W.guessFrom && pickedWay >= W.guessFrom) conf = 'guess'
    if (picked) {
      mark(ctrl, '#1f8a4c', q.slice(0, 80))
      ctrl.dataset.jrFilled = picked
      result.filled.push({ label: q.slice(0, 80), key: key || 'answer bank' })
    } else { result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f') }
  }
  for (const c of controls) c.dataset.jrSeen = '1'

  // ---- Education / Experience: press the section's "+ Add", fill one block per item of your
  // Apply kit, press the block's own Save / Update. Each item is tried once per page, and an
  // item the section already shows (by school or job title) is never added again.
  const ENTRY_FIELDS = {
    education: [
      ['field', /field of study|\bmajor\b|speciali[sz]|discipline|branch|stream|subject|area of study/],
      ['degree', /degree|qualification|level of education|education level|\bcourse\b|program/],
      ['school', /school|college|universit|institut|academy/],
      ['score', /\bgpa\b|cgpa|grade|percent|score|marks|result|division/],
      ['year', /year of (passing|graduation|completion)|passing year|graduation year|passed out/],
      ['start', /start|\bfrom\b|began|joined|commence/],
      ['end', /\bend\b|\bto\b|until|till|graduat|complet|passing|finish|expected/],
    ],
    experience: [
      ['summary', /summary|description|responsibilit|what you did|duties|achievement|details/],
      ['title', /title|\brole\b|position|designation/],
      ['company', /company|employer|organi[sz]ation|\bfirm\b/],
      ['industry', /industry|sector/],
      ['start', /start|\bfrom\b|began|joined|commence/],
      ['end', /\bend\b|\bto\b|until|till|finish|left|leaving/],
      ['location', /location|city/],
    ],
  }
  // the box that names a block: its school (else its university), or its job title (else the
  // company), never "Role description"
  const KEY_FIELD = {
    education: [/school|college|institut/, /universit/],
    experience: [/title|\brole\b|position|designation/, /company|employer|organi[sz]ation/],
  }
  const isKey = (kind, q, tier = 0) => KEY_FIELD[kind][tier].test(q) && !/descri|summary|responsib|detail|duties/.test(q)
  const CURRENT_RE = /current(ly)?|i work here|present|till date|still (work|study)/
  const qOf = (el) => { const d = describe(el); return norm(`${d.q} ${d.attrs}`) }
  const isCombo = (el) => el.tagName === 'INPUT' && (el.getAttribute('role') === 'combobox' || !!el.getAttribute('aria-autocomplete')
    || PLACEHOLDER.test((el.placeholder || '').trim()) || !!el.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root, [aria-haspopup=listbox]'))
  const emptyEl = (el) => (el.tagName === 'SELECT' ? el.selectedIndex <= 0 || !el.value : !el.value)
  // a block's name box is filled: typed in, or (a dropdown) showing what was picked
  const keyFilled = (k) => {
    if (!isCombo(k)) return !emptyEl(k)
    const wrap = k.closest(`${OUTER}, [data-automation-id^="formField"], [data-automation-id="multiSelectContainer"]`) || k.parentElement
    return !!(filledText(wrap) || wrap.querySelector(PICKED))
  }
  // the blocks of a section: one per school / job-title box, each the largest part of the
  // section that holds only that one
  function blocksIn(box, kind) {
    const cand = deepAll('input, textarea, select', box).filter((el) => visible(el) && el.type !== 'checkbox' && el.type !== 'radio')
    let keys = cand.filter((el) => isKey(kind, qOf(el)))
    if (!keys.length) keys = cand.filter((el) => isKey(kind, qOf(el), 1))
    return keys.map((k) => {
      let el = up(k)
      while (el && up(el) && up(el) !== box && deepContains(box, up(el))
        && keys.filter((x) => deepContains(up(el), x)).length === 1) el = up(el)
      return { key: k, el }
    })
  }
  const inputsOf = (blk) => deepAll('input, textarea, select', blk.el).filter((x) => visible(x))
  function shows(box, e) {
    const k = norm(e.school || e.title || '')
    if (!k) return true
    // (not the options of a list: a school list holds your school before you pick it)
    return norm(plainText(box)).includes(k) || deepAll('input, textarea', box).some((i) => norm(i.value) === k)
  }
  function dateText(el, iso, q) {
    const [y, m] = String(iso).split('-')
    if (!y) return ''
    const ph = (el.getAttribute('placeholder') || '').toLowerCase().replace(/\s+/g, '')
    if (el.type === 'month') return m ? `${y}-${m}` : ''
    if (el.type === 'date') return m ? `${y}-${m}-01` : ''
    // a box for the month or the year alone ("MM" / "YYYY", "Start date year", Workday's spin boxes)
    if (/^m{1,2}$/.test(ph) || (/\bmonth\b|\bmm\b/.test(q) && !/\byear\b|yyyy|\byy\b/.test(q))) return m || ''
    if (/^y{2,4}$/.test(ph) || (/\byear\b|yyyy/.test(q) && !/\bmonth\b|\bmm\b/.test(q)) || !m) return ph === 'yy' ? y.slice(2) : y
    if (/^mm\/yy$/.test(ph)) return `${m}/${y.slice(2)}`
    if (/^yyyy[-/]mm$/.test(ph)) return `${y}-${m}`
    if (/^dd[-/]mm[-/]yyyy$/.test(ph)) return `01/${m}/${y}`
    if (/^mm[-/]dd[-/]yyyy$/.test(ph)) return `${m}/01/${y}`
    return `${m}/${y}`
  }
  // A month calendar that ignores typing (react-datepicker on Workable): open it, go to the
  // year, click the month.
  const POPUP = '.react-datepicker, [class*="datepicker"][role=dialog], [class*="calendar"][role=dialog], [role=dialog]'
  async function pickMonth(el, iso) {
    const [y, m] = String(iso).split('-').map(Number)
    if (!y || !m) return false
    const before = new Set([...document.querySelectorAll(POPUP)].filter(shownBox))
    el.scrollIntoView({ block: 'center' })
    press(el); el.focus()
    const hasMonths = (p) => shownBox(p) && /jan/i.test(textOf(p)) && /dec/i.test(textOf(p))
    await waitFor(() => [...document.querySelectorAll(POPUP)].some((p) => !before.has(p) && hasMonths(p)), 400)
    let pop = [...document.querySelectorAll(POPUP)].find((p) => !before.has(p) && hasMonths(p))
    for (let n = el.parentElement, i = 0; !pop && n && i < 6; n = n.parentElement, i++) pop = [...n.querySelectorAll(POPUP)].find(hasMonths)
    if (!pop) return false
    for (let i = 0; i < 60; i++) {
      const head = pop.querySelector('.react-datepicker-year-header, .react-datepicker__header, [class*="year-header"], [class*="header"]')
      const cur = +(((head ? textOf(head) : '') || textOf(pop)).match(/\b(19|20)\d{2}\b/) || [])[0]
      if (!cur || cur === y) break
      const nav = pop.querySelector(cur > y ? '.react-datepicker__navigation--previous, [aria-label*="previous" i]' : '.react-datepicker__navigation--next, [aria-label*="next" i]')
      if (!nav || nav.disabled) break
      press(nav)
      await sleep(30)
    }
    const name = MONTHS[m - 1].slice(0, 3)
    const opt = [...pop.querySelectorAll('[role=option], .react-datepicker__month-text, button, td, div')]
      .find((o) => o.children.length === 0 && shownBox(o) && norm(textOf(o)).startsWith(name) && o.getAttribute('aria-disabled') !== 'true')
    if (!opt) {
      el.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
      return false
    }
    press(opt)
    await waitFor(() => !!el.value, 300)
    return !!el.value
  }
  async function setDate(el, iso, q) {
    const [y, m] = String(iso).split('-')
    if (el.tagName === 'SELECT') {
      const wants = /month/.test(q) && !/year/.test(q) ? (m ? [MONTHS[+m - 1], String(+m), m] : []) : [y]
      let best = null, score = 0
      for (const o of el.options) {
        if (o.value === '') continue
        for (const w of wants) { const sc = optionScore(o.text, w); if (sc > score) { score = sc; best = o } }
      }
      if (best && score >= 70) { setValue(el, best.value); return true }
      return false
    }
    const text = dateText(el, iso, q)
    if (!text) return false
    setValue(el, text)
    if (el.value.replace(/\s/g, '') === text) return true
    // a month or year box that takes only typed keys (Workday)
    if (text.length <= 4 && !el.value) {
      await typeKeys(el, text)
      if (el.value.replace(/\s/g, '') === text) return true
    }
    return pickMonth(el, iso)
  }
  async function fillEntry(blk, e, kind, box) {
    const label = kind === 'education' ? 'Education' : 'Experience'
    const fieldFor = (q) => {
      // "University" alone is its own box; "School or University" / "College / University" is the school
      if (kind === 'education' && /universit/.test(q) && !/school|college|institut/.test(q)) return 'university'
      for (const [f, re] of ENTRY_FIELDS[kind]) if (re.test(q)) return f
      return ''
    }
    const els = inputsOf(blk)
    els.forEach((x) => { x.dataset.jrEntry = '1'; x.dataset.jrSeen = '1' })
    if (document.activeElement && !blk.el.contains(document.activeElement)) document.activeElement.blur?.()
    const GUESS_WHY = {
      date: 'Job Radar guessed this from your graduation year: please check (set exact months in Apply kit)',
      near: 'Job Radar picked the closest choice in this list: please check',
    }
    const done = (el, q, why = 'date') => {
      mark(el, '#1f8a4c', `${label}: ${q}`.slice(0, 80))
      if (conf === 'guess') el.title = GUESS_WHY[why]
      result.filled.push({ label: `${label}: ${q}`.slice(0, 80), key: kind })
      conf = 'sure'
    }
    const isDate = (f) => f === 'start' || f === 'end' || f === 'year'
    const dateGuess = (f) => (e.guess || []).includes(f) || (f === 'year' && (e.guess || []).includes('end'))
    // what a box of the block wants: other ways to say a degree or a field of study for lists
    const wantsOf = (f, want) => (f === 'degree' ? degreeWants(want, e.level) : f === 'field' ? fieldWants(want) : { wants: [want], not: null })
    const wantOf = (f, el) => {
      if (f === 'year') return e.year || ''
      if (f === 'university') return e.university || (el === blk.key ? e.school : '') // a block named by its university
      return f ? e[f] || '' : ''
    }
    for (const el of els) {
      const type = (el.type || '').toLowerCase()
      if (['file', 'button', 'submit', 'reset', 'hidden', 'password', 'radio'].includes(type)) continue
      const q = norm(describe(el).q) || qOf(el)
      if (type === 'checkbox') {
        if (CURRENT_RE.test(norm(ownLabel(el)) || q) && !!e.current !== el.checked) { click(el); done(el, q) }
        continue
      }
      if (isCombo(el) || !emptyEl(el)) continue
      const f = fieldFor(qOf(el))
      let want = wantOf(f, el)
      // a list of levels ("Graduation / Post Graduation") needs no degree name
      if (!want && f === 'degree' && el.tagName === 'SELECT' && e.level) want = e.level
      if (!want) continue
      conf = isDate(f) && dateGuess(f) ? 'guess' : 'sure'
      if (isDate(f)) {
        if (await setDate(el, String(want), q)) done(el, q)
        else { conf = 'sure'; result.needs.push(`${label}: ${q}`.slice(0, 80)); mark(el, '#b7791f') }
        continue
      }
      if (el.tagName === 'SELECT') {
        const W = wantsOf(f, want)
        const hit = bestOption([...el.options].filter((o) => o.value !== ''), W, (o) => o.text)
        if (hit) {
          if (W.guessFrom && hit.i >= W.guessFrom) conf = 'guess'
          setValue(el, hit.item.value); done(el, q, 'near')
        } else { conf = 'sure'; result.needs.push(`${label}: ${q}`.slice(0, 80)); mark(el, '#b7791f') }
        continue
      }
      setValue(el, tmpl(String(want)))
      done(el, q)
    }
    // "I currently work here" drawn as a box of its own (role=checkbox)
    for (const cb of deepAll('[role=checkbox]', blk.el)) {
      const q = norm(ownLabel(cb) || textOf(cb.parentElement))
      if (CURRENT_RE.test(q) && !!e.current !== (cb.getAttribute('aria-checked') === 'true')) { press(cb); done(cb, q) }
    }
    // custom dropdowns in the block (school, degree, field of study, month and year lists)
    for (const ctrl of controlsIn(blk.el)) {
      if (!shown(ctrl) || filledText(ctrl)) continue
      const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector('input:not([type=hidden])')
      const q = norm(ctrlQuestion(ctrl, inp))
      const f = fieldFor(q)
      let W = null
      conf = 'sure'
      if (isDate(f)) {
        const [y, m] = String(wantOf(f, ctrl)).split('-')
        const monthBox = /\bmonth\b/.test(q) && !/\byear\b/.test(q)
        if (monthBox && m) W = { wants: [MONTHS[+m - 1], String(+m), m] }
        else if (!monthBox && y) W = { wants: [y] }
        if (W && dateGuess(f)) conf = 'guess'
      } else {
        let want = wantOf(f, inp || ctrl)
        if (!want && f === 'degree' && e.level) want = e.level
        if (want) W = wantsOf(f, want)
      }
      if (!W) continue
      pickedWay = 0
      const picked = await choose(ctrl, inp, W)
      if (picked) {
        if (W.guessFrom && pickedWay >= W.guessFrom) conf = 'guess'
        ctrl.dataset.jrFilled = picked
        done(ctrl, q, isDate(f) ? 'date' : 'near')
      } else { conf = 'sure'; result.needs.push(`${label}: ${q}`.slice(0, 80)); mark(ctrl, '#b7791f') }
    }
    await sleep(50)
    // (a dropdown's search box is empty once you pick: what counts is what it shows)
    const missing = inputsOf(blk).filter((x) => isRequired(x) && x.type !== 'checkbox' && x.type !== 'radio' && !keyFilled(x))
    if (missing.length) {
      missing.forEach((x) => { mark(x, '#b7791f'); result.needs.push(`${label}: ${norm(describe(x).q)}`.slice(0, 80)) })
      return false // left open for you
    }
    // the block's own Save / Update (Workable); blocks that are part of the form have none
    const SAVE = /^(save|update|done|ok|confirm|save (and|&) close)$/i
    let save = null
    for (let n = blk.el, i = 0; n && !save && i < 4; n = n.parentElement, i++) {
      save = [...n.querySelectorAll('button, [role=button]')].find((b) => shownBox(b) && (b.dataset.ui === 'save-section' || SAVE.test(textOf(b).trim()))
        && (b.type || '').toLowerCase() !== 'submit' && !/submit|apply|next|continue|cancel|delete|remove|discard/i.test(textOf(b)))
      if (n === box) break
    }
    if (!save) return true
    save.click()
    if (await waitFor(() => !els.some((x) => x.isConnected && visible(x)), 2400, 40)) return true
    result.needs.push(`${label}: check the block and press ${textOf(save).trim()}`)
    return false
  }
  const tried = window.__jrEntryTried = window.__jrEntryTried || new Set()
  for (const sec of sections) {
    const list = (data.entries || {})[sec.kind] || []
    for (let i = 0; i < list.length; i++) {
      const e = list[i]
      const id = `${sec.kind}:${i}:${norm(e.school || e.title || '')}`
      if (tried.has(id)) continue
      if (shows(sec.box, e)) { tried.add(id); continue }
      // an empty block already there (you pressed Add, or the form shows one): fill that one
      let blk = blocksIn(sec.box, sec.kind).find((b) => !keyFilled(b.key))
      if (!blk) {
        if (sec.btn.disabled || sec.btn.getAttribute('aria-disabled') === 'true' || !sec.btn.isConnected) break
        sec.btn.scrollIntoView({ block: 'center' })
        sec.btn.click()
        blk = await waitFor(() => blocksIn(sec.box, sec.kind).find((b) => !keyFilled(b.key)), 3000, 40)
        if (!blk) break
      }
      tried.add(id)
      if (!(await fillEntry(blk, e, sec.kind, sec.box))) break // leave it for you; add no more
    }
  }

  } finally { window.__jrFilling = false }
  UI.filled += result.filled.length + (result.resume ? 1 : 0)
  // the boxes of this pass are done; boxes your answers opened ("If yes, which one?") are not
  for (const el of passBoxes || deepAll('input, textarea, select')) el.dataset.jrSeen = '1'
  const pass = opts._pass || 0
  if (!opts.explain && pass < 2) {
    const fresh = () => deepAll('input:not([type=hidden]), textarea, select').filter((el) => !el.dataset.jrSeen && visible(el)
      && !['submit', 'button', 'reset', 'image', 'search'].includes((el.type || '').toLowerCase()) && !closestDeep(el, '[data-jr-entry-box]'))
    if (await waitFor(() => fresh().length, 150)) {
      const again = await fillPage(data, { ...opts, watch: false, auto: true, resume: null, _pass: pass + 1, _open: open })
      for (const k of ['filled', 'needs', 'skipped', 'long', 'guessed', 'used', 'suggested']) result[k].push(...(again[k] || []))
    }
  }
  if (!opts._open) {
    if (result.filled.length || result.needs.length || result.suggested.length || UI.sugg.length || open.length) renderUI()
    // what is still empty: one AI call for the page, in the background (the page stays yours)
    const todo = open.filter((o) => o.el.isConnected && !o.isFilled())
    if (data.ai && todo.length && !opts.explain) { result.aiPending = Math.min(todo.length, 25); askAI(todo.slice(0, 25)) }
  }
  return result

  // The AI step (see radar/aifill.py in the app): your own answer when a kit / learned question
  // asks the same, a choice from your skills, or a short draft for an open question. Facts about
  // you that are not known stay empty for you. Each answer is purple until you check it.
  async function askAI(items) {
    window.__jrAiCalls = (window.__jrAiCalls || 0) + 1
    if (window.__jrAiCalls > 4) return // at most 4 AI calls per page
    const qs = items.map((o, i) => ({ id: `q${i}`, q: o.q.slice(0, 300), kind: o.kind, options: (o.options || []).slice(0, 40).map((x) => String(x).slice(0, 120)), required: !!o.required, max: o.max || 0 }))
    UI.aiBusy = qs.length
    UI.aiNote = ''
    renderUI()
    const page = (document.body?.innerText || '').replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, ' ').replace(/\+?\d[\d\s-]{8,}\d/g, ' ').replace(/\s+/g, ' ').slice(0, 6000)
    let reply = null
    try {
      reply = await new Promise((resolve) => {
        const t = setTimeout(() => resolve({ error: 'AI took too long' }), 100000)
        chrome.runtime.sendMessage({ type: 'jr-ai-fill', questions: qs, company: opts.company || '', title: opts.title || '', page_text: page, site: host }, (r) => {
          clearTimeout(t)
          try { void chrome.runtime.lastError } catch (e) {}
          resolve(r || { error: 'Job Radar app did not answer' })
        })
      })
    } catch (e) { reply = { error: 'Job Radar app did not answer' } }
    UI.aiBusy = 0
    let n = 0
    if (reply?.error) UI.aiNote = `AI: ${String(reply.error).slice(0, 120)}. The orange boxes are for you.`
    window.__jrFilling = true
    try {
      for (const a of reply?.answers || []) {
        const o = items[+String(a.id).replace(/\D/g, '')]
        if (!o || !a.answer || !o.el.isConnected || o.isFilled() || mine(o.el)) continue // you filled it meanwhile
        conf = 'ai'
        lastHow = `ai-${a.how || ''}`
        let ok = false
        try { ok = await o.apply(String(a.answer)) } catch (e) { ok = false }
        if (!ok) continue
        n++
        if (o.el.dataset) { o.el.dataset.jrHow = lastHow; delete o.el.dataset.jrNeed }
        UI.need.delete(o.el)
        if (!UI.ai.has(o.el)) { UI.ai.add(o.el); o.el.style.outline = `2px dashed ${AI_COLOR}` }
      }
    } finally { window.__jrFilling = false; conf = 'sure'; lastHow = '' }
    UI.filled += n
    if (!reply?.error && !n && items.length) UI.aiNote = 'AI found nothing it could answer safely: the orange boxes are for you.'
    if (n && !UI.userMin) UI.min = false // open the card: these answers are for you to read
    renderUI()
    try { if (n) chrome.runtime.sendMessage({ type: 'jr-filled', n }) } catch (e) {}
  }
}

// Put AI drafts into the empty long-answer boxes whose question matches.
export function fillDrafts(drafts) {
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim().toLowerCase()
  let n = 0
  for (const el of document.querySelectorAll('textarea')) {
    if (el.value) continue
    const box = el.closest('div,fieldset,li,label') || el.parentElement
    const near = norm((el.labels?.[0]?.innerText || '') + ' ' + (box?.innerText || ''))
    const d = drafts.find((x) => near.includes(norm(x.question).slice(0, 40)))
    if (!d) continue
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
    el.focus(); setter.call(el, d.answer)
    el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }))
    el.style.outline = '2px solid #2f6fde'
    n++
  }
  return n
}

// On a job's own page (the role, not the form yet): press its Apply button once, so the
// application form opens and can be filled. Never a Submit or Send button, never on job sites
// whose terms forbid bots. Returns the button text it pressed, or ''.
export function clickApply() {
  if (/(^|\.)(linkedin\.com|naukri\.com|foundit\.in|instahyre\.com|internshala\.com|hirist\.tech|cutshort\.io)$|indeed\.|glassdoor\./.test(location.hostname)) return ''
  const visible = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length)
  const fields = [...document.querySelectorAll('input:not([type=hidden]):not([type=search]):not([type=submit]):not([type=button]):not([type=checkbox]), textarea, select')].filter(visible)
  if (fields.length >= 3) return '' // the form is already here
  const label = (e) => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ')
  const els = [...document.querySelectorAll('a, button, [role=button], input[type=button]')].filter(visible)
  const want = [/^apply manually$/i, /^apply now$/i, /^apply for this (job|position|role|opportunity)$/i,
    /^apply (to|for) (this )?(job|role|position)$/i, /^apply$/i, /^apply online$/i,
    /^start (your |my )?application$/i, /^i'?m interested$/i, /^apply on company (site|website)$/i]
  for (const re of want) {
    const el = els.find((e) => re.test(label(e)))
    if (el && !/submit|send|easy apply/i.test(label(el))) { el.click(); return label(el) }
  }
  return ''
}

// After the form is filled: press Next / Continue / Save and continue, so a multi-page form
// moves on by itself. Never Submit, Send, Apply, Finish or Review-and-submit: you press those.
// Does nothing when a required field on this page is still empty. Returns the button text or ''.
export function pressNext() {
  const visible = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length)
  const label = (e) => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ')
  const required = (el) => el.required || el.getAttribute('aria-required') === 'true'
  const fields = [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]), textarea, select')].filter(visible)
  for (const el of fields) {
    if (!required(el) || el.disabled) continue
    if (el.type === 'radio' || el.type === 'checkbox') {
      const group = el.name ? document.querySelectorAll(`input[name="${CSS.escape(el.name)}"]`) : [el]
      if (![...group].some((g) => g.checked)) return ''
    } else if (el.type === 'file') { if (!el.files?.length) return '' }
    else if (!String(el.value || '').trim()) return ''
  }
  // a custom dropdown still saying "Select…" next to a required mark
  for (const ctrl of document.querySelectorAll('[aria-required=true][role=combobox], [aria-required=true][aria-haspopup=listbox]')) {
    if (visible(ctrl) && /^(select|select one|choose|search)/i.test(label(ctrl))) return ''
  }
  const STOPWORDS = /submit|send|finish|complete|apply|review and|confirm|sign|agree|accept|pay|delete|remove|withdraw|cancel|back|previous|upload/i
  const want = [/^save (and|&) continue$/i, /^continue$/i, /^next$/i, /^next step$/i, /^next page$/i, /^save (and|&) next$/i,
    /^proceed$/i, /^continue to next step$/i, /^go to next step$/i, /^next ›$/i, /^next >$/i, /^next →$/i]
  const els = [...document.querySelectorAll('button, [role=button], input[type=button], input[type=submit], a.button, a[class*=btn]')]
    .filter((e) => visible(e) && !e.disabled && e.getAttribute('aria-disabled') !== 'true')
  for (const re of want) {
    const el = els.find((e) => re.test(label(e)))
    if (el && !STOPWORDS.test(label(el))) { el.click(); return label(el) }
  }
  return ''
}

// Watches the page you are applying on (only pages opened with Apply in Job Radar):
// 1. When you press Submit, checks the form first: required fields still empty, no resume
//    attached, or a name / email / phone that is not yours. If something is wrong you see a
//    note with "Go back" and "Submit anyway". It never presses Submit for you.
// 2. Keeps a copy of your answers with the application in Job Radar (never passwords or IDs).
// 3. After Submit, notices the "thank you for applying" page and tells Job Radar.
export function guardPage(values, opts) {
  if (window.__jrGuard) { window.__jrGuard.submitted = window.__jrGuard.submitted || !!opts?.afterSubmit; return 'again' }
  const G = window.__jrGuard = { submitted: !!opts?.afterSubmit, ok: false, done: false }
  const V = values || {}
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim()
  const visible = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length)
  const label = (e) => norm(e.innerText || e.value || e.getAttribute('aria-label') || '')
  const NEVER = /password|aadhaa?r|\bpan\b|otp|captcha|bank|ifsc|account number|ssn|cvv|card/i
  const qOf = (el) => {
    const l = el.labels?.[0]?.innerText || el.getAttribute('aria-label') ||
      (el.getAttribute('aria-labelledby') || '').split(' ').map((id) => document.getElementById(id)?.innerText || '').join(' ') ||
      el.closest('fieldset')?.querySelector('legend')?.innerText ||
      el.closest('[data-automation-id^=formField], .form-group, .field, .application-question, li, .question')?.querySelector('label, legend, .label, [class*=label]')?.innerText ||
      el.placeholder || el.name || el.id || ''
    return norm(l).replace(/\s*\*\s*$/, '').slice(0, 300)
  }
  const required = (el) => el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(norm(el.labels?.[0]?.innerText || ''))
  const fields = () => [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=search]), textarea, select')].filter(visible)

  function answers() {
    const out = [], seen = new Set()
    for (const el of fields()) {
      if (el.type === 'password' || el.type === 'file') continue
      const q = qOf(el)
      if (!q || NEVER.test(q)) continue
      let a = ''
      if (el.type === 'radio') { if (!el.checked) continue; a = norm(el.labels?.[0]?.innerText || el.value) }
      else if (el.type === 'checkbox') { if (!el.checked) continue; a = norm(el.labels?.[0]?.innerText || 'Yes') }
      else if (el.tagName === 'SELECT') a = el.selectedIndex > 0 ? norm(el.options[el.selectedIndex].text) : ''
      else a = norm(el.value)
      if (!a) continue
      const k = q + '|' + a
      if (seen.has(k)) continue
      seen.add(k)
      out.push({ q, a: a.slice(0, 4000), how: howOf(el, a) })
    }
    return out
  }
  // who gave this answer: Job Radar (your kit / learned answers), its AI, a guess, or you
  function howOf(el, a) {
    const f = el.dataset.jrFilled
    if (!f || el.dataset.jrMine === '1') return 'you'
    if (el.type !== 'radio' && el.type !== 'checkbox' && norm(f) !== a) return 'you'
    const h = el.dataset.jrHow || ''
    return /^ai-(write|pick)/.test(h) ? 'ai' : /meaning$|^skills/.test(h) ? 'guess' : 'radar'
  }

  function problems() {
    const list = []
    const groups = new Set()
    for (const el of fields()) {
      if (el.disabled) continue
      const q = qOf(el) || 'A field'
      if (el.type === 'radio' || el.type === 'checkbox') {
        if (!required(el) || !el.name || groups.has(el.name)) continue
        groups.add(el.name)
        if (![...document.querySelectorAll(`input[name="${CSS.escape(el.name)}"]`)].some((g) => g.checked)) list.push(`Not answered: ${q.slice(0, 90)}`)
        continue
      }
      if (el.type === 'file') {
        if (!el.files?.length && (required(el) || /resume|\bcv\b/i.test(q + ' ' + el.name))) list.push(`No file attached: ${q.slice(0, 90)}`)
        continue
      }
      const v = norm(el.tagName === 'SELECT' ? (el.selectedIndex > 0 ? el.value : '') : el.value)
      if (!v) { if (required(el)) list.push(`Empty: ${q.slice(0, 90)}`); continue }
      const hay = (q + ' ' + el.name + ' ' + el.id + ' ' + (el.getAttribute('autocomplete') || '')).toLowerCase()
      if ((el.type === 'email' || /e-?mail/.test(hay)) && V.email && /@/.test(v) && !/(alternate|alternative|secondary|referr|manager)/.test(hay) && v.toLowerCase() !== V.email.toLowerCase())
        list.push(`Email is ${v}, your email is ${V.email}`)
      if ((el.type === 'tel' || /phone|mobile/.test(hay)) && V.phone && !/(alternate|alternative|code|ext)/.test(hay)) {
        const a = v.replace(/\D/g, '').slice(-10), b = String(V.phone).replace(/\D/g, '').slice(-10)
        if (a.length >= 10 && b.length >= 10 && a !== b) list.push(`Phone is ${v}, yours is ${V.phone}`)
      }
      if (/first.?name|given/.test(hay) && V.first_name && !/(father|mother|parent|referr|emergency)/.test(hay) && v.toLowerCase() !== String(V.first_name).toLowerCase())
        list.push(`First name is "${v}", yours is "${V.first_name}"`)
    }
    return [...new Set(list)].slice(0, 12)
  }

  function note(list, btn) {
    const host = document.createElement('div')
    host.id = 'jr-check'
    const sh = host.attachShadow({ mode: 'open' })
    sh.innerHTML = `<style>
      .b{position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:2147483647;display:flex;align-items:center;justify-content:center;font:14px system-ui,sans-serif}
      .c{background:#fff;color:#1b1f24;max-width:520px;width:92%;border-radius:10px;padding:18px 20px;box-shadow:0 10px 40px rgba(0,0,0,.3)}
      h3{margin:0 0 8px;font-size:16px} ul{margin:8px 0 14px;padding-left:18px;max-height:260px;overflow:auto} li{margin:3px 0}
      .r{display:flex;gap:8px;justify-content:flex-end} button{font:inherit;padding:7px 14px;border-radius:7px;border:1px solid #c9ced6;background:#fff;cursor:pointer}
      .p{background:#2f6fde;color:#fff;border-color:#2f6fde}</style>
      <div class="b"><div class="c"><h3>Job Radar: check before you submit</h3><ul></ul>
      <div class="r"><button class="s">Submit anyway</button><button class="p g">Go back and fix</button></div></div></div>`
    const ul = sh.querySelector('ul')
    for (const t of list) { const li = document.createElement('li'); li.textContent = t; ul.appendChild(li) }
    sh.querySelector('.g').onclick = () => host.remove()
    sh.querySelector('.s').onclick = () => { host.remove(); G.ok = true; send(); btn.click() }
    document.documentElement.appendChild(host)
  }

  function send() {
    G.submitted = true
    try { chrome.runtime.sendMessage({ type: 'jr-submit', answers: answers(), page: location.href }) } catch (e) {}
  }

  const SUBMIT = /^(submit|submit application|submit my application|submit your application|send application|send|apply|apply now|finish|complete application|complete|confirm and submit|review and submit|submit now)$/i
  document.addEventListener('click', (ev) => {
    if (!ev.isTrusted) return // our own "Submit anyway" click goes through
    const btn = ev.target.closest?.('button, input[type=submit], [role=button], a')
    if (!btn) return
    const t = label(btn)
    if (!SUBMIT.test(t) || fields().length < 2) return
    if (G.ok) { send(); return }
    const list = problems()
    if (!list.length) { send(); return }
    ev.preventDefault(); ev.stopImmediatePropagation()
    note(list, btn)
  }, true)

  const THANKS = /thank you for (applying|your application|submitting)|thanks for (applying|your application)|application (has been |was )?(successfully )?(received|submitted|sent)|we('ve| have) received your application|successfully (applied|submitted)|you have (successfully )?applied|your application is (complete|on its way)/i
  let n = 0
  const tick = () => {
    if (G.done || ++n > 300) return
    if (G.submitted && THANKS.test((document.body?.innerText || '').slice(0, 20000))) {
      G.done = true
      try { chrome.runtime.sendMessage({ type: 'jr-done', page: location.href }) } catch (e) {}
      return
    }
    setTimeout(tick, 2000)
  }
  setTimeout(tick, 800)
  return 'on'
}
