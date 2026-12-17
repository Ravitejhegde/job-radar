// 1. Alt+Shift+F fills the current page.
// 2. A page you opened with Apply in Job Radar fills by itself when it loads, including the
//    next steps of multi-page forms. Pages you did not open from Job Radar are never touched.
//    If the page shows the role but not its form yet, the Apply button is pressed once first.
// 3. Answers you type on such a page are saved to your answer bank (never IDs or consents).
import { activeTab, readPage, autofill, api, pressApply } from './flow.js'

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
  const it = found?.intent
  if (!it) return
  await chrome.storage.session.set({ ['intent:' + tabId]: it })
  // give single-page apps a moment to draw the form
  const go = () => fillTab(tabId, { company: it.company, title: it.title, resumeId: it.resume_id, watch: true })
  setTimeout(async () => {
    try {
      const res = await go()
      if (res.filled.length > 0) return
      // The role page, not the form: press its Apply button (at most twice per tab, e.g.
      // Workday's Apply then Apply Manually), then fill what opens.
      const key = 'pressed:' + tabId
      const n = (await chrome.storage.session.get(key))[key] || 0
      if (n >= 2) return
      const pressed = await pressApply(tabId)
      if (!pressed) return
      await chrome.storage.session.set({ [key]: n + 1 })
      badge(tabId, '→', '#2f6fde')
      setTimeout(() => go().catch(() => {}), 2500) // same page forms; a new page fills on load
    } catch (e) { badge(tabId, '!', '#b42318') }
  }, 1500)
})

chrome.tabs.onRemoved.addListener((tabId) => chrome.storage.session.remove(['intent:' + tabId, 'pressed:' + tabId]))

chrome.runtime.onMessage.addListener((msg, sender) => {
  const tabId = sender.tab?.id
  if (msg?.type === 'jr-learn' && msg.items?.length) {
    api('/api/apply/learn', { items: msg.items })
      .then((r) => { if (tabId && (r.added || r.updated)) badge(tabId, '+' + (r.added + r.updated), '#2f6fde') })
      .catch(() => {})
  }
  if (msg?.type === 'jr-filled' && tabId) badge(tabId, '✓', '#1f8a4c')
})
