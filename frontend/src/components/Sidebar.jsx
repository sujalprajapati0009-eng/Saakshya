import { useEffect, useState } from 'react'
import { api } from '../api.js'
import Modal from './Modal.jsx'
import { IconPencil, IconPlus, IconTrash, IconFolder } from './Icons.jsx'
import Pager from './Pager.jsx'

const CASES_PER_PAGE = 10

function CaseForm({ initial, submitLabel, onSubmit, busy }) {
  const [num, setNum] = useState(initial?.case_number || '')
  const [title, setTitle] = useState(initial?.title || '')
  const [desc, setDesc] = useState(initial?.description || '')
  const [err, setErr] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    if (num.trim().length < 2) return setErr('Case number needs at least 2 characters.')
    if (title.trim().length < 2) return setErr('Title needs at least 2 characters.')
    setErr('')
    try { await onSubmit({ case_number: num.trim(), title: title.trim(), description: desc.trim() }) } catch (x) { setErr(x.message) }
  }
  return (
    <form className="form" onSubmit={submit}>
      <label>Case number<input value={num} onChange={(e) => { setNum(e.target.value); setErr('') }} placeholder="e.g. CR-2026-0101" autoFocus /></label>
      <label>Title<input value={title} onChange={(e) => { setTitle(e.target.value); setErr('') }} placeholder="e.g. Bank account takeover" /></label>
      <label>Description <span className="muted-text small">(optional)</span><textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Short summary of the case" /></label>
      {err && <div className="field-err">{err}</div>}
      <button className="btn primary full" disabled={busy}>{busy ? 'Saving…' : submitLabel}</button>
    </form>
  )
}

export default function Sidebar({ cases, caseId, setCaseId, actor, onChanged, notify }) {
  const [dialog, setDialog] = useState(null) // {type:'new'|'edit'|'delete', item}
  const [busy, setBusy] = useState(false)
  const [page, setPage] = useState(1)
  const pages = Math.max(1, Math.ceil(cases.length / CASES_PER_PAGE))

  // keep the page valid when cases are deleted, and jump to the page of the selected case
  useEffect(() => { if (page > pages) setPage(pages) }, [page, pages])
  useEffect(() => {
    const idx = cases.findIndex((c) => c.id === caseId)
    if (idx >= 0) setPage(Math.floor(idx / CASES_PER_PAGE) + 1)
  }, [caseId]) // eslint-disable-line react-hooks/exhaustive-deps

  const start = (page - 1) * CASES_PER_PAGE
  const visible = cases.slice(start, start + CASES_PER_PAGE)

  const seed = async () => {
    setBusy(true)
    try {
      const r = await api.seedDemo(actor)
      const n = r.results.filter((x) => x.status === 'ingested').length
      notify(n ? `Demo case loaded: ${n} files ingested.` : 'Demo case is already loaded.')
      onChanged(r.case_id)
    } catch (e) { notify(e.message, 'bad') } finally { setBusy(false) }
  }

  const create = async (data) => {
    setBusy(true)
    try {
      const r = await api.createCase({ ...data, actor })
      notify(`Case ${r.case_number} created.`)
      setDialog(null); onChanged(r.id)
    } finally { setBusy(false) }
  }
  const update = async (data) => {
    setBusy(true)
    try {
      await api.updateCase(dialog.item.id, { ...data, actor })
      notify('Case updated.')
      setDialog(null); onChanged(dialog.item.id)
    } finally { setBusy(false) }
  }
  const remove = async () => {
    const c = dialog.item
    setBusy(true)
    try {
      await api.deleteCase(c.id, actor)
      notify(`Case ${c.case_number} deleted.`)
      setDialog(null)
      onChanged(c.id === caseId ? 'first' : caseId)
    } catch (e) { notify(e.message, 'bad') } finally { setBusy(false) }
  }

  return (
    <aside className="sidebar">
      <div className="side-head">
        <span className="side-title">Cases <span className="count">{cases.length}</span></span>
        <button className="icon-btn accent" title="New case" onClick={() => setDialog({ type: 'new' })}><IconPlus /></button>
      </div>
      {cases.length > CASES_PER_PAGE && (
        <div className="side-pager">
          <Pager from={start + 1} to={Math.min(start + CASES_PER_PAGE, cases.length)} total={cases.length}
            canPrev={page > 1} canNext={page < pages}
            onPrev={() => setPage((p) => p - 1)} onNext={() => setPage((p) => p + 1)}
            prevLabel="Previous cases" nextLabel="More cases" />
        </div>
      )}

      <div className="case-list">
        {cases.length === 0 && <div className="empty-mini"><IconFolder size={28} /><span>No cases yet</span></div>}
        {visible.map((c) => (
          <div key={c.id} className={`case-item ${c.id === caseId ? 'active' : ''}`} onClick={() => setCaseId(c.id)}
            role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter') setCaseId(c.id) }}>
            <div className="ci-top">
              <span className="ci-num">{c.case_number}</span>
              <span className="ci-actions">
                <button className="icon-btn" title="Edit case" onClick={(e) => { e.stopPropagation(); setDialog({ type: 'edit', item: c }) }}><IconPencil size={15} /></button>
                <button className="icon-btn danger" title="Delete case" onClick={(e) => { e.stopPropagation(); setDialog({ type: 'delete', item: c }) }}><IconTrash size={15} /></button>
              </span>
            </div>
            <span className="ci-title">{c.title}</span>
            <span className="ci-count">{c.document_count} evidence file{c.document_count === 1 ? '' : 's'}</span>
          </div>
        ))}
      </div>

      <button className="btn primary full" onClick={() => setDialog({ type: 'new' })}><IconPlus size={16} /> New case</button>
      <button className="btn full ghost" onClick={seed} disabled={busy}>Load demo case</button>

      {dialog?.type === 'new' && (
        <Modal title="Create a new case" onClose={() => setDialog(null)}>
          <CaseForm submitLabel="Create case" onSubmit={create} busy={busy} />
        </Modal>
      )}
      {dialog?.type === 'edit' && (
        <Modal title={`Edit case ${dialog.item.case_number}`} onClose={() => setDialog(null)}>
          <CaseForm initial={dialog.item} submitLabel="Save changes" onSubmit={update} busy={busy} />
        </Modal>
      )}
      {dialog?.type === 'delete' && (
        <Modal title="Delete case?" onClose={() => setDialog(null)} width={460}>
          <p className="confirm-text">
            <b>{dialog.item.case_number} · {dialog.item.title}</b> and its <b>{dialog.item.document_count} evidence file{dialog.item.document_count === 1 ? '' : 's'}</b> will be permanently removed.
            The audit log keeps a record of the deletion, including every file's SHA-256.
          </p>
          <div className="confirm-actions">
            <button className="btn" onClick={() => setDialog(null)}>Cancel</button>
            <button className="btn danger" onClick={remove} disabled={busy}><IconTrash size={16} /> {busy ? 'Deleting…' : 'Delete case'}</button>
          </div>
        </Modal>
      )}
    </aside>
  )
}
