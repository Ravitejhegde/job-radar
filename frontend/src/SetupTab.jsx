import React, { useEffect, useState } from 'react'
import { get, post } from './api.js'
import { Field } from './ui.jsx'

export default function SetupTab({ onChanged }) {
  const [st, setSt] = useState(null)
  const [test, setTest] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = () => get('/api/ai/status').then(setSt)
  useEffect(() => { load() }, [])
  const run = async () => {
    setBusy(true); setTest(null)
    try { setTest(await post('/api/ai/test')) } catch (e) { setTest({ ok: false, message: e.message }) }
    setBusy(false); load(); onChanged && onChanged()
  }
  if (!st) return <p>Loading…</p>
  return (
    <div className="profile">
      <section className="card">
        <h3>AI (OpenRouter) status</h3>
        <p style={{ fontSize: 15 }}>
          {st.key_found
            ? <span className="note">✓ Key found: {st.key_hint}</span>
            : <span className="error">✗ No key found</span>}
        </p>
        <table className="results" style={{ maxWidth: 900 }}>
          <tbody>
            <tr><td>App folder</td><td><code>{st.root}</code></td></tr>
            <tr><td>File read</td><td><code>{st.file || '(none)'}</code> {st.encoding && <span className="hint">({st.encoding})</span>}</td></tr>
            <tr><td>Settings found in it</td><td>{st.names.join(', ') || '(none)'}</td></tr>
            <tr><td>Models tried in order</td><td>{st.models.join(', ')}</td></tr>
          </tbody>
        </table>
        {st.problems.length > 0 && (
          <>
            <h4>What to fix</h4>
            <ul>{st.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          </>
        )}
        <KeyForm current={st.model_setting} onSaved={() => { load(); onChanged && onChanged() }} />
        <p>
          <button className="primary" onClick={run} disabled={busy || !st.key_found}>
            {busy ? 'Testing… (up to a minute)' : 'Test AI now'}
          </button>{' '}
          <button onClick={load}>Read .env again</button>
        </p>
        {test && (
          <div className={test.ok ? 'note' : 'error'}>
            {test.message}
            {test.key && (
              <div className="hint">
                Free requests left today: {test.key.free_left_today ?? '?'} / {test.key.free_limit ?? '?'}
                {test.key.limit_remaining != null && <> · credit left: {test.key.limit_remaining}</>}
              </div>
            )}
          </div>
        )}
      </section>
      <SourceKeys />
      <ScheduleCard />
      <DataCard />
      <section className="card">
        <h3>Or add the key by hand (ಕೀ ಸೇರಿಸುವುದು ಹೇಗೆ)</h3>
        <ol style={{ fontSize: 13, lineHeight: 1.7 }}>
          <li>Open <code>{st.root}</code> in File Explorer. Turn on View → Show → File name extensions.</li>
          <li>The file must be named exactly <code>.env</code> (not <code>.env.txt</code>) and be in that folder.</li>
          <li>Open it with Notepad and put this on one line, no spaces, no quotes:
            <pre>OPENROUTER_API_KEY=sk-or-v1-your-key</pre></li>
          <li>Save, then press <b>Read .env again</b> and <b>Test AI now</b>. No restart needed.</li>
          <li>ಕನ್ನಡ: ಫೈಲ್ ಹೆಸರು <code>.env</code> ಆಗಿರಬೇಕು. ಒಂದೇ ಸಾಲು, ಸ್ಪೇಸ್ ಅಥವಾ quotes ಇಲ್ಲದೆ. ಉಳಿಸಿ, ನಂತರ ಮೇಲಿನ ಎರಡು ಬಟನ್ ಒತ್ತಿ.</li>
        </ol>
        {st.checked && (
          <details>
            <summary className="hint">Places checked</summary>
            <ul className="hint">{st.checked.map((c) => <li key={c.path}>{c.exists ? '✓' : '·'} {c.path}</li>)}</ul>
          </details>
        )}
      </section>
    </div>
  )
}

function KeyForm({ current, onSaved }) {
  const [key, setKey] = useState('')
  const [models, setModels] = useState(current || '')
  const [msg, setMsg] = useState('')
  const save = async (e) => {
    e.preventDefault()
    try {
      const r = await post('/api/ai/key', { key, models })
      setKey(''); setMsg('Saved in ' + r.file + '. It is kept when you update the app.'); onSaved()
    } catch (err) { setMsg(err.message) }
  }
  return (
    <form className="grid" onSubmit={save} style={{ margin: '12px 0' }}>
      <Field label="Paste your OpenRouter key here" hint="Saved only on this PC. Starts with sk-or-">
        <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="sk-or-v1-…" />
      </Field>
      <Field label="Models (optional, comma separated)" hint="Empty = free defaults. Yours are tried first.">
        <input value={models} onChange={(e) => setModels(e.target.value)} placeholder="openai/gpt-oss-120b:free" />
      </Field>
      <div><button className="primary" disabled={!key.trim()}>Save key</button> <span className="note">{msg}</span></div>
    </form>
  )
}

const SOURCE_KEYS = [
  ['BRAVE_API_KEY', 'Brave Search API key', 'Finds fresher jobs on company ATS sites posted today. Free monthly credit at api-dashboard.search.brave.com (set a usage limit of $5).'],
  ['RAPIDAPI_KEY', 'RapidAPI key (JSearch)', 'Google for Jobs results. Free plan: 200 a month.'],
  ['ADZUNA_APP_ID', 'Adzuna app id', 'Free at developer.adzuna.com'],
  ['ADZUNA_APP_KEY', 'Adzuna app key', ''],
  ['GMAIL_ADDRESS', 'Gmail address for job alerts', 'Alerts from LinkedIn, Naukri, Indeed, Foundit, Internshala and others are read from here.'],
  ['GMAIL_APP_PASSWORD', 'Gmail app password', 'myaccount.google.com → Security → App passwords (needs 2-step verification).'],
]

function SourceKeys() {
  const [st, setSt] = useState(null)
  const [vals, setVals] = useState({})
  const [msg, setMsg] = useState('')
  const load = () => get('/api/sources/keys').then(setSt).catch(() => {})
  useEffect(() => { load() }, [])
  const save = async (e) => {
    e.preventDefault()
    const values = Object.fromEntries(Object.entries(vals).filter(([, v]) => v.trim()))
    try { const r = await post('/api/sources/keys', { values }); setVals({}); setMsg('Saved in ' + r.file + '. Used from the next search.'); load() } catch (err) { setMsg(err.message) }
  }
  if (!st) return null
  return (
    <section className="card">
      <h3>Optional extra sources (only if you ever sign up; Job Radar works fine without them)</h3>
      <p className="sub">Keys are saved only on this PC, in your data folder. Used today: Brave {st.used_today.brave}, JSearch {st.used_today.jsearch}, Adzuna {st.used_today.adzuna}.</p>
      <form className="grid" onSubmit={save}>
        {SOURCE_KEYS.map(([k, label, hint]) => (
          <Field key={k} label={<>{label} {st.keys[k]?.set ? <span className="pill good">set {st.keys[k].hint}</span> : <span className="pill neutral">not set</span>}</>} hint={hint}>
            <input type={/PASSWORD|KEY/.test(k) ? 'password' : 'text'} autoComplete="off" value={vals[k] || ''} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} placeholder={st.keys[k]?.set ? 'Leave empty to keep' : ''} />
          </Field>
        ))}
        <div><button className="primary" disabled={!Object.values(vals).some((v) => v.trim())}>Save</button> <span className="note">{msg}</span></div>
      </form>
    </section>
  )
}

function DataCard() {
  const [d, setD] = useState(null)
  const [msg, setMsg] = useState('')
  const [dir, setDir] = useState('')
  const load = () => get('/api/data').then((x) => { setD(x); setDir(x.settings.backup_copy_dir || '') })
  useEffect(() => { load() }, [])
  if (!d) return null
  const act = async (fn, ok) => { try { await fn(); setMsg(ok); load() } catch (e) { setMsg(e.message) } }
  const upload = (e) => {
    const f = e.target.files[0]
    if (!f) return
    const r = new FileReader()
    r.onload = () => act(() => post('/api/data/upload', { filename: f.name, data: String(r.result).split(',')[1] }),
      'Uploaded. Press Restore on it below.')
    r.readAsDataURL(f)
  }
  const when = (t) => (t ? new Date(t).toLocaleString() : 'never')
  return (
    <section className="card">
      <h3>Your data and backups</h3>
      <p>
        Everything you save (profile, Apply kit, resumes, applications, jobs, AI key) lives in
        <br /><code>{d.home}</code><br />
        outside the app folder, so installing a new version never touches it. A backup is made
        automatically every day (the last 30 are kept). The AI key is never put in backups.
      </p>
      {d.imported_from && <p className="hint">Your earlier data was copied in from {d.imported_from}.</p>}
      <p>Last backup: <b>{when(d.last_backup)}</b></p>
      <p>
        <button className="primary" onClick={() => act(() => post('/api/data/backup'), 'Backup made.')}>Back up now</button>{' '}
        <button onClick={() => act(() => post('/api/data/open'), 'Opened in File Explorer.')}>Open folder</button>{' '}
        <label className="btnlike">Upload a backup zip <input type="file" accept=".zip" hidden onChange={upload} /></label>{' '}
        <span className="note">{msg}</span>
      </p>
      <div className="grid">
        <Field label="Also copy each backup to this folder (optional)" hint="e.g. C:\Users\you\OneDrive\JobRadar backups">
          <input value={dir} onChange={(e) => setDir(e.target.value)} />
        </Field>
        <div><button onClick={() => act(() => post('/api/settings', { backup_copy_dir: dir }), 'Saved.')}>Save folder</button></div>
      </div>
      {d.backups.length > 0 && (
        <details style={{ marginTop: 10 }}>
          <summary>Backups ({d.backups.length})</summary>
          <table className="results">
            <thead><tr><th>Backup</th><th>Size</th><th></th></tr></thead>
            <tbody>
              {d.backups.map((b) => (
                <tr key={b.name}>
                  <td>{b.name}</td><td>{Math.round(b.size / 1024)} KB</td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    <a href={`/api/data/backups/${b.name}`}>Download</a>{' '}
                    <button onClick={() => window.confirm('Restore this backup? Your current data is backed up first.') &&
                      act(() => post('/api/data/restore', { name: b.name }), 'Restored. Reload the page.')}>Restore</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  )
}

function ScheduleCard() {
  const [d, setD] = useState(null)
  const [msg, setMsg] = useState('')
  const load = () => get('/api/data').then((x) => setD(x.settings))
  useEffect(() => { load() }, [])
  if (!d) return null
  const save = async (changes) => {
    try { await post('/api/settings', changes); setMsg('Saved.'); load() } catch (e) { setMsg(e.message) }
  }
  const perm = 'Notification' in window ? Notification.permission : 'unsupported'
  return (
    <section className="card">
      <h3>Automatic job search</h3>
      <p className="hint">While Job Radar is open (even minimised), it looks for new jobs on its own.</p>
      <div className="grid">
        <Field label="Search private jobs every">
          <select value={d.fetch_every_minutes} onChange={(e) => save({ fetch_every_minutes: Number(e.target.value) })}>
            {[[0, 'Off'], [30, '30 minutes'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours']].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="Check government sites every">
          <select value={d.govt_every_hours} onChange={(e) => save({ govt_every_hours: Number(e.target.value) })}>
            {[[0, 'Off'], [6, '6 hours'], [12, '12 hours'], [24, '1 day']].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="AI on application forms">
          <select value={d.apply_ai === false ? 'off' : 'on'} onChange={(e) => save({ apply_ai: e.target.value === 'on' })}>
            <option value="on">On: AI answers what autofill could not (purple, for you to check)</option>
            <option value="off">Off: only your kit and learned answers</option>
          </select>
        </Field>
        <Field label="Windows notifications for new jobs">
          {perm === 'granted' ? <span className="note">On</span>
            : perm === 'denied' ? <span className="hint">Blocked in the browser settings for this site</span>
            : <button onClick={() => Notification.requestPermission().then(() => setMsg('Done.'))}>Allow notifications</button>}
        </Field>
      </div>
      <span className="note">{msg}</span>
    </section>
  )
}
