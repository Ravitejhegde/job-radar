import React, { useEffect, useState } from 'react'
import { get, post } from './api.js'

export function ApplicationsTab({ meta }) {
  const [data, setData] = useState(null)
  const load = () => get('/api/applications').then(setData)
  useEffect(() => { load() }, [])
  if (!data) return <p>Loading…</p>
  const change = async (e, status) => {
    await post('/api/status', { url: e.url, company: e.company, title: e.title, status })
    load()
  }
  return (
    <div className="card">
      {data.follow_ups.length > 0 && (
        <div className="warn">
          <b>Follow-ups due ({data.follow_ups.length})</b>
          <ul>{data.follow_ups.map((f) => <li key={f.url}><a href={f.url} target="_blank" rel="noreferrer">{f.title || f.url}</a> - {f.company}, applied {f.date}</li>)}</ul>
        </div>
      )}
      {data.rows.length === 0 ? <p>No applications yet. Mark jobs as applied in Private jobs.</p> : (
        <table>
          <thead><tr><th>Date</th><th>Job</th><th>Status</th></tr></thead>
          <tbody>
            {data.rows.map((e) => (
              <tr key={e.url}>
                <td>{e.date}</td>
                <td><a href={e.url} target="_blank" rel="noreferrer"><b>{e.title || e.url}</b></a><div className="sub">{e.company}</div></td>
                <td>
                  <select value={e.status} onChange={(ev) => change(e, ev.target.value)}>
                    {meta.options.statuses.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export function NumbersTab() {
  const [data, setData] = useState(null)
  useEffect(() => { get('/api/numbers').then(setData) }, [])
  if (!data) return <p>Loading…</p>
  const w = data.week
  const max = Math.max(1, ...data.weekly.map((r) => r.applied))
  return (
    <div className="card">
      <div className="metrics">
        {[['Applied (7 days)', w.applied], ['Replies', w.replies], ['Interviews', w.interviews], ['Offers', w.offers], ['Still open', w.open_applications]].map(([k, v]) => (
          <div key={k} className="metric"><div className="v">{v}</div><div className="k">{k}</div></div>
        ))}
      </div>
      <h3>Applications per week</h3>
      <div className="bars">
        {data.weekly.map((r) => (
          <div key={r.week} className="bar" title={`${r.week}: ${r.applied} applied, ${r.interviews} interviews`}>
            <span className="n">{r.applied}</span>
            <div style={{ height: `${(r.applied / max) * 120}px` }} />
            <span className="w">{r.week.slice(5)}</span>
          </div>
        ))}
      </div>
      <p className="hint">All time: {w.total_applied} applications.</p>
    </div>
  )
}
