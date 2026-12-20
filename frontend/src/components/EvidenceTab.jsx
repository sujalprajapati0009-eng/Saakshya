import { useEffect, useRef, useState } from 'react'
import { api, fmtBytes, fmtTime, short } from '../api.js'
import { useMask } from '../mask.js'

const TYPE_LABEL = {
  pdf_report: 'PDF report', call_records: 'Call records', financial_records: 'Financial records', csv_records: 'CSV records',
  email_export: 'Email export', json_records: 'JSON records', system_log: 'System log', chat_log: 'Chat log',
  witness_statement: 'Statement', seizure_memo: 'Seizure memo', fir_report: 'FIR', report: 'Report',
}

export default function EvidenceTab({ caseId, actor, onChanged, refreshKey }) {
  const [docs, setDocs] = useState([])
  const [results, setResults] = useState([])
  const [verify, setVerify] = useState({}) // docId -> result
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [drag, setDrag] = useState(false)
  const [viewer, setViewer] = useState(null)
  const fileRef = useRef(null)
  const mask = useMask()

  const load = () => api.documents(caseId).then(setDocs).catch((e) => setErr(e.message))
  useEffect(() => { setVerify({}); setResults([]); load() }, [caseId, refreshKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (files) => {
    if (!files?.length) return
    setBusy(true); setErr('')
    try {
      const r = await api.upload(caseId, files, actor)
      setResults(r.results)
      await load()
      onChanged()
    } catch (e) { setErr(e.message) } finally { setBusy(false); if (fileRef.current) fileRef.current.value = '' }
  }

  const verifyOne = async (id) => {
    try { const r = await api.verifyDoc(id, actor); setVerify((v) => ({ ...v, [id]: r })) } catch (e) { setErr(e.message) }
  }
  const verifyAll = async () => {
    setBusy(true)
    try {
      const r = await api.verifyAll(caseId, actor)
      setVerify(Object.fromEntries(r.results.map((x) => [x.document_id, x])))
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const openDoc = async (id) => {
    try { setViewer(await api.document(id, actor)) } catch (e) { setErr(e.message) }
  }

  const failed = Object.values(verify).filter((v) => !v.ok).length

  return (
    <div className="evidence">
      <div
        className={`dropzone ${drag ? 'drag' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files) }}
        onClick={() => fileRef.current?.click()}
      >
        <input ref={fileRef} type="file" multiple hidden accept=".txt,.md,.log,.csv,.json,.pdf" onChange={(e) => upload(e.target.files)} />
        <b>{busy ? 'Processing…' : 'Drop evidence files here or click to choose'}</b>
        <span className="muted-text small">TXT, LOG, CSV, JSON, PDF · fictional / authorised data only · a SHA-256 hash is recorded at intake and the stored copy is made read-only</span>
      </div>

      {results.length > 0 && (
        <div className="upload-results">
          {results.map((r, i) => (
            <div key={i} className={`alert ${r.status === 'ingested' ? 'ok' : r.status === 'duplicate' ? 'warn' : 'bad'}`}>
              <b>{r.filename}</b>: {r.status === 'ingested' ? `ingested as ${TYPE_LABEL[r.doc_type] || r.doc_type}, ${r.chunks} citable chunks, SHA-256 ${short(r.sha256, 16)}${r.injection_flags ? ` · SHIELD flagged ${r.injection_flags} passage(s) that try to instruct the AI` : ''}` : r.message}
            </div>
          ))}
        </div>
      )}
      {err && <div className="alert bad">{err}</div>}

      <div className="toolbar">
        <div className="panel-title">{docs.length} evidence file{docs.length === 1 ? '' : 's'} in this case</div>
        <button className="btn" onClick={verifyAll} disabled={busy || !docs.length}>Verify integrity of all files</button>
      </div>
      {Object.keys(verify).length > 0 && (
        <div className={`alert ${failed ? 'bad' : 'ok'}`}>
          {failed ? `${failed} file(s) FAILED integrity verification - the stored copy does not match the hash recorded at intake.` : 'All checked files match the SHA-256 recorded at intake.'}
        </div>
      )}

      <div className="table-wrap">
        <table className="doc-table">
          <thead>
            <tr><th>File</th><th>Type</th><th>Size</th><th>Chunks</th><th>SHA-256 (at intake)</th><th>Uploaded</th><th>Integrity</th></tr>
          </thead>
          <tbody>
            {docs.map((d) => {
              const v = verify[d.id]
              return (
                <tr key={d.id}>
                  <td>
                    <button className="link" onClick={() => openDoc(d.id)}>{d.filename}</button>
                    {d.injection_flags > 0 && <div><span className="badge bad" title="The prompt-injection shield found text that tries to instruct the AI. It is excluded from AI answers.">Shield: {d.injection_flags} suspicious passage{d.injection_flags === 1 ? '' : 's'}</span></div>}
                  </td>
                  <td>{TYPE_LABEL[d.doc_type] || d.doc_type}</td>
                  <td>{fmtBytes(d.size_bytes)}</td>
                  <td>{d.num_chunks}</td>
                  <td className="mono small" title={d.sha256}>{short(d.sha256, 20)}</td>
                  <td className="small">{d.uploaded_by}<br /><span className="muted-text">{fmtTime(d.uploaded_at)}</span></td>
                  <td>
                    {v ? (
                      <span className={`badge ${v.ok ? 'ok' : 'bad'}`} title={v.current_sha256 ? `current: ${v.current_sha256}` : v.message}>{v.ok ? 'Verified ✓' : 'TAMPERED'}</span>
                    ) : d.last_verify_ok === false ? (
                      <span className="badge bad" title="Flagged by the automatic integrity monitor">TAMPERED</span>
                    ) : (
                      <span className="badge ok" title={`Last automatic check: ${fmtTime(d.last_verified_at)}`}>Auto ✓</span>
                    )}{' '}
                    <button className="btn tiny" onClick={() => verifyOne(d.id)}>Verify</button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {viewer && (
        <div className="modal-back" onClick={() => setViewer(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <b>{viewer.filename}</b>
                <div className="mono small">SHA-256 {viewer.sha256}</div>
              </div>
              <button className="btn" onClick={() => setViewer(null)}>Close</button>
            </div>
            <div className="modal-body">
              {viewer.chunks.map((c) => (
                <div key={c.id} className={`chunk ${c.injection ? 'flagged' : ''}`}>
                  <div className="chunk-loc">{c.locator}{c.injection && <span className="badge bad" style={{ marginLeft: 8 }}>Shield: {c.injection.reasons.join(' · ')}</span>}</div>
                  <pre className="src-text">{mask(c.text)}</pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
