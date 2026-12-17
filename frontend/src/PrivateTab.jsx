import React, { useEffect, useRef, useState } from 'react'
import { get, post } from './api.js'
import { ApplyLink, Badge, Chips, Field, MatchBar, TaskButton, useOnEvent, usePersist } from './ui.jsx'

const LEVELS = ['fresher', 'entry', 'unclear', 'intern', 'senior']
const TIERS = [{ value: 1, label: 'Top companies' }, { value: 2, label: 'Well-known' }, { value: 0, label: 'Other' }]
const POSTED = [[24, '24 hours'], [48, '48 hours'], [72, '3 days'], [168, '7 days'], [336, '14 days'], [720, '30 days'], [1440, '60 days']]
const PAGE = 100

export default function PrivateTab({ meta, goProfile }) {
  const [f, setF] = usePersist('private.filters', null) // remembered between visits
  // The dashboard's "New for you in 24 hours" opens this page at 24 hours with the default filters.
  useEffect(() => {
    if (localStorage.getItem('jr.private.go24') !== '1') return
    localStorage.removeItem('jr.private.go24')
    setF(null)
  }, [])
  const [skills, setSkills] = useState([])
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const [pick, setPick] = useState(null)

  useEffect(() => {
    if (!meta.has_profile) return
    get('/api/private/defaults').then((d) => {
      setSkills(d.skills)
      setF((cur) => cur || {
        cities: d.cities, include_remote: d.include_remote, levels: d.levels,
        families: d.families, job_types: d.job_types, work_modes: d.work_modes,
        must_skills: [], tiers: [], days: 14,
        hours: localStorage.getItem('jr.private.hours24') === '1' ? (localStorage.removeItem('jr.private.hours24'), 24) : 168,
        sort: 'relevance', keyword: '', sources: [], hide_btech_only: false, batch_year: '',
        exclude_companies: d.exclude_companies, verdicts: ['apply', 'maybe'],
        min_score: 0, min_match: 0, show_tracked: false,
      })
    })
  }, [meta.has_profile])

  const [presets, setPresets] = usePersist('private.presets', [])
  const [more, setMore] = useState(false)
  const run = () => {
    if (!f) return
    setError('')
    post('/api/private/search', { ...f, hours: f.hours || 168, offset: 0, limit: PAGE })
      .then(setRes).catch((e) => setError(e.message))
  }
  const loadMore = () => {
    if (!res || more || res.hits.length >= res.total_hits) return
    setMore(true)
    post('/api/private/search', { ...f, hours: f.hours || 168, offset: res.hits.length, limit: PAGE })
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

  if (!meta.has_profile)
    return (
      <div className="card empty">
        <p>Save your profile first. The search uses your skills, roles and cities.</p>
        <button className="primary" onClick={goProfile}>Go to My profile</button>
      </div>
    )
  if (!f) return <p>Loading…</p>
  const set = (k) => (v) => setF({ ...f, [k]: v })
  return (
    <div className="split">
      <aside className="filters card">
        <TaskButton name="private_fetch" label="Find new jobs now" onDone={run} />
        <Field label="Posted within">
          <div className="seg">
            {POSTED.slice(0, 4).map(([h, l]) => (
              <button key={h} type="button" className={(f.hours || 168) === h ? 'on' : ''} onClick={() => set('hours')(h)}>{l}</button>
            ))}
          </div>
          <select style={{ marginTop: 6 }} value={f.hours || 168} onChange={(e) => set('hours')(Number(e.target.value))}>
            {POSTED.map(([h, l]) => <option key={h} value={h}>{l}</option>)}
          </select>
        </Field>
        <div className="presets">
          {presets.map((p) => (
            <span key={p.name} className="preset">
              <button type="button" onClick={() => setF({ ...p.f })}>{p.name}</button>
              <button type="button" title="Delete" onClick={() => setPresets(presets.filter((x) => x.name !== p.name))}>×</button>
            </span>
          ))}
          <button type="button" className="ghost" onClick={() => {
            const name = window.prompt('Name for these filters, e.g. Bengaluru fresher 48h')
            if (name) setPresets([...presets.filter((x) => x.name !== name), { name, f }])
          }}>+ Save filters</button>
        </div>
        <Chips label="City" options={meta.options.cities} value={f.cities} onChange={set('cities')} />
        <label className="check"><input type="checkbox" checked={f.include_remote} onChange={(e) => set('include_remote')(e.target.checked)} /> Include remote India</label>
        <Chips label="Experience level" options={LEVELS} value={f.levels} onChange={set('levels')} />
        <Chips label="Role area" options={meta.options.families} value={f.families} onChange={set('families')} />
        <Chips label="Job type" options={meta.options.job_types} value={f.job_types} onChange={set('job_types')} />
        <Chips label="Work mode" options={meta.options.work_modes} value={f.work_modes} onChange={set('work_modes')} />
        <Chips label="Must mention" options={skills} value={f.must_skills} onChange={set('must_skills')} />
        <Chips label="Company tier" options={TIERS} value={f.tiers} onChange={set('tiers')} />
        {res && res.sources && res.sources.length > 1 && (
          <Chips label="Source" options={res.sources} value={f.sources || []} onChange={set('sources')} />
        )}
        <label className="check"><input type="checkbox" checked={!!f.hide_btech_only} onChange={(e) => set('hide_btech_only')(e.target.checked)} /> Hide B.E/B.Tech-only jobs</label>
        <Field label="My batch year" hint="Hides jobs that ask only for other batches">
          <input value={f.batch_year || ''} placeholder="e.g. 2025" onChange={(e) => set('batch_year')(e.target.value.replace(/\D/g, '').slice(0, 4))} />
        </Field>
        <Field label={`Min skill match: ${f.min_match}%`}>
          <input type="range" min="0" max="100" step="5" value={f.min_match} onChange={(e) => set('min_match')(Number(e.target.value))} />
        </Field>
        <Field label={`Min radar score: ${f.min_score}`}>
          <input type="range" min="0" max="100" step="5" value={f.min_score} onChange={(e) => set('min_score')(Number(e.target.value))} />
        </Field>
        <Chips label="Screen verdict" options={['apply', 'maybe', 'skip']} value={f.verdicts} onChange={set('verdicts')} />
        <Field label="Hide companies (comma separated)">
          <input value={f.exclude_companies.join(', ')} onChange={(e) => set('exclude_companies')(e.target.value.split(',').map((x) => x.trim()).filter(Boolean))} />
        </Field>
        <label className="check"><input type="checkbox" checked={f.show_tracked} onChange={(e) => set('show_tracked')(e.target.checked)} /> Show jobs I already marked</label>
      </aside>
      <section className="results">
        <div className="results-bar">
          <input className="search" placeholder="Search title, company or job text" value={f.keyword} onChange={(e) => set('keyword')(e.target.value)} />
          <SortToggle value={f.sort || 'relevance'} onChange={set('sort')} />
        </div>
        {error && <p className="error">{error}</p>}
        {res && (
          <>
            <p className="hint">{res.note || `${res.total_hits} jobs match, ${(f.sort || 'relevance') === 'freshness' ? 'newest first' : 'best first'}. Showing ${res.hits.length}.`}</p>
            <table>
              <thead>
                <tr><th>Match</th><th>Score</th><th>Job</th><th>Where</th><th>Level</th><th>Type</th><th>Your skills found</th></tr>
              </thead>
              <tbody>
                {res.hits.map((h, n) => (
                  <React.Fragment key={h.id}>
                  {(f.sort || 'relevance') === 'relevance' && !h.strong && (n === 0 || res.hits[n - 1].strong) && (
                    <tr className="group-row"><td colSpan={7}>Lower relevance: still shown, never hidden</td></tr>
                  )}
                  <tr className={pick && pick.id === h.id ? 'sel' : ''} onClick={() => setPick(h)}>
                    <td><MatchBar value={h.match} /></td>
                    <td><Badge kind={h.verdict}>{h.score}</Badge></td>
                    <td><b>{h.title}</b>{h.new && <span className="new">NEW</span>}<div className="sub">{h.company}{h.tier === 1 ? ' ★' : ''} · {postedAgo(h.posted)}</div></td>
                    <td>{h.where}<div className="sub">{h.mode}</div></td>
                    <td><LevelCell h={h} /></td>
                    <td>{h.type}</td>
                    <td className="sub">{h.matched.join(', ')}
                      {h.degree === 'btech_only' && <div><span className="badge skip">B.Tech only</span></div>}
                      {h.batches.length > 0 && <div><span className="badge">Batch {h.batches.join(', ')}</span></div>}
                    </td>
                  </tr>
                  </React.Fragment>
                ))}
              </tbody>
            </table>
            <div ref={sentinel} className="hint" style={{ padding: 12, textAlign: 'center' }}>
              {res.hits.length < res.total_hits ? (more ? 'Loading more…' : <button onClick={loadMore}>Load more</button>) : res.total_hits > 0 && 'That is every matching job.'}
            </div>
          </>
        )}
      </section>
      {pick && <JobDrawer hit={pick} ai={meta.ai} onClose={() => setPick(null)} onMarked={() => { setPick(null); run() }} />}
    </div>
  )
}

export function JobDrawer({ hit, ai, onClose, onMarked }) {
  const [job, setJob] = useState(null)
  const [fit, setFit] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setJob(null)
    setFit(null)
    get(`/api/private/job/${hit.id}`).then(setJob)
  }, [hit.id])
  const mark = async (status) => {
    await post('/api/status', { url: hit.link, company: hit.company, title: hit.title, status, job_id: hit.id })
    onMarked()
  }
  const checkFit = async () => {
    setBusy(true)
    try { setFit(await post(`/api/private/job/${hit.id}/fit`)) } catch (e) { setFit({ error: e.message }) }
    setBusy(false)
  }
  return (
    <div className="drawer">
      <button className="close" onClick={onClose}>×</button>
      <h2>{hit.title}</h2>
      <p className="sub">{hit.company} · {hit.where} · {hit.type} · {hit.level}</p>
      <div className="row">
        <ApplyLink url={hit.link} jobId={hit.id} company={hit.company} title={hit.title}>Apply (autofill)</ApplyLink>
        <a className="button" href={hit.link} target="_blank" rel="noreferrer">Just open</a>
        <button onClick={() => mark('applied')}>Mark applied</button>
        <button onClick={() => mark('saved')}>Save for later</button>
        <button onClick={() => mark('not_interested')}>Not interested</button>
      </div>

      {ai && <button disabled={busy} onClick={checkFit}>{busy ? 'Asking AI…' : 'AI fit check'}</button>}
      {fit && (fit.error ? <p className="error">{fit.error}</p> : (
        <div className="card fit">
          <h3>AI fit {fit.fit}/100 <Badge kind={fit.verdict}>{fit.verdict}</Badge></h3>
          <p>{fit.reason}</p>
          <p><b>Matched:</b> {fit.matched_skills.join(', ') || '-'}</p>
          <p><b>Missing:</b> {fit.missing_skills.join(', ') || '-'}</p>
        </div>
      ))}
      {job && (
        <>
          {job.level && (
            <p className="level-box"><b>Experience level: {job.level}</b> <span className={'conf ' + job.level_conf}>{job.level_conf} confidence</span><br />
              <span className="sub">{job.level_why}{job.level_quote && job.level_quote !== hit.title ? <> · “{job.level_quote}”</> : null}</span></p>
          )}
          {job.reasons.length > 0 && <><h4>Why the radar picked it</h4><ul>{job.reasons.map((r) => <li key={r}>{r}</li>)}</ul></>}
          {Object.keys(job.evidence).length > 0 && <ul className="sub">{Object.entries(job.evidence).map(([k, v]) => <li key={k}><i>{k}:</i> {v}</li>)}</ul>}
          <h4>Job description</h4>
          <div className="jd">{job.description || '(no description stored)'}</div>
        </>
      )}
    </div>
  )
}


export function SortToggle({ value, onChange }) {
  return (
    <div className="seg sort" title="Order of the list">
      <button type="button" className={value === 'relevance' ? 'on' : ''} onClick={() => onChange('relevance')}>Most relevant</button>
      <button type="button" className={value === 'freshness' ? 'on' : ''} onClick={() => onChange('freshness')}>Newest first</button>
    </div>
  )
}

export function postedAgo(iso) {
  if (!iso) return 'date unknown'
  const t = new Date(iso.length <= 10 ? iso + 'T00:00:00Z' : iso).getTime()
  if (Number.isNaN(t)) return 'date unknown'
  const h = Math.max(0, Math.round((Date.now() - t) / 36e5))
  if (h < 1) return 'posted just now'
  if (h < 24) return `posted ${h}h ago`
  const d = Math.round(h / 24)
  return `posted ${d} day${d === 1 ? '' : 's'} ago`
}


const CONF = { high: 'Sure', medium: 'Fairly sure', low: 'Not sure' }
export function LevelCell({ h }) {
  return (
    <span title={(h.level_why || '') + (h.level_quote ? `\n“${h.level_quote}”` : '')}>
      {h.level} {h.level_conf && <span className={'conf-dot ' + h.level_conf} title={CONF[h.level_conf]} />}
      {h.level_why && <div className="sub why">{h.level_why}</div>}
    </span>
  )
}
