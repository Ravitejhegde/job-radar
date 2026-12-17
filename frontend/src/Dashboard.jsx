import React, { useEffect, useState } from 'react'
import { Briefcase, CalendarClock, Landmark, Send, Sparkles, TrendingUp } from 'lucide-react'
import { get } from './api.js'
import { Badge, Kpi, MatchBar, PageHeader, TaskButton, timeAgo } from './ui.jsx'

export default function Dashboard({ go, meta }) {
  const [d, setD] = useState(null)
  const load = () => get('/api/dashboard').then(setD)
  useEffect(() => { load() }, [])
  if (!d) return <div className="skeleton" />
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
      <div className="kpis">
        <Kpi icon={Sparkles} label="New in 24 hours" value={j.new_24h} tone="accent" onClick={() => go('jobs')} />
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
