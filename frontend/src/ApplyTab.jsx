import React, { useEffect, useMemo, useState } from 'react'
import { api, get, post } from './api.js'
import { Field } from './ui.jsx'

function Input({ q, value, suggested, onChange }) {
  const v = value ?? ''
  if (q.kind === 'textarea')
    return <textarea rows={3} value={v} placeholder={suggested || ''} onChange={(e) => onChange(e.target.value)} />
  if (q.kind === 'select')
    return (
      <select value={v || suggested || q.options[0]} onChange={(e) => onChange(e.target.value)}>
        {q.options.map((o) => <option key={o} value={o}>{o || '(leave empty)'}</option>)}
      </select>
    )
  return <input value={v} placeholder={suggested || ''} onChange={(e) => onChange(e.target.value)} />
}

function toB64(file) {
  return new Promise((ok, bad) => {
    const r = new FileReader()
    r.onload = () => ok(String(r.result).split(',')[1])
    r.onerror = bad
    r.readAsDataURL(file)
  })
}

function Resumes() {
  const [list, setList] = useState({ resumes: [], by_company: {} })
  const [name, setName] = useState('')
  const [kw, setKw] = useState('')
  const [file, setFile] = useState(null)
  const [msg, setMsg] = useState('')
  const load = () => get('/api/resumes').then(setList)
  useEffect(() => { load() }, [])
  const add = async (e) => {
    e.preventDefault()
    if (!file) return setMsg('Choose a PDF or Word file first.')
    try {
      await post('/api/resumes', {
        name: name || file.name.replace(/\.\w+$/, ''), filename: file.name,
        data: await toB64(file), keywords: kw.split(',').map((s) => s.trim()).filter(Boolean),
      })
      setName(''); setKw(''); setFile(null); e.target.reset(); setMsg('Added.'); load()
    } catch (err) { setMsg('Could not add: ' + err.message) }
  }
  const patch = (id, body) => api(`/api/resumes/${id}`, { method: 'PATCH', body }).then(load)
  const del = (id) => window.confirm('Delete this resume from Job Radar?') &&
    api(`/api/resumes/${id}`, { method: 'DELETE' }).then(load)
  const usedFor = (id) => Object.entries(list.by_company).filter(([, r]) => r === id).map(([c]) => c)
  return (
    <section className="card">
      <h3>My resumes</h3>
      <p className="hint">
        Keep one resume per kind of role (for example Backend, Frontend, Data). Add keywords for
        each. On a job page the extension suggests the best one: the one you used for that company
        before, else the one whose keywords appear most in the job, else your default.
      </p>
      {list.resumes.length > 0 && (
        <table className="results">
          <thead><tr><th>Name</th><th>File</th><th>Keywords (comma separated)</th><th>Used for</th><th></th></tr></thead>
          <tbody>
            {list.resumes.map((r) => (
              <tr key={r.id}>
                <td>
                  <input defaultValue={r.name} onBlur={(e) => e.target.value !== r.name && patch(r.id, { name: e.target.value })} />
                  {r.default && <div className="hint">default</div>}
                </td>
                <td><a href={`/api/resumes/${r.id}/file`} target="_blank" rel="noreferrer">{r.filename}</a></td>
                <td><input defaultValue={r.keywords.join(', ')} onBlur={(e) => patch(r.id, { keywords: e.target.value.split(',') })} /></td>
                <td className="hint">{usedFor(r.id).join(', ') || '-'}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {!r.default && <button onClick={() => patch(r.id, { default: true })}>Make default</button>}{' '}
                  <button onClick={() => del(r.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <form className="grid" onSubmit={add} style={{ marginTop: 12 }}>
        <Field label="Resume file (PDF or Word, up to 10 MB)">
          <input type="file" accept=".pdf,.doc,.docx" onChange={(e) => setFile(e.target.files[0] || null)} />
        </Field>
        <Field label="Name"><input value={name} placeholder="e.g. Backend Java" onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Keywords" hint="e.g. java, spring, backend, sql">
          <input value={kw} onChange={(e) => setKw(e.target.value)} />
        </Field>
        <div><button className="primary">Add resume</button> <span className="note">{msg}</span></div>
      </form>
    </section>
  )
}

function Bank({ bank, setBank }) {
  const set = (i, k, v) => setBank(bank.map((b, j) => (j === i ? { ...b, [k]: v } : b)))
  return (
    <section className="card">
      <h3>Answer bank (other questions)</h3>
      <p className="hint">
        For any question not covered above. If the question contains one of these words, this
        answer is used. Works for text boxes, dropdowns, radio buttons and checkboxes.
      </p>
      {bank.map((b, i) => (
        <div className="grid" key={i} style={{ marginBottom: 8 }}>
          <Field label="Question words (comma separated)">
            <input value={b.match.join(', ')} onChange={(e) => set(i, 'match', e.target.value.split(',').map((s) => s.trim()))} />
          </Field>
          <Field label="Answer"><input value={b.answer} onChange={(e) => set(i, 'answer', e.target.value)} /></Field>
          <div><button type="button" onClick={() => setBank(bank.filter((_, j) => j !== i))}>Remove</button></div>
        </div>
      ))}
      <button type="button" onClick={() => setBank([...bank, { match: [], answer: '' }])}>+ Add answer</button>
    </section>
  )
}

function ExtensionCard() {
  const [x, setX] = useState(null)
  useEffect(() => { get('/api/apply/extension').then(setX).catch(() => {}) }, [])
  const ok = x?.last_seen && Date.now() - new Date(x.last_seen).getTime() < 7 * 86400000
  const old = ok && x.version && x.version < '1.2.0'
  return (
    <section className="card">
      <h3>How autofill works {x && (ok ? <span className={'pill ' + (old ? 'warn' : 'good')}>{old ? `Extension ${x.version}: press reload on it` : `Extension connected (${x.version || 'ok'})`}</span> : <span className="pill warn">Extension not seen yet</span>)}</h3>
      <ol className="hint" style={{ fontSize: 13 }}>
        <li>Fill this Apply kit once and add your resumes below. It stays on your PC.</li>
        <li>Install the Job Radar extension in Chrome or Edge once: open <code>chrome://extensions</code>, turn on Developer mode, <b>Load unpacked</b>, choose the <code>extension</code> folder. After an update press its reload arrow.</li>
        <li>Press <b>Apply</b> on a job in Job Radar. The page opens and fills by itself, including the next pages of multi-step forms (Workday and others).</li>
        <li>Green outline = filled, orange = please fill yourself. Answers you type yourself are saved to the answer bank below, so they fill next time.</li>
        <li>Consent boxes, captcha, IDs and Submit are always left to you. On other pages, click the icon or press Alt+Shift+F.</li>
      </ol>
    </section>
  )
}

export default function ApplyTab() {
  const [kit, setKit] = useState(null)
  const [answers, setAnswers] = useState({})
  const [bank, setBank] = useState([])
  const [cover, setCover] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => {
    get('/api/apply/kit').then((k) => {
      setKit(k); setAnswers(k.answers); setBank(k.bank); setCover(k.cover_letter)
    })
  }, [])
  const sections = useMemo(() => {
    const out = {}
    ;(kit?.questions || []).forEach((q) => (out[q.section] = out[q.section] || []).push(q))
    return out
  }, [kit])
  if (!kit) return <p>Loading…</p>
  const useSuggestions = () => {
    const next = { ...answers }
    Object.entries(kit.suggested).forEach(([k, v]) => { if (!next[k]) next[k] = v })
    setAnswers(next)
  }
  const save = async (e) => {
    e.preventDefault()
    try {
      const r = await post('/api/apply/kit', { answers, bank, cover_letter: cover })
      setMsg('Saved. The extension uses it from now on.'); setTimeout(() => setMsg(''), 4000)
      return r
    } catch (err) { setMsg('Could not save: ' + err.message) }
  }
  return (
    <div className="profile">
      <ExtensionCard />
      <Resumes />
      <form onSubmit={save}>
        <div className="savebar" style={{ position: 'static', marginBottom: 12 }}>
          <span className="hint">Grey text = suggestion from your profile (used if you leave the box empty).</span>
          <button type="button" onClick={useSuggestions}>Copy all suggestions into the boxes</button>
        </div>
        {Object.entries(sections).map(([name, qs]) => (
          <section className="card" key={name}>
            <h3>{name}</h3>
            <div className="grid">
              {qs.map((q) => (
                <div key={q.id} className={q.kind === 'textarea' ? 'wide' : ''}>
                  <Field label={q.label} hint={q.help}>
                    <Input q={q} value={answers[q.id]} suggested={kit.suggested[q.id]}
                      onChange={(v) => setAnswers({ ...answers, [q.id]: v })} />
                  </Field>
                </div>
              ))}
            </div>
          </section>
        ))}
        <section className="card">
          <h3>Cover letter template</h3>
          <p className="hint">{'{company}'} and {'{title}'} are replaced with the job's company and role.</p>
          <textarea rows={8} style={{ width: '100%' }} value={cover} onChange={(e) => setCover(e.target.value)}
            placeholder={'Dear Hiring Team,\n\nI am applying for the {title} role at {company}. ...'} />
        </section>
        <Bank bank={bank} setBank={setBank} />
        <div className="savebar">
          <span className="note">{msg}</span>
          <button className="primary">Save Apply kit</button>
        </div>
      </form>
    </div>
  )
}
