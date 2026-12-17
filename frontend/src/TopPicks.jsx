import React, { useEffect, useMemo, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, ExternalLink, Flame, Megaphone, Timer } from 'lucide-react'
import { get, post } from './api.js'
import { ApplyLink, Badge, MatchBar, PageHeader, TaskButton, timeAgo, useOnEvent, usePersist } from './ui.jsx'

const KIND = { govt: 'Government', drive: 'Hiring drive', followup: 'Follow up' }

function daysLeft(iso) {
  const t = new Date(); t.setHours(0, 0, 0, 0)
  return Math.round((new Date(iso + 'T00:00:00') - t) / 86400000)
}

function LeftBadge({ iso }) {
  if (!iso) return <span className="muted">No last date</span>
  const n = daysLeft(iso)
  const tone = n < 0 ? 'neutral' : n <= 3 ? 'bad' : n <= 7 ? 'warn' : 'good'
  const txt = n < 0 ? 'Closed' : n === 0 ? 'Last day today' : `${n} day${n > 1 ? 's' : ''} left`
  return <span className={'pill ' + tone}>{txt} · {iso}</span>
}

function MustApply({ rows, hasProfile, go, onMarked }) {
  if (!hasProfile) return (
    <div className="card empty"><p>Fill in your profile first, then this list shows the jobs you should apply to.</p>
      <button className="primary" onClick={() => go('profile')}>Open My profile</button></div>
  )
  if (!rows.length) return (
    <div className="card empty"><p>No strong matches posted in the last 7 days yet. The search runs every hour by itself.</p>
      <TaskButton name="private_fetch" label="Find new jobs now" /></div>
  )
  const mark = async (h, status) => {
    await post('/api/status', { url: h.link, company: h.company, title: h.title, status, job_id: h.id })
    onMarked()
  }
  return (
    <div className="picks">
      {rows.map((h, i) => (
        <div key={h.id} className="card pick">
          <div className="pick-rank">{i + 1}</div>
          <div className="pick-body">
            <div className="pick-title">
              <b>{h.title}</b>
              {h.just_posted && <span className="pill bad"><Flame size={13} /> Just posted</span>}
            </div>
            <div className="sub">{h.company} · {h.where} · {timeAgo(h.posted)}</div>
            <div className="why">{h.why.map((w) => <span key={w} className="pill neutral">{w}</span>)}</div>
          </div>
          <div className="pick-side">
            <MatchBar value={h.match} />
            <div className="row">
              <ApplyLink url={h.link} jobId={h.id} company={h.company} title={h.title}>Apply <ExternalLink size={14} /></ApplyLink>
              <button onClick={() => mark(h, 'applied')}>Mark applied</button>
              <button className="ghost" title="Hide this job" onClick={() => mark(h, 'not_interested')}>Hide</button>
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

function Drives({ rows }) {
  return (
    <div className="card table-card">
      <table className="results">
        <thead><tr><th>Programme</th><th>Status</th><th>Last date</th><th>Batches</th><th>Checked</th><th /></tr></thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.url}>
              <td><b>{d.name}</b><div className="muted small">{d.company}{!d.verified && ' · page address not confirmed yet'}</div>
                {d.snippet && <div className="muted small clip">{d.snippet}</div>}
                {d.error && <div className="error small">{d.error}</div>}</td>
              <td><Badge kind={d.status === 'open' ? 'good' : d.status === 'closed' ? 'neutral' : d.status === 'failed' ? 'bad' : 'warn'}>{d.status}</Badge></td>
              <td>{d.last_date ? <LeftBadge iso={d.last_date} /> : <span className="muted">-</span>}</td>
              <td>{d.batches.join(', ') || '-'}</td>
              <td className="muted small">{d.checked_at ? timeAgo(d.checked_at) : 'never'}</td>
              <td><a className="button" href={d.url} target="_blank" rel="noreferrer">Open</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Calendar({ events }) {
  const [offset, setOffset] = useState(0)
  const today = new Date()
  const first = new Date(today.getFullYear(), today.getMonth() + offset, 1)
  const byDay = useMemo(() => {
    const m = {}
    for (const e of events) (m[e.date] = m[e.date] || []).push(e)
    return m
  }, [events])
  const start = (first.getDay() + 6) % 7 // Monday first
  const days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate()
  const cells = []
  for (let i = 0; i < start; i++) cells.push(null)
  for (let d = 1; d <= days; d++) cells.push(d)
  const iso = (d) => `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`
  const todayIso = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  return (
    <div className="card cal">
      <div className="cal-head">
        <button className="ghost" onClick={() => setOffset(offset - 1)} aria-label="Previous month"><ChevronLeft size={16} /></button>
        <b>{first.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</b>
        <button className="ghost" onClick={() => setOffset(offset + 1)} aria-label="Next month"><ChevronRight size={16} /></button>
      </div>
      <div className="cal-grid">
        {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => <div key={d} className="cal-dow">{d}</div>)}
        {cells.map((d, i) => (
          <div key={i} className={'cal-cell' + (d && iso(d) === todayIso ? ' today' : '') + (d ? '' : ' blank')}>
            {d && <span className="cal-num">{d}</span>}
            {d && (byDay[iso(d)] || []).slice(0, 3).map((e) => (
              <a key={e.key} href={e.link} target="_blank" rel="noreferrer" className={'cal-ev ' + e.kind} title={`${KIND[e.kind]}: ${e.title}`}>{e.title}</a>
            ))}
            {d && (byDay[iso(d)] || []).length > 3 && <span className="muted small">+{byDay[iso(d)].length - 3} more</span>}
          </div>
        ))}
      </div>
      <div className="cal-legend"><span className="cal-ev govt">Government</span><span className="cal-ev drive">Hiring drive</span><span className="cal-ev followup">Follow up</span></div>
    </div>
  )
}

export default function TopPicks({ go }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [tab, setTab] = usePersist('picks.tab', 'must')
  const load = () => get('/api/picks').then((x) => { setD(x); setErr('') }).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  useOnEvent((ev) => { if (ev.type === 'task_done') load() }, [])
  const open = d ? d.drives.filter((x) => x.status === 'open').length : 0
  return (
    <>
      <PageHeader title="Top picks" sub="The jobs you should apply to first, hiring drives and last dates">
        <TaskButton name="drives_check" label="Check hiring drives now" onDone={load} />
      </PageHeader>
      {err && <p className="error">{err} <button onClick={load}>Try again</button></p>}
      {!d && !err && <div className="skeleton" />}
      {d && (
        <>
          {d.closing.length > 0 && (
            <div className="callout warn-callout">
              <Timer size={18} /> <b>Closing within 7 days:</b>{' '}
              {d.closing.map((e, i) => (
                <span key={e.key}>{i > 0 && ' · '}<a href={e.link} target="_blank" rel="noreferrer">{e.title}</a> ({daysLeft(e.date) === 0 ? 'today' : `${daysLeft(e.date)}d`})</span>
              ))}
            </div>
          )}
          <div className="segmented big">
            <button className={tab === 'must' ? 'on' : ''} onClick={() => setTab('must')}><Flame size={15} /> Must apply ({d.must.length})</button>
            <button className={tab === 'drives' ? 'on' : ''} onClick={() => setTab('drives')}><Megaphone size={15} /> Hiring drives ({open} open)</button>
            <button className={tab === 'calendar' ? 'on' : ''} onClick={() => setTab('calendar')}><CalendarDays size={15} /> Last dates ({d.calendar.length})</button>
          </div>
          {tab === 'must' && <MustApply rows={d.must} hasProfile={d.has_profile} go={go} onMarked={load} />}
          {tab === 'drives' && <Drives rows={d.drives} />}
          {tab === 'calendar' && <Calendar events={d.calendar} />}
        </>
      )}
    </>
  )
}
