// 1. Alt+Shift+F fills the current page.
// 2. A page you opened with Apply in Job Radar fills by itself when it loads, including the
//    next steps of multi-page forms. Pages you did not open from Job Radar are never touched.
//    If the page shows the role but not its form yet, the Apply button is pressed once first.
// 3. Answers you type on such a page are saved to your answer bank (never IDs or consents).
// 4. When a page is filled and nothing required is missing, Next / Continue is pressed for
//    you (never Submit). Before you Submit, the form is checked; your answers are kept with
//    the application; the "thank you for applying" page marks it applied in Job Radar and,
//    in queue mode, opens the next job from Today.
// 5. "Open in tabs" on the Today page opens several jobs at once (through bridge.js).
// 6. Any job site (tracker.js): the job you look at is remembered for the tab (and for tabs it
//    opens, e.g. LinkedIn's Apply opening the company site). When you submit and the site says
//    "application sent", the job is saved as Applied in Job Radar with what the page showed.
import { activeTab, readPage, autofill, api, pressApply, pressNextStep, guard } from './flow.js'

const MAX_NEXT = 10
const sget = async (k) => (await chrome.storage.session.get(k))[k]
const sset = (k, v) => chrome.storage.session.set({ [k]: v })

const VERSION = chrome.runtime.getManifest().version

function badge(tabId, text, color) {
  chrome.action.setBadgeBackgroundColor({ color, tabId })
  chrome.action.setBadgeText({ text, tabId })
}

async function fillTab(tabId, { company, title, resumeId, watch, auto }) {
  let info = { company: '', title: '', text: '' }
  try { info = await readPage(tabId) } catch (e) { /* page not readable */ }
  company = company || info.company
  title = title || info.title
  if (!resumeId) {
    const s = await api('/api/resumes/suggest', { company, text: info.text }).catch(() => ({}))
    resumeId = s.resume?.id
  }
  const res = await autofill(tabId, { resumeId, company, title, overwrite: false, watch, auto })
  badge(tabId, String(res.filled.length), '#1f8a4c')
  return res
}

chrome.commands.onCommand.addListener(async (command) => {
  if (command !== 'autofill') return
  const tab = await activeTab()
  if (!tab?.id) return
  try { await fillTab(tab.id, { watch: true }) } catch (e) { badge(tab.id, '!', '#b42318') }
})

chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  if (change.status !== 'complete' || !/^https?:/.test(tab.url || '')) return
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:|\/)/.test(tab.url)) return
  let found
  try { found = await api(`/api/apply/intent?url=${encodeURIComponent(tab.url)}&version=${VERSION}`) } catch (e) { return }
  // the page after Submit can be on another host: keep the tab's job for 15 minutes then
  const sub = await sget('submitted:' + tabId)
  const it = found?.intent || (sub && Date.now() - sub < 15 * 60000 ? await sget('intent:' + tabId) : null)
  if (!it) return
  await sset('intent:' + tabId, it)
  const submitted = !!(await sget('submitted:' + tabId))
  guard(tabId, submitted).catch(() => {})
  if (submitted) return // the page after Submit: only watch for "thank you"
  // give single-page apps a moment to draw the form
  const go = () => fillTab(tabId, { company: it.company, title: it.title, resumeId: it.resume_id, watch: true, auto: true })
  setTimeout(async () => {
    try {
      const res = await go()
      if (res.filled.length > 0) { stepOn(tabId, res, go); return }
      // The role page, not the form: press its Apply button (at most twice per tab, e.g.
      // Workday's Apply then Apply Manually), then fill what opens.
      const key = 'pressed:' + tabId
      const n = (await sget(key)) || 0
      if (n >= 2) return
      const pressed = await pressApply(tabId)
      if (!pressed) return
      await sset(key, n + 1)
      badge(tabId, '→', '#2f6fde')
      setTimeout(() => go().then((r) => stepOn(tabId, r, go)).catch(() => {}), 2500) // same page forms; a new page fills on load
    } catch (e) { badge(tabId, '!', '#b42318') }
  }, 1500)
})

// Filled and nothing required missing: press Next / Continue, then fill the next step.
async function stepOn(tabId, res, go) {
  if (res.needs.length || (await sget('submitted:' + tabId))) return
  const opts = await chrome.storage.local.get('autoNext')
  if (opts.autoNext === false) return
  const key = 'next:' + tabId
  const n = (await sget(key)) || 0
  if (n >= MAX_NEXT) return
  await new Promise((r) => setTimeout(r, 1200)) // let you see what was filled
  const pressed = await pressNextStep(tabId).catch(() => '')
  if (!pressed) return
  await sset(key, n + 1)
  badge(tabId, '»', '#2f6fde')
  setTimeout(() => go().then((r) => stepOn(tabId, r, go)).catch(() => {}), 2500) // a new page load fills by itself
}

chrome.tabs.onRemoved.addListener((tabId) => chrome.storage.session.remove(
  ['intent:' + tabId, 'pressed:' + tabId, 'next:' + tabId, 'submitted:' + tabId, 'answers:' + tabId,
    'seen:' + tabId, 'tpend:' + tabId, 'tans:' + tabId]))

async function openNext(tabId, it) {
  const skip = (await sget('queueSkip')) || []
  skip.push(it.job_id)
  await sset('queueSkip', skip.slice(-200))
  const r = await api('/api/apply/next', { hours: it.hours || 24, skip_ids: skip, count: 1 }).catch(() => null)
  const job = r?.jobs?.[0]
  if (!job) { badge(tabId, '30', '#1f8a4c'); return }
  await api('/api/apply/intent', { url: job.link, job_id: job.id, company: job.company, title: job.title, queue: true, tailored: !!it.tailored })
  await chrome.storage.session.remove(['pressed:' + tabId, 'next:' + tabId, 'submitted:' + tabId, 'answers:' + tabId, 'intent:' + tabId])
  chrome.tabs.update(tabId, { url: job.link })
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const tabId = sender.tab?.id
  if (msg?.type === 'jr-learn' && msg.items?.length) {
    // the page's Job Radar card says what was learned
    api('/api/apply/learn', { items: msg.items })
      .then((r) => { if (tabId && (r.added || r.updated)) badge(tabId, '+' + (r.added + r.updated), '#2f6fde'); reply(r) })
      .catch(() => reply(null))
    return true
  }
  if (msg?.type === 'jr-ai-fill') {
    // the questions autofill left empty: the app asks the AI (your answers never leave the app)
    api('/api/apply/ai-fill', { questions: msg.questions || [], company: msg.company || '', title: msg.title || '', page_text: msg.page_text || '', site: msg.site || '' })
      .then((r) => reply(r))
      .catch(() => reply({ answers: [], error: 'Job Radar app is not running' }))
    return true
  }
  if (msg?.type === 'jr-filled' && tabId) badge(tabId, '✓', '#1f8a4c')
  if (msg?.type === 'jr-submit' && tabId) onSubmit(tabId, msg)
  if (msg?.type === 'jr-done' && tabId) onDone(tabId, msg)
  if (msg?.type === 'jr-open-tabs' && Array.isArray(msg.urls) && /^http:\/\/(127\.0\.0\.1|localhost):8000\//.test(sender.url || '')) {
    // from the Job Radar page itself (bridge.js); only http(s) links, at most 10
    msg.urls.filter((u) => /^https?:\/\//.test(u)).slice(0, 10)
      .forEach((url, i) => chrome.tabs.create({ url, active: i === 0 }))
  }
})

async function onSubmit(tabId, msg) {
  const it = await sget('intent:' + tabId)
  if (!it) return
  await sset('submitted:' + tabId, Date.now())
  const prev = (await sget('answers:' + tabId)) || []
  const all = [...prev, ...(msg.answers || [])].slice(-300)
  await sset('answers:' + tabId, all)
  // keep the answers now, in case the thank-you page never shows
  api('/api/apply/submitted', { url: it.url, page_url: msg.page, job_id: it.job_id, company: it.company, title: it.title, answers: msg.answers || [], confirmed: false }).catch(() => {})
  badge(tabId, '…', '#2f6fde')
}

async function onDone(tabId, msg) {
  const it = await sget('intent:' + tabId)
  if (!it || (await sget('done:' + it.url))) return
  await sset('done:' + it.url, 1)
  await api('/api/apply/submitted', { url: it.url, page_url: msg.page, job_id: it.job_id, company: it.company, title: it.title, confirmed: true }).catch(() => {})
  badge(tabId, '✓', '#1f8a4c')
  if (it.queue) setTimeout(() => openNext(tabId, it).catch(() => {}), 2500)
}

// ------------------------------------------------------------ any-site tracking (1.7.0)
const SEEN_MS = 3 * 3600 * 1000 // a job you looked at counts for 3 hours in that tab
const PEND_MS = 10 * 60 * 1000 // after Submit, wait up to 10 minutes for "application sent"

const trackOn = async () => (await chrome.storage.local.get('trackAny')).trackAny !== false
const same = (a, b) => !!(a && b && ((a.url && a.url === b.url) ||
  (a.company && b.company && a.company.toLowerCase() === b.company.toLowerCase())))

function fillBlanks(a, b) {
  const out = { ...a }
  if (!b) return out
  for (const k of ['company', 'title', 'location', 'salary', 'experience', 'work_mode', 'jd', 'posted']) {
    if (!out[k] && b[k]) out[k] = b[k]
  }
  if (k2(b.jd) > k2(out.jd) && same(a, b)) out.jd = b.jd
  return out
}
const k2 = (s) => (s || '').length
// answers from several steps / frames: the latest answer to a question wins
function mergeAnswers(a, b) {
  const m = new Map()
  for (const x of [...(a || []), ...(b || [])]) if (x?.q && x?.a) m.set(x.q, x)
  return [...m.values()].slice(-150)
}

// The job this application is for: the page itself when it clearly shows one job, otherwise
// the job you were looking at in this tab (or in the tab that opened it).
async function pickJob(tabId, current) {
  const seen = await sget('seen:' + tabId)
  const fresh = seen && Date.now() - seen.at < SEEN_MS ? seen.job : null
  if (current?.title && current.score >= 4) return fillBlanks(current, same(current, fresh) ? fresh : null)
  if (fresh) return fillBlanks(fresh, current && same(fresh, current) ? current : null)
  return current?.title && current.score >= 3 ? current : null
}

chrome.tabs.onCreated.addListener(async (tab) => {
  if (!tab.openerTabId) return
  const seen = await sget('seen:' + tab.openerTabId)
  if (seen && Date.now() - seen.at < SEEN_MS) await sset('seen:' + tab.id, seen)
})

async function flushQueue() {
  const q = (await chrome.storage.local.get('trackQueue')).trackQueue || []
  if (!q.length) return
  const left = []
  for (const body of q) {
    try { await api('/api/apply/track', body) } catch (e) { left.push(body) }
  }
  await chrome.storage.local.set({ trackQueue: left.slice(-100) })
}

async function saveTracked(tabId, pend, msg) {
  const job = fillBlanks(pend.job || {}, msg.job && same(pend.job, msg.job) ? msg.job : null)
  if (!job.title && !job.company) return
  const key = 'tsaved:' + (job.url || pend.page)
  if (await sget(key)) return
  await sset(key, Date.now())
  await chrome.storage.session.remove(['tpend:' + tabId, 'tans:' + tabId])
  const body = {
    url: job.url || pend.page, page_url: msg.page || pend.page, company: job.company || '', title: job.title || '',
    location: job.location || '', salary: job.salary || '', experience: job.experience || '',
    work_mode: job.work_mode || '', jd: job.jd || '', site: job.site || '', posted: job.posted || '',
    confirmed: !!msg.confirmed, answers: (pend.answers || []).slice(-150), resume_file: pend.resume_file || '',
  }
  let r = null, queued = false
  try { r = await api('/api/apply/track', body); flushQueue().catch(() => {}) } catch (e) {
    queued = true
    const q = (await chrome.storage.local.get('trackQueue')).trackQueue || []
    q.push(body)
    await chrome.storage.local.set({ trackQueue: q.slice(-100) })
  }
  badge(tabId, queued ? '…' : '✓', queued ? '#d97706' : '#1f8a4c')
  chrome.tabs.sendMessage(tabId, {
    type: 'jr-t-saved', title: body.title, company: body.company, confirmed: body.confirmed, queued,
    app_id: r?.app_id, created: r?.created, before: r?.before, already: r?.already,
    match_pct: r?.match_pct, missing: r?.missing || [],
  }, { frameId: 0 }).catch(() => {})
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const tabId = sender.tab?.id
  if (!tabId || !String(msg?.type || '').startsWith('jr-t-')) return
  ;(async () => {
    if (msg.type === 'jr-t-undo') {
      try { await api('/api/apply/track/undo', { app_id: msg.app_id, created: !!msg.created, before: msg.before || null }); return { ok: true } } catch (e) { return { ok: false } }
    }
    if (!(await trackOn())) return null
    if (await sget('intent:' + tabId)) return null // opened from Job Radar: the autofill flow saves it
    if (msg.type === 'jr-t-seen' && msg.job?.title) {
      await sset('seen:' + tabId, { job: msg.job, at: Date.now() })
      return null
    }
    if (msg.type === 'jr-t-answers') { // a Next / Continue step of a multi-page form
      const prev = await sget('tans:' + tabId)
      const keep = prev && Date.now() - prev.at < PEND_MS ? prev : { answers: [], resume_file: '' }
      await sset('tans:' + tabId, { at: Date.now(), answers: mergeAnswers(keep.answers, msg.answers), resume_file: msg.resume_file || keep.resume_file })
      return null
    }
    if (msg.type === 'jr-t-submit') {
      const job = await pickJob(tabId, msg.job)
      const old = await sget('tpend:' + tabId)
      const steps = await sget('tans:' + tabId)
      const earlier = steps && Date.now() - steps.at < PEND_MS ? steps : { answers: [], resume_file: '' }
      await sset('tpend:' + tabId, {
        job: job || old?.job || null, at: Date.now(), page: msg.page,
        strong: !!msg.strong || !!old?.strong,
        answers: mergeAnswers(mergeAnswers(earlier.answers, old?.answers), msg.answers),
        resume_file: msg.resume_file || old?.resume_file || earlier.resume_file || '',
      })
      return null
    }
    const pend = await sget('tpend:' + tabId)
    const live = pend && Date.now() - pend.at < PEND_MS
    if (msg.type === 'jr-t-state') return live ? { pending: true, strong: !!pend.strong } : { pending: false }
    if (msg.type === 'jr-t-done' && live && pend.job && (msg.confirmed || pend.strong)) await saveTracked(tabId, pend, msg)
    return null
  })().then(reply, () => reply(null))
  return true
})

chrome.runtime.onStartup.addListener(() => { flushQueue().catch(() => {}) })
flushQueue().catch(() => {})
