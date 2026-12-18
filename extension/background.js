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
import { activeTab, readPage, autofill, api, pressApply, pressNextStep, guard } from './flow.js'

const MAX_NEXT = 10
const sget = async (k) => (await chrome.storage.session.get(k))[k]
const sset = (k, v) => chrome.storage.session.set({ [k]: v })

const VERSION = chrome.runtime.getManifest().version

function badge(tabId, text, color) {
  chrome.action.setBadgeBackgroundColor({ color, tabId })
  chrome.action.setBadgeText({ text, tabId })
}

async function fillTab(tabId, { company, title, resumeId, watch }) {
  let info = { company: '', title: '', text: '' }
  try { info = await readPage(tabId) } catch (e) { /* page not readable */ }
  company = company || info.company
  title = title || info.title
  if (!resumeId) {
    const s = await api('/api/resumes/suggest', { company, text: info.text }).catch(() => ({}))
    resumeId = s.resume?.id
  }
  const res = await autofill(tabId, { resumeId, company, title, overwrite: false, watch })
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
  const go = () => fillTab(tabId, { company: it.company, title: it.title, resumeId: it.resume_id, watch: true })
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
  ['intent:' + tabId, 'pressed:' + tabId, 'next:' + tabId, 'submitted:' + tabId, 'answers:' + tabId]))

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

chrome.runtime.onMessage.addListener((msg, sender) => {
  const tabId = sender.tab?.id
  if (msg?.type === 'jr-learn' && msg.items?.length) {
    api('/api/apply/learn', { items: msg.items })
      .then((r) => { if (tabId && (r.added || r.updated)) badge(tabId, '+' + (r.added + r.updated), '#2f6fde') })
      .catch(() => {})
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
