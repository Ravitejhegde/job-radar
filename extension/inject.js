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
  const result = { filled: [], needs: [], skipped: [], long: [], resume: '', guessed: [], used: [] }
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

  function ownLabel(el) {
    let t = ''
    if (el.labels && el.labels.length) t = [...el.labels].map(textOf).join(' ')
    if (!t && el.getAttribute('aria-labelledby')) t = byIds(el.getAttribute('aria-labelledby'), el)
    if (!t) t = el.getAttribute('aria-label') || ''
    if (!t && el.closest('label')) t = textOf(el.closest('label'))
    return norm(t)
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
  function keyFor(q, attrs) {
    const hay = q || attrs
    if (!hay) return null
    if (never.some((r) => r.test(hay))) return 'NEVER'
    for (const text of [q, attrs]) {
      if (!text) continue
      for (const r of rules) {
        if (r.match.some((m) => m.test(text)) && !r.avoid.some((a) => a.test(text))) return r.key
      }
    }
    return null
  }
  function bankAnswer(q) {
    if (!q) return null
    for (const b of data.bank || []) if (!b.site && b.match.some((m) => m && q.includes(m.toLowerCase()))) return b.answer
    return null
  }
  // Words that carry meaning, for matching questions worded differently.
  const STOP = new Set('a an the of to in on for and or your you are is do does did have has what which how when where who please enter select provide our we us with as at by be if any this that will would can from yes no currently kindly mention'.split(' '))
  const stem = (w) => w.replace(/(ing|ed|es|s)$/, '').replace(/(.)\1$/, '$1')
  // Different words for the same thing, so "CTC" matches "salary" and "mobile" matches "phone".
  const SYN = {
    ctc: 'salary', compensation: 'salary', package: 'salary', pay: 'salary', remuneration: 'salary', lpa: 'salary', stipend: 'salary',
    mobile: 'phone', cell: 'phone', contact: 'phone', telephone: 'phone', whatsapp: 'phone',
    cgpa: 'score', gpa: 'score', percentage: 'score', marks: 'score', grade: 'score', aggregate: 'score',
    joining: 'notice', join: 'notice', available: 'notice', availability: 'notice', earliest: 'notice',
    relocate: 'relocation', relocating: 'relocation', move: 'relocation', shift: 'relocation',
    graduation: 'passout', graduated: 'passout', passing: 'passout', batch: 'passout', completion: 'passout',
    college: 'university', institute: 'university', institution: 'university', school: 'university',
    surname: 'last', family: 'last', given: 'first', forename: 'first',
    hear: 'source', heard: 'source', learn: 'source', know: 'source', referred: 'referral', referrer: 'referral',
    experience: 'exp', exp: 'exp', yrs: 'year', years: 'year',
    visa: 'sponsorship', sponsor: 'sponsorship', authorised: 'authorized', authorization: 'authorized', eligible: 'authorized',
    hometown: 'city', town: 'city', residence: 'city', reside: 'city', located: 'city', location: 'city',
    zip: 'pincode', postal: 'pincode', postcode: 'pincode', pin: 'pincode',
    linkedin: 'linkedin', profile: 'profile', portfolio: 'portfolio', website: 'portfolio',
    degree: 'qualification', education: 'qualification', highest: 'qualification',
  }
  const toks = (t) => new Set(norm(t).replace(/[^a-z0-9 ]/g, ' ').split(' ').filter((w) => w.length > 1 && !STOP.has(w)).map((w) => SYN[w] || stem(w)))
  function similar(a, b) {
    const A = toks(a), B = toks(b)
    if (!A.size || !B.size) return 0
    let same = 0
    for (const w of A) if (B.has(w)) same++
    if (same < Math.min(2, Math.min(A.size, B.size))) return 0
    return same / Math.max(A.size, B.size) * 0.5 + same / Math.min(A.size, B.size) * 0.5
  }
  const onThisSite = (b) => b.site && (host === b.site || host.endsWith('.' + b.site))
  // The answer to a question: what you corrected on this site first, then your Apply kit,
  // then answers you typed before, then (marked blue, "please check") similar wording.
  function answerFor(q, attrs, field, key) {
    conf = 'sure'
    const ql = (q || '').toLowerCase()
    for (const b of data.bank || []) {
      if (!onThisSite(b)) continue
      if ((field && b.field && b.field === field) || b.match.some((m) => m && (ql === m || ql.includes(m) || (m.length > 8 && m.includes(ql) && ql.length > 8)))) {
        return { want: b.answer, id: b.id }
      }
    }
    if (key && V[key]) return { want: V[key], id: '' }
    for (const b of data.bank || []) {
      if (!b.site && b.match.some((m) => m && ql.includes(m.toLowerCase()))) return { want: b.answer, id: b.id }
    }
    if (!ql || ql.length < 4) return { want: null }
    let best = null, score = 0
    for (const b of data.bank || []) {
      if (b.site) continue
      for (const m of b.match) { const sc = similar(ql, m); if (sc > score) { score = sc; best = { want: b.answer, id: b.id } } }
    }
    for (const l of data.labels || []) {
      if (!V[l.key]) continue
      const sc = similar(ql, l.label)
      if (sc > score) { score = sc; best = { want: V[l.key], id: '' } }
    }
    if (best && score >= 0.6) { conf = 'guess'; return best }
    return { want: null }
  }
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
  function optionScore(label, want) {
    const a = norm(label), b = norm(want)
    if (!a || !b) return 0
    if (a === b) return 100
    if (YES.test(b) && YES.test(a)) return 90
    if (NO.test(b) && NO.test(a)) return 90
    const na = parseFloat(a), nb = parseFloat(b)
    if (!isNaN(nb) && /\d/.test(a)) {
      const m = a.match(/(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)/)
      if (m && nb >= +m[1] && nb <= +m[2]) return 85
      if (!isNaN(na) && na === nb) return 80
      if (/(less than|below|under|<)\s*1|fresher|0\s*year|no experience/.test(a) && nb < 1) return 80
    }
    // a short answer ("BE", "MCA") must be a word of the option, not part of one ("Bengaluru")
    const short = b.length <= 3 && !wordIn(a, b)
    if ((a.startsWith(b) && !short) || b.startsWith(a)) return 70
    if ((a.includes(b) && !short) || (b.length > 3 && b.includes(a))) return 60
    if (/immediate/.test(b) && /immediate|0\s*day|less than 15|15 days/.test(a)) return 75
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
  function wantsFor(key, want, level) {
    if (/^(highest_qualification|pg_degree|ug_degree)$/.test(key || '')) return degreeWants(want, level || (key === 'ug_degree' ? 'bachelor' : ''))
    if (/^(pg_specialization|ug_specialization)$/.test(key || '')) return fieldWants(want)
    return { wants: [want], not: null }
  }
  const flat = (s) => norm(s).replace(/['’.]/g, '').replace(/[-\s]+/g, ' ').trim()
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
        const s = i === 0 ? Math.max(optionScore(t, W.wants[0]), altScore(t, W.wants[0])) : altScore(t, W.wants[i])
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
  const mark = (el, color, label) => {
    try {
      if (color === '#1f8a4c' && conf === 'guess') {
        color = '#2f6fde'
        el.style.outlineStyle = 'dashed'
        el.title = 'Job Radar guessed this from similar wording: please check'
        if (label && !result.guessed.includes(label)) result.guessed.push(label)
      }
      el.style.outline = `2px ${conf === 'guess' && color === '#2f6fde' ? 'dashed' : 'solid'} ${color}`; el.style.outlineOffset = '1px'
      if (color === '#1f8a4c' || color === '#2f6fde') {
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
    await sleep(450)
    // around this box: its parents up to the first one that holds another question's box
    let around = el.parentElement
    for (let i = 0; i < 4 && around?.parentElement && around.parentElement !== document.body; i++) {
      const others = [...around.parentElement.querySelectorAll('input, select, textarea')].filter((x) => x !== el && x.type !== 'hidden')
      if (others.length) break
      around = around.parentElement
    }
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
    await sleep(200)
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
  const OPEN_LIST = '[role=listbox] [role=option], .ng-dropdown-panel .ng-option, .select2-results__option, [class*="select__option"], [class*="menu"] [class*="-option"], mat-option, .mat-option'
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
      if (!d.q || d.q.length < 3 || never.some((r) => r.test(d.q))) return
      let answer = ''
      if (type === 'radio') { if (!el.checked) return; answer = ownLabel(el) || el.value }
      else if (type === 'checkbox') return
      else if (el.tagName === 'SELECT') answer = el.selectedIndex > 0 ? el.options[el.selectedIndex].text : ''
      else answer = el.value
      answer = (answer || '').trim()
      if (!answer || answer === el.dataset.jrFilled) return
      const ours = type === 'radio'
        ? [...document.querySelectorAll(`input[type=radio][name="${CSS.escape(el.name || '')}"]`)].some((r) => r.dataset.jrFilled)
        : !!el.dataset.jrFilled
      queue({ question: d.q, answer, site: host, field: fieldId(el), kind: type === 'radio' ? 'radio' : el.tagName === 'SELECT' ? 'select' : 'text', source: ours ? 'corrected' : 'typed' })
    }
    const queue = (item) => {
      pending.set(item.question, item)
      clearTimeout(flush)
      flush = setTimeout(() => {
        const items = [...pending.values()]
        pending.clear()
        try { chrome.runtime.sendMessage({ type: 'jr-learn', items }) } catch (e) {}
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
      const opt = t.closest?.('[role=option], .ng-option, .select2-results__option, [class*="select__option"], [class*="-option"], .dropdown-item, mat-option, li[class*="option"]')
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
  }
  window.__jrFilling = true
  try {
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
      if (!want) { if (group.some(isRequired)) { result.needs.push(d.q.slice(0, 80) || el.name); group.forEach((g) => mark(g, '#b7791f')) } continue }
      if (group.some((g) => g.checked) && !opts.overwrite) continue
      if (type === 'radio' || group.length > 1) {
        const wants = type === 'checkbox' ? String(want).split(',').map((s) => s.trim()).filter(Boolean) : [want]
        // ticking skills from your list: only the ones you named exactly ("Java" is not "JavaScript")
        const min = type === 'checkbox' && key === 'skills_line' ? 100 : 60
        let any = false
        for (const w of wants) {
          const W = wantsFor(key, w)
          const hit = bestOption(group, W, (g) => ownLabel(g) || g.value, min)
          if (hit && !hit.item.checked) {
            if (W.guessFrom && hit.i >= W.guessFrom) conf = 'guess'
            click(hit.item); mark(hit.item, '#1f8a4c', d.q.slice(0, 80)); any = true
          }
        }
        if (any) result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
        else { result.needs.push(d.q.slice(0, 80)); group.forEach((g) => mark(g, '#b7791f')) }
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
      continue
    }
    if (el.tagName === 'SELECT') {
      const W = partW || wantsFor(key, want)
      const hit = bestOption([...el.options].filter((o) => o.value !== ''), W, (o) => o.text)
      if (hit) {
        if (W.guessFrom && hit.i >= W.guessFrom) conf = 'guess'
        setValue(el, hit.item.value); mark(el, '#1f8a4c', d.q.slice(0, 80)); result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
      } else { result.needs.push(d.q.slice(0, 80)); mark(el, '#b7791f') }
      continue
    }
    const v = partW ? want : fmtFor(el, key, want)
    if (!v) continue
    setValue(el, v)
    counted(el)
    mark(el, '#1f8a4c', d.q.slice(0, 80))
    result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
    if (key === 'city' && el.tagName === 'INPUT') await pickPlace(el, v)
  }

  // Yes / No questions drawn as two buttons (Ashby): press the button that answers. Only groups
  // whose every button is an answer word, so no other button on the page is ever pressed.
  const ANSWER_BTN = /^(yes|no|maybe|not sure|prefer not to say)$/i
  const isPressed = (b) => b.getAttribute('aria-pressed') === 'true' || b.getAttribute('aria-checked') === 'true'
    || /(^|[\s_-])(active|selected|checked|is-selected|pressed)([\s_-]|$)/i.test(String(b.className || ''))
  const btnGroups = new Set()
  for (const b of deepAll('button, [role=button], [role=radio]')) {
    if (!ANSWER_BTN.test(textOf(b).trim()) || !shown(b) || btnGroups.has(b.parentElement)) continue
    const grp = b.parentElement
    btnGroups.add(grp)
    const btns = [...grp.children].filter((x) => x.matches('button, [role=button], [role=radio]') && shown(x))
    if (btns.length < 2 || btns.length > 4 || !btns.every((x) => ANSWER_BTN.test(textOf(x).trim()) && (x.type || '').toLowerCase() !== 'submit')) continue
    if (btns.some(isPressed) || closestDeep(grp, '[data-jr-entry-box]') || (opts.auto && grp.dataset.jrSeen)) continue
    grp.dataset.jrSeen = '1'
    let q = stripQ(grp.getAttribute('aria-label')) || stripQ(byIds(grp.getAttribute('aria-labelledby'), grp))
    if (!q) {
      for (let n = grp.parentElement, i = 0; n && i < 3 && !q; n = n.parentElement, i++) {
        let t = norm(plainText(n))
        for (const x of btns) { const l = norm(textOf(x)); const at = t.lastIndexOf(l); if (at >= 0) t = `${t.slice(0, at)} ${t.slice(at + l.length)}` }
        t = stripQ(t)
        if (/[a-z]{3}/.test(t) && t.length < 300) q = t
      }
    }
    // not a question of the application: cookies, "was this helpful?", newsletters, consent
    if (!q || /cookie|consent|agree|accept|privacy|terms|newsletter|marketing|subscribe|notification|helpful|feedback/.test(q)) continue
    const key = keyFor(q, '')
    if (key === 'NEVER') { result.skipped.push(q.slice(0, 80)); continue }
    const A = answerFor(q, '', '', key)
    if (A.id) result.used.push(A.id)
    if (!A.want) { if (/\*/.test(textOf(grp.parentElement))) result.needs.push(q.slice(0, 80)); continue }
    const hit = bestOption(btns, { wants: [A.want] }, (x) => textOf(x))
    if (!hit) { result.needs.push(q.slice(0, 80)); continue }
    press(hit.item)
    mark(hit.item, '#1f8a4c', q.slice(0, 80))
    result.filled.push({ label: q.slice(0, 80), key: key || 'answer bank' })
  }

  // Custom "Search and Select" dropdowns (Darwinbox, ng-select, react-select, select2, MUI,
  // Workday): open, type the answer, click the best option. One at a time.
  const PLACEHOLDER = /^(search and select|select|select an option|select one|choose|choose an option|please select|--\s*select\s*--|search|type to search)\.*$/i
  const CONTROL = '.ng-select, .select2-container, .select2-selection, [class*="select__control"], [class*="Select-control"], .MuiAutocomplete-root, [data-automation-id="selectWidget"], [role=combobox], [aria-haspopup=listbox], [class*="dropdown"][class*="select"], [class*="searchable"], [class*="multiselect"]'
  const OPTION = '[role=option], .ng-option, .select2-results__option, [class*="select__option"], [class*="-option"]:not([class*="options"]), .dropdown-item, mat-option, li[class*="option"], [class*="list-item"][class*="option"], .mat-option'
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
  async function choose(ctrl, inp, want, exact = false) {
    const W = typeof want === 'object' ? want : { wants: [want], not: null }
    ctrl.scrollIntoView({ block: 'center' })
    press(inp || ctrl)
    if (inp) inp.focus()
    await sleep(350)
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
    const pick = () => {
      const shownOpts = [...document.querySelectorAll(OPTION)].filter((o) => shown(o) && !o.closest('select') && o.getAttribute('aria-disabled') !== 'true')
      const hit = bestOption(shownOpts, W, textOf, exact ? 100 : 60)
      if (hit) pickedWay = hit.i
      return hit ? hit.item : null
    }
    let opt = null
    // your own first word, then the whole list, then the first words of the other ways
    const attempts = exact ? words.slice(0, 1) : [words[0], '', ...words.slice(1, 3)]
    for (const attempt of attempts) {
      if (typeIn) { setText(attempt || ''); await sleep(exact ? 400 : 600) }
      for (let i = 0; i < (exact ? 3 : 6) && !opt; i++) { opt = pick(); if (!opt) await sleep(exact ? 150 : 250) }
      if (opt || !typeIn) break
    }
    if (opt) {
      opt.scrollIntoView({ block: 'nearest' })
      const text = norm(textOf(opt)) || '1'
      press(opt)
      await sleep(300)
      return text
    }
    if (typeIn) setText('')
    const escTo = document.activeElement || document.body
    escTo.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(150)
    return ''
  }
  // A dropdown that takes several answers (skills): pick each of your skills the list has,
  // matched exactly, up to 8.
  async function chooseMany(ctrl, inp, list) {
    // look at the whole list once, then pick only the skills it has
    press(inp || ctrl)
    if (inp) inp.focus()
    await sleep(400)
    const texts = [...document.querySelectorAll(OPTION)].filter((o) => shown(o) && !o.closest('select')).map((o) => textOf(o))
    ;(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(150)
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
    if (!want) { if (q) { result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f') } continue }
    const W = wantsFor(key, want)
    const many = key === 'skills_line' && /,/.test(String(want)) && isMulti(ctrl)
    pickedWay = 0
    const picked = many ? await chooseMany(ctrl, inp, String(want).split(',').map((x) => x.trim()).filter(Boolean)) : await choose(ctrl, inp, W)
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
    await sleep(250)
    const hasMonths = (p) => shownBox(p) && /jan/i.test(textOf(p)) && /dec/i.test(textOf(p))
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
    await sleep(200)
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
    await sleep(100)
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
    for (let t = 0; t < 12; t++) {
      await sleep(200)
      if (!els.some((x) => x.isConnected && visible(x))) return true
    }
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
        for (let t = 0; t < 15 && !blk; t++) {
          await sleep(200)
          blk = blocksIn(sec.box, sec.kind).find((b) => !keyFilled(b.key))
        }
        if (!blk) break
      }
      tried.add(id)
      if (!(await fillEntry(blk, e, sec.kind, sec.box))) break // leave it for you; add no more
    }
  }

  } finally { window.__jrFilling = false }
  for (const el of deepAll('input, textarea, select')) el.dataset.jrSeen = '1'
  return result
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
      out.push({ q, a: a.slice(0, 4000) })
    }
    return out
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
