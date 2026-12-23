import React, { useEffect, useRef, useState } from 'react'
import { Bell, ExternalLink } from 'lucide-react'
import { post } from './api.js'
import { timeAgo } from './ui.jsx'

// Notification bell in the top bar: important job emails from every mailbox.
export function MailBell({ mail, go, reload }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])
  const items = mail?.recent || []
  const unseen = mail?.unseen_important || 0
  const markSeen = async () => {
    const ids = items.filter((i) => !i.seen).map((i) => i.msgid)
    if (ids.length) { await post('/api/inbox/mark', { msgids: ids, seen: true }); reload() }
  }
  return (
    <div className="bell" ref={box}>
      <button className="icon-btn" title="Job email notifications" onClick={() => setOpen(!open)}>
        <Bell size={18} />{unseen > 0 && <span className="bell-count">{unseen}</span>}
      </button>
      {open && (
        <div className="bell-panel card">
          <div className="row" style={{ margin: '0 0 8px', alignItems: 'center' }}>
            <b>Job updates</b><span className="spacer" />
            {unseen > 0 && <button className="ghost small" onClick={markSeen}>Mark all seen</button>}
          </div>
          {!items.length && <p className="muted small">No important job emails in the last 14 days. Job Radar checks your mailboxes every hour.</p>}
          {items.map((i) => (
            <div key={i.msgid} className={'bell-item' + (i.seen ? '' : ' unseen')}>
              <div className="small">{i.urgent ? <span className="pill bad" style={{ marginRight: 6 }}>Urgent</span> : null}<b>{i.label}</b>{i.company ? ` · ${i.company}` : ''} <span className="muted">· {timeAgo(i.received)}</span></div>
              <div className="bell-subject">{i.ai_summary || i.subject}</div>
              <div className="muted small">{i.account}{i.ai_action ? ` · ${i.ai_action}` : ''}{i.ai_deadline ? ` · by ${i.ai_deadline}` : ''}</div>
              <a className="small" href={i.open_url} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Open in Gmail</a>
            </div>
          ))}
          <button className="primary" style={{ width: '100%', marginTop: 8 }} onClick={() => { setOpen(false); go('mail') }}>Open Job emails</button>
        </div>
      )}
    </div>
  )
}
