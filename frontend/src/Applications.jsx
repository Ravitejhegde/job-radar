import React, { useCallback, useEffect, useState } from 'react'
import { GraduationCap, BadgeCheck, Briefcase, CalendarCheck, Clock, Copy, Download, ExternalLink, FileText, IndianRupee, KanbanSquare, List, Mail, MapPin, MessageSquareReply, Pencil, Plus, Send, Sparkles, Trash2, Wand2 } from 'lucide-react'
import './applications.css'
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

const STEPS = ['saved', 'applied', 'assessment', 'interview', 'offer']
const AV_COLORS = ['#2f6fde', '#12804a', '#b25e09', '#7c3aed', '#c0352b', '#0e7490', '#be185d']
export function Avatar({ name, size = 38 }) {
  const n = (name || '?').trim()
  const c = AV_COLORS[[...n].reduce((h, ch) => h + ch.charCodeAt(0), 0) % AV_COLORS.length]
  return <span className="app-avatar" style={{ width: size, height: size, background: c, fontSize: size * 0.42 }}>{n[0]?.toUpperCase() || '?'}</span>
}
const lab = (a, s) => a.skill_labels?.[s] || s

// Matched / missing / extra skills, with where they came from.
function SkillsCard({ a }) {
  const need = a.skills_required || []
  const shown = [...(a.skills_resume || []), ...(a.skills_form || [])]
  if (!need.length && !shown.length) {
    return <div className="app-card"><h3><Sparkles size={15} /> Skills</h3><p className="muted small">The job description was not saved for this one, so its skills are not known. Paste it with Edit to see your match.</p></div>
  }
  const pct = a.match_pct
  const tone = pct == null ? '' : pct >= 70 ? 'good' : pct >= 40 ? 'warn' : 'bad'
  return (
    <div className="app-card">
      <div className="skills-head">
        <h3><Sparkles size={15} /> Skills</h3>
        {pct != null && <div className={'match ' + tone}><div className="match-track"><div style={{ width: pct + '%' }} /></div><b>{pct}%</b><span className="muted small">match</span></div>}
      </div>
      {need.length > 0 && <>
        <div className="skill-group">
          <div className="skill-label">The job needs, and you have <span className="count">{a.skills_have.length}</span></div>
          <div className="chips">{a.skills_have.length ? a.skills_have.map((s) => <span key={s} className="chip have">✓ {lab(a, s)}</span>) : <span className="muted small">None of them</span>}</div>
        </div>
        <div className="skill-group">
          <div className="skill-label">The job needs, not in your resume or answers <span className="count">{a.skills_missing.length}</span></div>
          <div className="chips">{a.skills_missing.length ? a.skills_missing.map((s) => <span key={s} className="chip miss">{lab(a, s)}</span>) : <span className="muted small">Nothing missing</span>}</div>
          {a.skills_missing.length > 0 && <p className="hint">Know any of these? Add them to your resume so the next form matches better.</p>}
        </div>
      </>}
      {a.skills_extra?.length > 0 && (
        <div className="skill-group">
          <div className="skill-label">You also showed <span className="count">{a.skills_extra.length}</span></div>
          <div className="chips">{a.skills_extra.map((s) => <span key={s} className="chip extra">{lab(a, s)}</span>)}</div>
        </div>
      )}
      <div className="skill-src">
        <span><FileText size={13} /> Resume{a.resume ? ` (${a.resume})` : ''}: {a.skills_resume?.length ? a.skills_resume.map((s) => lab(a, s)).join(', ') : 'not read'}</span>
        <span><Pencil size={13} /> Your form answers: {a.skills_form?.length ? a.skills_form.map((s) => lab(a, s)).join(', ') : 'no skills typed'}</span>
      </div>
    </div>
  )
}

function Fact({ icon: Icon, label, value }) {
  return <div className="fact"><span className="fact-k">{Icon && <Icon size={13} />} {label}</span><span className={'fact-v' + (value ? '' : ' fact-none')}>{value || 'Not given'}</span></div>
}

function Detail({ id, statuses, onClose, onChanged }) {
  const [a, setA] = useState(null)
  const [edit, setEdit] = useState({})
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState('')
  const [showJd, setShowJd] = useState(false)
  const [saved, setSaved] = useState('')
  const load = useCallback(() => get(`/api/applications/${id}`).then((x) => { setA(x); setEdit({}) }), [id])
  useEffect(() => { load() }, [load])
  useEffect(() => { const k = (e) => { if (e.key === 'Escape') onClose() }; window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [onClose])
  if (!a) return <div className="drawer app-drawer"><div className="spinner" /></div>
  const v = (k) => (k in edit ? edit[k] : a[k] ?? '')
  const set = (k) => (e) => setEdit({ ...edit, [k]: e.target.value })
  const save = async (extra = {}) => {
    const body = { ...edit, ...extra }
    if (note) body.note = note
    const r = await patch(`/api/applications/${id}`, body)
    setA(r); setEdit({}); setNote(''); setSaved('Saved'); setTimeout(() => setSaved(''), 2000)
    if (!extra.status) setEditing(false)
    onChanged()
  }
  const remove = async () => {
    if (!window.confirm(`Delete ${a.title || a.company || 'this application'} from your history? This cannot be undone.`)) return
    await del(`/api/applications/${id}`); onChanged(); onClose()
  }
  const dirty = Object.keys(edit).length > 0
  const stepAt = STEPS.indexOf(a.status)
  const closed = !STEPS.includes(a.status)
  const host = (() => { try { return new URL(a.url).hostname.replace(/^www\./, '') } catch (e) { return '' } })()
  return (
    <>
      <div className="drawer-scrim" onClick={onClose} />
      <div className="drawer app-drawer">
        <button className="close" onClick={onClose} title="Close (Esc)">×</button>
        <div className="app-hero">
          <Avatar name={a.company || a.title} size={48} />
          <div className="app-hero-text">
            <h2 className={a.title ? '' : 'missing'}>{a.title || 'Role name not read from the page'}</h2>
            <div className="app-hero-sub">
              <b className={a.company ? '' : 'missing'}>{a.company || 'Company not known'}</b>
              {a.source && <span className="src-chip">via {a.source}</span>}
              <StatusPill s={a.status} label={a.label} />
            </div>
            {(!a.title || !a.company) && <button className="link-btn" onClick={() => setEditing(true)}><Pencil size={13} /> Add the missing {!a.title ? 'role' : 'company'}</button>}
          </div>
        </div>

        <div className="app-actions">
          {a.status === 'saved'
            ? <ApplyLink url={a.url} jobId={a.job_id} appId={a.id} company={a.company} title={a.title} className="primary">Apply (autofill)</ApplyLink>
            : <a className="button primary" href={a.url} target="_blank" rel="noreferrer"><ExternalLink size={14} /> Open job{host && <span className="muted-on"> · {host}</span>}</a>}
          {a.open && a.status !== 'saved' && <button onClick={() => { localStorage.setItem('jr.prep.id', String(a.id)); window.location.hash = '/prep' }}><GraduationCap size={14} /> Prepare</button>}
          {a.portal_url && <a className="button" href={a.portal_url} target="_blank" rel="noreferrer">Application status page</a>}
          {a.days !== null && a.applied_on && <span className="muted small">Applied {a.applied_on.slice(0, 10)} · {a.days === 0 ? 'today' : `${a.days} days ago`}</span>}
        </div>

        <div className="app-card">
          <h3>Stage</h3>
          <div className="stepper">
            {STEPS.map((s, i) => {
              const st = statuses.find((x) => x.id === s)
              return (
                <button key={s} className={'step' + (i < stepAt && !closed ? ' done' : '') + (s === a.status ? ' on' : '')} onClick={() => save({ status: s })}>
                  <span className="dot">{i < stepAt && !closed ? '✓' : i + 1}</span>{st?.label || s}
                </button>
              )
            })}
          </div>
          <div className="stage-more">
            {statuses.filter((x) => !STEPS.includes(x.id)).map((x) => (
              <button key={x.id} className={'ghost small' + (a.status === x.id ? ' on' : '')} onClick={() => save({ status: x.id })}>{x.label}</button>
            ))}
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for this step (e.g. HR call Monday 11 AM)" />
          </div>
          {a.open && (
            <div className="next-step">
              <CalendarCheck size={15} />
              <input type="date" value={v('next_action').slice(0, 10)} onChange={set('next_action')} />
              <input value={v('next_action_note')} onChange={set('next_action_note')} placeholder="Next step: follow up, prepare for test…" />
              {(('next_action' in edit) || ('next_action_note' in edit)) && <button className="primary small" onClick={() => save()}>Save</button>}
            </div>
          )}
        </div>

        <SkillsCard a={a} />

        <div className="app-card">
          <div className="skills-head">
            <h3><Briefcase size={15} /> Job details</h3>
            <button className="ghost small" onClick={() => setEditing(!editing)}><Pencil size={13} /> {editing ? 'Close editing' : 'Edit'}</button>
          </div>
          {!editing ? (
            <div className="facts">
              <Fact icon={MapPin} label="Location" value={a.location} />
              <Fact icon={IndianRupee} label="Salary" value={a.salary} />
              <Fact icon={BadgeCheck} label="Experience asked" value={a.experience} />
              <Fact label="Work mode" value={a.work_mode} />
              <Fact icon={FileText} label="Resume sent" value={a.resume} />
              <Fact label="Posted on" value={a.posted} />
              <Fact label="Last date to apply" value={a.deadline} />
              <Fact label="Recruiter / HR" value={a.contact} />
              <Fact label="Referral" value={a.referral} />
              {a.notes && <div className="fact wide"><span className="fact-k">Notes</span><span className="fact-v notes">{a.notes}</span></div>}
            </div>
          ) : (
            <>
              <div className="form-grid">
                <Field label="Role"><input value={v('title')} onChange={set('title')} /></Field>
                <Field label="Company"><input value={v('company')} onChange={set('company')} /></Field>
                <Field label="Location"><input value={v('location')} onChange={set('location')} /></Field>
                <Field label="Salary"><input value={v('salary')} onChange={set('salary')} /></Field>
                <Field label="Experience asked"><input value={v('experience')} onChange={set('experience')} /></Field>
                <Field label="Work mode"><input value={v('work_mode')} onChange={set('work_mode')} placeholder="Office, Hybrid, Remote" /></Field>
                <Field label="Resume sent"><input value={v('resume')} onChange={set('resume')} /></Field>
                <Field label="Applied on"><input type="date" value={v('applied_on').slice(0, 10)} onChange={set('applied_on')} /></Field>
                <Field label="Last date to apply"><input type="date" value={v('deadline').slice(0, 10)} onChange={set('deadline')} /></Field>
                <Field label="Recruiter / HR"><input value={v('contact')} onChange={set('contact')} /></Field>
                <Field label="Referral"><input value={v('referral')} onChange={set('referral')} /></Field>
                <Field label="Application status page"><input value={v('portal_url')} onChange={set('portal_url')} placeholder="Candidate portal link" /></Field>
              </div>
              <Field label="Notes"><textarea rows={3} value={v('notes')} onChange={set('notes')} /></Field>
              <div className="row">
                <button className="primary" disabled={!dirty} onClick={() => save()}>Save changes</button>
                <button onClick={() => { setEdit({}); setEditing(false) }}>Cancel</button>
                {saved && <span className="note">{saved}</span>}
              </div>
            </>
          )}
        </div>

        <div className="app-card">
          <h3>Timeline</h3>
          <ol className="timeline">
            {a.events.map((e, i) => (
              <li key={i}><StatusPill s={e.status} label={e.label} /> <span className="muted small">{e.at.replace('T', ' ').slice(0, 16)}</span>{e.note && <div className="small">{e.note}</div>}</li>
            ))}
          </ol>
        </div>

        <div className="app-card"><Extras id={id} /></div>
        {a.jd && (
          <div className="app-card">
            <div className="skills-head"><h3><FileText size={15} /> Job description (as it was when you applied)</h3>
              <button className="ghost small" onClick={() => setShowJd(!showJd)}>{showJd ? 'Hide' : 'Show'}</button></div>
            {showJd ? <div className="jd">{a.jd}</div> : <p className="muted small clamp">{a.jd.slice(0, 260)}…</p>}
          </div>
        )}
        <button className="danger ghost" onClick={remove}><Trash2 size={14} /> Delete from history</button>
      </div>
    </>
  )
}

// One application in the list: who, what stage, how well your skills match.
function AppRow({ r, onOpen }) {
  const today = new Date().toISOString().slice(0, 10)
  const due = r.open && r.next_action && r.next_action <= today
  const pct = r.match_pct
  const tone = pct == null ? '' : pct >= 70 ? 'good' : pct >= 40 ? 'warn' : 'bad'
  return (
    <div className="app-row" onClick={() => onOpen(r.id)} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') onOpen(r.id) }}>
      <Avatar name={r.company || r.title} />
      <div className="app-main">
        <div className={'app-title' + (r.title ? '' : ' missing')}>{r.title || 'Role not read: open to add it'}</div>
        <div className="app-meta">
          <span className={r.company ? '' : 'missing'}>{r.company || 'Company not known'}</span>
          {r.location && <span><MapPin size={12} /> {r.location}</span>}
          {r.salary && <span><IndianRupee size={12} /> {r.salary}</span>}
          {r.source && <span className="src-chip">{r.source}</span>}
        </div>
        {(r.skills_required?.length > 0) && (
          <div className="chips small-chips">
            {r.skills_have.slice(0, 4).map((s) => <span key={s} className="chip have">✓ {lab(r, s)}</span>)}
            {r.skills_missing.slice(0, 3).map((s) => <span key={s} className="chip miss">{lab(r, s)}</span>)}
            {r.skills_required.length > 7 && <span className="muted small">+{r.skills_required.length - 7}</span>}
          </div>
        )}
      </div>
      <div className="app-side">
        <StatusPill s={r.status} label={r.label} />
        <div className="muted small">{r.applied_on ? (r.days === 0 ? 'Applied today' : `Applied ${r.days}d ago`) : 'Not applied yet'}</div>
        {pct != null && <div className={'match mini ' + tone}><div className="match-track"><div style={{ width: pct + '%' }} /></div><b>{pct}%</b></div>}
        {r.open && r.next_action && <div className={'small ' + (due ? 'urgent' : 'muted')}><Clock size={12} /> {r.next_action.slice(5, 10).split('-').reverse().join('/')} {r.next_action_note}</div>}
      </div>
    </div>
  )
}

// Who gave each answer on the form (saved by the extension when you pressed Submit)
const HOW = { radar: ['Autofill', 'good'], ai: ['AI, kept by you', 'ai'], guess: ['Autofill guess', 'info'], you: ['You', 'neutral'] }
const HowPill = ({ how }) => HOW[how] ? <span className={'pill how ' + HOW[how][1]}>{HOW[how][0]}</span> : null
const copy = (t) => navigator.clipboard?.writeText(t)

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
        <>
          <p className="muted small">{['radar', 'ai', 'guess', 'you'].map((h) => [h, ans.filter((x) => x.how === h).length]).filter(([, n]) => n).map(([h, n]) => `${HOW[h][0]}: ${n}`).join(' · ')}</p>
          <table className="table small answers"><tbody>
            {ans.map((x, i) => (
              <tr key={i}>
                <td className="muted">{x.question}</td>
                <td>{x.answer}</td>
                <td className="nowrap"><HowPill how={x.how} />{x.answer.length > 40 && <button className="ghost icon" title="Copy" onClick={() => copy(x.answer)}><Copy size={13} /></button>}</td>
              </tr>
            ))}
          </tbody></table>
        </>
      )}
    </div>
  )
}

// Your answers on earlier forms that match the search (to copy into a new form)
function PastAnswers({ q }) {
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (q.trim().length < 3) { setRows(null); return }
    const t = setTimeout(() => get('/api/answers/search?' + new URLSearchParams({ q })).then((d) => setRows(d.answers)).catch(() => setRows(null)), 250)
    return () => clearTimeout(t)
  }, [q])
  if (!rows?.length) return null
  return (
    <div className="card past-answers">
      <button className="ghost" onClick={() => setOpen(!open)}><Pencil size={14} /> {open ? 'Hide' : 'Show'} your {rows.length} past answers with “{q.trim()}”</button>
      {open && (
        <table className="table small answers"><tbody>
          {rows.map((x, i) => (
            <tr key={i}>
              <td className="muted">{x.question}<div className="small">{x.company}{x.title ? ` · ${x.title}` : ''} · {x.at.slice(0, 10)}</div></td>
              <td>{x.answer}</td>
              <td className="nowrap"><HowPill how={x.how} /><button className="ghost icon" title="Copy" onClick={() => copy(x.answer)}><Copy size={13} /></button></td>
            </tr>
          ))}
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
                <b>{r.title || 'Role not read'}</b>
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
  const [tidied, setTidied] = useState('')
  const tidy = async () => {
    setTidied('Tidying…')
    try { const r = await post('/api/applications/repair', {}); setTidied(`Fixed ${r.changed}`) } catch (e) { setTidied('Failed') }
    setTimeout(() => setTidied(''), 3000); load()
  }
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
        <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search company, role, skill, notes, your answers" />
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
          <button className={view === 'table' ? 'on' : ''} onClick={() => setView('table')}><List size={15} /> List</button>
          <button className={view === 'board' ? 'on' : ''} onClick={() => setView('board')}><KanbanSquare size={15} /> Board</button>
        </div>
        <span className="spacer" />
        <button className="ghost" onClick={tidy} title="Clean titles, companies, places and skills of every saved application">{tidied || <><Wand2 size={15} /> Tidy all</>}</button>
        <a className="button" href="/api/applications/export.xlsx"><Download size={15} /> Excel</a>
        <button className="primary" onClick={() => setAdding(true)}><Plus size={15} /> Add</button>
      </div>

      <PastAnswers q={q} />
      <EmailBox onDone={load} />
      {adding && <AddForm statuses={data.statuses} onCancel={() => setAdding(false)} onDone={() => { setAdding(false); load() }} />}

      {data.rows.length === 0 && !adding ? (
        <div className="card empty">
          <p>{q || status ? 'Nothing matches this search.' : 'No applications yet. Press "Mark applied" on a job, or Add one you applied to elsewhere.'}</p>
        </div>
      ) : view === 'board' ? (
        <Board rows={data.rows} statuses={data.statuses} open={setOpenId} move={move} />
      ) : (
        <div className="app-list">
          {data.rows.map((r) => <AppRow key={r.id} r={r} onOpen={setOpenId} />)}
        </div>
      )}
      {openId && <Detail id={openId} statuses={data.statuses} onClose={() => setOpenId(null)} onChanged={load} />}
    </>
  )
}
