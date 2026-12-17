import React, { useEffect, useState } from 'react'
import { Briefcase, CalendarClock, Cpu, Landmark, Send, Sparkles, TrendingUp } from 'lucide-react'
import { get } from './api.js'
import { Badge, Kpi, MatchBar, PageHeader, TaskButton, timeAgo, useOnEvent } from './ui.jsx'

export default function Dashboard({ go, meta }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = () => get('/api/dashboard').then((x) => { setD(x); setErr('') }).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  useOnEvent((ev) => { if (ev.type === 'task_done') load() }, [])
  if (err) return (
    <div className="card empty">
      <h3>The dashboard could not load</h3>
      <p className="error">{err}</p>
      <button className="primary" onClick={load}>Try again</button>
    </div>
  )
  if (!d) return <><PageHeader title="Dashboard" sub="Loading…" /><div className="skeleton" /></>
  const noJobs = !d.jobs || d.jobs.tracked_30d === undefined
  const j = d.jobs || {}
  const a = d.apps || {}
  return (
    <>
      <PageHeader title="Dashboard" sub={`Last job search: ${timeAgo(j.last_fetch)}`}>
        <TaskButton name="private_fetch" label="Find new jobs now" onDone={load} />
      </PageHeader>
      {!d.has_profile && (
        <div className="callout">
          <b>Start here:</b> fill in your profile so Job Radar can rank jobs for you.{' '}
          <button className="primary" onClick={() => go('profile')}>Open My profile</button>
        </div>
      )}
      {d.errors && d.errors.length > 0 && <p className="warn">Some parts could not load: {d.errors.join('; ')}</p>}
      {noJobs && d.has_profile && (
        <div className="card empty hero">
          <h2>No jobs found yet</h2>
          <p className="muted">Press the button: Job Radar searches every company on its list (1 to 3 minutes). After that it searches again every hour by itself.</p>
          <TaskButton name="private_fetch" label="Find new jobs now" onDone={load} />
        </div>
      )}
      <div className="kpis">
        <Kpi icon={Sparkles} label="New for you (24h)" value={j.new_24h ?? "–"} tone="accent" sub="matches your profile" onClick={() => { localStorage.setItem('jr.private.go24', '1'); localStorage.setItem('jr.private.hours24', '1'); go('jobs') }} />
        <Kpi icon={Cpu} label="All IT jobs (24h)" value={j.it_24h ?? 0} sub="any role, all India" onClick={() => { localStorage.setItem('jr.it.hours24', '1'); go('it') }} />
        <Kpi icon={Briefcase} label="Match you (7 days)" value={j.matching_7d} onClick={() => go('jobs')} />
        <Kpi icon={Landmark} label="Govt jobs you can apply" value={d.govt.eligible} sub={d.govt.total ? `of ${d.govt.total} notices` : ''} onClick={() => go('govt')} />
        <Kpi icon={Send} label="Applied this week" value={a.applied} sub={`${a.total_applied || 0} all time`} onClick={() => go('apps')} />
        <Kpi icon={TrendingUp} label="Interviews (7 days)" value={a.interviews} tone={a.interviews ? 'good' : ''} onClick={() => go('apps')} />
        <Kpi icon={CalendarClock} label="Closing in 14 days" value={d.closing.length} tone={d.closing.length ? 'warn' : ''} onClick={() => go('govt')} />
      </div>
      <div className="dash-grid">
        <section className="panel">
          <div className="panel-head"><h3>Best matches this week</h3><button className="ghost" onClick={() => go('jobs')}>All jobs →</button></div>
          {d.top.length === 0 ? <p className="muted pad">No matches yet. Press “Find new jobs now”.</p> : (
            <table className="grid-table">
              <tbody>
                {d.top.map((h) => (
                  <tr key={h.id} onClick={() => window.open(h.link, '_blank')}>
                    <td><div className="t1">{h.title}{h.new && <span className="pill new">NEW</span>}</div><div className="t2">{h.company} · {h.where}</div></td>
                    <td className="right"><MatchBar value={h.match} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className="panel">
          <div className="panel-head"><h3>Deadlines</h3><button className="ghost" onClick={() => go('govt')}>Government →</button></div>
          {d.closing.length === 0 ? <p className="muted pad">No deadlines in the next 14 days.</p> : (
            <ul className="list">
              {d.closing.map((r) => (
                <li key={r.id}>
                  <a href={r.link} target="_blank" rel="noreferrer">{r.title}</a>
                  <div className="t2">{r.org} · <span className={r.days_left <= 3 ? 'urgent' : ''}>{r.days_left} days left</span> <Badge kind={r.status}>{r.status.replace('_', ' ')}</Badge></div>
                </li>
              ))}
            </ul>
          )}
          {d.follow_ups.length > 0 && (
            <>
              <div className="panel-head"><h3>Follow-ups due</h3></div>
              <ul className="list">
                {d.follow_ups.map((f) => <li key={f.url}><a href={f.url} target="_blank" rel="noreferrer">{f.title || f.url}</a><div className="t2">{f.company} · applied {f.date}</div></li>)}
              </ul>
            </>
          )}
        </section>
      </div>
      {!meta.ai && <p className="muted small">AI is off. Everything still works; AI only helps with long answers. <button className="link" onClick={() => go('setup')}>Turn it on</button></p>}
    </>
  )
}
