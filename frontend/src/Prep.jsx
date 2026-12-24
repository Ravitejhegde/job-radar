import React, { useCallback, useEffect, useState } from 'react'
import { Building2, CalendarCheck, Check, ExternalLink, FolderGit2, Lightbulb, ListChecks, MessagesSquare, UserRound } from 'lucide-react'
import { get, post } from './api.js'
import { PageHeader, useOnEvent, usePersist } from './ui.jsx'

const STATE = { yours: ['On your resume', 'good'], missing: ['Job asks, not on your resume', 'bad'], basics: ['Basics', 'neutral'] }

// One question: read it, answer aloud, then open the points. Tick it when it comes easily.
function Question({ x, onTick, onNote, empty }) {
  const [open, setOpen] = useState(false)
  const [note, setNote] = useState(x.note)
  return (
    <li className={'prep-q' + (x.done ? ' done' : '')}>
      <button className="tick" role="checkbox" aria-checked={x.done} aria-label={`Ready: ${x.q}`} onClick={() => onTick(x)}>{x.done && <Check size={14} />}</button>
      <div className="prep-q-body">
        <button className="link-btn prep-q-text" aria-expanded={open} onClick={() => setOpen(!open)}>{x.q}</button>
        {open && (
          <div className="prep-a">
            {x.a ? <p>{x.a}</p> : empty ? <p className="muted">{empty}</p> : null}
            <textarea rows={2} aria-label="Your notes" placeholder="Your own words" value={note} onChange={(e) => setNote(e.target.value)} onBlur={() => { if (note !== x.note) onNote(x, note) }} />
          </div>
        )}
        {!open && x.note && <div className="muted small clip">{x.note}</div>}
      </div>
    </li>
  )
}

function Page({ id }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [notes, setNotes] = useState('')
  const load = useCallback(() => get(`/api/prep/${id}`).then((x) => { setD(x); setNotes(x.notes); setErr('') }).catch((e) => setErr(e.message)), [id])
  useEffect(() => { setD(null); load() }, [load])
  if (err) return <p className="error">{err}</p>
  if (!d) return <div className="skeleton" />
  const change = (qid, upd) => {
    const f = (x) => (x.id === qid ? { ...x, ...upd } : x)
    const next = { ...d, hr: d.hr.map(f), skills: d.skills.map((s) => ({ ...s, questions: s.questions.map(f) })), projects: d.projects.map((p) => ({ ...p, questions: p.questions.map(f) })) }
    const all = new Map([...next.hr, ...next.skills.flatMap((s) => s.questions), ...next.projects.flatMap((p) => p.questions)].map((x) => [x.id, x.done]))
    next.done = [...all.values()].filter(Boolean).length
    setD(next)
    post(`/api/prep/${id}`, { item: qid, ...upd }).catch((e) => setErr(e.message))
  }
  const tick = (x) => change(x.id, { done: !x.done })
  const note = (x, text) => change(x.id, { note: text })
  const a = d.app
  return (
    <div className="prep-page">
      <div className="card">
        <div className="skills-head">
          <div><h2 className="prep-title">{a.title || 'Role not read'}</h2><div className="sub">{[a.company, a.location, a.label].filter(Boolean).join(' · ')}</div></div>
          <div className="match" title="Questions you ticked"><div className="match-track"><div style={{ width: `${(100 * d.done) / Math.max(1, d.total)}%` }} /></div><b>{d.done}</b><span className="muted small">of {d.total} ready</span></div>
        </div>
        {a.next_action && <p><CalendarCheck size={15} /> <b>{a.next_action}</b> {a.next_action_note}</p>}
        {d.emails.map((m, i) => (
          <div key={i} className="prep-mail">
            <span className="pill info">{m.label}</span> <a href={m.open_url} target="_blank" rel="noreferrer">{m.subject}</a>
            {m.when_text && <b> · {m.when_text}</b>}
            <div className="muted small">{m.ai_action || m.ai_summary || m.summary}</div>
          </div>
        ))}
        <div className="row">
          <a className="button" href={a.url} target="_blank" rel="noreferrer">Job page <ExternalLink size={14} /></a>
          {a.portal_url && <a className="button" href={a.portal_url} target="_blank" rel="noreferrer">Application status page</a>}
        </div>
      </div>

      {d.rounds && (
        <div className="card">
          <h3><Building2 size={15} /> How {a.company} selects</h3>
          <ol className="prep-rounds">{d.rounds.rounds.map((r) => <li key={r}>{r}</li>)}</ol>
          <p className="muted small">{d.rounds.note} <a href={d.rounds.source} target="_blank" rel="noreferrer">Company page</a>, checked {d.rounds.checked}.</p>
        </div>
      )}

      {d.points.length > 0 && (
        <div className="card">
          <h3><ListChecks size={15} /> What you would do there</h3>
          <p className="muted small">For each line, have one thing ready that you have built or learned.</p>
          <ul>{d.points.map((x) => <li key={x}>{x}</li>)}</ul>
        </div>
      )}

      <div className="card">
        <h3><Lightbulb size={15} /> Technical questions</h3>
        {!d.has_jd && <p className="muted small">The job text was not saved for this one, so these come from your profile and the usual basics.</p>}
        {d.skills.map((s) => (
          <section key={s.skill} className="prep-skill">
            <h4>{s.label} <span className={'pill ' + STATE[s.state][1]}>{STATE[s.state][0]}</span>
              {s.projects.length > 0 && <span className="muted small">used in {s.projects.join(', ')}</span>}</h4>
            <ul className="prep-list">{s.questions.map((x) => <Question key={x.id} x={x} onTick={tick} onNote={note} />)}</ul>
          </section>
        ))}
      </div>

      {d.projects.length > 0 && (
        <div className="card">
          <h3><FolderGit2 size={15} /> Your projects</h3>
          {d.projects.map((p) => (
            <section key={p.name} className="prep-skill">
              <h4>{p.name} {p.tech.length > 0 && <span className="muted small">{p.tech.join(', ')}</span>}</h4>
              <ul className="prep-list">{p.questions.map((x) => <Question key={x.id} x={x} onTick={tick} onNote={note} />)}</ul>
            </section>
          ))}
        </div>
      )}

      <div className="card">
        <h3><UserRound size={15} /> HR questions</h3>
        <ul className="prep-list">{d.hr.map((x) => <Question key={x.id} x={x} onTick={tick} onNote={note} empty="No answer in your Apply kit yet. Write it here, or add it there to reuse it on forms." />)}</ul>
        {d.answers.length > 0 && (
          <details><summary>What you told them on the form ({d.answers.length})</summary>
            <table className="table small answers"><tbody>{d.answers.map((x, i) => <tr key={i}><td className="muted">{x.question}</td><td>{x.answer}</td></tr>)}</tbody></table>
          </details>
        )}
      </div>

      <div className="card">
        <h3><MessagesSquare size={15} /> Questions to ask them</h3>
        <ul>{d.ask.map((x) => <li key={x}>{x}</li>)}</ul>
        <label className="field"><div className="label">Your notes for this company</div>
          <textarea rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => { if (notes !== d.notes) post(`/api/prep/${id}`, { item: 'notes', note: notes }).then(() => setD((x) => ({ ...x, notes }))).catch((e) => setErr(e.message)) }} /></label>
      </div>
    </div>
  )
}

export default function Prep({ go }) {
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState('')
  const [id, setId] = usePersist('prep.id', null)
  const load = useCallback(() => get('/api/prep').then((d) => setRows(d.rows)).catch((e) => setErr(e.message)), [])
  useEffect(() => { load() }, [load])
  useOnEvent((ev) => { if (ev.type === 'applications_changed') load() }, [load])
  const cur = rows && (rows.find((r) => r.id === Number(id)) || rows[0])
  return (
    <>
      <PageHeader title="Interview prep" sub="Questions to practise for one application, from its job text, your projects and your answers" />
      {err && <p className="error">{err}</p>}
      {!rows && !err && <div className="skeleton" />}
      {rows?.length === 0 && <div className="card empty"><p>This opens once you have applied somewhere. Applications in the test or interview stage come first.</p><button className="primary" onClick={() => go('today')}>Open Today</button></div>}
      {cur && (
        <>
          <label className="field prep-pick"><div className="label">Application</div>
            <select value={cur.id} onChange={(e) => setId(Number(e.target.value))}>
              {rows.map((r) => <option key={r.id} value={r.id}>{r.label}: {[r.company, r.title].filter(Boolean).join(', ') || 'no name'}{r.ticked ? ` (${r.ticked} ready)` : ''}</option>)}
            </select></label>
          <Page key={cur.id} id={cur.id} />
        </>
      )}
    </>
  )
}
