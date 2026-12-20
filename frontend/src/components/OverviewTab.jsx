import { useEffect, useState } from 'react'
import { api, fmtBytes } from '../api.js'
import { useMask } from '../mask.js'
import { IconAlert, IconCheck, IconFolder, IconLink, IconShield, IconUser, IconClock, IconChat } from './Icons.jsx'

const TYPE_LABEL = {
  pdf_report: 'PDF reports', call_records: 'Call records', financial_records: 'Financial records', csv_records: 'CSV records',
  email_export: 'Email exports', json_records: 'JSON records', system_log: 'System logs', chat_log: 'Chat logs',
  witness_statement: 'Statements', seizure_memo: 'Seizure memos', fir_report: 'FIR', report: 'Reports',
}
const LEVEL = { critical: ['bad', 'Critical'], high: ['warn', 'High'], medium: ['info', 'Notable'], info: ['muted', 'Info'], good: ['ok', 'OK'] }
const TAB_NAME = { evidence: 'Evidence vault', contradictions: 'Contradictions', graph: 'Link graph', entities: 'Entities', timeline: 'Timeline' }

function inr(n) {
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`
  return `₹${Math.round(n).toLocaleString('en-IN')}`
}

// single-series bar chart of timestamped events per day, with hover tooltip
function ActivityChart({ data }) {
  const [hover, setHover] = useState(null)
  if (!data.length) return <div className="muted-text">No timestamps found.</div>
  const W = 1100, H = 210, padL = 34, padB = 28, padT = 14
  const max = Math.max(...data.map((d) => d.count))
  const step = (W - padL) / data.length
  const bw = Math.max(6, Math.min(44, step - 10))
  const y = (v) => padT + (H - padT - padB) * (1 - v / max)
  const ticks = [0, Math.ceil(max / 2), max]
  const fmt = (d) => new Date(d + 'T00:00:00').toLocaleDateString(undefined, { day: '2-digit', month: 'short' })
  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} className="chart-svg" role="img" aria-label="Timestamped events per day">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={W} y1={y(t)} y2={y(t)} className="grid" />
            <text x={padL - 6} y={y(t) + 4} textAnchor="end" className="axis">{t}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = padL + i * step + (step - bw) / 2
          const h = H - padB - y(d.count)
          return (
            <g key={d.day} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={padL + i * step} y={padT} width={step} height={H - padT - padB} fill="transparent" />
              <path d={`M${x},${H - padB} v${-(h - 4)} q0,-4 4,-4 h${bw - 8} q4,0 4,4 v${h - 4} z`} className={`bar ${hover === i ? 'on' : ''}`} />
              {(data.length <= 14 || i % Math.ceil(data.length / 10) === 0) && (
                <text x={x + bw / 2} y={H - padB + 16} textAnchor="middle" className="axis">{fmt(d.day)}</text>
              )}
            </g>
          )
        })}
      </svg>
      {hover != null && (
        <div className="chart-tip" style={{ left: `${((padL + hover * step + step / 2) / W) * 100}%` }}>
          <b>{data[hover].count} event{data[hover].count === 1 ? '' : 's'}</b><span>{new Date(data[hover].day + 'T00:00:00').toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}</span>
        </div>
      )}
    </div>
  )
}

function TypeBars({ data }) {
  const max = Math.max(1, ...data.map((d) => d.count))
  return (
    <div className="hbars">
      {data.map((d) => (
        <div key={d.type} className="hbar" title={`${TYPE_LABEL[d.type] || d.type}: ${d.count} file(s)`}>
          <span className="hbar-label">{TYPE_LABEL[d.type] || d.type}</span>
          <span className="hbar-track"><span className="hbar-fill" style={{ width: `${(d.count / max) * 100}%` }} /></span>
          <span className="hbar-val">{d.count}</span>
        </div>
      ))}
    </div>
  )
}

export default function OverviewTab({ caseId, goTab, askAbout, refreshKey }) {
  const mask = useMask()
  const [o, setO] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { setO(null); api.overview(caseId).then(setO).catch((e) => setErr(e.message)) }, [caseId, refreshKey])

  if (err) return <div className="alert bad">{err}</div>
  if (!o) return <div className="muted-text">Building the case overview…</div>
  const s = o.stats
  if (!s.files) return <div className="empty-state"><IconFolder size={36} /><h2>No evidence yet</h2><p>Upload files in the Evidence vault and this overview fills in automatically.</p><button className="btn primary" onClick={() => goTab('evidence')}>Go to Evidence vault</button></div>

  const tiles = [
    { icon: IconFolder, label: 'Evidence files', value: s.files, sub: `${fmtBytes(s.bytes)} · ${s.chunks} citable passages`, tab: 'evidence' },
    { icon: IconLink, label: 'Identifiers', value: s.identifiers, sub: `${s.linked_identifiers} link 2+ files`, tab: 'entities' },
    { icon: IconUser, label: 'People identified', value: s.people.length, sub: s.people.slice(0, 3).join(', ') || 'none detected', tab: 'graph' },
    { icon: IconChat, label: 'Money moved', value: inr(s.money_total), sub: `${s.transfers} transfers · ${s.mules.length} possible mule${s.mules.length === 1 ? '' : 's'}`, tab: 'graph' },
    { icon: IconAlert, label: 'Contradictions', value: s.contradictions, sub: `${s.contradictions_high} high severity`, tab: 'contradictions', alert: s.contradictions > 0 },
    { icon: IconShield, label: 'Integrity', value: s.integrity_failed ? `${s.integrity_failed} failed` : 'Intact', sub: `audit chain ${s.chain_ok ? 'verified' : 'BROKEN'} · shield ${s.shield_flags} flag${s.shield_flags === 1 ? '' : 's'}`, tab: 'evidence', bad: s.integrity_failed > 0 || !s.chain_ok, good: !s.integrity_failed && s.chain_ok },
  ]

  return (
    <div className="overview">
      <div className="tiles">
        {tiles.map((t) => {
          const Icon = t.icon
          return (
            <button key={t.label} className={`tile ${t.bad ? 'bad' : ''} ${t.good ? 'good' : ''} ${t.alert ? 'alert' : ''}`} onClick={() => goTab(t.tab)}>
              <span className="tile-top"><Icon size={16} /> {t.label}</span>
              <span className="tile-value">{t.value}</span>
              <span className="tile-sub">{mask(t.sub)}</span>
            </button>
          )
        })}
      </div>

      <div className="ov-grid">
        <section className="ov-card">
          <div className="ov-title"><IconAlert size={16} /> Key findings <span className="muted-text small">generated automatically from the evidence</span></div>
          <ul className="findings">
            {o.findings.map((f, i) => (
              <li key={i} className={`finding ${f.level}`}>
                <span className={`badge ${LEVEL[f.level]?.[0] || 'info'}`}>{f.level === 'good' ? <IconCheck size={12} /> : null}{LEVEL[f.level]?.[1] || f.level}</span>
                <span className="finding-text">{mask(f.text)}</span>
                <span className="finding-actions">
                  {f.ask && <button className="btn tiny" onClick={() => askAbout(f.ask)}>Ask</button>}
                  {f.tab && <button className="btn tiny ghost" onClick={() => goTab(f.tab)}>{TAB_NAME[f.tab] || 'Open'} →</button>}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="ov-card">
          <div className="ov-title"><IconFolder size={16} /> Evidence by type</div>
          <TypeBars data={o.by_type} />
          {s.people.length > 0 && (
            <>
              <div className="ov-title" style={{ marginTop: 16 }}><IconUser size={16} /> People named in the evidence</div>
              <div className="chips">{s.people.map((p) => <button key={p} className="chip" onClick={() => askAbout(`What do the documents say about ${p}?`)}>{p}</button>)}</div>
            </>
          )}
        </section>

        <section className="ov-card wide">
          <div className="ov-title"><IconClock size={16} /> Activity by day
            <span className="muted-text small">{s.events} timestamped events{s.first_event ? ` · ${s.first_event.slice(0, 10)} to ${s.last_event.slice(0, 10)}` : ''}</span>
            <button className="btn tiny ghost" style={{ marginLeft: 'auto' }} onClick={() => goTab('timeline')}>Open timeline →</button>
          </div>
          <ActivityChart data={o.per_day} />
        </section>
      </div>
    </div>
  )
}
