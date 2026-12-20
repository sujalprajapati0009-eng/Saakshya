import { useEffect, useMemo, useRef, useState } from 'react'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, forceCenter } from 'd3-force'
import { api } from '../api.js'
import { useMask } from '../mask.js'

const TYPE_COLOR = { phone: '#38bdf8', upi_id: '#a78bfa', bank_account: '#f59e0b', ip_address: '#34d399', email: '#f472b6', imei: '#94a3b8' }
const KIND_COLOR = { money: '#f59e0b', call: '#38bdf8', chat: '#a78bfa', login: '#34d399' }
const KIND_LABEL = { money: 'Money transfer', call: 'Phone call', chat: 'Chat', login: 'Login / access', record: 'Same record', statement: 'Same statement', report: 'Same report', mentioned: 'Mentioned together' }
const W = 900
const H = 600

function layout(nodes, edges) {
  const ns = nodes.map((n) => ({ ...n }))
  const byId = Object.fromEntries(ns.map((n) => [n.id, n]))
  const ls = edges.filter((e) => byId[e.source] && byId[e.target]).map((e) => ({ ...e }))
  const sim = forceSimulation(ns)
    .force('link', forceLink(ls).id((d) => d.id).distance((l) => (l.kind === 'money' ? 150 : 130)).strength(0.4))
    .force('charge', forceManyBody().strength(-700))
    .force('center', forceCenter(W / 2, H / 2))
    .force('x', forceX(W / 2).strength(0.05))
    .force('y', forceY(H / 2).strength(0.07))
    .force('collide', forceCollide().radius((d) => radius(d) + 38))
    .stop()
  for (let i = 0; i < 320; i++) sim.tick()
  ns.forEach((n) => { n.x = Math.max(70, Math.min(W - 70, n.x)); n.y = Math.max(30, Math.min(H - 45, n.y)) })
  return { ns, ls }
}
const radius = (n) => Math.min(20, 7 + 2.2 * Math.sqrt(n.degree || 0) + (n.owner ? 2 : 0))

export default function GraphTab({ caseId, askAbout, refreshKey }) {
  const mask = useMask()
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [showAll, setShowAll] = useState(false)
  const [selected, setSelected] = useState(null)
  const [hover, setHover] = useState(null)
  const [pos, setPos] = useState({})
  const [view, setView] = useState({ k: 1, x: 0, y: 0 })
  const drag = useRef(null)
  const svgRef = useRef(null)

  useEffect(() => { setSelected(null); api.graph(caseId).then(setData).catch((e) => setErr(e.message)) }, [caseId, refreshKey])

  const { ns, ls } = useMemo(() => {
    if (!data) return { ns: [], ls: [] }
    // default view = key identifiers only: in 2+ files, owner known, or part of a large money transfer
    const strong = new Set()
    data.edges.forEach((e) => { if (e.kind === 'money' && e.amount >= 10000) { strong.add(e.source); strong.add(e.target) } })
    const keep = new Set(data.nodes.filter((n) => showAll || n.file_count > 1 || n.owner || strong.has(n.id)).map((n) => n.id))
    const nodes = data.nodes.filter((n) => keep.has(n.id))
    const edges = data.edges.filter((e) => keep.has(e.source) && keep.has(e.target))
    return layout(nodes, edges)
  }, [data, showAll])

  useEffect(() => { setPos(Object.fromEntries(ns.map((n) => [n.id, { x: n.x, y: n.y }]))); setView({ k: 1, x: 0, y: 0 }) }, [ns])

  const toSvg = (e) => {
    const r = svgRef.current.getBoundingClientRect()
    return { x: ((e.clientX - r.left) / r.width * W - view.x) / view.k, y: ((e.clientY - r.top) / r.height * H - view.y) / view.k }
  }
  const onDown = (e, id) => { e.stopPropagation(); drag.current = { id, moved: false }; e.currentTarget.setPointerCapture?.(e.pointerId) }
  const onBgDown = (e) => { const r = svgRef.current.getBoundingClientRect(); drag.current = { pan: true, sx: e.clientX, sy: e.clientY, vx: view.x, vy: view.y, s: W / r.width } }
  const onMove = (e) => {
    const d = drag.current
    if (!d) return
    if (d.pan) { setView((v) => ({ ...v, x: d.vx + (e.clientX - d.sx) * d.s, y: d.vy + (e.clientY - d.sy) * d.s })); return }
    d.moved = true
    const p = toSvg(e)
    setPos((old) => ({ ...old, [d.id]: p }))
  }
  const onUp = () => {
    const d = drag.current
    drag.current = null
    if (d && !d.pan && !d.moved) setSelected((s) => (s === d.id ? null : d.id))
  }
  const zoom = (f) => setView((v) => { const k = Math.max(0.4, Math.min(3, v.k * f)); return { k, x: W / 2 - (W / 2 - v.x) * (k / v.k), y: H / 2 - (H / 2 - v.y) * (k / v.k) } })

  const focus = hover || selected
  const neighbours = useMemo(() => {
    const s = new Set()
    if (!focus) return s
    ls.forEach((l) => { const a = l.source.id ?? l.source, b = l.target.id ?? l.target; if (a === focus) s.add(b); if (b === focus) s.add(a) })
    return s
  }, [focus, ls])

  const sel = ns.find((n) => n.id === selected)
  const selEdges = sel ? ls.filter((l) => (l.source.id ?? l.source) === sel.id || (l.target.id ?? l.target) === sel.id) : []

  if (err) return <div className="alert bad">{err}</div>
  if (!data) return <div className="muted-text">Building the link graph…</div>

  return (
    <div className="graph">
      <p className="muted-text">
        Every phone number, UPI ID, bank account, IP address and email in the evidence is a node. Lines connect identifiers that appear in the same record:
        <b style={{ color: KIND_COLOR.call }}> calls</b> and <b style={{ color: KIND_COLOR.money }}>money transfers</b> have arrows showing direction.
        Owners (e.g. “Arjun Mehta”) are detected automatically from phrases like “belongs to” or a statement header. Drag nodes, drag the background to move, click a node for details.
      </p>
      <div className="toolbar">
        <div className="legend">
          {Object.entries(TYPE_COLOR).map(([t, c]) => <span key={t}><i style={{ background: c }} />{t.replace('_', ' ')}</span>)}
        </div>
        <div className="toolbar-left">
          <label className="check"><input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> Show one-off identifiers too</label>
          <button className="btn tiny" onClick={() => zoom(1.25)}>+</button>
          <button className="btn tiny" onClick={() => zoom(0.8)}>−</button>
          <button className="btn tiny" onClick={() => setView({ k: 1, x: 0, y: 0 })}>Reset</button>
        </div>
      </div>
      <div className="graph-wrap">
        <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="graph-svg" onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={onUp} onPointerDown={onBgDown}
          onWheel={(e) => zoom(e.deltaY < 0 ? 1.1 : 0.9)}>
          <defs>
            {Object.entries({ ...KIND_COLOR, other: '#64748b' }).map(([k, c]) => (
              <marker key={k} id={`arr-${k}`} viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill={c} />
              </marker>
            ))}
          </defs>
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
            {ls.map((l, i) => {
              const a = pos[l.source.id ?? l.source], b = pos[l.target.id ?? l.target]
              if (!a || !b) return null
              const src = ns.find((n) => n.id === (l.source.id ?? l.source)), dst = ns.find((n) => n.id === (l.target.id ?? l.target))
              const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1
              const r2 = radius(dst) + 4, r1 = radius(src) + 2
              const color = KIND_COLOR[l.kind] || '#64748b'
              const dim = focus && !(focus === src.id || focus === dst.id)
              return (
                <line key={i} x1={a.x + dx / len * r1} y1={a.y + dy / len * r1} x2={b.x - dx / len * r2} y2={b.y - dy / len * r2}
                  stroke={color} strokeWidth={Math.min(5, 1.2 + Math.log2(l.weight + (l.amount > 0 ? 2 : 0)))}
                  strokeDasharray={KIND_COLOR[l.kind] ? '' : '4 4'} opacity={dim ? 0.12 : 0.85}
                  markerEnd={l.directed ? `url(#arr-${KIND_COLOR[l.kind] ? l.kind : 'other'})` : undefined} />
              )
            })}
            {ns.map((n) => {
              const p = pos[n.id]
              if (!p) return null
              const dim = focus && focus !== n.id && !neighbours.has(n.id)
              return (
                <g key={n.id} transform={`translate(${p.x},${p.y})`} className={`gnode ${selected === n.id ? 'sel' : ''}`} opacity={dim ? 0.2 : 1}
                  onPointerDown={(e) => onDown(e, n.id)} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)}>
                  <circle r={radius(n)} fill={TYPE_COLOR[n.type] || '#94a3b8'} fillOpacity={0.22} stroke={TYPE_COLOR[n.type] || '#94a3b8'} strokeWidth={selected === n.id ? 3 : 1.6} />
                  <text y={radius(n) + 13} textAnchor="middle" className="glabel">{mask(n.id)}</text>
                  {n.owner && <text y={radius(n) + 26} textAnchor="middle" className="gowner">{n.owner}</text>}
                </g>
              )
            })}
          </g>
        </svg>

        <aside className={`graph-side ${sel ? 'open' : ''}`}>
          {!sel ? (
            <div className="muted-text">Click a node to see who it belongs to, which files mention it and how it is connected.
              <div className="graph-stats"><b>{ns.length}</b> identifiers · <b>{ls.length}</b> links shown</div>
            </div>
          ) : (
            <div className="fade-in">
              <span className="badge info">{sel.type_label}</span>
              <div className="entity-value mono" style={{ marginTop: 8 }}>{mask(sel.id)}</div>
              {sel.owner && <div className="owner-line">Linked to <b>{sel.owner}</b></div>}
              <div className="muted-text small">In {sel.file_count} file{sel.file_count === 1 ? '' : 's'}: {sel.files.join(', ')}</div>
              <div className="panel-title" style={{ marginTop: 12 }}>Connections ({selEdges.length})</div>
              <ul className="conn-list">
                {selEdges.map((l, i) => {
                  const a = l.source.id ?? l.source, b = l.target.id ?? l.target
                  const other = a === sel.id ? b : a
                  const out = a === sel.id
                  const on = ns.find((n) => n.id === other)
                  return (
                    <li key={i}>
                      <span className="conn-kind" style={{ color: KIND_COLOR[l.kind] || 'var(--muted)' }}>{KIND_LABEL[l.kind] || l.kind}{l.directed ? (out ? ' → ' : ' ← ') : ' · '}</span>
                      <button className="link" onClick={() => setSelected(other)}>{mask(other)}</button>{on?.owner ? ` (${on.owner})` : ''}
                      {l.amount > 0 && <b> Rs. {l.amount.toLocaleString('en-IN')}</b>}
                      <span className="muted-text small"> · {l.weight}× · {l.sources.slice(0, 2).map((s) => `${s.file} ${s.locator}`).join('; ')}</span>
                    </li>
                  )
                })}
              </ul>
              <button className="btn tiny" onClick={() => askAbout(`What do the documents say about ${sel.id}?`)}>Ask about this</button>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
