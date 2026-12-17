import React, { useEffect, useMemo, useState } from 'react'
import { get, post } from './api.js'
import { Chips, Field } from './ui.jsx'

function Input({ q, value, onChange }) {
  if (q.kind === 'textarea')
    return <textarea rows={q.id === 'resume_text' ? 8 : 3} value={value || ''} onChange={(e) => onChange(e.target.value)} />
  if (q.kind === 'select')
    return (
      <select value={value || q.options[0]} onChange={(e) => onChange(e.target.value)}>
        {q.options.map((o) => <option key={o}>{o}</option>)}
      </select>
    )
  if (q.kind === 'multiselect')
    return <Chips options={q.options} value={Array.isArray(value) ? value : []} onChange={onChange} />
  return (
    <input
      type={q.id === 'dob' ? 'date' : 'text'}
      inputMode={q.kind === 'number' ? 'decimal' : undefined}
      value={value || ''}
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

export default function ProfileTab({ meta, onSaved }) {
  const [answers, setAnswers] = useState({})
  const [profile, setProfile] = useState(null)
  const [useAi, setUseAi] = useState(meta.ai)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  useEffect(() => {
    get('/api/profile').then((p) => {
      if (p) {
        setProfile(p)
        setAnswers(p.answers || {})
      }
    })
  }, [])
  const sections = useMemo(() => {
    const out = {}
    meta.questions.forEach((q) => (out[q.section] = out[q.section] || []).push(q))
    return out
  }, [meta])
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setNote('')
    try {
      const r = await post('/api/profile', { answers, use_ai: useAi })
      setProfile(r.profile)
      setNote(r.note)
      onSaved && onSaved()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (err) {
      setNote('Could not save: ' + err.message)
    }
    setBusy(false)
  }
  const car = profile && profile.career
  return (
    <div className="profile">
      {car && (
        <section className="card summary">
          <h2>{car.headline || 'Your profile'}</h2>
          {note && <p className="note">{note}</p>}
          {car.summary && <p>{car.summary}</p>}
          <div className="cols3">
            <div><h4>Skills</h4><div className="tags">{allSkills(car).map((s) => <span key={s}>{s}</span>)}</div></div>
            <div><h4>Target roles</h4><div className="tags">{car.target_roles.map((s) => <span key={s}>{s}</span>)}</div></div>
            <div><h4>Searches</h4><div className="tags">{car.search_queries.map((s) => <span key={s}>{s}</span>)}</div></div>
          </div>
          {car.gaps && car.gaps.length > 0 && <p className="hint">Worth learning for these roles: {car.gaps.join(', ')}</p>}
          <p className="hint">Saved on your PC in data/my_profile.json ({profile.built_with}).</p>
        </section>
      )}
      <form onSubmit={save}>
        <p className="hint">
          🔒 answers stay on your PC only. Other answers may go to the AI (OpenRouter) to build your
          profile; your name, email, phone, date of birth and category never do.
        </p>
        {Object.entries(sections).map(([name, qs]) => (
          <section className="card" key={name}>
            <h3>{name}</h3>
            <div className="grid">
              {qs.map((q) => (
                <div key={q.id} className={q.kind === 'textarea' || q.kind === 'multiselect' ? 'wide' : ''}>
                  <Field label={q.label + (q.private ? ' 🔒' : '')} hint={q.help}>
                    <Input q={q} value={answers[q.id]} onChange={(v) => setAnswers({ ...answers, [q.id]: v })} />
                  </Field>
                </div>
              ))}
            </div>
          </section>
        ))}
        <div className="savebar">
          <label className="check">
            <input type="checkbox" checked={useAi} disabled={!meta.ai} onChange={(e) => setUseAi(e.target.checked)} />
            Use AI to understand my answers {meta.ai ? '' : '(add OPENROUTER_API_KEY to .env)'}
          </label>
          <button className="primary" disabled={busy}>{busy ? 'Building your profile…' : 'Save my profile'}</button>
        </div>
      </form>
    </div>
  )
}

function allSkills(car) {
  const s = car.skills || {}
  const seen = new Map()
  ;['languages', 'frameworks', 'databases', 'tools', 'cloud', 'other'].forEach((k) =>
    (s[k] || []).forEach((x) => seen.has(x.toLowerCase()) || seen.set(x.toLowerCase(), x)),
  )
  return [...seen.values()]
}
