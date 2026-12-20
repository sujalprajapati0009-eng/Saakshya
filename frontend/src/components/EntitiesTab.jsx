import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { useMask } from '../mask.js'

export default function EntitiesTab({ caseId, askAbout, refreshKey }) {
  const [items, setItems] = useState([])
  const [type, setType] = useState('all')
  const [crossOnly, setCrossOnly] = useState(true)
  const [err, setErr] = useState('')
  const [owners, setOwners] = useState({})
  const mask = useMask()

  useEffect(() => {
    api.entities(caseId).then(setItems).catch((e) => setErr(e.message))
    api.graph(caseId).then((g) => setOwners(g.owners || {})).catch(() => {})
  }, [caseId, refreshKey])

  const types = useMemo(() => [...new Set(items.map((i) => i.type_label))], [items])
  const shown = items.filter((i) => (type === 'all' || i.type_label === type) && (!crossOnly || i.document_count > 1))

  return (
    <div className="entities">
      <p className="muted-text">
        Identifiers extracted automatically from every evidence file (phone numbers, UPI IDs, IP addresses, emails, transaction IDs, bank accounts, IMEI).
        Different spellings are normalised, so “9000011223” and “+91 90000 11223” count as the same number. Identifiers that appear in more than one file are the links between pieces of evidence.
      </p>
      {err && <div className="alert bad">{err}</div>}
      <div className="toolbar">
        <div className="chips">
          <button className={`chip ${type === 'all' ? 'on' : ''}`} onClick={() => setType('all')}>All</button>
          {types.map((t) => <button key={t} className={`chip ${type === t ? 'on' : ''}`} onClick={() => setType(t)}>{t}</button>)}
        </div>
        <label className="check"><input type="checkbox" checked={crossOnly} onChange={(e) => setCrossOnly(e.target.checked)} /> Only identifiers found in 2+ files</label>
      </div>
      <div className="entity-grid">
        {shown.map((e) => (
          <div key={e.type + e.value} className={`entity ${e.document_count > 1 ? 'linked' : ''}`}>
            <div className="entity-top">
              <span className="badge info">{e.type_label}</span>
              <span className="muted-text small">{e.mentions} mention{e.mentions === 1 ? '' : 's'} · {e.document_count} file{e.document_count === 1 ? '' : 's'}</span>
            </div>
            <div className="entity-value mono">{mask(e.value)}</div>
            {owners[e.value] && <div className="owner-line">Linked to <b>{owners[e.value].name}</b> <span className="muted-text small">({owners[e.value].file}, {owners[e.value].locator})</span></div>}
            <ul className="entity-docs">
              {e.documents.map((d) => (
                <li key={d.filename}><b>{d.filename}</b> <span className="muted-text">{d.locators.join(' · ')}{d.more ? ` +${d.more} more` : ''}</span></li>
              ))}
            </ul>
            <button className="btn tiny" onClick={() => askAbout(`What do the documents say about ${e.value}?`)}>Ask about this</button>
          </div>
        ))}
        {shown.length === 0 && <div className="muted-text">No identifiers match this filter.</div>}
      </div>
    </div>
  )
}
