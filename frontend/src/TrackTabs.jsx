import React, { useEffect, useState } from 'react'
import { get } from './api.js'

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
