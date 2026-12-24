import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  BarChart3, Briefcase, GraduationCap, Cpu, Flame, ClipboardList, FileText, Landmark, LayoutDashboard, Mail, Moon, Search,
  Settings, Sun, Sunrise, UserRound,
} from 'lucide-react'
import { get, post } from './api.js'
import { MailBell } from './MailBell.jsx'
import ProfileTab from './ProfileTab.jsx'
import PrivateTab from './PrivateTab.jsx'
import ItJobs from './ItJobs.jsx'
import GovtTab from './GovtTab.jsx'
import ApplyTab from './ApplyTab.jsx'
import SetupTab from './SetupTab.jsx'
import Dashboard from './Dashboard.jsx'
import Today from './Today.jsx'
import TopPicks from './TopPicks.jsx'
import { NumbersTab } from './TrackTabs.jsx'
import Applications from './Applications.jsx'
import JobEmails from './JobEmails.jsx'
import Prep from './Prep.jsx'
import { PageHeader, timeAgo, useLiveEvents, usePersist } from './ui.jsx'

const PAGES = [
  { id: 'today', label: 'Today (apply list)', icon: Sunrise, group: 'Find' },
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, group: 'Find' },
  { id: 'picks', label: 'Top picks', icon: Flame, group: 'Find' },
  { id: 'jobs', label: 'Private jobs', icon: Briefcase, group: 'Find' },
  { id: 'it', label: 'All IT jobs', icon: Cpu, group: 'Find' },
  { id: 'govt', label: 'Government jobs', icon: Landmark, group: 'Find' },
  { id: 'mail', label: 'Job emails', icon: Mail, group: 'Apply' },
  { id: 'apps', label: 'Applications', icon: ClipboardList, group: 'Apply' },
  { id: 'prep', label: 'Interview prep', icon: GraduationCap, group: 'Apply' },
  { id: 'applykit', label: 'Apply kit & resumes', icon: FileText, group: 'Apply' },
  { id: 'stats', label: 'Numbers', icon: BarChart3, group: 'Apply' },
  { id: 'profile', label: 'My profile', icon: UserRound, group: 'You' },
  { id: 'setup', label: 'Settings', icon: Settings, group: 'You' },
]
const TITLES = Object.fromEntries(PAGES.map((p) => [p.id, p.label]))

function pageFromHash() {
  const id = window.location.hash.replace(/^#\/?/, '')
  return TITLES[id] ? id : null
}

export default function App() {
  const [meta, setMeta] = useState(null)
  const [page, setPage] = useState(pageFromHash() || 'today')
  const [theme, setTheme] = usePersist('theme', 'light')
  const [palette, setPalette] = useState(false)
  const [error, setError] = useState('')
  const [toasts, setToasts] = useState([])
  const [sched, setSched] = useState(null)
  const [mail, setMail] = useState(null)
  const mailNew = mail?.unseen_important || 0
  const loadMail = useCallback(() => get('/api/inbox/summary').then(setMail).catch(() => {}), [])
  useEffect(() => { loadMail() }, [loadMail])
  const loadSched = useCallback(() => get('/api/schedule').then(setSched).catch(() => {}), [])
  useEffect(() => { loadSched(); const t = setInterval(loadSched, 60000); return () => clearInterval(t) }, [loadSched])
  const toast = useCallback((text, tone) => {
    const id = Math.random()
    setToasts((t) => [...t, { id, text, tone }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6000)
  }, [])
  useLiveEvents((ev) => {
    loadSched()
    if (ev.type === 'inbox_changed') { loadMail(); return }
    if (ev.type === 'job_email') {
      const text = `${ev.label}${ev.company ? ' · ' + ev.company : ''}: ${ev.subject}${ev.account ? ` (${ev.account})` : ''}`
      toast(text, 'good')
      loadMail()
      if ('Notification' in window && Notification.permission === 'granted') {
        const n = new Notification('Job Radar: important job email', { body: text, icon: '/favicon.png' })
        n.onclick = () => { window.focus(); go('mail') }
      }
      return
    }
    if (ev.type === 'task_done' && ev.name === 'inbox_scan') {
      loadMail()
      if (ev.code !== 0) toast('Could not read your mail. Open Job emails to see why.', 'bad')
      return
    }
    if (ev.type === 'reminder') {
      toast(ev.text, 'bad')
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification('Job Radar: last date', { body: ev.text, icon: '/favicon.png' })
      }
      return
    }
    if (ev.type === 'new_today') {
      const text = `${ev.count} new 0-year job${ev.count > 1 ? 's' : ''}${ev.near ? `, ${ev.near} in your cities` : ''}: ${ev.top.join(', ')}`
      toast(text, 'good')
      if ('Notification' in window && Notification.permission === 'granted') {
        const n = new Notification('Job Radar: apply early', { body: text, icon: '/favicon.png' })
        n.onclick = () => { window.focus(); go('today') }
      }
      return
    }
    if (ev.type !== 'task_done') return
    const what = { private_fetch: 'Job search', govt_check: 'Government check', drives_check: 'Hiring drive check' }[ev.name] || 'Task'
    if (ev.code !== 0) { toast(`${what} failed. Open the page to see why.`, 'bad'); return }
    const msg = ev.name === 'private_fetch' ? `${ev.new ?? 0} new jobs found` : ev.name === 'drives_check' ? 'Hiring drive pages checked' : 'Government sites checked'
    toast(msg, 'good')
    if (ev.name !== 'private_fetch' && ev.new > 0 && document.hidden && 'Notification' in window && Notification.permission === 'granted') {
      new Notification('Job Radar', { body: msg, icon: '/favicon.png' })
    }
  })
  const refresh = useCallback(() => get('/api/meta').then(setMeta).catch((e) => setError(e.message)), [])
  useEffect(() => { refresh() }, [refresh])
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const go = useCallback((id) => { window.location.hash = '/' + id }, [])
  useEffect(() => {
    if (!window.location.hash) go('today') // every morning starts on the apply list
    const onHash = () => { const p = pageFromHash(); if (p) { setPage(p); localStorage.setItem('jr.page', JSON.stringify(p)) } }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [go])
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette((x) => !x) }
      if (e.key === 'Escape') setPalette(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  if (error) return <div className="boot"><p className="error">Cannot reach Job Radar: {error}. Is its window still open?</p></div>
  if (!meta) return <div className="boot"><div className="spinner" /></div>
  const groups = [...new Set(PAGES.map((p) => p.group))]
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><img src="/favicon.png" alt="" /><span>Job Radar</span></div>
        {groups.map((g) => (
          <nav key={g}>
            <div className="nav-group">{g}</div>
            {PAGES.filter((p) => p.group === g).map((p) => (
              <a key={p.id} href={'#/' + p.id} className={'nav-item' + (page === p.id ? ' on' : '')}>
                <p.icon size={18} /><span>{p.label}</span>
                {p.id === 'mail' && mailNew > 0 && <span className="nav-badge">{mailNew}</span>}
              </a>
            ))}
          </nav>
        ))}
        <div className="sidebar-foot">
          <button className={'ai-pill ' + (meta.ai ? 'on' : 'off')} onClick={() => go('setup')}>
            <span className="dot" />AI {meta.ai ? 'on' : 'off'}
          </button>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="searchbox" onClick={() => setPalette(true)}>
            <Search size={16} /><span>Search jobs or go to…</span><kbd>Ctrl K</kbd>
          </button>
          {sched && (
            <span className="status-chip" title={`Last search ${timeAgo(sched.last_private_fetch)}`}>
              {sched.running.includes('private_fetch') ? <><span className="live" />Searching for jobs…</>
                : sched.next_private_fetch ? <>Next search {new Date(sched.next_private_fetch).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</>
                : 'Auto search off'}
            </span>
          )}
          <MailBell mail={mail} go={go} reload={loadMail} />
          <button className="icon-btn" title="Light / dark" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </header>
        <main className="content"><ErrorBoundary key={page}>
          {page === 'today' && <Today meta={meta} go={go} />}
          {page === 'dashboard' && <Dashboard go={go} meta={meta} />}
          {page === 'picks' && <TopPicks go={go} />}
          {page === 'jobs' && <><PageHeader title="Private jobs" sub="Every matching job, best first" /><PrivateTab meta={meta} goProfile={() => go('profile')} /></>}
          {page === 'it' && <><PageHeader title="All IT jobs" sub="Every IT role in India, any level. Not limited by your profile" /><ItJobs meta={meta} /></>}
          {page === 'govt' && <><PageHeader title="Government jobs" sub="Every notification you are eligible for" /><GovtTab goProfile={() => go('profile')} /></>}
          {page === 'mail' && <JobEmails />}
          {page === 'apps' && <><PageHeader title="Applications" sub="Every job you applied to, with its full history" /><Applications /></>}
          {page === 'prep' && <Prep go={go} />}
          {page === 'applykit' && <><PageHeader title="Apply kit & resumes" sub="Answers the autofill extension uses" /><ApplyTab /></>}
          {page === 'stats' && <><PageHeader title="Numbers" /><NumbersTab /></>}
          {page === 'profile' && <><PageHeader title="My profile" sub="Used to rank jobs and check government eligibility" /><ProfileTab meta={meta} onSaved={refresh} /></>}
          {page === 'setup' && <><PageHeader title="Settings" /><SetupTab onChanged={refresh} /></>}
        </ErrorBoundary></main>
      </div>
      <div className="toasts">{toasts.map((t) => <div key={t.id} className={'toast ' + (t.tone || '')}>{t.text}</div>)}</div>
      {palette && <Palette close={() => setPalette(false)} go={go} meta={meta} theme={theme} setTheme={setTheme} />}
    </div>
  )
}

function Palette({ close, go, meta, theme, setTheme }) {
  const [q, setQ] = useState('')
  const [jobs, setJobs] = useState([])
  const [i, setI] = useState(0)
  const input = useRef(null)
  useEffect(() => { input.current?.focus() }, [])
  useEffect(() => {
    if (q.trim().length < 2 || !meta.has_profile) { setJobs([]); return }
    const t = setTimeout(() => {
      post('/api/private/search', { keyword: q.trim(), days: 60, levels: [], verdicts: ['apply', 'maybe', 'skip'], include_remote: true })
        .then((r) => setJobs(r.hits.slice(0, 8))).catch(() => setJobs([]))
    }, 200)
    return () => clearTimeout(t)
  }, [q, meta.has_profile])
  const items = useMemo(() => {
    const low = q.toLowerCase()
    const pages = PAGES.filter((p) => p.label.toLowerCase().includes(low)).map((p) => ({ key: 'p' + p.id, label: p.label, hint: 'Go to', icon: p.icon, run: () => go(p.id) }))
    const actions = [
      { key: 'a-fetch', label: 'Find new jobs now', hint: 'Action', run: () => { post('/api/tasks/private_fetch'); go('dashboard') } },
      { key: 'a-govt', label: 'Check government sites now', hint: 'Action', run: () => { post('/api/tasks/govt_check'); go('govt') } },
      { key: 'a-backup', label: 'Back up my data now', hint: 'Action', run: () => post('/api/data/backup') },
      { key: 'a-theme', label: theme === 'dark' ? 'Light theme' : 'Dark theme', hint: 'Action', run: () => setTheme(theme === 'dark' ? 'light' : 'dark') },
    ].filter((a) => a.label.toLowerCase().includes(low))
    const found = jobs.map((h) => ({ key: 'j' + h.id, label: h.title, hint: h.company, run: () => window.open(h.link, '_blank') }))
    return [...found, ...pages, ...actions]
  }, [q, jobs, go, theme, setTheme])
  const pick = (it) => { it.run(); close() }
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setI((x) => Math.min(x + 1, items.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setI((x) => Math.max(x - 1, 0)) }
    if (e.key === 'Enter' && items[i]) pick(items[i])
  }
  return (
    <div className="overlay" onMouseDown={close}>
      <div className="palette" onMouseDown={(e) => e.stopPropagation()}>
        <div className="palette-input"><Search size={18} /><input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setI(0) }} onKeyDown={onKey} placeholder="Search jobs, pages and actions" /></div>
        <ul>
          {items.length === 0 && <li className="muted">Nothing found</li>}
          {items.map((it, n) => (
            <li key={it.key} className={n === i ? 'on' : ''} onMouseEnter={() => setI(n)} onClick={() => pick(it)}>
              <span>{it.label}</span><span className="muted">{it.hint}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

// Shows what went wrong on a page instead of a blank screen.
class ErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="card empty">
        <h3>This page hit an error</h3>
        <pre style={{ textAlign: 'left', whiteSpace: 'pre-wrap' }}>{String(this.state.error && this.state.error.stack || this.state.error)}</pre>
        <p className="muted">Press Ctrl+F5. If it stays, send a screenshot of this box.</p>
        <button onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    )
  }
}
