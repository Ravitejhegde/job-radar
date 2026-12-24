import React, { useEffect, useState } from 'react'
import { get } from './api.js'

const TABLES = [['source', 'Where the job came from'], ['resume', 'Resume you sent'], ['match', 'How well your skills match'], ['speed', 'How soon after posting you applied']]

function Report() {
  const [r, setR] = useState(null)
  useEffect(() => { get('/api/report').then(setR).catch(() => {}) }, [])
  if (!r) return null
  const t = r.total
  return (
    <div className="card">
      <h3>What gets you tests and interviews</h3>
      {t.sent === 0 ? <p className="muted">This fills up as you apply.</p> : (
        <>
          <p>{t.rate === null ? 'It is too early for a rate.' : <><b>{t.rate}%</b> of {t.finished} applications led to a test or interview.</>}
            {t.waiting > 0 && ` ${t.waiting} more ${t.waiting === 1 ? 'is' : 'are'} under ${r.wait_days} days old without a reply, so not counted yet.`}</p>
          {r.findings.length > 0
            ? <ul className="findings">{r.findings.map((f) => <li key={f}>{f}</li>)}</ul>
            : <p className="muted small">No clear difference between groups yet. Each group needs at least {r.enough} finished applications before Job Radar compares it.</p>}
          <div className="report-grid">
            {TABLES.map(([k, title]) => (
              <table key={k} className="table small">
                <thead><tr><th>{title}</th><th>Sent</th><th>Tests and interviews</th></tr></thead>
                <tbody>{r.tables[k].map((g) => (
                  <tr key={g.name}><td>{g.name}</td><td>{g.sent}</td>
                    <td>{g.good} of {g.finished}{g.few ? <span className="muted"> (too few to judge)</span> : <b> · {g.rate}%</b>}</td></tr>
                ))}</tbody>
              </table>
            ))}
          </div>
        </>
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
    <>
    <Report />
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
    </>
  )
}
