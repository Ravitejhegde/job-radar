import React, { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Copy, ExternalLink, FileText, Layers, Mail, Play, SkipForward, Sunrise } from 'lucide-react'
import { get, post } from './api.js'
import { JobDrawer } from './PrivateTab.jsx'
import { PageHeader, TaskButton, timeAgo, useOnEvent, usePersist } from './ui.jsx'

const WINDOWS = [{ h: 24, label: '24 hours' }, { h: 48, label: '48 hours' }, { h: 72, label: '3 days' }]
const TIER_TONE = { sure: 'good', likely: 'warn', check: 'neutral' }

// Apply settings shared by every Apply button on this page.
const OPTS = { queue: false, tailored: false, view: null }

function intent(h) {
  return fetch('/api/apply/intent', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, keepalive: true,
    body: JSON.stringify({ url: h.link, job_id: h.id, company: h.company, title: h.title, queue: OPTS.queue, tailored: OPTS.tailored, view: OPTS.view }),
  }).then((r) => r.json()).catch(() => ({}))
}

// The extension's bridge answers on this page, so we can open several tabs at once.
let EXT = null
window.addEventListener('message', (ev) => {
  if (ev.source === window && ev.data?.source === 'jobradar-ext' && ev.data.type === 'pong') EXT = ev.data.version
})
setTimeout(() => window.postMessage({ source: 'jobradar', type: 'ping' }, '*'), 300)

function Letter({ h, onClose }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { post('/api/apply/letter', { job_id: h.id }).then(setD).catch((e) => setErr(e.message)) }, [h.id])
  const copy = (t) => navigator.clipboard?.writeText(t)
  const parts = [['cover_letter', 'Cover letter'], ['why_company', `Why ${h.company}?`], ['about_project', 'About your project']]
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="card modal" onClick={(e) => e.stopPropagation()}>
        <h3>Text for {h.title} at {h.company}</h3>
        {err && <p className="error">{err}</p>}
        {!d && !err && <div className="spinner" />}
        {d && <p className="muted small">{d.made_with === 'ai' ? 'Written by AI from your profile and this job. Read it before you use it.' : 'Made from your profile (AI is off or busy). Edit it to sound like you.'}</p>}
        {d && parts.filter(([k]) => d[k]).map(([k, label]) => (
          <div key={k} className="letter">
            <div className="row"><b>{label}</b><button className="ghost" onClick={() => copy(d[k])}><Copy size={14} /> Copy</button></div>
            <textarea rows={k === 'cover_letter' ? 10 : 4} defaultValue={d[k]} />
          </div>
        ))}
        <div className="row" style={{ justifyContent: 'flex-end' }}>
          <a className="button" href={`/api/apply/resume.pdf?job_id=${h.id}`} target="_blank" rel="noreferrer"><FileText size={14} /> Resume PDF for this job</a>
          <button onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

function Row({ h, n, opened, onOpened, onOpen, onMark, asking, setAsking, onLetter }) {
  const manual = h.apply_kind === 'manual'
  const [warn, setWarn] = useState('')
  const open = async () => {
    const pending = manual ? null : intent(h) // register first, so the page fills when it loads
    window.open(h.link, '_blank', 'noopener')
    setAsking(h.id)
    onOpened?.()
    if (pending) {
      const r = await pending
      const same = (r.prior || []).filter((x) => x.same_role)
      if (same.length) setWarn(`You applied for "${same[0].title}" here ${same[0].days_ago} days ago. Some companies ignore a repeat within 6 months.`)
    }
  }
  return (
    <div className={'card today-row' + (h.applied ? ' done' : '')}>
      <div className="pick-rank">{h.applied ? <CheckCircle2 size={20} /> : n}</div>
      <div className="pick-body">
        <div className="pick-title">
          <a href="#" onClick={(e) => { e.preventDefault(); onOpen(h) }}><b>{h.title}</b></a>
          <span className={'pill ' + TIER_TONE[h.tier]} title={h.level_why}>{h.tier_label}</span>
          {h.unread && <span className="pill neutral" title="Radar could not open this job's own page. Check the years it asks for before you apply.">Page not read</span>}
          {opened && !h.applied && <span className="pill neutral" title="You opened this one already">Opened</span>}
          {!h.near && <span className="pill neutral" title="Outside your cities">Other city</span>}
          {h.degree === 'btech_only' && <span className="pill warn">B.E/B.Tech only</span>}
          {h.batches?.length > 0 && <span className="pill neutral">Batch {h.batches.join(', ')}</span>}
          {h.applied_before?.length > 0 && <span className="pill warn" title={'You applied here before: ' + h.applied_before.join('; ')}>Applied here before</span>}
        </div>
        <div className="sub">{h.company} · {h.where || 'India'} · posted {timeAgo(h.posted)}</div>
        {!h.unread && h.level_quote && h.level_quote !== h.title && <div className="quote">“{h.level_quote}”</div>}
        {h.note && !h.applied && <div className="hint">{h.note}</div>}
        {warn && <div className="notice small">{warn}</div>}
      </div>
      <div className="pick-side">
        {h.applied ? <span className="pill good">Applied</span> : asking === h.id ? (
          <div className="row ask">
            <span>Did you apply?</span>
            <button className="primary" onClick={() => onMark(h, 'applied')}>Yes, applied</button>
            <button onClick={() => setAsking(null)}>Not yet</button>
          </div>
        ) : (
          <div className="row">
            <button className="primary" onClick={open} title={manual ? 'Opens the job page on the job site. Apply there yourself (this site does not allow autofill).' : 'Opens this role\'s apply page. The extension clicks Apply and fills the form; you review and submit.'}>
              {manual ? <>Open role <ExternalLink size={14} /></> : h.blog ? <>Open post <ExternalLink size={14} /></> : <>Apply (autofill) <ExternalLink size={14} /></>}
            </button>
            <button onClick={() => onMark(h, 'applied')}>Mark applied</button>
            <button className="ghost" title="Cover letter, 'why this company' and a resume PDF made for this job" onClick={() => onLetter(h)}><FileText size={14} /></button>
            <button className="ghost" title="Hide this job: closed, or not for you" aria-label="Hide this job" onClick={() => onMark(h, 'not_interested')}><SkipForward size={14} /></button>
          </div>
        )}
        {!h.direct && !h.applied && <div className="hint">{h.blog ? 'Opens the post: press its Apply link there' : 'Link goes to the careers site: search the role there'}</div>}
      </div>
    </div>
  )
}

function SourcesCheck({ open }) {
  const [d, setD] = useState(null)
  const [show, setShow] = useState(open)
  useEffect(() => {
    const f = () => get('/api/sources/check').then(setD).catch(() => setD({ rows: [] }))
    f(); const t = setInterval(f, 15000); return () => clearInterval(t)
  }, [])
  useOnEvent((ev) => { if (ev.type === 'task_done') get('/api/sources/check').then(setD).catch(() => {}) }, [])
  if (!d) return null
  return (
    <div className="card">
      <button className="ghost" onClick={() => setShow((x) => !x)}>{show ? 'Hide' : 'Show'} where jobs came from (last search{d.run ? ' ' + timeAgo(d.run) : ''})</button>
      {d.running && <p className="note"><span className="live" /> A search is running now (started {timeAgo(d.running_since)}). The table updates when it finishes; the first search after an update can take 5 to 10 minutes.</p>}
      {!d.running && d.last_code ? <><p className="error">The last search stopped with an error. Please send a photo of this:</p><pre className="jd">{d.last_output}</pre></> : null}
      {show && (d.rows.length === 0 ? <p className="muted">No search has run yet. Press "Find new jobs now".</p> : (
        <table className="table small">
          <thead><tr><th>Source</th><th>Places read</th><th>Jobs fetched</th><th>New</th><th>Failed</th><th>First error</th></tr></thead>
          <tbody>{d.rows.map((r) => (
            <tr key={r.source}>
              <td><b>{r.name}</b></td><td>{r.places}</td><td>{r.fetched}</td><td>{r.new}</td>
              <td className={r.failed ? 'error' : ''}>{r.failed}</td><td className="muted">{r.error}</td>
            </tr>))}
          </tbody>
        </table>
      ))}
    </div>
  )
}

// Important job emails (shortlisted, interview, test, offer...) waiting on the Job emails page.
function MailBanner({ go }) {
  const [m, setM] = useState(null)
  const load = useCallback(() => get('/api/inbox/summary').then(setM).catch(() => {}), [])
  useEffect(() => { load() }, [load])
  useOnEvent((ev) => { if (ev.name === 'inbox_scan' || ev.type === 'inbox_changed') load() }, [load])
  if (!m || !m.important) return null
  return (
    <button type="button" className="card mail-banner" onClick={() => go('mail')}>
      <Mail size={18} />
      <span><b>{m.important} important job email{m.important > 1 ? 's' : ''}</b>{m.unseen_important ? ` (${m.unseen_important} new)` : ''}: {m.top.map((t) => `${t.label}${t.company ? ' · ' + t.company : ''}`).join(', ')}</span>
      <span className="spacer" /><span className="link">Open Job emails</span>
    </button>
  )
}

// Mass hiring whose last date (or walk-in) is within a week and that you have not acted on.
function DriveBanner({ go }) {
  const [rows, setRows] = useState([])
  const load = () => get('/api/hiring').then((d) => setRows(d.rows)).catch(() => {})
  useEffect(() => { load() }, [])
  useOnEvent((ev) => { if (ev.type === 'task_done' || ev.type === 'applications_changed') load() }, [])
  const soon = rows.filter((r) => r.fit !== 'no' && !r.state && r.days_left !== null && r.days_left <= 7)
  if (!soon.length) return null
  const open = () => { localStorage.setItem('jr.picks.tab', JSON.stringify('drives')); go('picks') }
  return (
    <div className="callout warn-callout">
      <span><b>Hiring drives closing soon:</b> {soon.slice(0, 3).map((r) => `${r.name} (${r.days_left === 0 ? 'last day' : `${r.days_left} day${r.days_left > 1 ? 's' : ''} left`})`).join(', ')}{soon.length > 3 && ` and ${soon.length - 3} more`}</span>
      <button onClick={open}>See drives</button>
    </div>
  )
}

export default function Today({ meta, go }) {
  const [hours, setHours] = usePersist('today.hours', 24)
  const [target, setTarget] = usePersist('today.target', 30)
  const [interns, setInterns] = usePersist('today.interns', false)
  const [nearOnly, setNearOnly] = usePersist('today.near', false)
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [pick, setPick] = useState(null)
  const [asking, setAsking] = useState(null)
  const [showChecks, setShowChecks] = useState(false)
  const [showOther, setShowOther] = useState(false)
  const [queue, setQueue] = usePersist('today.queue', true)
  const [tailored, setTailored] = usePersist('today.tailored', false)
  const [letter, setLetter] = useState(null)
  const [tabsMsg, setTabsMsg] = useState('')
  const [opened, setOpened] = useState(() => new Set()) // opened in a tab already, not applied yet
  const [showApplied, setShowApplied] = useState(false)
  const [undo, setUndo] = useState(null)
  OPTS.queue = queue
  OPTS.tailored = tailored
  OPTS.view = { hours, include_interns: interns, near_only: nearOnly }
  const load = useCallback((tries = 2) => {
    setErr('')
    post('/api/today', { hours, target, include_interns: interns, near_only: nearOnly })
      .then(setData)
      .catch((e) => {
        if (tries > 0) setTimeout(() => load(tries - 1), 4000) // a search may be saving: retry
        else setErr(e.message)
      })
  }, [hours, target, interns, nearOnly])
  useEffect(() => { load() }, [load])
  const reload = () => load()
  useOnEvent((ev) => { if (ev.type === 'task_done' || ev.type === 'new_today' || ev.type === 'applications_changed') load() }, [load])

  const mark = async (h, status) => {
    const r = await post('/api/status', { url: h.link, company: h.company, title: h.title, status, job_id: h.id })
    setAsking(null)
    setUndo({ text: `${status === 'applied' ? 'Marked as applied' : 'Hidden'}: ${h.title} at ${h.company}`, app_id: r.id, created: r.created, before: r.before })
    load()
  }
  const takeBack = async () => {
    await post('/api/apply/track/undo', { app_id: undo.app_id, created: undo.created, before: undo.before }).catch(() => {})
    setUndo(null)
    load()
  }
  if (!meta.has_profile) return (
    <><PageHeader title="Today" /><div className="card empty"><p>Fill in your profile first.</p>
      <button className="primary" onClick={() => go('profile')}>Open My profile</button></div></>
  )
  const s = data?.summary
  const done = s?.applied_today ?? 0
  const todo = (data?.hits || []).filter((h) => !h.applied)
  const applied = (data?.hits || []).filter((h) => h.applied)
  const isOpened = (h) => h.opened || opened.has(h.id)
  const fresh = todo.filter((h) => !isOpened(h))
  const next = fresh[0] || todo[0]
  // Blog posts and careers home pages have no form to fill, so they are opened one at a time.
  const canFill = fresh.filter((h) => h.apply_kind !== 'manual' && h.direct)
  const wasOpened = (hs) => setOpened((old) => new Set([...old, ...hs.map((h) => h.id)]))
  const startNext = () => {
    if (!next) return
    window.open(next.link, '_blank', 'noopener')
    if (next.apply_kind !== 'manual') intent(next)
    setAsking(next.id)
    wasOpened([next])
  }
  // Open the next 5 jobs in tabs: each one fills by itself; you check and submit tab by tab.
  const openTabs = async () => {
    const jobs = canFill.slice(0, 5)
    if (!jobs.length) return
    if (!EXT) { setTabsMsg('Install or reload the Job Radar Autofill extension (version 1.6.0) to open several tabs at once.'); return }
    for (const h of jobs) await intent({ ...h })
    window.postMessage({ source: 'jobradar', type: 'open-tabs', urls: jobs.map((h) => h.link) }, '*')
    wasOpened(jobs)
    setTabsMsg(`Opened ${jobs.length} jobs in tabs. Each one fills itself; check each tab and press Submit there.`)
  }
  return (
    <>
      <PageHeader title="Today" sub="Jobs that accept 0 years of experience, newest first. Apply, then mark it." >
        <TaskButton name="private_fetch" label="Find new jobs now" onDone={reload} />
      </PageHeader>
      <MailBanner go={go} />
      <DriveBanner go={go} />
      <div className="card today-head">
        <div className="today-progress">
          <Sunrise size={22} />
          <div>
            <div className="big">{done} / {target}</div>
            <div className="muted small">applied today</div>
          </div>
          <div className="bar"><div style={{ width: `${Math.min(100, (100 * done) / Math.max(1, target))}%` }} /></div>
        </div>
        <div className="row">
          <div className="seg" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
            {WINDOWS.map((w) => <button key={w.h} className={hours === w.h ? 'on' : ''} onClick={() => setHours(w.h)}>{w.label}</button>)}
          </div>
          <label className="check"><input type="checkbox" checked={nearOnly} onChange={(e) => setNearOnly(e.target.checked)} /> Only my cities</label>
          <label className="check"><input type="checkbox" checked={interns} onChange={(e) => setInterns(e.target.checked)} /> Include internships</label>
          <label className="check">Daily target <input type="number" min="1" max="200" value={target} style={{ width: 64 }} onChange={(e) => setTarget(Math.max(1, Number(e.target.value) || 30))} /></label>
          <button className="primary" disabled={!next} onClick={startNext}><Play size={14} /> Apply to next</button>
          <button disabled={!canFill.length} onClick={openTabs} title="Opens the next 5 jobs you have not opened yet; each fills by itself"><Layers size={14} /> Open next 5 in tabs</button>
        </div>
        <div className="row">
          <label className="check" title="After the company's thank-you page, the same tab opens your next job from this list"><input type="checkbox" checked={queue} onChange={(e) => setQueue(e.target.checked)} /> Keep going: after you submit, open the next job</label>
          <label className="check" title="Attach a resume PDF made from your profile with this job's skills first, instead of your uploaded resume"><input type="checkbox" checked={tailored} onChange={(e) => setTailored(e.target.checked)} /> Attach a resume made for each job</label>
        </div>
        {tabsMsg && <div className="muted small">{tabsMsg}</div>}
        {s && (
          <div className="muted small">
            {s.main} fresher jobs in the last {hours} hours ({s.sure} say 0 years, {s.likely} likely) · {s.near} in your cities · {s.check} more to check first
          </div>
        )}
        {s && s.main < target && (
          <div className="notice">
            Only {s.main} of your {target} today. Try 48 hours, or open "jobs to check first" below.
            New jobs arrive every hour from company sites, fresher blogs and Telegram channels.
          </div>
        )}
      </div>
      {err && <div className="card"><p className="error">{err}</p><button onClick={reload}>Try again</button></div>}
      {!data && !err && <div className="spinner" />}
      {data?.note && <div className="card empty"><p>{data.note}</p></div>}
      {undo && (
        <div className="notice row" role="status">
          <span>{undo.text}</span>
          <button className="ghost" onClick={takeBack}>Undo</button>
          <button className="ghost" onClick={() => setUndo(null)}>Close</button>
        </div>
      )}
      {todo.map((h, i) => (
        <Row key={h.id} h={h} n={i + 1} opened={isOpened(h)} onOpened={() => wasOpened([h])} onOpen={setPick} onMark={mark} asking={asking} setAsking={setAsking} onLetter={setLetter} />
      ))}
      {data && data.checks.length > 0 && (
        <>
          <button className="ghost" onClick={() => setShowChecks((x) => !x)}>
            {showChecks ? 'Hide' : 'Show'} {data.checks.length} jobs to check first (each says why)
          </button>
          {showChecks && data.checks.map((h, i) => (
            <Row key={h.id} h={h} n={todo.length + i + 1} onOpen={setPick} onMark={mark} asking={asking} setAsking={setAsking} onLetter={setLetter} />
          ))}
        </>
      )}
      {applied.length > 0 && (
        <>
          <button className="ghost" onClick={() => setShowApplied((x) => !x)}>
            {showApplied ? 'Hide' : 'Show'} {applied.length} you applied to from this list
          </button>
          {showApplied && applied.map((h, i) => (
            <Row key={h.id} h={h} n={i + 1} onOpen={setPick} onMark={mark} asking={asking} setAsking={setAsking} onLetter={setLetter} />
          ))}
        </>
      )}
      {data?.other_batch?.length > 0 && (
        <>
          <button className="ghost" onClick={() => setShowOther((x) => !x)}>
            {showOther ? 'Hide' : 'Show'} {data.other_batch.length} job{data.other_batch.length > 1 ? 's' : ''} for other batches only (yours is {data.my_batch})
          </button>
          {showOther && data.other_batch.map((h, i) => (
            <Row key={h.id} h={h} n={i + 1} onOpen={setPick} onMark={mark} asking={asking} setAsking={setAsking} onLetter={setLetter} />
          ))}
        </>
      )}
      {data && <SourcesCheck open={(data.summary?.main ?? 0) < target} />}
      {letter && <Letter h={letter} onClose={() => setLetter(null)} />}
      {pick && <JobDrawer hit={{ ...pick, type: '', level: pick.tier_label }} ai={meta.ai} onClose={() => setPick(null)} onMarked={() => { setPick(null); load() }} />}
    </>
  )
}
