import React, { useEffect, useMemo, useState } from 'react'
import { get } from './api.js'
import { Badge, Chips, Field, TaskButton } from './ui.jsx'

const STATUSES = [
  { value: 'eligible', label: 'Eligible' },
  { value: 'check', label: 'Check yourself' },
  { value: 'not_eligible', label: 'Not eligible' },
  { value: 'closed', label: 'Closed' },
]

export default function GovtTab({ goProfile }) {
  const [data, setData] = useState(null)
  const [status, setStatus] = useState(['eligible', 'check'])
  const [types, setTypes] = useState([])
  const [states, setStates] = useState([])
  const [within, setWithin] = useState(0)
  const [kw, setKw] = useState('')
  const [open, setOpen] = useState(null)
  const load = () => get('/api/govt/notices').then(setData)
  useEffect(() => { load() }, [])

  const rows = useMemo(() => {
    if (!data) return []
    const k = kw.toLowerCase()
    return data.rows
      .filter((r) => !status.length || status.includes(r.status))
      .filter((r) => !types.length || types.includes(r.type))
      .filter((r) => !states.length || states.includes(r.state))
      .filter((r) => !within || (r.days_left !== null && r.days_left <= within))
      .filter((r) => !k || `${r.title} ${r.org} ${r.posts.join(' ')}`.toLowerCase().includes(k))
      .sort((a, b) => (a.days_left ?? 9999) - (b.days_left ?? 9999))
  }, [data, status, types, states, within, kw])

  if (!data) return <p>Loading…</p>
  const all = data.rows
  const uniq = (key) => [...new Set(all.map((r) => r[key]))].sort()
  const count = (s) => all.filter((r) => r.status === s).length
  return (
    <div className="split">
      <aside className="filters card">
        <TaskButton name="govt_check" label="Check government sites now" onDone={load} />
        {!data.has_profile && (
          <p className="warn">Save your profile (with date of birth and category) to see eligibility. <button className="link" onClick={goProfile}>Go</button></p>
        )}
        <Chips label="Status" options={STATUSES} value={status} onChange={setStatus} />
        <Chips label="Organisation type" options={uniq('type')} value={types} onChange={setTypes} />
        <Chips label="State" options={uniq('state')} value={states} onChange={setStates} />
        <Field label="Closing within">
          <select value={within} onChange={(e) => setWithin(Number(e.target.value))}>
            {[0, 7, 14, 30, 60].map((d) => <option key={d} value={d}>{d ? `${d} days` : 'any time'}</option>)}
          </select>
        </Field>
        {data.sites.length > 0 && (
          <details>
            <summary>Site status ({data.sites.filter((s) => s.error).length} failed)</summary>
            <table className="small">
              <tbody>
                {data.sites.map((s) => (
                  <tr key={s.source}><td>{s.source}</td><td>{s.error ? <span className="error">{s.error}</span> : `${s.links} links, ${s.new} new`}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="hint">Fix a failed address in govt_sources.yaml.</p>
          </details>
        )}
      </aside>
      <section className="results">
        <input className="search" placeholder="Search post or organisation" value={kw} onChange={(e) => setKw(e.target.value)} />
        <p className="hint">
          Every notification you are eligible for is listed, whatever the post. {count('eligible')} eligible,{' '}
          {count('check')} to check yourself. Eligibility is checked on your PC.
        </p>
        {all.length === 0 && <p>No notices yet. Press "Check government sites now".</p>}
        <table>
          <thead><tr><th>Status</th><th>Notice</th><th>Organisation</th><th>Last date</th><th>Days left</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <React.Fragment key={r.id}>
                <tr onClick={() => setOpen(open === r.id ? null : r.id)} className={open === r.id ? 'sel' : ''}>
                  <td><Badge kind={r.status}>{STATUSES.find((s) => s.value === r.status)?.label}</Badge></td>
                  <td><b>{r.title}</b>{r.posts.length > 0 && <div className="sub">{r.posts.join(', ')}</div>}</td>
                  <td>{r.org}<div className="sub">{r.type} · {r.state}</div></td>
                  <td>{r.last_date || '-'}</td>
                  <td className={r.days_left !== null && r.days_left <= 7 ? 'urgent' : ''}>{r.days_left ?? '-'}</td>
                </tr>
                {open === r.id && (
                  <tr className="detail"><td colSpan="5">
                    {r.kannada && <p className="kn">{r.kannada}</p>}
                    {r.summary && <p>{r.summary}</p>}
                    {r.reasons.length > 0 && <ul>{r.reasons.map((x) => <li key={x}>{x}</li>)}</ul>}
                    {r.fee && <p><b>Fee:</b> {r.fee}</p>}
                    {r.selection && <p><b>Selection:</b> {r.selection}</p>}
                    <a className="button primary" href={r.link} target="_blank" rel="noreferrer">Open notification</a>
                    <span className="hint"> Read by {r.read_with || '-'}</span>
                  </td></tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
