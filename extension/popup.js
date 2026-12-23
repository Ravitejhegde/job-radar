import { api, activeTab, readPage, autofill, draftLong } from './flow.js'

const $ = (id) => document.getElementById(id)
let tab, info, last, intent
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

async function init() {
  tab = await activeTab()
  let fill
  try { fill = await api('/api/apply/fill') } catch (e) { $('offline').hidden = false; return }
  $('main').hidden = false
  $('ai').textContent = fill.ai ? 'AI on' : 'AI off'
  if (fill.ai) $('ai').classList.add('on')
  try { info = await readPage(tab.id) } catch (e) {
    info = { company: '', title: '', url: tab.url || '', text: '' }
    $('result').innerHTML = '<span class="err">This page cannot be filled (browser page or blocked site).</span>'
  }
  intent = (await chrome.storage.session.get('intent:' + tab.id))['intent:' + tab.id]
  $('company').value = intent?.company || info.company
  $('title').value = intent?.title || info.title
  const list = await api('/api/resumes')
  const sel = $('resume')
  sel.innerHTML = '<option value="">No resume</option>' + list.resumes
    .map((r) => `<option value="${esc(r.id)}">${esc(r.name)}${r.default ? ' (default)' : ''}</option>`).join('')
  if (!list.resumes.length) $('why').textContent = 'No resumes yet: add them in the Apply kit tab of the app.'
  else {
    const s = await api('/api/resumes/suggest', { company: info.company, text: info.text })
    if (s.resume) { sel.value = s.resume.id; $('why').textContent = `Suggested: ${s.why}` }
  }
  if (intent) {
    if (intent.resume_id) sel.value = intent.resume_id
    $('why').textContent = 'Opened from Job Radar: this page was filled by itself. Check it, then Submit.'
  }
}

$('fill').onclick = async () => {
  $('fill').disabled = true
  $('result').textContent = 'Filling...'
  try {
    info.company = $('company').value.trim(); info.title = $('title').value.trim()
    last = await autofill(tab.id, {
      resumeId: $('resume').value, company: info.company, title: info.title, overwrite: $('overwrite').checked, watch: true,
    })
    const needs = [...new Set(last.needs)].filter(Boolean)
    $('result').innerHTML =
      `<div class="ok">Filled ${last.filled.length} fields${last.resume ? ' + attached ' + esc(last.resume) : ''}.</div>` +
      (last.guessed.length ? `<div>Please check (blue, guessed from similar wording):</div><ul>${[...new Set(last.guessed)].map((n) => `<li>${esc(n)}</li>`).join('')}</ul>` : '') +
      (last.aiPending ? `<div>AI is answering ${last.aiPending} more question(s) on the page (purple when done): read and edit them.</div>` : '') +
      (last.suggested?.length ? `<div>Suggested, not filled (press Use on the Job Radar card on the page):</div><ul>${last.suggested.map((n) => `<li>${esc(n.label)}: ${esc(n.want)}</li>`).join('')}</ul>` : '') +
      (needs.length ? `<div>Please fill yourself (orange):</div><ul>${needs.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>` : '') +
      (last.skipped.length ? `<div class="muted">Left for you on purpose: ${last.skipped.length} consent/declaration items.</div>` : '')
    $('draft').hidden = !last.long.length
  } catch (e) {
    $('result').innerHTML = `<span class="err">${esc(e.message)}</span>`
  } finally { $('fill').disabled = false }
}

$('draft').onclick = async () => {
  $('draft').disabled = true; $('draft').textContent = 'Drafting...'
  try {
    const n = await draftLong(tab.id, [...new Set(last.long)].slice(0, 8), info)
    $('draft').textContent = `Drafted ${n} answers (blue). Edit them before submitting.`
  } catch (e) {
    $('draft').textContent = 'AI draft failed: ' + e.message.slice(0, 80)
  }
}

$('applied').onclick = async () => {
  try {
    let job = null
    try { // the job as the page shows it (read by tracker.js on this tab)
      const [r] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => (window.__jrExtract ? window.__jrExtract() : null) })
      job = r?.result
    } catch (e) { /* not readable */ }
    const company = $('company').value.trim() || job?.company || ''
    const title = $('title').value.trim() || job?.title || ''
    if (job && !intent) {
      const r = await api('/api/apply/track', { ...job, company, title, url: job.url || tab.url, page_url: tab.url, confirmed: true })
      $('applied').textContent = r.already ? 'Already in My applications ✓' : 'Saved in My applications ✓'
      return
    }
    await api('/api/status', {
      url: intent?.url || info.url || tab.url, company, title,
      status: 'applied', job_id: intent?.job_id || null, resume: $('resume').value ? $('resume').selectedOptions[0]?.text : '',
      note: 'Applied on ' + new URL(tab.url).hostname,
    })
    $('applied').textContent = 'Saved in My applications ✓'
  } catch (e) { $('applied').textContent = 'Could not save: ' + e.message.slice(0, 80) }
}

init()

// "Press Next for me" (on by default); Submit is always yours.
const autoNextBox = document.getElementById('autonext')
chrome.storage.local.get('autoNext').then((o) => { autoNextBox.checked = o.autoNext !== false })
autoNextBox.addEventListener('change', () => chrome.storage.local.set({ autoNext: autoNextBox.checked }))

// Any-site tracking (on by default): tracker.js saves jobs you submit on any job site.
const trackBox = document.getElementById('trackany')
chrome.storage.local.get('trackAny').then((o) => { trackBox.checked = o.trackAny !== false })
trackBox.addEventListener('change', () => chrome.storage.local.set({ trackAny: trackBox.checked }))
