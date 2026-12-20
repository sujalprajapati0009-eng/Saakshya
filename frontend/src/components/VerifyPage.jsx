import { useEffect, useRef, useState } from 'react'
import { api, fmtBytes } from '../api.js'
import { IconSearch, IconShield, IconCheck, IconX, IconAlert, IconFile } from './Icons.jsx'

// Public page (no login): anyone - a court, a supervisor, a judge - can check that a Saakshya report is genuine.
export default function VerifyPage({ onBack }) {
  const params = new URLSearchParams(window.location.search)
  const [code, setCode] = useState((params.get('code') || '').toUpperCase())
  const [lookup, setLookup] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [drag, setDrag] = useState(false)
  const fileRef = useRef(null)

  const doLookup = async (c = code) => {
    if (!/^FQ-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(c.trim())) { setErr('Enter a code like FQ-ABCD-2345 (printed under the QR code).'); return }
    setErr(''); setLookup(null)
    try { setLookup((await api.verifyReportCode(c.trim())).report) } catch (e) { setErr(e.message) }
  }
  useEffect(() => { if (code) doLookup(code) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const check = async (file) => {
    if (!file) return
    setBusy(true); setErr(''); setResult(null)
    try { setResult(await api.verifyReportFile(file, code.trim())) } catch (e) { setErr(e.message) } finally { setBusy(false); if (fileRef.current) fileRef.current.value = '' }
  }

  const R = result?.report || lookup
  return (
    <div className="verify-page">
      <header className="verify-head">
        <div className="brand">
          <div className="brand-logo"><IconSearch size={22} /></div>
          <div><div className="brand-name">Saakshya</div><div className="brand-sub">Report verification</div></div>
        </div>
        <button className="btn" onClick={onBack}>← Back</button>
      </header>

      <main className="verify-main">
        <h1><IconShield size={26} /> Is this report genuine?</h1>
        <p className="muted-text">Every Saakshya report has a verification code and QR code on its first page, and its SHA-256 fingerprint is registered when it is issued.
          Upload the PDF to check that it is genuine and has not been changed by even one byte. No login needed; the file is only hashed, not stored.</p>

        <div className="verify-row">
          <label className="af" style={{ flex: 1 }}>
            <span className="af-label">Verification code <span className="muted-text small">(optional, from the QR code)</span></span>
            <input value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); setErr('') }} placeholder="FQ-ABCD-2345" className="mono" />
          </label>
          <button className="btn" onClick={() => doLookup()}>Look up code</button>
        </div>

        <div className={`dropzone big ${drag ? 'drag' : ''}`} onClick={() => fileRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); check(e.dataTransfer.files[0]) }}>
          <input ref={fileRef} type="file" accept="application/pdf,.pdf" hidden onChange={(e) => check(e.target.files[0])} />
          <IconFile size={28} />
          <b>{busy ? 'Checking…' : 'Drop the report PDF here or click to choose'}</b>
          <span className="muted-text small">The SHA-256 of the file is compared with the fingerprint registered when the report was issued.</span>
        </div>

        {err && <div className="alert bad pop">{err}</div>}

        {result && (
          <div className={`verdict pop ${result.verdict}`}>
            <div className="verdict-icon">{result.verdict === 'genuine' ? <IconCheck size={30} /> : result.verdict === 'modified' ? <IconAlert size={30} /> : <IconX size={30} />}</div>
            <div>
              <div className="verdict-title">{result.verdict === 'genuine' ? 'GENUINE' : result.verdict === 'modified' ? 'MODIFIED' : 'NOT RECOGNISED'}</div>
              <div>{result.message}</div>
              <div className="mono small muted-text" style={{ marginTop: 6, wordBreak: 'break-all' }}>Uploaded file SHA-256: {result.file_sha256}</div>
            </div>
          </div>
        )}

        {R && (
          <div className="ov-card pop" style={{ marginTop: 14 }}>
            <div className="ov-title"><IconFile size={16} /> Registered report {R.code}</div>
            <div className="reg-grid">
              <span>Case</span><b>{R.case_number} · {R.case_title}</b>
              <span>Issued by</span><b>{R.generated_by}</b>
              <span>Issued on</span><b>{new Date(R.generated_at).toLocaleString()}</b>
              <span>Size</span><b>{fmtBytes(R.size_bytes)}{R.masked ? ' · identifiers masked' : ''}</b>
              <span>Registered SHA-256</span><b className="mono small" style={{ wordBreak: 'break-all' }}>{R.sha256}</b>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
