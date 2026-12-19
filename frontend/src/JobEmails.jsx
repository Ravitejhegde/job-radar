import React, { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, CalendarClock, CheckCircle2, ExternalLink, Landmark, Mail, MailCheck, Megaphone, RotateCcw, Search, Star, UserRound, XCircle } from 'lucide-react'
import { get, post } from './api.js'
import { Field, PageHeader, TaskButton, timeAgo, useOnEvent, usePersist } from './ui.jsx'

const VIEWS = [
  { id: 'important', label: 'Important' },
  { id: 'updates', label: 'Application updates' },
  { id: 'openings', label: 'New openings' },
  { id: 'govt', label: 'Government' },
  { id: 'all', label: 'All job emails' },
  { id: 'done', label: 'Done' },
]
const LOOK = {
  offer: { tone: 'good', icon: Star },
  interview: { tone: 'good', icon: BadgeCheck },
  assessment: { tone: 'warn', icon: CalendarClock },
  recruiter: { tone: 'info', icon: UserRound },
  govt: { tone: 'info', icon: Landmark },
  drive: { tone: 'warn', icon: Megaphone },
  update: { tone: 'neutral', icon: MailCheck },
  openings: { tone: 'neutral', icon: Mail },
  rejected: { tone: 'bad', icon: XCircle },
}
const STATUS_LABEL = { interview: 'Interview', assessment: 'Online test', offer: 'Offer', rejected: 'Rejected' }

function Setup({ onSaved }) {
  const [addr, setAddr] = useState('')
  const [pw, setPw] = useState('')
  const [msg, setMsg] = useState('')
  const save = async (e) => {
    e.preventDefault()
    try {
      await post('/api/sources/keys', { values: { GMAIL_ADDRESS: addr.trim(), GMAIL_APP_PASSWORD: pw.trim() } })
      setMsg('Saved. Reading your mail now…')
      await post('/api/tasks/inbox_scan')
      onSaved()
    } catch (err) { setMsg(err.message) }
  }
  return (
    <section className="card">
      <h3><Mail size={16} /> Connect your Gmail (one time, about 2 minutes)</h3>
      <p>Job Radar reads your mail <b>only on this PC</b>, read-only: it never marks mail as read, moves, deletes or sends anything, and no email text goes to AI or any website.</p>
      <ol className="steps">
        <li>Open <a href="https://myaccount.google.com/signinoptions/twosv" target="_blank" rel="noreferrer">2-Step Verification</a> and turn it on if it is off.</li>
        <li>Open <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App passwords</a>, type the name <code>Job Radar</code> and press Create.</li>
        <li>Copy the 16-letter password Google shows and paste it below with your Gmail address.</li>
      </ol>
      <p className="muted small">ಕನ್ನಡ: ನಿಮ್ಮ Google ಖಾತೆಯಲ್ಲಿ 2-Step Verification ಆನ್ ಮಾಡಿ, ನಂತರ App passwords ನಲ್ಲಿ “Job Radar” ಎಂದು ಹೆಸರು ಕೊಟ್ಟು Create ಒತ್ತಿ. ಬಂದ 16 ಅಕ್ಷರಗಳ ಪಾಸ್‌ವರ್ಡ್ ಅನ್ನು ಕೆಳಗೆ ಹಾಕಿ. ನಿಮ್ಮ ಸಾಮಾನ್ಯ Gmail ಪಾಸ್‌ವರ್ಡ್ ಬೇಡ. ಮೇಲ್ ನಿಮ್ಮ PC ಯಲ್ಲೇ ಓದಲಾಗುತ್ತದೆ, ಎಲ್ಲೂ ಕಳುಹಿಸುವುದಿಲ್ಲ.</p>
      <form className="grid" onSubmit={save}>
        <Field label="Gmail address"><input type="email" value={addr} onChange={(e) => setAddr(e.target.value)} placeholder="you@gmail.com" /></Field>
        <Field label="App password (16 letters, not your normal password)"><input type="password" autoComplete="off" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="abcd efgh ijkl mnop" /></Field>
        <div><button className="primary" disabled={!addr.includes('@') || pw.replace(/\s/g, '').length < 12}>Save and scan my mail</button> <span className="note">{msg}</span></div>
      </form>
    </section>
  )
}

function EmailCard({ e, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const look = LOOK[e.category] || LOOK.update
  const Icon = look.icon
  const mark = async (done) => { setBusy(true); await post('/api/inbox/mark', { msgids: [e.msgid], done }); setBusy(false); onChanged() }
  const moveApp = async () => {
    setBusy(true)
    try { const r = await post('/api/inbox/update-application', { msgid: e.msgid }); setNote(`Application moved to ${r.label}`); onChanged() } catch (err) { setNote(err.message) }
    setBusy(false)
  }
  return (
    <div className={'card mail-item' + (e.important ? ' important' : '') + (e.seen ? '' : ' unseen')}>
      <div className="mail-head">
        <span className={'pill ' + look.tone}><Icon size={13} /> {e.label}</span>
        {e.company && <b>{e.company}</b>}
        {e.app_title && <span className="muted small">· your application: {e.app_title}</span>}
        <span className="spacer" />
        <span className="muted small" title={new Date(e.received).toLocaleString()}>{timeAgo(e.received)}</span>
      </div>
      <div className="mail-subject">{e.subject}</div>
      <div className="muted small">{e.sender}</div>
      {e.summary && <p className="mail-summary">{e.summary}</p>}
      {e.when_text && !e.summary?.includes(e.when_text) && <p className="mail-when"><CalendarClock size={14} /> {e.when_text}</p>}
      {e.jobs?.length > 0 && (
        <ul className="mail-jobs">
          {e.jobs.map((j, i) => (
            <li key={i}><a href={j.url} target="_blank" rel="noreferrer">{j.title}</a> <span className="muted small">{j.company}{j.location ? ` · ${j.location}` : ''}</span></li>
          ))}
        </ul>
      )}
      <div className="row">
        <a className="button" href={e.open_url} target="_blank" rel="noreferrer"><ExternalLink size={14} /> Open in Gmail</a>
        {e.links.map((u, i) => (
          <a key={i} className="button ghost" href={u} target="_blank" rel="noreferrer">{/hackerrank|hackerearth|codility|mettl|amcat|imocha|codesignal|testgorilla|tcsion/i.test(u) ? 'Open test' : /zoom|teams|meet\.google|calendly|calendar/i.test(u) ? 'Join / book slot' : 'Open link'}</a>
        ))}
        {e.suggest_status && <button className="primary" disabled={busy} onClick={moveApp}>Move application to {STATUS_LABEL[e.suggest_status]}</button>}
        <span className="spacer" />
        {e.done
          ? <button className="ghost" disabled={busy} onClick={() => mark(false)}><RotateCcw size={14} /> Not done</button>
          : <button className="ghost" disabled={busy} onClick={() => mark(true)}><CheckCircle2 size={14} /> Done</button>}
      </div>
      {note && <p className="note small">{note}</p>}
    </div>
  )
}

export default function JobEmails() {
  const [view, setView] = usePersist('inbox.view', 'important')
  const [q, setQ] = useState('')
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => {
    get(`/api/inbox?view=${view}&q=${encodeURIComponent(q)}`).then((x) => { setD(x); setErr('') }).catch((e) => setErr(e.message))
  }, [view, q])
  useEffect(() => { load() }, [load])
  useOnEvent((ev) => {
    if ((ev.type === 'task_done' && ev.name === 'inbox_scan') || ev.type === 'inbox_changed' || ev.type === 'applications_changed') load()
  }, [load])
  // opening the page counts as seeing the important ones (clears the sidebar number)
  useEffect(() => {
    if (!d || view !== 'important') return
    const ids = d.items.filter((e) => !e.seen).map((e) => e.msgid)
    if (!ids.length) return
    const t = setTimeout(() => post('/api/inbox/mark', { msgids: ids, seen: true }).catch(() => {}), 2500)
    return () => clearTimeout(t)
  }, [d, view])

  const c = d?.counts
  const last = c?.last_scan
  return (
    <>
      <PageHeader title="Job emails" sub="Shortlisted, interviews, tests, offers, recruiter messages and new openings from your mailbox">
        {d?.configured && <TaskButton name="inbox_scan" label="Check my mail now" onDone={load} />}
      </PageHeader>
      {err && <p className="error">{err}</p>}
      {!d && !err && <div className="spinner" />}
      {d && !d.configured && <Setup onSaved={load} />}
      {d && d.configured && (
        <>
          <p className="muted small">
            Reading <b>{d.address}</b> every hour, read-only, on this PC.
            {last ? <> Last check {timeAgo(last.at)}: {last.read} emails read, {last.found} about jobs.</> : ' First check is running…'}
            {last?.error && <span className="error"> {last.error}</span>}
          </p>
          <div className="row">
            <div className="segmented small-seg">
              {VIEWS.map((v) => (
                <button key={v.id} className={view === v.id ? 'on' : ''} onClick={() => setView(v.id)}>
                  {v.label}{v.id === 'important' && c?.important ? ` (${c.important})` : ''}
                </button>
              ))}
            </div>
            <span className="spacer" />
            <label className="searchfield"><Search size={14} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Company or subject" /></label>
          </div>
          {d.items.length === 0 && (
            <div className="card empty"><p>{view === 'important' ? 'No important job emails right now. Job Radar checks your mail every hour and tells you when one arrives.' : 'Nothing here in the last 30 days.'}</p></div>
          )}
          {d.items.map((e) => <EmailCard key={e.msgid} e={e} onChanged={load} />)}
        </>
      )}
    </>
  )
}
