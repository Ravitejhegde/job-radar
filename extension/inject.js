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

// Fill every field we can. Never clicks a button and never ticks consent boxes.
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

  const visible = (el) => {
    if (el.type === 'hidden' || el.disabled || el.readOnly) return false
    const r = el.getBoundingClientRect()
    const st = getComputedStyle(el)
    if (el.type === 'radio' || el.type === 'checkbox' || el.type === 'file') return st.display !== 'none'
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'
  }
  const textOf = (el) => (el ? (el.innerText || el.textContent || '') : '')
  const byIds = (ids) => (ids || '').split(/\s+/).map((id) => textOf(document.getElementById(id))).join(' ')

  function ownLabel(el) {
    let t = ''
    if (el.labels && el.labels.length) t = [...el.labels].map(textOf).join(' ')
    if (!t && el.getAttribute('aria-labelledby')) t = byIds(el.getAttribute('aria-labelledby'))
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
      const t = grp.getAttribute('aria-label') || byIds(grp.getAttribute('aria-labelledby'))
      if (t) return norm(t)
    }
    let node = el.parentElement
    for (let i = 0; i < 6 && node; i++, node = node.parentElement) {
      const inputs = node.querySelectorAll('input,select,textarea')
      const all = norm(textOf(node))
      if (all && all.length < 400) {
        let q = all
        for (const x of inputs) { const l = ownLabel(x); if (l && (x.type === 'radio' || x.type === 'checkbox')) q = q.replace(l, ' ') }
        q = norm(q)
        if (q.length > 2) return q.slice(0, 250)
      }
      if (inputs.length > 12) break
    }
    return ''
  }
  function describe(el) {
    let q = el.type === 'radio' || el.type === 'checkbox' ? question(el) : ownLabel(el)
    if (!q) q = ownLabel(el) || question(el)
    if (!q) q = norm(el.getAttribute('placeholder') || '')
    const attrs = norm(`${el.name || ''} ${el.id || ''}`.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_\-[\]]+/g, ' '))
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
  const toks = (t) => new Set(norm(t).replace(/[^a-z0-9 ]/g, ' ').split(' ').filter((w) => w.length > 1 && !STOP.has(w)).map(stem))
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
  const fieldId = (el) => (el ? (el.name || el.id || '') : '').slice(0, 120)
  function setValue(el, value) {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype
      : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set
    el.focus()
    setter.call(el, value)
    el.dispatchEvent(new Event('input', { bubbles: true }))
    el.dispatchEvent(new Event('change', { bubbles: true }))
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
    if (a.startsWith(b) || b.startsWith(a)) return 70
    if (a.includes(b) || (b.length > 3 && b.includes(a))) return 60
    if (/immediate/.test(b) && /immediate|0\s*day|less than 15|15 days/.test(a)) return 75
    if (/^(prefer not|decline|i don.t wish)/.test(b) && /prefer not|decline|don.t wish|not to/.test(a)) return 75
    return 0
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
      return el.type === 'number' || /inr|rupee|₹|per annum|annual/.test(q0) ? String(Math.round(+v * 100000)) : `${v} LPA`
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
  // Watch mode (opened from Job Radar): fill the next steps of multi-page forms too, and learn
  // the answers you type yourself. Runs once per page; stops after 45 minutes.
  if (opts.watch && !window.__jrWatching) {
    window.__jrWatching = true
    const started = Date.now()
    let timer = null
    let busy = false
    const self = fillPage
    const obs = new MutationObserver(() => {
      if (busy || Date.now() - started > 45 * 60 * 1000) { if (!busy) obs.disconnect(); return }
      clearTimeout(timer)
      timer = setTimeout(() => {
        if (window.__jrFilling) return // the first fill is still running
        const empty = [...document.querySelectorAll('input:not([type=hidden]), textarea, select')]
          .filter((el) => !el.dataset.jrSeen)
        if (!empty.length) return
        busy = true
        self(data, { ...opts, watch: false, resume: result.resume ? null : opts.resume }).then((again) => {
          if (again.filled.length || again.resume) {
            try { chrome.runtime.sendMessage({ type: 'jr-filled', n: again.filled.length }) } catch (e) {}
          }
          if (again.resume) result.resume = again.resume
        }).catch(() => {}).finally(() => { busy = false })
      }, 900)
    })
    obs.observe(document.body, { childList: true, subtree: true })
    const pending = new Map()
    let flush = null
    const learnOne = (el) => {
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
      const t = e.target
      const c = t.closest?.(CTRL_SEL) || (t.matches?.('input[placeholder]') && /search and select|^select|choose/i.test(t.placeholder || '') ? t : null)
      if (c) { lastCtrl = c; return }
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
      if (!window.__jrFilling && e.isTrusted && e.target.matches?.('input,select,textarea')) learnOne(e.target)
    }, true)
  }
  window.__jrFilling = true
  try {
  const fields = [...document.querySelectorAll('input, textarea, select')].filter(visible)
  const doneGroups = new Set()
  for (const el of fields) {
    const type = (el.type || '').toLowerCase()
    if (['submit', 'button', 'reset', 'image', 'password', 'search'].includes(type)) continue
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
        const wants = type === 'checkbox' ? String(want).split(',').map((s) => s.trim()) : [want]
        let any = false
        for (const w of wants) {
          let best = null, score = 0
          for (const g of group) { const s = optionScore(ownLabel(g) || g.value, w); if (s > score) { score = s; best = g } }
          if (best && score >= 60 && !best.checked) { click(best); mark(best, '#1f8a4c', d.q.slice(0, 80)); any = true }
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
    if (!want) {
      if (el.tagName === 'TEXTAREA' && d.q.length > 8) result.long.push(d.q.slice(0, 300))
      if (isRequired(el)) { result.needs.push(d.q.slice(0, 80) || el.name); mark(el, '#b7791f') }
      continue
    }
    if (el.tagName === 'SELECT') {
      let best = null, score = 0
      for (const o of el.options) { const s = optionScore(o.text, want); if (s > score && o.value !== '') { score = s; best = o } }
      if (best && score >= 60) { setValue(el, best.value); mark(el, '#1f8a4c', d.q.slice(0, 80)); result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' }) }
      else { result.needs.push(d.q.slice(0, 80)); mark(el, '#b7791f') }
      continue
    }
    const v = fmtFor(el, key, want)
    if (!v) continue
    setValue(el, v)
    mark(el, '#1f8a4c', d.q.slice(0, 80))
    result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
  }

  // Custom "Search and Select" dropdowns (Darwinbox, ng-select, react-select, select2, MUI,
  // Workday): open, type the answer, click the best option. One at a time.
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const shown = (el) => { const r = el.getBoundingClientRect(); const st = getComputedStyle(el); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none' }
  const press = (el) => {
    for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
      el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window }))
    }
  }
  const PLACEHOLDER = /^(search and select|select|select an option|select one|choose|choose an option|please select|--\s*select\s*--|search|type to search)\.*$/i
  const CONTROL = '.ng-select, .select2-container, .select2-selection, [class*="select__control"], [class*="Select-control"], .MuiAutocomplete-root, [data-automation-id="selectWidget"], [role=combobox], [aria-haspopup=listbox], [class*="dropdown"][class*="select"], [class*="searchable"], [class*="multiselect"]'
  const OPTION = '[role=option], .ng-option, .select2-results__option, [class*="select__option"], [class*="-option"]:not([class*="options"]), .dropdown-item, mat-option, li[class*="option"], [class*="list-item"][class*="option"], .mat-option'
  const filledText = (ctrl) => {
    const v = ctrl.querySelector?.('.ng-value, [class*="singleValue"], [class*="single-value"], .select2-selection__rendered, [class*="selected-value"], [class*="selectedValue"]')
    const t = norm(v ? textOf(v) : '')
    if (t && !PLACEHOLDER.test(t)) return t
    const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector?.('input:not([type=hidden])')
    if (inp && inp.value && !PLACEHOLDER.test(inp.value.trim())) return inp.value
    return ''
  }
  const controls = []
  const seenCtrl = new Set()
  const cands = [...document.querySelectorAll(CONTROL), ...[...document.querySelectorAll('input[placeholder]')].filter((i) => PLACEHOLDER.test((i.placeholder || '').trim()))]
  for (let el of cands) {
    if (el.closest('select') || el.tagName === 'SELECT' || el.type === 'hidden') continue
    const outer = el.closest('.ng-select, .select2-container, [class*="select__control"], .MuiAutocomplete-root') || el
    if (seenCtrl.has(outer) || [...seenCtrl].some((c) => c.contains(outer) || outer.contains(c))) continue
    if (!shown(outer)) continue
    seenCtrl.add(outer)
    controls.push(outer)
  }
  for (const ctrl of controls) {
    if (filledText(ctrl)) continue
    const inp = ctrl.tagName === 'INPUT' ? ctrl : ctrl.querySelector('input:not([type=hidden])')
    const d = describe(inp || ctrl)
    const q = ctrlQuestion(ctrl, inp)
    const key = keyFor(q, d.attrs)
    if (key === 'NEVER') { result.skipped.push(q.slice(0, 80)); continue }
    const A = answerFor(q, d.attrs, fieldId(inp) || ctrl.id || '', key)
    const want = A.want
    if (A.id) result.used.push(A.id)
    if (!want) { if (q) { result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f') } continue }
    ctrl.scrollIntoView({ block: 'center' })
    const before = new Set(document.querySelectorAll(OPTION))
    press(inp || ctrl)
    if (inp) inp.focus()
    await sleep(350)
    const typeIn = (document.activeElement && document.activeElement.tagName === 'INPUT' && !document.activeElement.readOnly) ? document.activeElement : (inp && !inp.readOnly ? inp : null)
    const typed = String(want).split(/\s+/)[0].slice(0, 20)
    const setText = (t) => {
      if (!typeIn) return
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
      setter.call(typeIn, t)
      typeIn.dispatchEvent(new Event('input', { bubbles: true }))
      typeIn.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: t.slice(-1) || 'a' }))
    }
    const pick = () => {
      let best = null, score = 0
      for (const o of document.querySelectorAll(OPTION)) {
        if (!shown(o) || o.closest('select') || o.getAttribute('aria-disabled') === 'true') continue
        const s = optionScore(textOf(o), want)
        if (s > score) { score = s; best = o }
      }
      return score >= 60 ? best : null
    }
    let opt = null
    for (const attempt of [typed, '']) {
      if (typeIn) { setText(attempt); await sleep(600) }
      for (let i = 0; i < 6 && !opt; i++) { opt = pick(); if (!opt) await sleep(250) }
      if (opt || !typeIn) break
    }
    if (opt) {
      opt.scrollIntoView({ block: 'nearest' })
      press(opt)
      await sleep(300)
      mark(ctrl, '#1f8a4c', q.slice(0, 80))
      ctrl.dataset.jrFilled = norm(textOf(opt))
      result.filled.push({ label: q.slice(0, 80), key: key || 'answer bank' })
    } else {
      if (typeIn) setText('')
      const esc = document.activeElement || document.body
      esc.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape', code: 'Escape', keyCode: 27 }))
      document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
      await sleep(150)
      result.needs.push(q.slice(0, 80)); mark(ctrl, '#b7791f')
    }
    void before
  }
  } finally { window.__jrFilling = false }
  for (const el of document.querySelectorAll('input, textarea, select')) el.dataset.jrSeen = '1'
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
