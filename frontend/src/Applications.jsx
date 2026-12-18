import React, { useCallback, useEffect, useState } from 'react'
import { CalendarCheck, Clock, Copy, Download, KanbanSquare, Mail, MessageSquareReply, Plus, Send, Table2, Trash2 } from 'lucide-react'
import { del, get, patch, post } from './api.js'
import { ApplyLink, Field, Kpi, useOnEvent, usePersist } from './ui.jsx'

const TONE = { saved: 'neutral', applied: 'info', assessment: 'warn', interview: 'warn', offer: 'good', rejected: 'bad', withdrawn: 'neutral', not_interested: 'neutral' }
const BOARD = ['saved', 'applied', 'assessment', 'interview', 'offer', 'rejected']

function StatusPill({ s, label }) {
  return <span className={'pill ' + (TONE[s] || 'neutral')}>{label || s}</span>
}

function AddForm({ statuses, onDone, onCancel }) {
  const [f, setF] = useState({ url: '', company: '', title: '', status: 'applied', applied_on: new Date().toISOString().slice(0, 10), location: '', salary: '', notes: '', portal_url: '', jd: '' })
  const [err, setErr] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async () => {
    try { await post('/api/applications', f); onDone() } catch (e) { setErr(e.message) }
  }
  return (
    <div className="card add-app">
      <h3>Add an application you made somewhere else</h3>
      <p className="muted small">For LinkedIn, Naukri, a referral or a company site. Paste the job description too: Job Radar picks out the skills.</p>
      <div className="form-grid">
        <Field label="Job link *"><input value={f.url} onChange={set('url')} placeholder="https://…" /></Field>
        <Field label="Company"><input value={f.company} onChange={set('company')} /></Field>
        <Field label="Role"><input value={f.title} onChange={set('title')} /></Field>
        <Field label="Status"><select value={f.status} onChange={set('status')}>{statuses.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
        <Field label="Applied on"><input type="date" value={f.applied_on} onChange={set('applied_on')} /></Field>
        <Field label="Location"><input value={f.location} onChange={set('location')} /></Field>
        <Field label="Salary"><input value={f.salary} onChange={set('salary')} placeholder="e.g. 6 LPA" /></Field>
        <Field label="Application status page"><input value={f.portal_url} onChange={set('portal_url')} placeholder="Candidate portal link" /></Field>
      </div>
      <Field label="Job description (optional)"><textarea rows={4} value={f.jd} onChange={set('jd')} /></Field>
      <Field label="Notes"><textarea rows={2} value={f.notes} onChange={set('notes')} /></Field>
      {err && <p className="error">{err}</p>}
      <div className="row"><button className="primary" disabled={!f.url} onClick={save}>Add</button><button onClick={onCancel}>Cancel</button></div>
    </div>
  )
}

function Detail({ id, statuses, onClose, onChanged }) {
  const [a, setA] = useState(null)
  const [edit, setEdit] = useState({})
  const [note, setNote] = useState('')
  const [showJd, setShowJd] = useState(false)
  const [saved, setSaved] = useState('')
  const load = useCallback(() => get(`/api/applications/${id}`).then((x) => { setA(x); setEdit({}) }), [id])
  useEffect(() => { load() }, [load])
  if (!a) return <div className="drawer"><div className="spinner" /></div>
  const v = (k) => (k in edit ? edit[k] : a[k] ?? '')
  const set = (k) => (e) => setEdit({ ...edit, [k]: e.target.value })
  const save = async (extra = {}) => {
    const body = { ...edit, ...extra }
    if (note) body.note = note
    const r = await patch(`/api/applications/${id}`, body)
    setA(r); setEdit({}); setNote(''); setSaved('Saved'); setTimeout(() => setSaved(''), 2000)
    onChanged()
  }
  const remove = async () => {
    if (!window.confirm(`Delete ${a.title || a.url} from your history? This cannot be undone.`)) return
    await del(`/api/applications/${id}`); onChanged(); onClose()
  }
  const dirty = Object.keys(edit).length > 0
  return (
    <div className="drawer app-detail">
      <button className="close" onClick={onClose}>×</button>
      <h2>{a.title || 'Untitled role'}</h2>
      <p className="sub">{a.company}{a.location && ` · ${a.location}`}{a.work_mode && ` · ${a.work_mode}`}{a.source && ` · via ${a.source}`}</p>
      <div className="row">
        {a.status === 'saved'
          ? <ApplyLink url={a.url} jobId={a.job_id} appId={a.id} company={a.company} title={a.title}>Apply (autofill)</ApplyLink>
          : <a className="button primary" href={a.url} target="_blank" rel="noreferrer">Open job</a>}
        {a.portal_url && <a className="button" href={a.portal_url} target="_blank" rel="noreferrer">Application status page</a>}
        <StatusPill s={a.status} label={a.label} />
        {a.days !== null && a.applied_on && <span className="muted small">{a.days} days since you applied</span>}
      </div>

      <div className="card inset">
        <h3>Move to a new stage</h3>
        <div className="stage-row">
          {statuses.map((s) => (
            <button key={s.id} className={a.status === s.id ? 'on' : ''} onClick={() => save({ status: s.id })}>{s.label}</button>
          ))}
        </div>
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for this step (e.g. 'HR call on Monday 11 AM')" />
      </div>

      <div className="form-grid">
        <Field label="Company"><input value={v('company')} onChange={set('company')} /></Field>
        <Field label="Role"><input value={v('title')} onChange={set('title')} /></Field>
        <Field label="Applied on"><input type="date" value={v('applied_on').slice(0, 10)} onChange={set('applied_on')} /></Field>
        <Field label="Last date to apply"><input type="date" value={v('deadline').slice(0, 10)} onChange={set('deadline')} /></Field>
        <Field label="Next step on"><input type="date" value={v('next_action').slice(0, 10)} onChange={set('next_action')} /></Field>
        <Field label="Next step"><input value={v('next_action_note')} onChange={set('next_action_note')} placeholder="Follow up, prepare for test…" /></Field>
        <Field label="Location"><input value={v('location')} onChange={set('location')} /></Field>
        <Field label="Salary"><input value={v('salary')} onChange={set('salary')} /></Field>
        <Field label="Resume sent"><input value={v('resume')} onChange={set('resume')} /></Field>
        <Field label="Experience asked"><input value={v('experience')} onChange={set('experience')} /></Field>
        <Field label="Contact (recruiter / HR)"><input value={v('contact')} onChange={set('contact')} /></Field>
        <Field label="Referral"><input value={v('referral')} onChange={set('referral')} /></Field>
      </div>
      <Field label="Application status page"><input value={v('portal_url')} onChange={set('portal_url')} placeholder="Candidate portal link, to check your status later" /></Field>
      <Field label="Notes"><textarea rows={3} value={v('notes')} onChange={set('notes')} /></Field>
      <div className="row">
        <button className="primary" disabled={!dirty} onClick={() => save()}>Save changes</button>
        {saved && <span className="note">{saved}</span>}
      </div>

      <h3>Skills the job asked for</h3>
      <div className="why">
        {a.skills_required.length === 0 && <span className="muted">Not known</span>}
        {a.skills_required.map((s) => <span key={s} className={'pill ' + (a.skills_matched.includes(s) ? 'good' : 'neutral')}>{a.skills_matched.includes(s) ? '✓ ' : ''}{s}</span>)}
      </div>

      <h3>Timeline</h3>
      <ol className="timeline">
        {a.events.map((e, i) => (
          <li key={i}><StatusPill s={e.status} label={e.label} /> <span className="muted small">{e.at.replace('T', ' ').slice(0, 16)}</span>{e.note && <div>{e.note}</div>}</li>
        ))}
      </ol>

      <Extras id={id} />
      {a.jd && (
        <>
          <button className="ghost" onClick={() => setShowJd(!showJd)}>{showJd ? 'Hide' : 'Show'} the job description as it was when you applied</button>
          {showJd && <div className="jd">{a.jd}</div>}
        </>
      )}
      <hr />
      <button className="danger ghost" onClick={remove}><Trash2 size={14} /> Delete from history</button>
    </div>
  )
}

// Your answers on the form, and follow-up / referral messages to copy (never sent by the app).
function Extras({ id }) {
  const [ans, setAns] = useState(null)
  const [show, setShow] = useState(false)
  const [msg, setMsg] = useState(null)
  useEffect(() => { get(`/api/applications/${id}/answers`).then((d) => setAns(d.answers)).catch(() => setAns([])) }, [id])
  const draft = (kind) => get(`/api/applications/${id}/followup?kind=${kind}`).then((d) => setMsg({ kind, text: d.text }))
  return (
    <div className="extras">
      <div className="row">
        <button onClick={() => draft('followup')}><MessageSquareReply size={14} /> Follow-up message</button>
        <button onClick={() => draft('referral')}>Referral request</button>
        {ans?.length > 0 && <button className="ghost" onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'} your {ans.length} answers on the form</button>}
      </div>
      {msg && (
        <div className="letter">
          <div className="row"><b>{msg.kind === 'referral' ? 'Referral request (send on LinkedIn to someone at the company)' : 'Follow-up email to HR'}</b>
            <button className="ghost" onClick={() => navigator.clipboard?.writeText(msg.text)}><Copy size={14} /> Copy</button></div>
          <textarea rows={7} style={{ width: '100%' }} defaultValue={msg.text} key={msg.kind} />
          <p className="muted small">Job Radar never sends this. Copy it and send it yourself.</p>
        </div>
      )}
      {show && ans && (
        <table className="table small"><tbody>
          {ans.map((x, i) => <tr key={i}><td className="muted">{x.question}</td><td>{x.answer}</td></tr>)}
        </tbody></table>
      )}
    </div>
  )
}

// Paste an email you got from a company: Job Radar reads it and moves the application.
function EmailBox({ onDone }) {
  const [text, setText] = useState('')
  const [r, setR] = useState(null)
  const [err, setErr] = useState('')
  const [scan, setScan] = useState(null)
  const scanGmail = () => { setScan({ busy: true }); get('/api/applications/email/scan').then(setScan).catch((e) => setScan({ error: e.message })) }
  const moveFound = async (f) => {
    await post('/api/applications/email', { text: f.text, app_id: f.app_id, save: true })
    setScan({ ...scan, found: scan.found.filter((x) => x !== f) }); onDone()
  }
  const check = async (save) => {
    setErr('')
    try { const x = await post('/api/applications/email', { text, save }); setR(x); if (save && x.saved) { onDone(); setText('') } } catch (e) { setErr(e.message) }
  }
  return (
    <div className="card email-box">
      <b><Mail size={15} /> Got an email from a company?</b> <span className="muted small">Paste it here. Job Radar says what it means and moves that application. Nothing leaves your PC.</span>
      <textarea rows={4} value={text} onChange={(e) => { setText(e.target.value); setR(null) }} placeholder="Paste the email (subject and text)" />
      <div className="row">
        <button disabled={!text.trim()} onClick={() => check(false)}>Read it</button>
        {r && <span className="small">
          {r.status ? <>Looks like: <b>{r.label}</b></> : 'Could not tell what this email means.'}
          {r.match ? <> · for <b>{r.match.title}</b> at {r.match.company}</> : r.status ? ' · no matching application found (company name not in the email)' : ''}
          {r.saved && ' · saved'}
        </span>}
        {r && r.status && r.match && !r.saved && <button className="primary" onClick={() => check(true)}>Move it to {r.label}</button>}
        <span className="spacer" />
        <button className="ghost small" onClick={scanGmail} title="Only works if you ever add a Gmail app password in Settings. Not needed.">Check my Gmail</button>
      </div>
      {scan?.busy && <div className="spinner" />}
      {scan && !scan.busy && scan.enabled === false && <p className="muted small">Gmail is not connected (optional, it needs an app password). Pasting an email here works without it.</p>}
      {scan?.error && <p className="error">{scan.error}</p>}
      {scan?.found?.length === 0 && <p className="muted small">No new replies found in the last 14 days.</p>}
      {scan?.found?.map((f, i) => (
        <div key={i} className="row small">
          <span><b>{f.company}</b> {f.title}: “{f.subject}” looks like <b>{f.status}</b></span>
          <button className="primary" onClick={() => moveFound(f)}>Move it</button>
        </div>
      ))}
      {err && <p className="error">{err}</p>}
    </div>
  )
}

function Board({ rows, statuses, open, move }) {
  const [over, setOver] = useState('')
  const label = Object.fromEntries(statuses.map((s) => [s.id, s.label]))
  return (
    <div className="board">
      {BOARD.map((col) => {
        const items = rows.filter((r) => r.status === col)
        return (
          <div key={col} className={'board-col' + (over === col ? ' over' : '')}
            onDragOver={(e) => { e.preventDefault(); setOver(col) }}
            onDragLeave={() => setOver('')}
            onDrop={(e) => { setOver(''); const id = Number(e.dataTransfer.getData('text/plain')); if (id) move(id, col) }}>
            <div className="board-head"><StatusPill s={col} label={label[col]} /><span className="muted">{items.length}</span></div>
            {items.map((r) => (
              <div key={r.id} className="board-card" draggable onDragStart={(e) => e.dataTransfer.setData('text/plain', String(r.id))} onClick={() => open(r.id)}>
                <b>{r.title || r.url}</b>
                <div className="muted small">{r.company}</div>
                <div className="muted small">{r.applied_on ? `Applied ${r.applied_on.slice(0, 10)}` : 'Not applied yet'}{r.next_action && r.open ? ` · next ${r.next_action.slice(5, 10)}` : ''}</div>
              </div>
            ))}
          </div>
        )
      })}
    </div>
  )
}

export default function Applications() {
  const [data, setData] = useState(null)
  const [q, setQ] = usePersist('apps.q', '')
  const [status, setStatus] = usePersist('apps.status', '')
  const [sort, setSort] = usePersist('apps.sort', 'updated')
  const [view, setView] = usePersist('apps.view', 'table')
  const [openId, setOpenId] = useState(null)
  const [adding, setAdding] = useState(false)
  const load = useCallback(() => {
    const p = new URLSearchParams({ q, status: view === 'board' ? '' : status, sort })
    return get('/api/applications?' + p).then(setData)
  }, [q, status, sort, view])
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t) }, [load])
  useOnEvent((ev) => { if (ev.type === 'applications_changed') load() }, [load])
  if (!data) return <div className="skeleton" />
  const s = data.stats
  const move = async (id, st) => { await patch(`/api/applications/${id}`, { status: st }); load() }
  return (
    <>
      <div className="kpis">
        <Kpi label="All applications" value={s.total} icon={Send} sub={`${s.sent} sent`} />
        <Kpi label="This week" value={s.this_week} icon={CalendarCheck} />
        <Kpi label="Reply rate" value={`${s.reply_rate}%`} icon={MessageSquareReply} sub={s.avg_days_to_reply != null ? `replies take ${s.avg_days_to_reply} days` : 'no replies yet'} tone={s.reply_rate >= 20 ? 'good' : ''} />
        <Kpi label="Follow-ups due" value={s.due} icon={Clock} tone={s.due ? 'warn' : ''} onClick={s.due ? () => { setStatus('open'); setSort('next'); setView('table') } : undefined} />
      </div>

      <div className="toolbar">
        <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search company, role, skill, notes" />
        {view === 'table' && (
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All stages</option>
            <option value="open">Still open</option>
            {data.statuses.map((x) => <option key={x.id} value={x.id}>{x.label} ({s.counts[x.id] || 0})</option>)}
          </select>
        )}
        <select value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="updated">Recently changed</option>
          <option value="applied">Applied date</option>
          <option value="next">Next step date</option>
          <option value="company">Company A-Z</option>
        </select>
        <div className="segmented small-seg">
          <button className={view === 'table' ? 'on' : ''} onClick={() => setView('table')}><Table2 size={15} /> Table</button>
          <button className={view === 'board' ? 'on' : ''} onClick={() => setView('board')}><KanbanSquare size={15} /> Board</button>
        </div>
        <span className="spacer" />
        <a className="button" href="/api/applications/export.xlsx"><Download size={15} /> Excel</a>
        <button className="primary" onClick={() => setAdding(true)}><Plus size={15} /> Add</button>
      </div>

      <EmailBox onDone={load} />
      {adding && <AddForm statuses={data.statuses} onCancel={() => setAdding(false)} onDone={() => { setAdding(false); load() }} />}

      {data.rows.length === 0 && !adding ? (
        <div className="card empty">
          <p>{q || status ? 'Nothing matches this search.' : 'No applications yet. Press "Mark applied" on a job, or Add one you applied to elsewhere.'}</p>
        </div>
      ) : view === 'board' ? (
        <Board rows={data.rows} statuses={data.statuses} open={setOpenId} move={move} />
      ) : (
        <div className="card table-card">
          <table className="results">
            <thead><tr><th>Role</th><th>Stage</th><th>Applied</th><th>Skills asked</th><th>Next step</th><th>Resume</th></tr></thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => setOpenId(r.id)}>
                  <td><b>{r.title || r.url}</b><div className="muted small">{r.company}{r.location && ` · ${r.location}`}</div></td>
                  <td><StatusPill s={r.status} label={r.label} /></td>
                  <td>{r.applied_on ? r.applied_on.slice(0, 10) : '-'}{r.days !== null && r.applied_on && <div className="muted small">{r.days}d ago</div>}</td>
                  <td className="small">{r.skills_required.slice(0, 5).join(', ') || '-'}{r.skills_required.length > 5 && ` +${r.skills_required.length - 5}`}</td>
                  <td className={r.open && r.next_action && r.next_action <= new Date().toISOString().slice(0, 10) ? 'urgent small' : 'small'}>{r.open && r.next_action ? `${r.next_action.slice(0, 10)} ${r.next_action_note}` : '-'}</td>
                  <td className="small">{r.resume || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {openId && <Detail id={openId} statuses={data.statuses} onClose={() => setOpenId(null)} onChanged={load} />}
    </>
  )
}
