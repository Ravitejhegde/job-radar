import React, { useEffect, useState } from 'react'
import { get, post } from './api.js'

export default function SetupTab({ onChanged }) {
  const [st, setSt] = useState(null)
  const [test, setTest] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = () => get('/api/ai/status').then(setSt)
  useEffect(() => { load() }, [])
  const run = async () => {
    setBusy(true); setTest(null)
    try { setTest(await post('/api/ai/test')) } catch (e) { setTest({ ok: false, message: e.message }) }
    setBusy(false); load(); onChanged && onChanged()
  }
  if (!st) return <p>Loading…</p>
  return (
    <div className="profile">
      <section className="card">
        <h3>AI (OpenRouter) status</h3>
        <p style={{ fontSize: 15 }}>
          {st.key_found
            ? <span className="note">✓ Key found: {st.key_hint}</span>
            : <span className="error">✗ No key found</span>}
        </p>
        <table className="results" style={{ maxWidth: 900 }}>
          <tbody>
            <tr><td>App folder</td><td><code>{st.root}</code></td></tr>
            <tr><td>File read</td><td><code>{st.file || '(none)'}</code> {st.encoding && <span className="hint">({st.encoding})</span>}</td></tr>
            <tr><td>Settings found in it</td><td>{st.names.join(', ') || '(none)'}</td></tr>
            <tr><td>Models tried in order</td><td>{st.models.join(', ')}</td></tr>
          </tbody>
        </table>
        {st.problems.length > 0 && (
          <>
            <h4>What to fix</h4>
            <ul>{st.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          </>
        )}
        <p>
          <button className="primary" onClick={run} disabled={busy || !st.key_found}>
            {busy ? 'Testing… (up to a minute)' : 'Test AI now'}
          </button>{' '}
          <button onClick={load}>Read .env again</button>
        </p>
        {test && (
          <div className={test.ok ? 'note' : 'error'}>
            {test.message}
            {test.key && (
              <div className="hint">
                Free requests left today: {test.key.free_left_today ?? '?'} / {test.key.free_limit ?? '?'}
                {test.key.limit_remaining != null && <> · credit left: {test.key.limit_remaining}</>}
              </div>
            )}
          </div>
        )}
      </section>
      <section className="card">
        <h3>How to add the key (ಕೀ ಸೇರಿಸುವುದು ಹೇಗೆ)</h3>
        <ol style={{ fontSize: 13, lineHeight: 1.7 }}>
          <li>Open <code>{st.root}</code> in File Explorer. Turn on View → Show → File name extensions.</li>
          <li>The file must be named exactly <code>.env</code> (not <code>.env.txt</code>) and be in that folder.</li>
          <li>Open it with Notepad and put this on one line, no spaces, no quotes:
            <pre>OPENROUTER_API_KEY=sk-or-v1-your-key</pre></li>
          <li>Save, then press <b>Read .env again</b> and <b>Test AI now</b>. No restart needed.</li>
          <li>ಕನ್ನಡ: ಫೈಲ್ ಹೆಸರು <code>.env</code> ಆಗಿರಬೇಕು. ಒಂದೇ ಸಾಲು, ಸ್ಪೇಸ್ ಅಥವಾ quotes ಇಲ್ಲದೆ. ಉಳಿಸಿ, ನಂತರ ಮೇಲಿನ ಎರಡು ಬಟನ್ ಒತ್ತಿ.</li>
        </ol>
        {st.checked && (
          <details>
            <summary className="hint">Places checked</summary>
            <ul className="hint">{st.checked.map((c) => <li key={c.path}>{c.exists ? '✓' : '·'} {c.path}</li>)}</ul>
          </details>
        )}
      </section>
    </div>
  )
}
