import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import Highlight from './Highlight.jsx'
import { useMask } from '../mask.js'

const fmtDate = (iso) => new Date(iso).toLocaleDateString(undefined, { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' })
const fmtClock = (iso) => iso.slice(11, 19)

export default function TimelineTab({ caseId, refreshKey }) {
  const [events, setEvents] = useState([])
  const [filter, setFilter] = useState('')
  const [timedOnly, setTimedOnly] = useState(true)
  const [file, setFile] = useState('all')
  const [futureOnly, setFutureOnly] = useState(false)
  const [err, setErr] = useState('')
  const mask = useMask()

  useEffect(() => { api.timeline(caseId).then(setEvents).catch((e) => setErr(e.message)) }, [caseId, refreshKey])

  const files = useMemo(() => [...new Set(events.map((e) => e.filename))].sort(), [events])
  const f = filter.trim().toLowerCase()
  const futureCount = events.filter((e) => e.future).length
  const shown = events.filter((e) => (!timedOnly || e.has_time) && (file === 'all' || e.filename === file) && (!futureOnly || e.future) &&
    (!f || e.text.toLowerCase().includes(f) || e.filename.toLowerCase().includes(f)))

  const groups = []
  for (const e of shown) {
    const day = e.datetime.slice(0, 10)
    if (!groups.length || groups[groups.length - 1].day !== day) groups.push({ day, items: [] })
    groups[groups.length - 1].items.push(e)
  }

  return (
    <div className="timeline">
      <p className="muted-text">
        Timestamps written in different formats across files (ISO logs, dd-mm-yyyy bank records, WhatsApp “14/03/26, 3:05 AM”, “14 March 2026 at 11:30 AM” in statements, email headers) are normalised into one chronology. Each event links back to its source file and location. Dates are read day-first (Indian format) and all times are treated as IST.
      </p>
      {err && <div className="alert bad">{err}</div>}
      {futureCount > 0 && (
        <div className="alert bad">
          <b>{futureCount} future-dated timestamp{futureCount === 1 ? '' : 's'} found.</b> Evidence cannot describe events that have not happened yet. Check these entries: possible wrong device clock, typing error, or a back-dated / fabricated document.{' '}
          <button className="btn tiny" onClick={() => setFutureOnly((v) => !v)}>{futureOnly ? 'Show all events' : 'Show only these'}</button>
        </div>
      )}
      <div className="toolbar">
        <input className="search" placeholder="Filter, e.g. arjun, 203.0.113.45, kabir…" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <select value={file} onChange={(e) => setFile(e.target.value)}>
          <option value="all">All files</option>
          {files.map((x) => <option key={x} value={x}>{x}</option>)}
        </select>
        <label className="check"><input type="checkbox" checked={timedOnly} onChange={(e) => setTimedOnly(e.target.checked)} /> Only events with a time</label>
        <span className="muted-text small">{shown.length} events</span>
      </div>
      {groups.map((g) => (
        <div key={g.day} className="tl-day">
          <div className="tl-date">{fmtDate(g.day + 'T00:00:00')}</div>
          {g.items.map((e, i) => (
            <div key={i} className={`tl-item ${e.future ? 'future' : ''}`}>
              <div className="tl-time mono">{e.has_time ? fmtClock(e.datetime) : 'date only'}</div>
              <div className="tl-dot" />
              <div className="tl-content">
                <div className="tl-src">{e.future && <span className="badge bad">FUTURE DATE</span>} <b>{e.filename}</b> · {e.locator} · <span className="muted-text">as written: “{e.raw}”</span></div>
                <div className="tl-text"><Highlight text={mask(e.text)} terms={f ? [f] : []} /></div>
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
