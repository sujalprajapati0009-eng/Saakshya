import { useCallback, useEffect, useRef, useState } from 'react'
import { api, hasToken, setToken } from './api.js'
import AuthPage from './components/AuthPage.jsx'
import VerifyPage from './components/VerifyPage.jsx'
import OverviewTab from './components/OverviewTab.jsx'
import Sidebar from './components/Sidebar.jsx'
import AskTab from './components/AskTab.jsx'
import EvidenceTab from './components/EvidenceTab.jsx'
import EntitiesTab from './components/EntitiesTab.jsx'
import TimelineTab from './components/TimelineTab.jsx'
import AuditTab from './components/AuditTab.jsx'
import Profile from './components/Profile.jsx'
import Footer from './components/Footer.jsx'
import GraphTab from './components/GraphTab.jsx'
import ContradictionsTab from './components/ContradictionsTab.jsx'
import IntegrityBanner from './components/IntegrityBanner.jsx'
import { MaskContext } from './mask.js'
import { IconChat, IconClock, IconFolder, IconLink, IconSearch, IconShield, IconVault, IconCheck, IconX, IconEye, IconFile, IconGraph, IconAlert } from './components/Icons.jsx'

const TABS = [
  { id: 'overview', label: 'Overview', icon: IconGraph, hint: 'The case at a glance: key findings, money, people, activity' },
  { id: 'ask', label: 'Ask the evidence', icon: IconChat, hint: 'Ask questions, get answers with citations' },
  { id: 'evidence', label: 'Evidence vault', icon: IconVault, hint: 'Upload files, check SHA-256 integrity' },
  { id: 'entities', label: 'Entities', icon: IconLink, hint: 'Phones, IPs, UPI IDs linking the files' },
  { id: 'graph', label: 'Link graph', icon: IconGraph, hint: 'Who is connected to whom: calls, money, logins' },
  { id: 'contradictions', label: 'Contradictions', icon: IconAlert, hint: 'Statements checked against records automatically' },
  { id: 'timeline', label: 'Timeline', icon: IconClock, hint: 'All timestamps in one chronology' },
  { id: 'audit', label: 'Audit log', icon: IconShield, hint: 'Every action, newest first, tamper-evident' },
]

// ---- auth gate: the dashboard is only shown after a correct email + password ----
export default function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(hasToken())
  const [expired, setExpired] = useState('')
  const [route, setRoute] = useState(() => (window.location.pathname.startsWith('/verify') ? 'verify' : 'app'))
  const openVerify = () => { window.history.pushState({}, '', '/verify'); setRoute('verify') }
  const closeVerify = () => { window.history.pushState({}, '', '/'); setRoute('app') }
  useEffect(() => {
    const onPop = () => setRoute(window.location.pathname.startsWith('/verify') ? 'verify' : 'app')
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  useEffect(() => {
    if (hasToken()) {
      api.me().then(setUser).catch(() => setToken('')).finally(() => setChecking(false))
    }
    const onUnauthorized = () => { setUser(null); setExpired('Your session has ended. Please log in again.') }
    window.addEventListener('fq-unauthorized', onUnauthorized)
    return () => window.removeEventListener('fq-unauthorized', onUnauthorized)
  }, [])

  const logout = async () => {
    try { await api.logout() } catch { /* already logged out */ }
    setToken('')
    setUser(null)
    setExpired('You have been logged out.')
  }

  if (route === 'verify') return <VerifyPage onBack={closeVerify} />  // public: no login needed
  if (checking) return <div className="auth-loading">Loading…</div>
  if (!user) return <AuthPage onLoggedIn={(u) => { setExpired(''); setUser(u) }} expiredMessage={expired} onVerify={openVerify} />
  return <Dashboard key={user.id} user={user} onLogout={logout} onVerify={openVerify} />
}

function Dashboard({ user, onLogout, onVerify }) {
  const [health, setHealth] = useState(null)
  const [healthErr, setHealthErr] = useState('')
  const [cases, setCases] = useState([])
  const [caseId, setCaseId] = useState(null)
  const [tab, setTab] = useState('overview')
  const actor = user.name
  const [history, setHistory] = useState({}) // caseId -> [answers]
  const [pendingQuestion, setPendingQuestion] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [toasts, setToasts] = useState([])
  const [masked, setMasked] = useState(() => { try { return localStorage.getItem('fq_mask') === '1' } catch { return false } })
  const toastId = useRef(0)

  const notify = useCallback((msg, type = 'ok') => {
    const id = ++toastId.current
    setToasts((t) => [...t, { id, msg, type }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3500)
  }, [])

  const loadCases = useCallback(async (select) => {
    const list = await api.cases()
    setCases(list)
    if (select === 'first') setCaseId(list[0]?.id ?? null)
    else if (select) setCaseId(select)
    else setCaseId((cur) => (list.some((c) => c.id === cur) ? cur : list[0]?.id ?? null))
  }, [])

  // check the backend every 10 s; show a red banner while it is down, reload cases when it comes back
  useEffect(() => {
    let alive = true, wasDown = false
    const check = () => api.health()
      .then((h) => { if (!alive) return; setHealth(h); setHealthErr(''); if (wasDown) loadCases().catch(() => {}); wasDown = false })
      .catch((e) => { if (!alive) return; setHealthErr(e.message); wasDown = true })
    check()
    loadCases().catch(() => {})
    const t = setInterval(check, 10000)
    return () => { alive = false; clearInterval(t) }
  }, [loadCases])

  const current = cases.find((c) => c.id === caseId)
  const onChanged = (select) => { loadCases(select).catch(() => {}); setRefreshKey((k) => k + 1) }
  const askAbout = (q) => { setPendingQuestion(q); setTab('ask') }
  const toggleMask = () => setMasked((m) => {
    try { localStorage.setItem('fq_mask', m ? '0' : '1') } catch { /* storage unavailable */ }
    notify(m ? 'Identifiers visible again.' : 'Privacy mask on: phone numbers, accounts, UPI IDs and IPs are hidden on screen.')
    return !m
  })
  const downloadReport = async () => {
    notify(`Generating the investigation report${masked ? ' (masked)' : ''}…`)
    try {
      await api.downloadReport(current.id, masked)
      notify('Report downloaded.')
      setRefreshKey((k) => k + 1)
    } catch (e) { notify(e.message, 'bad') }
  }

  return (
    <MaskContext.Provider value={masked}>
    <div className={`app ${masked ? 'masked' : ''}`}>
      <header className="topbar">
        <div className="brand">
          <div className="brand-logo"><IconSearch size={22} /></div>
          <div>
            <div className="brand-name">Saakshya</div>
            <div className="brand-sub">Ask questions across evidence · cited · verifiable</div>
          </div>
        </div>
        <Profile user={user} notify={notify} onLogout={onLogout} onVerify={onVerify} />
      </header>
      {healthErr && (
        <div className="integrity-banner pop" role="alert">
          <IconX size={20} />
          <div className="ib-text">
            <b>Backend not available.</b> {healthErr}
            <div className="small">Common causes: uvicorn is not running, a library is missing (run <code>pip install -r requirements.txt</code>), or a code file was not copied. This message disappears by itself once the backend is back.</div>
          </div>
        </div>
      )}
      <IntegrityBanner notify={notify} onAlert={() => setRefreshKey((k) => k + 1)} />

      <div className="body">
        <Sidebar cases={cases} caseId={caseId} setCaseId={setCaseId} actor={actor} onChanged={onChanged} notify={notify} />

        <main className="main">
          {!current ? (
            <div className="empty-state fade-in">
              <div className="empty-icon"><IconFolder size={40} /></div>
              <h2>No case selected</h2>
              <p>Create a new case with the <b>+ New case</b> button, or click <b>Load demo case</b> to explore the fictional case CR-2026-0417.</p>
            </div>
          ) : (
            <>
              <div className="case-head">
                <div>
                  <div className="case-number">{current.case_number}</div>
                  <h1>{current.title}</h1>
                  {current.description && <p className="muted-text">{current.description}</p>}
                </div>
                <div className="case-actions">
                  <button className={`switch ${masked ? 'on' : ''}`} onClick={toggleMask} title="Hide identifiers for screen-sharing">
                    <span className="switch-track"><span className="switch-dot" /></span><IconEye size={16} /> Mask identifiers
                  </button>
                  <button className="btn primary" onClick={downloadReport} disabled={!current.document_count}><IconFile size={16} /> Generate report</button>
                  <span className="stat"><b>{current.document_count}</b> evidence file{current.document_count === 1 ? '' : 's'}</span>
                </div>
              </div>
              <nav className="tabs">
                {TABS.map((t) => {
                  const Icon = t.icon
                  return (
                    <button key={t.id} className={tab === t.id ? 'active' : ''} onClick={() => setTab(t.id)} title={t.hint}>
                      <Icon size={16} /> {t.label}
                    </button>
                  )
                })}
              </nav>
              <div className="tab-hint">{TABS.find((t) => t.id === tab)?.hint}</div>
              <div className="tab-body fade-in" key={`${tab}-${current.id}`}>
                {tab === 'overview' && <OverviewTab caseId={current.id} goTab={setTab} askAbout={askAbout} refreshKey={refreshKey} />}
                {tab === 'ask' && (
                  <AskTab caseObj={current} actor={actor}
                    history={history[current.id] || []}
                    pushHistory={(r) => setHistory((h) => ({ ...h, [current.id]: [...(h[current.id] || []), r] }))}
                    pendingQuestion={pendingQuestion} clearPending={() => setPendingQuestion('')} />
                )}
                {tab === 'evidence' && <EvidenceTab caseId={current.id} actor={actor} onChanged={onChanged} refreshKey={refreshKey} />}
                {tab === 'entities' && <EntitiesTab caseId={current.id} askAbout={askAbout} refreshKey={refreshKey} />}
                {tab === 'graph' && <GraphTab caseId={current.id} askAbout={askAbout} refreshKey={refreshKey} />}
                {tab === 'contradictions' && <ContradictionsTab caseId={current.id} actor={actor} askAbout={askAbout} refreshKey={refreshKey} />}
                {tab === 'timeline' && <TimelineTab caseId={current.id} refreshKey={refreshKey} />}
                {tab === 'audit' && <AuditTab caseId={current.id} refreshKey={refreshKey} />}
              </div>
            </>
          )}
        </main>
      </div>

      <Footer />

      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.type}`}>
            {t.type === 'bad' ? <IconX size={16} /> : <IconCheck size={16} />} {t.msg}
          </div>
        ))}
      </div>
    </div>
    </MaskContext.Provider>
  )
}
