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
    return () => clearTimeout(timer.current)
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
