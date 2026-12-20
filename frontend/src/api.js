// Thin wrapper around the FastAPI backend.
const BASE = import.meta.env.VITE_API_BASE || ''

// ---- login session token (kept in this browser only) ----
let token = (() => { try { return localStorage.getItem('fq_token') || '' } catch { return '' } })()
export function setToken(t) {
  token = t || ''
  try { t ? localStorage.setItem('fq_token', t) : localStorage.removeItem('fq_token') } catch { /* storage unavailable */ }
}
export const hasToken = () => !!token

async function request(path, { method = 'GET', body, form, timeout = 20000 } = {}) {
  const opts = { method, headers: {} }
  if (token) opts.headers.Authorization = `Bearer ${token}`
  if (form) {
    opts.body = form
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  // never spin forever: if the backend does not answer, show a clear message
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeout)
  opts.signal = ctrl.signal
  let res
  try {
    res = await fetch(BASE + path, opts)
  } catch (e) {
    throw new Error(e.name === 'AbortError'
      ? 'The backend is not responding. Look at the uvicorn window for a red error, fix it, then restart uvicorn.'
      : 'Cannot reach the backend. Is uvicorn running on http://localhost:8000 ?')
  } finally {
    clearTimeout(timer)
  }
  if (res.status === 401 && !path.startsWith('/api/auth/login')) {
    setToken('')
    window.dispatchEvent(new Event('fq-unauthorized')) // session expired -> back to the login page
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const data = await res.json()
      msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch { /* not JSON */ }
    if (res.status >= 500 && !msg) msg = 'The backend had an error. Check the uvicorn window.'
    throw new Error(msg || `Request failed (${res.status})`)
  }
  return res.json()
}

export const api = {
  health: () => request('/api/health'),
  register: (data) => request('/api/auth/register', { method: 'POST', body: data }),
  login: (email, password) => request('/api/auth/login', { method: 'POST', body: { email, password } }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  me: () => request('/api/auth/me'),
  downloadReport: async (caseId, mask) => {
    const res = await fetch(`${BASE}/api/cases/${caseId}/report.pdf?mask=${mask ? 1 : 0}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
    if (!res.ok) {
      let msg = 'Could not generate the report.'
      try { msg = (await res.json()).detail || msg } catch { /* not JSON */ }
      throw new Error(msg)
    }
    const name = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'Saakshya_report.pdf'
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url; a.download = name
    document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 5000)
  },
  cases: () => request('/api/cases'),
  createCase: (data) => request('/api/cases', { method: 'POST', body: data }),
  updateCase: (id, data) => request(`/api/cases/${id}`, { method: 'PUT', body: data }),
  deleteCase: (id, actor) => request(`/api/cases/${id}?actor=${encodeURIComponent(actor)}`, { method: 'DELETE' }),
  seedDemo: (actor) => request('/api/demo/seed', { method: 'POST', body: { actor }, timeout: 120000 }),
  documents: (caseId) => request(`/api/cases/${caseId}/documents`),
  document: (docId, actor) => request(`/api/documents/${docId}?actor=${encodeURIComponent(actor)}`),
  upload: (caseId, files, actor) => {
    const form = new FormData()
    for (const f of files) form.append('files', f)
    form.append('actor', actor)
    return request(`/api/cases/${caseId}/documents`, { method: 'POST', form, timeout: 300000 })
  },
  verifyDoc: (docId, actor) => request(`/api/documents/${docId}/verify`, { method: 'POST', body: { actor } }),
  verifyAll: (caseId, actor) => request(`/api/cases/${caseId}/verify-all`, { method: 'POST', body: { actor } }),
  ask: (caseId, question, actor) => request(`/api/cases/${caseId}/ask`, { method: 'POST', body: { question, actor }, timeout: 120000 }),
  entities: (caseId) => request(`/api/cases/${caseId}/entities`),
  timeline: (caseId) => request(`/api/cases/${caseId}/timeline`),
  audit: (caseId, page = 1, pageSize = 10) => request(`/api/audit?case_id=${caseId}&page=${page}&page_size=${pageSize}`),
  verifyAudit: () => request('/api/audit/verify'),
  contradictions: (caseId) => request(`/api/cases/${caseId}/contradictions`),
  scanContradictions: (caseId, actor) => request(`/api/cases/${caseId}/contradictions/scan`, { method: 'POST', body: { actor } }),
  graph: (caseId) => request(`/api/cases/${caseId}/graph`),
  overview: (caseId) => request(`/api/cases/${caseId}/overview`),
  verifyReportCode: (code) => request(`/api/reports/verify?code=${encodeURIComponent(code)}`),
  verifyReportFile: (file, code) => {
    const form = new FormData()
    form.append('file', file)
    form.append('code', code || '')
    return request('/api/reports/verify', { method: 'POST', form, timeout: 60000 })
  },
  suggestions: (caseId) => request(`/api/cases/${caseId}/suggestions`),
  monitor: () => request('/api/monitor'),
  monitorRun: () => request('/api/monitor/run', { method: 'POST' }),
  reportUrl: (caseId, actor, mask) => `${BASE}/api/cases/${caseId}/report.pdf?actor=${encodeURIComponent(actor)}&mask=${mask ? 1 : 0}`,
}

export const short = (h, n = 10) => (h ? `${h.slice(0, n)}…` : '')
export const fmtTime = (iso) => {
  if (!iso) return ''
  const d = new Date(iso)
  return isNaN(d) ? iso : d.toLocaleString()
}
export const fmtBytes = (b) => (b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`)

const STOP = new Set('what which who whom whose when where why how did does was were the and for from with about this that have has had into over under after before tell show give list find please there their they them your is are of to in on at by a an'.split(' '))
export function queryTerms(q) {
  return [...new Set((q.toLowerCase().match(/[a-z0-9@._+-]+/g) || []).filter((w) => w.length > 2 && !STOP.has(w)))]
}
