// Alt+Shift+F: fill the current page with the suggested resume, no popup needed.
import { activeTab, readPage, autofill, api } from './flow.js'

chrome.commands.onCommand.addListener(async (command) => {
  if (command !== 'autofill') return
  const tab = await activeTab()
  if (!tab?.id) return
  try {
    const info = await readPage(tab.id)
    const s = await api('/api/resumes/suggest', { company: info.company, text: info.text })
    const res = await autofill(tab.id, {
      resumeId: s.resume?.id, company: info.company, title: info.title, overwrite: false,
    })
    chrome.action.setBadgeBackgroundColor({ color: '#1f8a4c', tabId: tab.id })
    chrome.action.setBadgeText({ text: String(res.filled.length), tabId: tab.id })
  } catch (e) {
    chrome.action.setBadgeBackgroundColor({ color: '#b42318', tabId: tab.id })
    chrome.action.setBadgeText({ text: '!', tabId: tab.id })
  }
})
