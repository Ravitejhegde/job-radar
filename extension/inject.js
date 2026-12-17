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
  const isIp = /^[\d.]+$|^localhost$/.test(host)
  company = company || meta('og:site_name') || (isIp ? '' : host.replace(/^(www|careers|jobs|apply)\./, '').split('.')[0])
  company = decodeURIComponent(company).replace(/[-_]+/g, ' ').trim()
  const h1 = document.querySelector('h1, h2')?.innerText?.trim() || ''
  const title = (meta('og:title') || h1 || document.title).slice(0, 160)
  const text = (document.body?.innerText || '').replace(/\s+/g, ' ').slice(0, 8000)
  return { company, title, url: location.href, text }
}

// Fill every field we can. Never clicks a button and never ticks consent boxes.
export function fillPage(data, opts) {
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
  const result = { filled: [], needs: [], skipped: [], long: [], resume: '' }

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
    for (const b of data.bank || []) if (b.match.some((m) => m && q.includes(m.toLowerCase()))) return b.answer
    return null
  }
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
    if (el.type === 'number') { const n = v.match(/\d+(\.\d+)?/); return n ? n[0] : '' }
    if (key === 'phone' && el.type === 'tel' && !/code/.test(describe(el).q)) {
      const ml = el.maxLength > 0 ? el.maxLength : 0
      const digits = v.replace(/\D/g, '')
      if (ml >= 13) return V.phone_full || v
      return ml && ml < 10 ? digits.slice(-ml) : digits.slice(-10)
    }
    return tmpl(v)
  }
  const mark = (el, color) => {
    try {
      el.style.outline = `2px solid ${color}`; el.style.outlineOffset = '1px'
      if (color === '#1f8a4c') {
        el.dataset.jrFilled = el.type === 'radio' || el.type === 'checkbox' ? '1'
          : el.tagName === 'SELECT' ? (el.options[el.selectedIndex]?.text || '1').trim() : (el.value || '1')
      }
    } catch (e) {}
  }
  const isRequired = (el) => el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(textOf(el.labels?.[0] || null))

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
      const want = (key && V[key]) || bankAnswer(d.q)
      if (!want) { if (group.some(isRequired)) { result.needs.push(d.q.slice(0, 80) || el.name); group.forEach((g) => mark(g, '#b7791f')) } continue }
      if (group.some((g) => g.checked) && !opts.overwrite) continue
      if (type === 'radio' || group.length > 1) {
        const wants = type === 'checkbox' ? String(want).split(',').map((s) => s.trim()) : [want]
        let any = false
        for (const w of wants) {
          let best = null, score = 0
          for (const g of group) { const s = optionScore(ownLabel(g) || g.value, w); if (s > score) { score = s; best = g } }
          if (best && score >= 60 && !best.checked) { click(best); mark(best, '#1f8a4c'); any = true }
        }
        if (any) result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
        else { result.needs.push(d.q.slice(0, 80)); group.forEach((g) => mark(g, '#b7791f')) }
      } else {
        // a single yes/no checkbox, e.g. "I am willing to relocate"
        if (YES.test(String(want)) && !el.checked) { click(el); mark(el, '#1f8a4c'); result.filled.push({ label: d.q.slice(0, 80), key }) }
      }
      continue
    }
    const d = describe(el)
    const key = keyFor(d.q, d.attrs)
    if (key === 'NEVER') { result.skipped.push(d.q.slice(0, 80)); continue }
    let want = (key && V[key]) || bankAnswer(d.q)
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
      if (best && score >= 60) { setValue(el, best.value); mark(el, '#1f8a4c'); result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' }) }
      else { result.needs.push(d.q.slice(0, 80)); mark(el, '#b7791f') }
      continue
    }
    const v = fmtFor(el, key, want)
    if (!v) continue
    setValue(el, v)
    mark(el, '#1f8a4c')
    result.filled.push({ label: d.q.slice(0, 80), key: key || 'answer bank' })
  }
  } finally { window.__jrFilling = false }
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
        const empty = [...document.querySelectorAll('input:not([type=hidden]), textarea, select')]
          .filter((el) => !el.dataset.jrSeen)
        if (!empty.length) return
        busy = true
        try {
          const again = self(data, { ...opts, watch: false, resume: result.resume ? null : opts.resume })
          if (again.filled.length || again.resume) {
            try { chrome.runtime.sendMessage({ type: 'jr-filled', n: again.filled.length }) } catch (e) {}
          }
          if (again.resume) result.resume = again.resume
        } finally { busy = false }
      }, 900)
    })
    obs.observe(document.body, { childList: true, subtree: true })
    const pending = new Map()
    let flush = null
    const learnOne = (el) => {
      const type = (el.type || '').toLowerCase()
      if (['password', 'file', 'hidden', 'submit', 'button', 'search'].includes(type)) return
      const d = describe(el)
      if (!d.q || d.q.length < 3 || never.some((r) => r.test(d.q))) return
      let answer = ''
      if (type === 'radio') { if (!el.checked) return; answer = ownLabel(el) || el.value }
      else if (type === 'checkbox') return
      else if (el.tagName === 'SELECT') answer = el.selectedIndex > 0 ? el.options[el.selectedIndex].text : ''
      else answer = el.value
      answer = (answer || '').trim()
      if (!answer || answer === el.dataset.jrFilled) return
      pending.set(d.q, answer)
      clearTimeout(flush)
      flush = setTimeout(() => {
        const items = [...pending].map(([question, a]) => ({ question, answer: a }))
        pending.clear()
        try { chrome.runtime.sendMessage({ type: 'jr-learn', items }) } catch (e) {}
      }, 1500)
    }
    document.addEventListener('change', (e) => {
      if (!window.__jrFilling && e.isTrusted && e.target.matches?.('input,select,textarea')) learnOne(e.target)
    }, true)
  }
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
