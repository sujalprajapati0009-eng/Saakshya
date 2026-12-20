import { useEffect, useRef, useState } from 'react'
import { api, queryTerms, short } from '../api.js'
import Highlight from './Highlight.jsx'
import { useMask } from '../mask.js'
import VoiceButton from './VoiceButton.jsx'


const STATUS = {
  answered: { label: 'Answered · all sentences verified', cls: 'ok' },
  partially_verified: { label: 'Answered · check flagged sentences', cls: 'warn' },
  abstained: { label: 'Abstained · insufficient evidence', cls: 'muted' },
}
const SENT = {
  verified: { icon: '✓', cls: 'ok', title: 'Supported by the cited excerpt' },
  weak: { icon: '!', cls: 'warn', title: 'Weak support - check manually' },
  uncited: { icon: '✗', cls: 'bad', title: 'No citation' },
  invalid: { icon: '✗', cls: 'bad', title: 'Invalid citation' },
}

export default function AskTab({ caseObj, actor, history, pushHistory, pendingQuestion, clearPending }) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [selected, setSelected] = useState(null) // index in history
  const [focusRef, setFocusRef] = useState(null)
  const endRef = useRef(null)
  const mask = useMask()
  const [suggest, setSuggest] = useState([])

  useEffect(() => { setSuggest([]); api.suggestions(caseObj.id).then(setSuggest).catch(() => {}) }, [caseObj.id, caseObj.document_count])

  useEffect(() => {
    if (pendingQuestion) { setQ(pendingQuestion); clearPending() }
  }, [pendingQuestion, clearPending])

  useEffect(() => { setSelected(history.length ? history.length - 1 : null) }, [history.length])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [history.length, busy])

  const ask = async (question) => {
    const text = (question ?? q).trim()
    if (text.length < 3 || busy) return
    setBusy(true); setErr('')
    try {
      const r = await api.ask(caseObj.id, text, actor)
      pushHistory(r)
      setQ('')
      setFocusRef(null)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const current = selected != null ? history[selected] : null
  const terms = current ? queryTerms(current.question) : []

  const showSource = (idx, ref) => {
    setSelected(idx); setFocusRef(ref)
    setTimeout(() => document.getElementById(`src-${ref}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 50)
  }

  return (
    <div className="ask-layout">
      <section className="chat">
        <div className="chat-scroll">
          {history.length === 0 && (
            <div className="intro">
              <h3>Ask a question about this case</h3>
              <p>Every answer cites the exact file and location it came from. If the evidence does not support an answer, Saakshya says so instead of guessing.</p>
              {suggest.length > 0 && (
                <>
                  <div className="panel-title">Suggested for this case (generated automatically from the evidence)</div>
                  <div className="suggestions">
                    {suggest.map((x) => (
                      <button key={x.q} className="chip sugg" onClick={() => ask(x.q)} disabled={busy} title={x.why}>
                        {mask(x.q)}<span className="why">{x.why}</span>
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
          {history.map((r, idx) => (
            <div key={idx} className={`qa ${idx === selected ? 'selected' : ''}`} onClick={() => setSelected(idx)}>
              <div className="q-bubble">{mask(r.question)}</div>
              <div className="a-card">
                <div className="a-head">
                  <span className={`badge ${STATUS[r.status]?.cls}`}>{STATUS[r.status]?.label || r.status}</span>
                  <span className="muted-text small">
                    {r.mode === 'llm' ? `LLM · ${r.model}` : 'Extractive (exact evidence lines)'} · coverage {Math.round(r.coverage * 100)}%
                  </span>
                </div>
                {r.warnings?.map((w, i) => <div key={i} className="alert warn">{w}</div>)}
                {r.status === 'abstained' ? (
                  <div className="abstain">
                    <p>{mask(r.abstain_reason)}</p>
                    {r.sources.length > 0 && <p className="muted-text small">The closest excerpts are shown on the right so you can check for yourself.</p>}
                  </div>
                ) : (
                  <ol className="sentences">
                    {r.sentences.map((s, i) => (
                      <li key={i} className={`sent ${SENT[s.status]?.cls}`} title={s.note}>
                        <span className={`sent-icon ${SENT[s.status]?.cls}`} title={SENT[s.status]?.title}>{SENT[s.status]?.icon}</span>
                        <span>{mask(s.text)}{' '}
                          {s.citations.map((c) => (
                            <button key={c} className="cite" onClick={(e) => { e.stopPropagation(); showSource(idx, `S${c}`) }}>S{c}</button>
                          ))}
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
                <div className="a-foot muted-text small">Logged as audit entry #{r.audit_entry_id} · hash {short(r.audit_hash, 12)}</div>
              </div>
            </div>
          ))}
          {busy && <div className="thinking">Searching evidence and checking citations…</div>}
          <div ref={endRef} />
        </div>
        {err && <div className="alert bad">{err}</div>}
        {history.length > 0 && suggest.length > 0 && (
          <div className="sugg-row">
            {suggest.slice(0, 4).map((x) => <button key={x.q} className="chip" onClick={() => ask(x.q)} disabled={busy} title={x.why}>{mask(x.q)}</button>)}
          </div>
        )}
        <form className="ask-box" onSubmit={(e) => { e.preventDefault(); ask() }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a question, or press the mic and speak it" disabled={busy} />
          <VoiceButton disabled={busy} onText={(t) => setQ(t)} onFinal={(t) => ask(t)} />
          <button className="btn primary" disabled={busy || q.trim().length < 3}>{busy ? 'Working…' : 'Ask'}</button>
        </form>
      </section>

      <section className="sources">
        <div className="panel-title">Evidence excerpts {current ? `for: “${current.question.slice(0, 60)}${current.question.length > 60 ? '…' : ''}”` : ''}</div>
        {!current && <div className="muted-text small">Ask a question to see the excerpts used.</div>}
        {current?.sources.map((s) => (
          <div key={s.ref} id={`src-${s.ref}`} className={`src ${s.cited ? 'cited' : ''} ${focusRef === s.ref ? 'focus' : ''}`}>
            <div className="src-head">
              <span className="src-ref">{s.ref}</span>
              <span className="src-file">{s.filename}</span>
              <span className="src-loc">{s.locator}</span>
            </div>
            <div className="src-meta">
              <span className={`badge ${s.integrity_ok ? 'ok' : 'bad'}`}>{s.integrity_ok ? 'Integrity ✓' : 'Integrity FAILED'}</span>
              <span className="mono small" title={s.sha256}>SHA-256 {short(s.sha256, 16)}</span>
              {s.cited && <span className="badge info">cited</span>}
              {s.injection && <span className="badge bad" title={s.injection.reasons.join('; ')}>Shield: AI-instruction text removed</span>}
              <span className="muted-text small" title="hybrid score = BM25 + vector + identifier match">score {s.score}{s.entity_matches ? ` · ${s.entity_matches} identifier match` : ''}</span>
            </div>
            <pre className="src-text"><Highlight text={mask(s.text)} terms={terms} /></pre>
          </div>
        ))}
      </section>
    </div>
  )
}
