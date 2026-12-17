import React, { useEffect, useState } from 'react'
import { get } from './api.js'
import ProfileTab from './ProfileTab.jsx'
import PrivateTab from './PrivateTab.jsx'
import GovtTab from './GovtTab.jsx'
import ApplyTab from './ApplyTab.jsx'
import SetupTab from './SetupTab.jsx'
import { ApplicationsTab, NumbersTab } from './TrackTabs.jsx'

const TABS = [
  ['profile', '1. My profile'],
  ['private', '2. Private jobs'],
  ['govt', '3. Government jobs'],
  ['apply', '4. Apply kit'],
  ['apps', 'My applications'],
  ['numbers', 'Numbers'],
  ['setup', 'Settings'],
]

export default function App() {
  const [meta, setMeta] = useState(null)
  const [tab, setTab] = useState(null)
  const [error, setError] = useState('')
  const refresh = () =>
    get('/api/meta')
      .then((m) => {
        setMeta(m)
        setTab((t) => t || (m.has_profile ? 'private' : 'profile'))
      })
      .catch((e) => setError(e.message))
  useEffect(() => {
    refresh()
  }, [])

  if (error) return <div className="page"><p className="error">Cannot reach the app: {error}</p></div>
  if (!meta) return <div className="page"><p>Loading…</p></div>
  return (
    <div className="page">
      <header>
        <h1>Job Radar</h1>
        <nav>
          {TABS.map(([id, label]) => (
            <button key={id} className={tab === id ? 'tab on' : 'tab'} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </nav>
        <button className={'ai ' + (meta.ai ? 'on' : 'off')} title="AI settings" onClick={() => setTab('setup')}>
          AI {meta.ai ? 'on' : 'off'}
        </button>
      </header>
      {!meta.ai && tab !== 'setup' && (
        <p className="banner">AI is off. <button className="link" onClick={() => setTab('setup')}>See why and fix it</button></p>
      )}
      <main>
        {tab === 'profile' && <ProfileTab meta={meta} onSaved={refresh} />}
        {tab === 'private' && <PrivateTab meta={meta} goProfile={() => setTab('profile')} />}
        {tab === 'govt' && <GovtTab goProfile={() => setTab('profile')} />}
        {tab === 'apply' && <ApplyTab />}
        {tab === 'apps' && <ApplicationsTab meta={meta} />}
        {tab === 'numbers' && <NumbersTab />}
        {tab === 'setup' && <SetupTab onChanged={refresh} />}
      </main>
    </div>
  )
}
