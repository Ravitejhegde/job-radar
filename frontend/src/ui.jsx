import React, { useEffect, useRef, useState } from 'react'
import { get, post } from './api.js'

export function Chips({ options, value, onChange, label }) {
  const toggle = (o) =>
    onChange(value.includes(o) ? value.filter((v) => v !== o) : [...value, o])
  return (
    <div className="field">
      {label && <div className="label">{label}</div>}
      <div className="chips">
        {options.map((o) => {
          const key = typeof o === 'object' ? o.value : o
          const text = typeof o === 'object' ? o.label : o
          return (
            <button
              type="button"
              key={key}
              className={'chip' + (value.includes(key) ? ' on' : '')}
              onClick={() => toggle(key)}
            >
              {text}
            </button>
          )
        })}
      </div>
    </div>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="field">
      <div className="label">{label}</div>
      {children}
      {hint && <div className="hint">{hint}</div>}
    </label>
  )
}

export function Badge({ kind, children }) {
  return <span className={'badge ' + (kind || '')}>{children}</span>
}

export function MatchBar({ value }) {
  return (
    <div className="matchbar" title={`${value}% of your skills appear in this job`}>
      <div style={{ width: `${Math.min(100, value)}%` }} />
      <span>{value}%</span>
    </div>
  )
}

// Runs a backend task (fetch jobs, check govt sites) and polls until it finishes.
export function TaskButton({ name, label, onDone }) {
  const [state, setState] = useState(null)
  const timer = useRef(null)
  const poll = async () => {
    const s = await get(`/api/tasks/${name}`)
    setState(s)
    if (s.running) timer.current = setTimeout(poll, 2000)
    else if (s.code !== null && onDone) onDone(s)
  }
  useEffect(() => {
    get(`/api/tasks/${name}`).then((s) => {
      setState(s)
      if (s.running) poll()
    })
    const onEvent = (e) => {
      const ev = e.detail
      if (ev.name === name && ev.type === 'task_started') { clearTimeout(timer.current); poll() }
    }
    window.addEventListener('jr:event', onEvent)
    return () => { clearTimeout(timer.current); window.removeEventListener('jr:event', onEvent) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name])
  const start = async () => {
    setState(await post(`/api/tasks/${name}`))
    timer.current = setTimeout(poll, 1500)
  }
  const running = state && state.running
  return (
    <div className="task">
      <button className="primary" disabled={running} onClick={start}>
        {running ? 'Working… (1 to 3 minutes)' : label}
      </button>
      {state && state.code !== null && !running && (
        <details className={state.code === 0 ? 'ok' : 'bad'}>
          <summary>{state.code === 0 ? 'Done. Show output' : 'Failed. Show output'}</summary>
          <pre>{state.output}</pre>
        </details>
      )}
    </div>
  )
}

// State that survives closing the app (saved in this browser).
export function usePersist(key, initial) {
  const [v, setV] = React.useState(() => {
    try {
      const raw = localStorage.getItem('jr.' + key)
      return raw !== null ? JSON.parse(raw) : initial
    } catch { return initial }
  })
  React.useEffect(() => {
    try { localStorage.setItem('jr.' + key, JSON.stringify(v)) } catch { /* full or blocked */ }
  }, [key, v])
  return [v, setV]
}

export function Kpi({ label, value, sub, tone, icon: Icon, onClick }) {
  return (
    <button type="button" className={'kpi ' + (tone || '')} onClick={onClick} disabled={!onClick}>
      <div className="kpi-top">{Icon && <Icon size={16} />}<span>{label}</span></div>
      <div className="kpi-v">{value ?? '–'}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </button>
  )
}

export function PageHeader({ title, sub, children }) {
  return (
    <div className="page-head">
      <div><h1>{title}</h1>{sub && <p className="sub">{sub}</p>}</div>
      <div className="page-actions">{children}</div>
    </div>
  )
}

export function timeAgo(iso) {
  if (!iso) return 'never'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 90) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} days ago`
}

// Live events from the app (server-sent). Components listen to the 'jr:event' window event.
export function useLiveEvents(onEvent) {
  React.useEffect(() => {
    const es = new EventSource('/api/events')
    es.onmessage = (m) => {
      try {
        const ev = JSON.parse(m.data)
        if (ev.type === 'hello') return
        window.dispatchEvent(new CustomEvent('jr:event', { detail: ev }))
        onEvent && onEvent(ev)
      } catch { /* ignore */ }
    }
    return () => es.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
}

export function useOnEvent(handler, deps) {
  React.useEffect(() => {
    const f = (e) => handler(e.detail)
    window.addEventListener('jr:event', f)
    return () => window.removeEventListener('jr:event', f)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

// Opens the job and tells the Job Radar extension to fill that page when it loads.
export function ApplyLink({ url, jobId, appId, company, title, children, className }) {
  const onClick = () => {
    fetch('/api/apply/intent', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, keepalive: true,
      body: JSON.stringify({ url, job_id: jobId || null, app_id: appId || null, company: company || '', title: title || '' }),
    }).catch(() => {})
  }
  return <a className={className || 'button primary'} href={url} target="_blank" rel="noreferrer" onClick={onClick} title="Opens the job; the Job Radar extension fills the form">{children}</a>
}
