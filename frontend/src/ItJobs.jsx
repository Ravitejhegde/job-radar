import React, { useEffect, useRef, useState } from 'react'
import { get, post } from './api.js'
import { Badge, Chips, Field, MatchBar, TaskButton, useOnEvent, usePersist } from './ui.jsx'
import { JobDrawer, LevelCell, SortToggle, postedAgo } from './PrivateTab.jsx'

const LEVELS = ['intern', 'fresher', 'entry', 'unclear', 'senior']
const TIERS = [{ value: 1, label: 'Top companies' }, { value: 2, label: 'Well-known' }, { value: 0, label: 'Other' }]
const POSTED = [[24, '24 hours'], [48, '48 hours'], [72, '3 days'], [168, '7 days'], [336, '14 days'], [720, '30 days'], [1440, '60 days']]
const PAGE = 100
const START = {
  cities: [], include_remote: true, levels: [], families: [], job_types: [], work_modes: [],
  tiers: [], hours: 168, keyword: '', sources: [], exclude_companies: [], show_tracked: true, sort: 'freshness',
}

// Every IT job in India: all roles and levels. Your profile is used only to show a skill match.
export default function ItJobs({ meta }) {
  const [f, setF] = usePersist('it.filters', START)
  const [families, setFamilies] = useState([])
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const [pick, setPick] = useState(null)
  const [more, setMore] = useState(false)

  useEffect(() => {
    get('/api/it/options').then((o) => setFamilies(o.families)).catch(() => {})
    if (localStorage.getItem('jr.it.hours24') === '1') {
      localStorage.removeItem('jr.it.hours24')
      setF({ ...START, hours: 24 })
    }
  }, [])

  const body = (offset) => ({ ...START, ...f, offset, limit: PAGE })
  const run = () => {
    setError('')
    post('/api/it/search', body(0)).then(setRes).catch((e) => setError(e.message))
  }
  const loadMore = () => {
    if (!res || more || res.hits.length >= res.total_hits) return
    setMore(true)
    post('/api/it/search', body(res.hits.length))
      .then((r) => setRes((cur) => ({ ...cur, hits: [...cur.hits, ...r.hits] })))
      .finally(() => setMore(false))
  }
  const sentinel = useRef(null)
  useEffect(() => {
    if (!sentinel.current) return
    const io = new IntersectionObserver((es) => es[0].isIntersecting && loadMore(), { rootMargin: '400px' })
    io.observe(sentinel.current)
    return () => io.disconnect()
  })
  useOnEvent((ev) => { if (ev.type === 'task_done' && ev.name === 'private_fetch') run() }, [f])
  useEffect(() => {
    const t = setTimeout(run, 250)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f])

  const set = (k) => (v) => setF({ ...f, [k]: v })
  const hours = f.hours || 168
  return (
    <div className="split">
      <aside className="filters card">
        <TaskButton name="private_fetch" label="Find new jobs now" onDone={run} />
        <Field label="Posted within">
          <div className="seg">
            {POSTED.slice(0, 4).map(([h, l]) => (
              <button key={h} type="button" className={hours === h ? 'on' : ''} onClick={() => set('hours')(h)}>{l}</button>
            ))}
          </div>
          <select style={{ marginTop: 6 }} value={hours} onChange={(e) => set('hours')(Number(e.target.value))}>
            {POSTED.map(([h, l]) => <option key={h} value={h}>{l}</option>)}
          </select>
        </Field>
        <Chips label="Role area (none = all IT roles)" options={families} value={f.families} onChange={set('families')} />
        <Chips label="City (none = all India)" options={meta.options.cities} value={f.cities} onChange={set('cities')} />
        <label className="check"><input type="checkbox" checked={f.include_remote} onChange={(e) => set('include_remote')(e.target.checked)} /> Include remote India</label>
        <Chips label="Experience level (none = all)" options={LEVELS} value={f.levels} onChange={set('levels')} />
        <Chips label="Job type" options={meta.options.job_types} value={f.job_types} onChange={set('job_types')} />
        <Chips label="Work mode" options={meta.options.work_modes} value={f.work_modes} onChange={set('work_modes')} />
        <Chips label="Company tier" options={TIERS} value={f.tiers} onChange={set('tiers')} />
        {res && res.sources && res.sources.length > 1 && (
          <Chips label="Source" options={res.sources} value={f.sources || []} onChange={set('sources')} />
        )}
        <Field label="Hide companies (comma separated)">
          <input value={(f.exclude_companies || []).join(', ')} onChange={(e) => set('exclude_companies')(e.target.value.split(',').map((x) => x.trim()).filter(Boolean))} />
        </Field>
        <label className="check"><input type="checkbox" checked={f.show_tracked} onChange={(e) => set('show_tracked')(e.target.checked)} /> Show jobs I already marked</label>
        <button type="button" className="ghost" onClick={() => setF({ ...START })}>Reset filters</button>
      </aside>
      <section className="results">
        <div className="results-bar">
          <input className="search" placeholder="Search title, company, skill or job text" value={f.keyword} onChange={(e) => set('keyword')(e.target.value)} />
          <SortToggle value={f.sort || 'freshness'} onChange={set('sort')} />
        </div>
        {error && <p className="error">{error}</p>}
        {res && (
          <>
            <p className="hint">
              {res.note || `${res.total_hits} IT jobs, ${(f.sort || 'freshness') === 'freshness' ? 'newest first' : 'most relevant first'}. Showing ${res.hits.length}.`}
              {!res.note && !res.has_profile && f.sort === 'relevance' && ' Save My profile to rank by your skills too.'}
            </p>
            <table>
              <thead>
                <tr><th>Match</th><th>Score</th><th>Job</th><th>Role area</th><th>Where</th><th>Level</th><th>Type</th></tr>
              </thead>
              <tbody>
                {res.hits.map((h) => (
                  <tr key={h.id} className={pick && pick.id === h.id ? 'sel' : ''} onClick={() => setPick(h)}>
                    <td><MatchBar value={h.match} /></td>
                    <td><Badge kind={h.verdict}>{h.score}</Badge></td>
                    <td><b>{h.title}</b>{h.new && <span className="new">NEW</span>}<div className="sub">{h.company}{h.tier === 1 ? ' ★' : ''} · {postedAgo(h.posted)}</div></td>
                    <td className="sub">{h.families.join(', ')}</td>
                    <td>{h.where}<div className="sub">{h.mode}</div></td>
                    <td><LevelCell h={h} /></td>
                    <td>{h.type}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div ref={sentinel} className="hint" style={{ padding: 12, textAlign: 'center' }}>
              {res.hits.length < res.total_hits ? (more ? 'Loading more…' : <button onClick={loadMore}>Load more</button>) : res.total_hits > 0 && 'That is every IT job in this window.'}
            </div>
          </>
        )}
      </section>
      {pick && <JobDrawer hit={pick} ai={meta.ai && meta.has_profile} onClose={() => setPick(null)} onMarked={() => { setPick(null); run() }} />}
    </div>
  )
}
