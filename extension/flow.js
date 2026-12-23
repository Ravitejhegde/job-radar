// Shared steps used by the popup and the keyboard shortcut.
import { pageInfo, fillPage, fillDrafts, clickApply, pressNext, guardPage } from './inject.js'

export const API = 'http://127.0.0.1:8000'

export async function api(path, body, method) {
  const r = await fetch(API + path, {
    method: method || (body ? 'POST' : 'GET'),
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) throw new Error((await r.text()).slice(0, 200) || r.statusText)
  return r.json()
}

export async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  return tab
}

export async function readPage(tabId) {
  const [res] = await chrome.scripting.executeScript({ target: { tabId }, func: pageInfo })
  return res?.result || { company: '', title: '', url: '', text: '' }
}

function toB64(buf) {
  let bin = ''
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000))
  return btoa(bin)
}

async function resumePayload(id) {
  if (!id) return null
  if (String(id).startsWith('tailored:')) { // a resume PDF made for this job from your profile
    const resp = await fetch(`${API}/api/apply/resume.pdf?job_id=${encodeURIComponent(String(id).slice(9))}`)
    if (!resp.ok) return null
    const name = (resp.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'Resume.pdf'
    return { data: toB64(new Uint8Array(await resp.arrayBuffer())), filename: name, mime: 'application/pdf' }
  }
  const meta = await api('/api/resumes')
  const r = meta.resumes.find((x) => x.id === id)
  if (!r) return null
  const resp = await fetch(`${API}/api/resumes/${id}/file`)
  if (!resp.ok) return null
  const buf = new Uint8Array(await resp.arrayBuffer())
  const ext = r.filename.split('.').pop().toLowerCase()
  const mime = ext === 'pdf' ? 'application/pdf' : ext === 'docx'
    ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' : 'application/msword'
  return { data: toB64(buf), filename: r.filename, mime }
}

// Fill every frame of the tab. Returns the merged result.
export async function autofill(tabId, { resumeId, company, title, overwrite, watch, auto }) {
  const data = await api('/api/apply/fill')
  const resume = await resumePayload(resumeId)
  const runs = await chrome.scripting.executeScript({
    target: { tabId, allFrames: true },
    func: fillPage,
    args: [data, { resume, company, title, overwrite: !!overwrite, watch: !!watch, auto: !!auto }],
  })
  const out = { filled: [], needs: [], skipped: [], long: [], resume: '', guessed: [], used: [], suggested: [] }
  for (const r of runs) {
    const x = r.result
    if (!x) continue
    out.filled.push(...x.filled); out.needs.push(...x.needs)
    out.skipped.push(...x.skipped); out.long.push(...x.long)
    out.guessed.push(...(x.guessed || [])); out.used.push(...(x.used || [])); out.suggested.push(...(x.suggested || []))
    out.resume = out.resume || x.resume
    out.aiPending = (out.aiPending || 0) + (x.aiPending || 0)
  }
  if (out.used.length) api('/api/apply/used', { ids: [...new Set(out.used)] }).catch(() => {})
  if (resumeId && company) api('/api/resumes/remember', { company, id: resumeId }).catch(() => {})
  return out
}

export async function draftLong(tabId, questions, info) {
  const d = await api('/api/apply/draft', {
    questions, company: info.company, title: info.title, page_text: info.text,
  })
  const runs = await chrome.scripting.executeScript({
    target: { tabId, allFrames: true }, func: fillDrafts, args: [d.answers || []],
  })
  return runs.reduce((n, r) => n + (r.result || 0), 0)
}

// Press the role page's Apply button (main frame only). Returns the button text or ''.
export async function pressApply(tabId) {
  const [res] = await chrome.scripting.executeScript({ target: { tabId }, func: clickApply })
  return res?.result || ''
}

// Press Next / Continue in whichever frame has it. Returns the button text or ''.
export async function pressNextStep(tabId) {
  const runs = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, func: pressNext })
  return runs.map((r) => r.result).find(Boolean) || ''
}

// Turn on the Submit check, answer copy and thank-you detection on this tab.
export async function guard(tabId, afterSubmit) {
  const data = await api('/api/apply/fill')
  await chrome.scripting.executeScript({
    target: { tabId, allFrames: true }, func: guardPage, args: [data.values || {}, { afterSubmit: !!afterSubmit }],
  })
}
