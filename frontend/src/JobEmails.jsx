import React, { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Sparkles, BadgeCheck, CalendarClock, CheckCircle2, ExternalLink, Landmark, Mail, MailCheck, Megaphone, Plus, RotateCcw, Search, Star, Trash2, UserRound, XCircle } from 'lucide-react'
import { del, get, post } from './api.js'
import { Field, PageHeader, TaskButton, timeAgo, useOnEvent, usePersist } from './ui.jsx'

const VIEWS = [
  { id: 'important', label: 'Important' },
  { id: 'updates', label: 'Application updates' },
  { id: 'openings', label: 'New openings' },
  { id: 'govt', label: 'Government' },
  { id: 'all', label: 'All job emails' },
  { id: 'ads', label: 'Ads & other' },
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
  promo: { tone: 'neutral', icon: Megaphone },
  not_job: { tone: 'neutral', icon: Mail },
}
const STATUS_LABEL = { interview: 'Interview', assessment: 'Online test', offer: 'Offer', rejected: 'Rejected' }

function Mailboxes({ accounts, onSaved, open: startOpen }) {
  const [open, setOpen] = useState(startOpen)
  const [adding, setAdding] = useState(false)
  const [addr, setAddr] = useState('')
  const [pw, setPw] = useState('')
  const [msg, setMsg] = useState('')
  const save = async (e) => {
    e.preventDefault()
    try {
      await post('/api/inbox/accounts', { address: addr.trim(), password: pw.trim() })
      setMsg(`Saved ${addr.trim()}. Reading its mail now…`); setAddr(''); setPw('')
      onSaved()
    } catch (err) { setMsg(err.message) }
  }
  const remove = async (a) => {
    if (!window.confirm(`Stop reading ${a.address}? Emails already found stay here.`)) return
    await del(`/api/inbox/accounts/${a.slot}`); onSaved()
  }
  if (!open && !startOpen) {
    return (
      <div className="mailbox-strip">
        {accounts.map((a) => (
          <span key={a.slot} className={'pill ' + (!a.has_password || (a.last && !a.last.ok) ? 'bad' : 'neutral')} title={a.last?.error || ''}>
            <Mail size={12} /> {a.address}{a.last && !a.last.ok ? ' · login failed' : ''}
          </span>
        ))}
        <button className="ghost small" onClick={() => setOpen(true)}>Manage mailboxes</button>
      </div>
    )
  }
  return (
    <section className="card">
      <div className="row" style={{ margin: 0, alignItems: 'center' }}>
        <h3 style={{ margin: 0 }}><Mail size={16} /> Mailboxes ({accounts.length})</h3>
        <span className="spacer" />
        {!startOpen && !adding && <button className="ghost" onClick={() => setAdding(true)}><Plus size={14} /> Add a mailbox / new app password</button>}
        {!startOpen && <button className="ghost" onClick={() => { setOpen(false); setAdding(false) }}>Close</button>}
      </div>
      {accounts.map((a) => (
        <div key={a.slot} className="mailbox-row">
          <b>{a.address}</b>
          {!a.has_password ? <span className="pill warn">app password missing</span>
            : !a.last ? <span className="pill neutral">not checked yet</span>
            : a.last.ok ? <span className="pill good">checked {timeAgo(a.last.at)} · {a.last.found} job emails</span>
            : <span className="pill bad" title={a.last.error}>login failed</span>}
          {a.last && !a.last.ok && <span className="error small">{a.last.error}</span>}
          <span className="spacer" />
          <button className="ghost small" onClick={() => remove(a)}><Trash2 size={14} /> Remove</button>
        </div>
      ))}
      {(adding || startOpen) && (
        <>
          <p>Add each Gmail account here (up to 4), each with <b>its own</b> app password. Job Radar reads them <b>only on this PC</b>, read-only: it never marks mail as read, moves, deletes or sends anything, and no email text goes to AI or any website.</p>
          <ol className="steps">
            <li>Sign in to that Gmail account and open <a href="https://myaccount.google.com/signinoptions/twosv" target="_blank" rel="noreferrer">2-Step Verification</a>; turn it on if it is off.</li>
            <li>Open <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App passwords</a>, type the name <code>Job Radar</code> and press Create.</li>
            <li>Paste that account's address and the 16-letter password below. Repeat for your other account.</li>
          </ol>
          <p className="muted small">ಕನ್ನಡ: ಪ್ರತಿ Gmail ಖಾತೆಗೂ ಬೇರೆ app password ಬೇಕು. ಆ ಖಾತೆಗೆ sign in ಮಾಡಿ, 2-Step Verification ಆನ್ ಮಾಡಿ, App passwords ನಲ್ಲಿ “Job Radar” ಎಂದು Create ಒತ್ತಿ. ಆ address ಮತ್ತು 16 ಅಕ್ಷರಗಳ password ಕೆಳಗೆ ಹಾಕಿ Save ಒತ್ತಿ. ಎರಡನೇ ಖಾತೆಗೂ ಇದನ್ನೇ ಮಾಡಿ. ಸಾಮಾನ್ಯ Gmail password ಬೇಡ.</p>
          <form className="grid" onSubmit={save}>
            <Field label="Gmail address"><input type="email" value={addr} onChange={(e) => setAddr(e.target.value)} placeholder="you@gmail.com" /></Field>
            <Field label="App password for this account (16 letters)"><input type="password" autoComplete="off" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="abcd efgh ijkl mnop" /></Field>
            <div><button className="primary" disabled={!addr.includes('@') || pw.replace(/\s/g, '').length < 12}>Save and check this mailbox</button></div>
          </form>
        </>
      )}
      {msg && <p className="note">{msg}</p>}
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
        {e.urgent && <span className="pill bad"><AlertTriangle size={13} /> Urgent</span>}
        <span className={'pill ' + look.tone}><Icon size={13} /> {e.label}</span>
        {e.company && <b>{e.company}</b>}
        {e.app_title && <span className="muted small">· your application: {e.app_title}</span>}
        <span className="spacer" />
        <span className="muted small" title={new Date(e.received).toLocaleString()}>{timeAgo(e.received)}</span>
      </div>
      <div className="mail-subject">{e.subject}</div>
      <div className="muted small">{e.sender}{e.account && <> · to <b>{e.account}</b></>}</div>
      {e.ai_summary
        ? <p className="mail-summary"><Sparkles size={13} className="ai-mark" /> {e.ai_summary}</p>
        : e.summary && <p className="mail-summary">{e.summary}</p>}
      {(e.ai_action || e.ai_deadline) && (
        <p className="mail-when"><CalendarClock size={14} /> {e.ai_action}{e.ai_deadline ? `${e.ai_action ? ' · ' : ''}by ${new Date(e.ai_deadline + 'T00:00:00').toLocaleDateString([], { day: 'numeric', month: 'short' })}` : ''}</p>
      )}
      {!e.ai && e.when_text && !e.summary?.includes(e.when_text) && <p className="mail-when"><CalendarClock size={14} /> {e.when_text}</p>}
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
  const [acct, setAcct] = usePersist('inbox.account', '')
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => {
    get(`/api/inbox?view=${view}&q=${encodeURIComponent(q)}&account=${encodeURIComponent(acct)}`).then((x) => { setD(x); setErr('') }).catch((e) => setErr(e.message))
  }, [view, q, acct])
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
      {d && <Mailboxes key={d.configured ? 'on' : 'off'} accounts={d.accounts} onSaved={load} open={!d.configured} />}
      {d && d.configured && (
        <>
          <p className="muted small">
            {last ? <>Checked {timeAgo(last.at)} · {last.found} job emails. </> : 'First check is running… '}
            {d.ai_on ? 'AI checks each email is real (passwords, numbers and links are removed first).' : <>AI check is off: labels come from rules. <a href="#/setup">Add an AI key in Settings</a>.</>}
          </p>
          {c?.by_category?.urgent > 0 && view !== 'important' && (
            <button type="button" className="card mail-banner urgent" onClick={() => setView('important')}>
              <AlertTriangle size={18} /><b>{c.by_category.urgent} urgent job email{c.by_category.urgent > 1 ? 's' : ''}</b><span className="spacer" /><span className="link">Show</span>
            </button>
          )}
          {d.accounts.length > 1 && (
            <div className="chips" style={{ marginBottom: 8 }}>
              {[{ address: '' }, ...d.accounts].map((a) => (
                <button key={a.address || 'all'} className={'chip' + (acct === a.address ? ' on' : '')} onClick={() => setAcct(a.address)}>{a.address || 'All mailboxes'}</button>
              ))}
            </div>
          )}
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
