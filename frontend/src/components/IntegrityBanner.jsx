import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { IconShield, IconRefresh } from './Icons.jsx'

// Polls the automatic integrity monitor and raises an alert without the user clicking anything.
export default function IntegrityBanner({ notify, onAlert }) {
  const [st, setSt] = useState(null)
  const [checking, setChecking] = useState(false)
  const lastKey = useRef('')

  const apply = (s) => {
    setSt(s)
    const key = s.problems.map((p) => `${p.type}:${p.document_id}:${p.detail}`).join('|')
    if (key && key !== lastKey.current) {
      notify(`Integrity alert: ${s.problems.length} problem${s.problems.length === 1 ? '' : 's'} detected automatically.`, 'bad')
      onAlert?.()
    } else if (!key && lastKey.current) {
      notify('Integrity restored: all evidence matches its intake hash again.')
      onAlert?.()
    }
    lastKey.current = key
  }

  useEffect(() => {
    let alive = true
    const tick = () => api.monitor().then((s) => alive && apply(s)).catch(() => {})
    tick()
    const t = setInterval(tick, 8000)
    return () => { alive = false; clearInterval(t) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const checkNow = async () => {
    setChecking(true)
    try { apply(await api.monitorRun()) } catch { /* ignore */ } finally { setChecking(false) }
  }

  if (!st || !st.problems.length) return null
  return (
    <div className="integrity-banner pop" role="alert">
      <IconShield size={20} />
      <div className="ib-text">
        <b>Integrity alert, detected automatically.</b>
        <ul>
          {st.problems.slice(0, 4).map((p, i) => (
            <li key={i}>{p.type === 'file' ? <><b>{p.filename}</b> in case {p.case_number}: {p.detail}</> : <><b>Audit log</b>: {p.detail}</>}</li>
          ))}
        </ul>
      </div>
      <button className="btn tiny" onClick={checkNow} disabled={checking}><IconRefresh size={14} /> {checking ? 'Checking…' : 'Check now'}</button>
    </div>
  )
}
