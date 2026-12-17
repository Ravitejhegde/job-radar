import React, { useEffect, useState } from 'react'
import { get, post } from './api.js'
import { Badge, Chips, Field, MatchBar, TaskButton, usePersist } from './ui.jsx'

const LEVELS = ['fresher', 'entry', 'unclear', 'intern', 'senior']
const TIERS = [{ value: 1, label: 'Tier 1' }, { value: 2, label: 'Tier 2' }, { value: 0, label: 'Other' }]

export default function PrivateTab({ meta, goProfile }) {
  const [f, setF] = usePersist('private.filters', null) // remembered between visits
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
        must_skills: [], tiers: [], days: 14, keyword: '',
        exclude_companies: d.exclude_companies, verdicts: ['apply', 'maybe'],
        min_score: 0, min_match: 0, show_tracked: false,
      })
    })
  }, [meta.has_profile])

  const run = () => {
    if (!f) return
    post('/api/private/search', f).then(setRes).catch((e) => setError(e.message))
  }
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
        <TaskButton name="private_fetch" label="Fetch new jobs" onDone={run} />
        <Chips label="City" options={meta.options.cities} value={f.cities} onChange={set('cities')} />
        <label className="check"><input type="checkbox" checked={f.include_remote} onChange={(e) => set('include_remote')(e.target.checked)} /> Include remote India</label>
        <Chips label="Experience level" options={LEVELS} value={f.levels} onChange={set('levels')} />
        <Chips label="Role area" options={meta.options.families} value={f.families} onChange={set('families')} />
        <Chips label="Job type" options={meta.options.job_types} value={f.job_types} onChange={set('job_types')} />
        <Chips label="Work mode" options={meta.options.work_modes} value={f.work_modes} onChange={set('work_modes')} />
        <Chips label="Must mention" options={skills} value={f.must_skills} onChange={set('must_skills')} />
        <Chips label="Company tier" options={TIERS} value={f.tiers} onChange={set('tiers')} />
        <Field label="Posted within">
          <select value={f.days} onChange={(e) => set('days')(Number(e.target.value))}>
            {[1, 3, 7, 14, 30, 60].map((d) => <option key={d} value={d}>{d} days</option>)}
          </select>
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
        <input className="search" placeholder="Search title, company or job text" value={f.keyword} onChange={(e) => set('keyword')(e.target.value)} />
        {error && <p className="error">{error}</p>}
        {res && (
          <>
            <p className="hint">{res.note || `${res.hits.length} of ${res.total} recent jobs match. Best match with your skills first.`}</p>
            <table>
              <thead>
                <tr><th>Match</th><th>Score</th><th>Job</th><th>Where</th><th>Level</th><th>Type</th><th>Your skills found</th></tr>
              </thead>
              <tbody>
                {res.hits.map((h) => (
                  <tr key={h.id} className={pick && pick.id === h.id ? 'sel' : ''} onClick={() => setPick(h)}>
                    <td><MatchBar value={h.match} /></td>
                    <td><Badge kind={h.verdict}>{h.score}</Badge></td>
                    <td><b>{h.title}</b>{h.new && <span className="new">NEW</span>}<div className="sub">{h.company}{h.tier === 1 ? ' ★' : ''}</div></td>
                    <td>{h.where}<div className="sub">{h.mode}</div></td>
                    <td>{h.level}</td>
                    <td>{h.type}</td>
                    <td className="sub">{h.matched.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
      {pick && <JobDrawer hit={pick} ai={meta.ai} onClose={() => setPick(null)} onMarked={() => { setPick(null); run() }} />}
    </div>
  )
}

function JobDrawer({ hit, ai, onClose, onMarked }) {
  const [job, setJob] = useState(null)
  const [fit, setFit] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setJob(null)
    setFit(null)
    get(`/api/private/job/${hit.id}`).then(setJob)
  }, [hit.id])
  const mark = async (status) => {
    await post('/api/status', { url: hit.link, company: hit.company, title: hit.title, status })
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
        <a className="button primary" href={hit.link} target="_blank" rel="noreferrer">Open job</a>
        <button onClick={() => mark('applied')}>Mark applied</button>
        <button onClick={() => mark('not_interested')}>Not interested</button>
      </div>
      <p className="hint">Form filler: <code>uv run python -m assist apply {hit.id}</code></p>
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
          {job.reasons.length > 0 && <><h4>Why the radar picked it</h4><ul>{job.reasons.map((r) => <li key={r}>{r}</li>)}</ul></>}
          {Object.keys(job.evidence).length > 0 && <ul className="sub">{Object.entries(job.evidence).map(([k, v]) => <li key={k}><i>{k}:</i> {v}</li>)}</ul>}
          <h4>Job description</h4>
          <div className="jd">{job.description || '(no description stored)'}</div>
        </>
      )}
    </div>
  )
}
