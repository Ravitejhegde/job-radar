import React, { useEffect, useMemo, useState } from 'react'
import { api, del, get, patch, post } from './api.js'
import { Field, useOnEvent } from './ui.jsx'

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

const SRC = { typed: ['Typed by you', 'info'], corrected: ['Your correction', 'warn'], picked: ['Picked in a dropdown', 'info'], kept: ['AI answer you sent', 'info'], manual: ['Added here', 'neutral'] }

function LearnedAnswers() {
  const [rows, setRows] = useState(null)
  const [q, setQ] = useState('')
  const [src, setSrc] = useState('')
  const [edit, setEdit] = useState(null)
  const [add, setAdd] = useState({ match: '', answer: '', site: '' })
  const load = () => get('/api/apply/learned').then((r) => setRows(r.rows))
  useEffect(() => { load() }, [])
  useOnEvent((ev) => { if (ev.type === 'learned') load() }, [])
  if (!rows) return null
  const shown = rows.filter((r) => (!src || r.source === src) && (!q || `${r.match.join(' ')} ${r.answer} ${r.site}`.toLowerCase().includes(q.toLowerCase())))
  const save = async () => {
    await patch(`/api/apply/learned/${edit.id}`, { answer: edit.answer, match: edit.match.split(',').map((x) => x.trim()), site: edit.site })
    setEdit(null); load()
  }
  const remove = async (r) => { await del(`/api/apply/learned/${r.id}`); load() }
  const addOne = async () => {
    await post('/api/apply/learned', { match: add.match.split(',').map((x) => x.trim()), answer: add.answer, site: add.site })
    setAdd({ match: '', answer: '', site: '' }); load()
  }
  return (
    <section className="card learned">
      <h3>Learned answers ({rows.length})</h3>
      <p className="hint">
        Answers the extension learned from forms: what you typed, what you corrected (kept for that site only), what you picked in dropdowns, and AI answers you sent without changing them.
        It fills them next time. When a form words a question differently, it guesses from similar wording and marks the field <b style={{ color: '#2f6fde' }}>blue</b> for you to check.
        IDs, bank details, passwords and consent boxes are never learned.
      </p>
      <div className="toolbar">
        <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search question, answer or site" />
        <select value={src} onChange={(e) => setSrc(e.target.value)}>
          <option value="">All</option>
          {Object.entries(SRC).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </div>
      <table className="results small">
        <thead><tr><th>Question</th><th>Answer</th><th>Where</th><th>From</th><th>Used</th><th /></tr></thead>
        <tbody>
          {shown.map((r) => edit?.id === r.id ? (
            <tr key={r.id}>
              <td><input value={edit.match} onChange={(e) => setEdit({ ...edit, match: e.target.value })} /></td>
              <td><input value={edit.answer} onChange={(e) => setEdit({ ...edit, answer: e.target.value })} /></td>
              <td><input value={edit.site} placeholder="every site" onChange={(e) => setEdit({ ...edit, site: e.target.value })} /></td>
              <td colSpan={2} />
              <td style={{ whiteSpace: 'nowrap' }}><button type="button" className="primary" onClick={save}>Save</button><button type="button" onClick={() => setEdit(null)}>Cancel</button></td>
            </tr>
          ) : (
            <tr key={r.id}>
              <td>{r.match.join(', ')}</td>
              <td><b>{r.answer.length > 120 ? r.answer.slice(0, 120) + '…' : r.answer}</b></td>
              <td>{r.site || <span className="muted">every site</span>}</td>
              <td><span className={'pill ' + (SRC[r.source]?.[1] || 'neutral')}>{SRC[r.source]?.[0] || r.source}</span></td>
              <td>{r.uses ? `${r.uses}×` : '-'}</td>
              <td style={{ whiteSpace: 'nowrap' }}>
                <button type="button" className="ghost" onClick={() => setEdit({ id: r.id, match: r.match.join(', '), answer: r.answer, site: r.site })}>Edit</button>
                <button type="button" className="ghost danger" onClick={() => remove(r)}>Delete</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="grid add-learned">
        <Field label="Question words (comma separated)"><input value={add.match} onChange={(e) => setAdd({ ...add, match: e.target.value })} placeholder="e.g. preferred shift" /></Field>
        <Field label="Answer"><input value={add.answer} onChange={(e) => setAdd({ ...add, answer: e.target.value })} /></Field>
        <Field label="Only on this site (optional)"><input value={add.site} onChange={(e) => setAdd({ ...add, site: e.target.value })} placeholder="e.g. adaglobal.darwinbox.com" /></Field>
        <div><button type="button" disabled={!add.match || !add.answer} onClick={addOne}>+ Add answer</button></div>
      </div>
    </section>
  )
}

function ExtensionCard() {
  const [x, setX] = useState(null)
  useEffect(() => { get('/api/apply/extension').then(setX).catch(() => {}) }, [])
  const ok = x?.last_seen && Date.now() - new Date(x.last_seen).getTime() < 7 * 86400000
  const old = ok && x.version && x.version < '1.4.0'
  return (
    <section className="card">
      <h3>How autofill works {x && (ok ? <span className={'pill ' + (old ? 'warn' : 'good')}>{old ? `Extension ${x.version}: press reload on it` : `Extension connected (${x.version || 'ok'})`}</span> : <span className="pill warn">Extension not seen yet</span>)}</h3>
      <ol className="hint" style={{ fontSize: 13 }}>
        <li>Fill this Apply kit once and add your resumes below. It stays on your PC.</li>
        <li>Install the Job Radar extension in Chrome or Edge once: open <code>chrome://extensions</code>, turn on Developer mode, <b>Load unpacked</b>, choose the <code>extension</code> folder. After an update press its reload arrow.</li>
        <li>Press <b>Apply</b> on a job in Job Radar. The page opens and fills by itself, including the next pages of multi-step forms (Workday and others).</li>
        <li>Green outline = filled, blue dashed = guessed (please check), orange = please fill yourself. What you type, correct or pick is learned (see Learned answers below), so it fills next time.</li>
        <li>Consent boxes, captcha, IDs and Submit are always left to you. On other pages, click the icon or press Alt+Shift+F.</li>
      </ol>
    </section>
  )
}

export default function ApplyTab() {
  const [kit, setKit] = useState(null)
  const [answers, setAnswers] = useState({})
  const [cover, setCover] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => {
    get('/api/apply/kit').then((k) => {
      setKit(k); setAnswers(k.answers); setCover(k.cover_letter)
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
      const r = await post('/api/apply/kit', { answers, cover_letter: cover })
      setMsg('Saved. The extension uses it from now on.'); setTimeout(() => setMsg(''), 4000)
      return r
    } catch (err) { setMsg('Could not save: ' + err.message) }
  }
  return (
    <div className="profile">
      <ExtensionCard />
      <Resumes />
      <LearnedAnswers />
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
        <div className="savebar">
          <span className="note">{msg}</span>
          <button className="primary">Save Apply kit</button>
        </div>
      </form>
    </div>
  )
}
