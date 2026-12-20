import { useEffect, useState } from 'react'
import { api, fmtTime, short } from '../api.js'
import { IconShield } from './Icons.jsx'
import Pager from './Pager.jsx'
import { useMask } from '../mask.js'

const PAGE_SIZE = 10

const ACTION_LABEL = {
  QUERY: 'Question asked', EVIDENCE_INGESTED: 'Evidence added', INTEGRITY_CHECK: 'Integrity check',
  DUPLICATE_REJECTED: 'Duplicate rejected', CASE_CREATED: 'Case created', CASE_UPDATED: 'Case edited',
  CASE_DELETED: 'Case deleted', DOCUMENT_VIEWED: 'File opened', INTEGRITY_ALERT: 'Integrity alert',
  INTEGRITY_RESTORED: 'Integrity restored', INJECTION_FLAGGED: 'Shield flag', CONTRADICTION_SCAN: 'Contradiction scan',
  REPORT_GENERATED: 'Report generated',
}
const ACTION_CLASS = {
  QUERY: 'info', EVIDENCE_INGESTED: 'ok', INTEGRITY_CHECK: 'ok', DUPLICATE_REJECTED: 'warn',
  CASE_CREATED: 'info', CASE_UPDATED: 'warn', CASE_DELETED: 'bad', DOCUMENT_VIEWED: 'muted',
  INTEGRITY_ALERT: 'bad', INTEGRITY_RESTORED: 'ok', INJECTION_FLAGGED: 'bad', CONTRADICTION_SCAN: 'warn', REPORT_GENERATED: 'info',
}

function summary(e) {
  const d = e.details || {}
  switch (e.action) {
    case 'QUERY': return `“${d.question}” → ${d.status === 'abstained' ? 'abstained' : 'answered'}${d.cited_sources?.length ? ` · ${d.cited_sources.length} citation${d.cited_sources.length === 1 ? '' : 's'}` : ''}`
    case 'EVIDENCE_INGESTED': return `${d.filename} · ${d.chunks} chunks · SHA-256 ${short(d.sha256, 16)}`
    case 'INTEGRITY_CHECK': return `${d.ok ? 'Verified' : 'FAILED'}: ${d.filename}`
    case 'DUPLICATE_REJECTED': return `${d.filename} (identical to ${d.duplicate_of})`
    case 'CASE_CREATED': return `${d.case_number} · ${d.title}`
    case 'CASE_UPDATED': return Object.entries(d.changes || {}).map(([k, v]) => `${k.replace('_', ' ')}: “${v.from}” → “${v.to}”`).join(' · ') || 'No changes'
    case 'CASE_DELETED': return `${d.case_number} · ${d.documents_deleted} file(s) removed`
    case 'DOCUMENT_VIEWED': return `${d.filename}`
    case 'INTEGRITY_ALERT': return `${d.filename} changed after intake (found by the automatic monitor)`
    case 'INTEGRITY_RESTORED': return `${d.filename} matches its intake hash again`
    case 'INJECTION_FLAGGED': return `${d.filename}: ${d.flagged_chunks} passage(s) try to instruct the AI`
    case 'CONTRADICTION_SCAN': return `${d.statements_checked} statement passage(s) checked · ${d.contradictions_found} contradiction(s) found`
    case 'REPORT_GENERATED': return `PDF report${d.masked ? ' (masked)' : ''} · SHA-256 ${short(d.pdf_sha256, 16)}`
    default: return JSON.stringify(d).slice(0, 160)
  }
}

function ago(iso) {
  const s = Math.round((Date.now() - new Date(iso)) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return fmtTime(iso)
}

export default function AuditTab({ caseId, refreshKey }) {
  const [data, setData] = useState({ total: 0, page: 1, pages: 1, items: [] })
  const [page, setPage] = useState(1)
  const [check, setCheck] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')
  const mask = useMask()

  const load = (p = page) => {
    setLoading(true)
    return api.audit(caseId, p, PAGE_SIZE)
      .then((r) => { setData(r); setPage(r.page); setErr('') })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false))
  }
  useEffect(() => { setPage(1); setCheck(null); load(1) }, [caseId, refreshKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const go = (p) => { if (p >= 1 && p <= data.pages && p !== page) load(p) }
  const verify = async () => {
    try { setCheck(await api.verifyAudit()); load(1) } catch (e) { setErr(e.message) }
  }

  const from = data.total ? (data.page - 1) * PAGE_SIZE + 1 : 0
  const to = Math.min(data.page * PAGE_SIZE, data.total)

  return (
    <div className="audit">
      <p className="muted-text">
        Every action on this case is recorded here, newest first: files added or opened, questions asked, integrity checks and case edits.
        Each entry stores the SHA-256 of the entry before it, so editing or deleting any row in the database breaks the chain and is detected.
      </p>
      {err && <div className="alert bad">{err}</div>}

      <div className="toolbar">
        <div className="toolbar-left">
          <button className="btn primary" onClick={verify}><IconShield size={16} /> Verify audit chain</button>
          <span className="audit-count">
            <b>{data.total}</b> action{data.total === 1 ? '' : 's'} in this case
            {data.total_all > data.total && <span className="muted-text"> · {data.total_all} across all cases</span>}
          </span>
        </div>
        <Pager from={from} to={to} total={data.total}
          canPrev={page > 1} canNext={page < data.pages}
          onPrev={() => go(page - 1)} onNext={() => go(page + 1)} />
      </div>
      {check && (
        <div className={`alert ${check.ok ? 'ok' : 'bad'} pop`}>
          <b>{check.ok ? 'Chain intact.' : 'CHAIN BROKEN.'}</b> {check.reason.replace('Entry #', 'Entry ID ')} ({check.checked} entries checked)
        </div>
      )}

      <div className={`audit-list ${loading ? 'loading' : ''}`}>
        {data.items.length === 0 && !loading && <div className="muted-text">No activity recorded for this case yet.</div>}
        {data.items.map((e, i) => (
          <div key={e.id} className={`audit-row fade-in ${check && !check.ok && check.broken_at_id === e.id ? 'broken' : ''}`} style={{ animationDelay: `${i * 25}ms` }}>
            <div className="audit-id" title={`Database entry ID #${e.id} (used by the hash chain)`}>
              <span className="audit-num">{from + i}</span>
              <span className="audit-dbid mono">ID {e.id}</span>
            </div>
            <div className="audit-main">
              <div className="audit-line">
                <span className={`badge ${ACTION_CLASS[e.action] || 'info'}`}>{ACTION_LABEL[e.action] || e.action}</span>
                <b>{e.actor}</b>
                <span className="muted-text small" title={fmtTime(e.created_at)}>{ago(e.created_at)}</span>
              </div>
              <div className="audit-sum">{mask(summary(e))}</div>
              <div className="audit-hashes mono">
                <div><span className="hash-label">prev</span><span className="hash-val">{e.prev_hash}</span></div>
                <div><span className="hash-label">hash</span><span className="hash-val">{e.entry_hash}</span></div>
              </div>
            </div>

          </div>
        ))}
      </div>

    </div>
  )
}
