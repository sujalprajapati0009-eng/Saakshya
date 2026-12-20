import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { useMask } from '../mask.js'
import { IconRefresh } from './Icons.jsx'

const SEV = { high: 'bad', medium: 'warn', low: 'info' }

export default function ContradictionsTab({ caseId, actor, askAbout, refreshKey }) {
  const mask = useMask()
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const timer = useRef(null)

  const load = () => api.contradictions(caseId).then((d) => {
    setData(d); setErr('')
    clearTimeout(timer.current)
    if (d.status.state === 'running') timer.current = setTimeout(load, 2500) // live progress while the scan runs
  }).catch((e) => setErr(e.message))

  useEffect(() => { setData(null); load(); return () => clearTimeout(timer.current) }, [caseId, refreshKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const scan = async () => {
    try { await api.scanContradictions(caseId, actor); load() } catch (e) { setErr(e.message) }
  }

  if (err) return <div className="alert bad">{err}</div>
  if (!data) return <div className="muted-text">Loading…</div>
  const st = data.status
  const running = st.state === 'running'
  const pct = st.total ? Math.round((st.progress / st.total) * 100) : 5

  return (
    <div className="contra">
      <p className="muted-text">
        After every upload, Saakshya automatically compares each statement with the other evidence (call records, logs, bank data, chats, reports)
        and lists direct conflicts. Both quotes are checked against the original files, and anything the AI cannot back with real text is thrown away.
        A contradiction is a lead for the investigator, never proof of wrongdoing.
      </p>

      {!st.ai_available && (
        <div className="alert warn">
          <b>The automatic scan needs the AI model.</b> {st.ai_message} You can check your key with <code>python check_llm.py</code> in the backend folder.
        </div>
      )}

      <div className="toolbar">
        <div className="toolbar-left">
          <span className="audit-count"><b>{data.items.length}</b> contradiction{data.items.length === 1 ? '' : 's'} found</span>
          {st.finished_at && !running && <span className="muted-text small">last scan finished {new Date(st.finished_at).toLocaleTimeString()}</span>}
        </div>
        <button className="btn" onClick={scan} disabled={running || !st.ai_available}><IconRefresh size={16} /> {running ? 'Scanning…' : 'Scan again'}</button>
      </div>

      {running && (
        <div className="progress-card pop">
          <div className="progress-text">Checking statement {Math.max(1, st.progress)} of {st.total || '…'} {st.found ? `· ${st.found} found so far` : ''} {st.message ? `· ${st.message}` : ''}</div>
          <div className="progress"><div style={{ width: `${pct}%` }} /></div>
        </div>
      )}
      {st.state === 'error' && <div className="alert bad">{st.message}</div>}

      {data.items.length === 0 && !running && st.ai_available && (
        <div className="empty-mini" style={{ padding: 30 }}>No contradictions recorded yet. Upload statements and records, or click “Scan again”.</div>
      )}

      <div className="contra-list">
        {data.items.map((c) => (
          <div key={c.id} className="contra-card fade-in">
            <div className="contra-head">
              <span className={`badge ${SEV[c.severity] || 'info'}`}>{c.severity.toUpperCase()}</span>
              <span className="contra-expl">{mask(c.explanation)}</span>
            </div>
            <div className="contra-sides">
              <div className="side claim">
                <div className="side-label">Statement says</div>
                <blockquote>“{mask(c.claim.quote)}”</blockquote>
                <div className="muted-text small">{c.claim.file} · {c.claim.locator}</div>
              </div>
              <div className="vs">vs</div>
              <div className="side record">
                <div className="side-label">Record shows</div>
                <blockquote>“{mask(c.evidence.quote)}”</blockquote>
                <div className="muted-text small">{c.evidence.file} · {c.evidence.locator}</div>
              </div>
            </div>
            <button className="btn tiny" onClick={() => askAbout(`The statement says "${c.claim.quote}". What do the records show about this?`)}>Ask about this</button>
          </div>
        ))}
      </div>
    </div>
  )
}
