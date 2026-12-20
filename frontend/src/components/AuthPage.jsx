import { useState } from 'react'
import { api, setToken } from '../api.js'
import { IconSearch, IconEye, IconChat, IconVault, IconShield, IconCheck, IconX } from './Icons.jsx'

const COUNTRIES = ['India', 'Afghanistan', 'Australia', 'Bangladesh', 'Bhutan', 'Brazil', 'Canada', 'China', 'France', 'Germany', 'Indonesia',
  'Ireland', 'Italy', 'Japan', 'Kenya', 'Malaysia', 'Maldives', 'Mexico', 'Myanmar', 'Nepal', 'Netherlands', 'New Zealand', 'Nigeria',
  'Pakistan', 'Philippines', 'Qatar', 'Russia', 'Saudi Arabia', 'Singapore', 'South Africa', 'South Korea', 'Spain', 'Sri Lanka',
  'Sweden', 'Switzerland', 'Thailand', 'United Arab Emirates', 'United Kingdom', 'United States', 'Vietnam']
const INDIA_STATES = ['Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh',
  'Jharkhand', 'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Punjab',
  'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal', 'Andaman and Nicobar Islands',
  'Chandigarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Jammu and Kashmir', 'Ladakh', 'Lakshadweep', 'Puducherry']

const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/
const NAME_RE = /^[A-Za-z][A-Za-z .'-]{0,79}$/
const PLACE_RE = /^[A-Za-z][A-Za-z .,'()-]{1,79}$/

function strength(pw) {
  let s = 0
  if (pw.length >= 8) s++
  if (pw.length >= 12) s++
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s++
  if (/\d/.test(pw)) s++
  if (/[^A-Za-z0-9]/.test(pw)) s++
  return Math.min(4, s)
}
const STRENGTH = ['Very weak', 'Weak', 'Fair', 'Good', 'Strong']

// Browsers auto-fill saved logins into fields that are editable when the page loads.
// Fields stay read-only until the user clicks/focuses them, so nothing is pre-filled after logout.
function useNoAutofill() {
  const [locked, setLocked] = useState(true)
  return { readOnly: locked, onFocus: () => setLocked(false), onPointerDown: () => setLocked(false) }
}

function PasswordInput({ value, onChange, placeholder, autoComplete, invalid, name }) {
  const [show, setShow] = useState(false)
  const guard = useNoAutofill()
  return (
    <div className={`pw-wrap ${invalid ? 'invalid' : ''}`}>
      <input type={show ? 'text' : 'password'} value={value} onChange={onChange} placeholder={placeholder}
        autoComplete={autoComplete} name={name} spellCheck={false} {...guard} />
      <button type="button" className="pw-eye" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'} title={show ? 'Hide password' : 'Show password'}>
        <IconEye size={17} />
      </button>
    </div>
  )
}

function Field({ label, error, children }) {
  return (
    <label className="af">
      <span className="af-label">{label}</span>
      {children}
      {error && <span className="af-err">{error}</span>}
    </label>
  )
}

function Login({ onLoggedIn, goRegister, initialEmail, notice }) {
  const emailGuard = useNoAutofill()
  const [email, setEmail] = useState(initialEmail || '')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    if (!EMAIL_RE.test(email.trim())) return setErr('Please enter a valid email address.')
    if (!password) return setErr('Please enter your password.')
    setBusy(true); setErr('')
    try {
      const r = await api.login(email.trim(), password)
      setToken(r.token)
      onLoggedIn(r.user)
    } catch (x) { setErr(x.message); setPassword('') } finally { setBusy(false) }
  }

  return (
    <form className="auth-form" onSubmit={submit} noValidate autoComplete="off">
      <h2>Welcome back</h2>
      <p className="auth-sub">Log in to see your cases.</p>
      {notice && <div className="alert ok pop"><IconCheck size={15} /> {notice}</div>}
      <Field label="Email">
        <input type="email" value={email} onChange={(e) => { setEmail(e.target.value); setErr('') }} placeholder="you@example.com"
          autoComplete="off" name="fq-login-email" spellCheck={false} {...emailGuard} />
      </Field>
      <Field label="Password">
        <PasswordInput value={password} onChange={(e) => { setPassword(e.target.value); setErr('') }} placeholder="Your password" autoComplete="new-password" name="fq-login-secret" />
      </Field>
      {err && <div className="alert bad pop"><IconX size={15} /> {err}</div>}
      <button className="btn primary full auth-btn" disabled={busy}>{busy ? 'Checking…' : 'Login'}</button>
      <div className="auth-switch">Not registered? <button type="button" className="link" onClick={goRegister}>Register</button></div>
    </form>
  )
}

function Register({ goLogin }) {
  const [f, setF] = useState({ first_name: '', last_name: '', email: '', password: '', confirm_password: '', country: 'India', state: '', city: '' })
  const [touched, setTouched] = useState({})
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => { setF((x) => ({ ...x, [k]: e.target.value })); setErr('') }
  const blur = (k) => () => setTouched((t) => ({ ...t, [k]: true }))

  const errors = {
    first_name: !NAME_RE.test(f.first_name.trim()) ? 'Enter your first name (letters only).' : '',
    last_name: !NAME_RE.test(f.last_name.trim()) ? 'Enter your last name (letters only).' : '',
    email: !EMAIL_RE.test(f.email.trim()) ? 'Enter a valid email address.' : '',
    password: f.password.length < 8 ? 'At least 8 characters.' : !(/[A-Za-z]/.test(f.password) && /\d/.test(f.password)) ? 'Use at least one letter and one number.' : '',
    confirm_password: f.confirm_password !== f.password || !f.confirm_password ? 'Passwords do not match.' : '',
    country: !PLACE_RE.test(f.country.trim()) ? 'Enter your country.' : '',
    state: !PLACE_RE.test(f.state.trim()) ? 'Enter your state.' : '',
    city: !PLACE_RE.test(f.city.trim()) ? 'Enter your city.' : '',
  }
  const show = (k) => (touched[k] || touched._submit) && errors[k]
  const st = strength(f.password)

  const submit = async (e) => {
    e.preventDefault()
    setTouched({ _submit: true })
    if (Object.values(errors).some(Boolean)) return setErr('Please fix the highlighted fields.')
    setBusy(true); setErr('')
    try {
      const r = await api.register(f)
      goLogin(r.email, 'Account created successfully. Please log in.')
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <form className="auth-form" onSubmit={submit} noValidate autoComplete="off">
      <h2>Create your account</h2>
      <p className="auth-sub">Only registered investigators can open or upload cases.</p>
      <div className="af-row">
        <Field label="First name" error={show('first_name')}>
          <input value={f.first_name} onChange={set('first_name')} onBlur={blur('first_name')} placeholder="First name" autoComplete="given-name" autoFocus className={show('first_name') ? 'invalid' : ''} />
        </Field>
        <Field label="Last name" error={show('last_name')}>
          <input value={f.last_name} onChange={set('last_name')} onBlur={blur('last_name')} placeholder="Last name" autoComplete="family-name" className={show('last_name') ? 'invalid' : ''} />
        </Field>
      </div>
      <Field label="Email" error={show('email')}>
        <input type="email" value={f.email} onChange={set('email')} onBlur={blur('email')} placeholder="you@example.com" autoComplete="email" className={show('email') ? 'invalid' : ''} />
      </Field>
      <Field label="Password" error={show('password')}>
        <div onBlur={blur('password')}><PasswordInput value={f.password} onChange={set('password')} placeholder="At least 8 characters, with a letter and a number" autoComplete="new-password" invalid={show('password')} /></div>
        {f.password && (
          <div className="pw-meter"><div className={`s${st}`} style={{ width: `${(st + 1) * 20}%` }} /><span>{STRENGTH[st]}</span></div>
        )}
      </Field>
      <Field label="Confirm password" error={show('confirm_password')}>
        <div onBlur={blur('confirm_password')}><PasswordInput value={f.confirm_password} onChange={set('confirm_password')} placeholder="Type the password again" autoComplete="new-password" invalid={show('confirm_password')} /></div>
        {f.confirm_password && !errors.confirm_password && <span className="af-ok"><IconCheck size={13} /> Passwords match</span>}
      </Field>
      <Field label="Country" error={show('country')}>
        <input list="fq-countries" value={f.country} onChange={set('country')} onBlur={blur('country')} placeholder="Country" autoComplete="country-name" className={show('country') ? 'invalid' : ''} />
        <datalist id="fq-countries">{COUNTRIES.map((c) => <option key={c} value={c} />)}</datalist>
      </Field>
      <Field label="State" error={show('state')}>
        <input list="fq-states" value={f.state} onChange={set('state')} onBlur={blur('state')} placeholder={f.country.trim().toLowerCase() === 'india' ? 'Start typing, e.g. Gujarat' : 'State / province'} autoComplete="address-level1" className={show('state') ? 'invalid' : ''} />
        <datalist id="fq-states">{f.country.trim().toLowerCase() === 'india' && INDIA_STATES.map((s) => <option key={s} value={s} />)}</datalist>
      </Field>
      <Field label="City" error={show('city')}>
        <input value={f.city} onChange={set('city')} onBlur={blur('city')} placeholder="City" autoComplete="address-level2" className={show('city') ? 'invalid' : ''} />
      </Field>
      {err && <div className="alert bad pop"><IconX size={15} /> {err}</div>}
      <button className="btn primary full auth-btn" disabled={busy}>{busy ? 'Creating account…' : 'Register'}</button>
      <div className="auth-switch">Already registered? <button type="button" className="link" onClick={() => goLogin('', '')}>Login</button></div>
    </form>
  )
}

export default function AuthPage({ onLoggedIn, expiredMessage, onVerify }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [notice, setNotice] = useState(expiredMessage || '')

  return (
    <div className="auth-page">
      <section className="auth-brand">
        <div className="brand">
          <div className="brand-logo"><IconSearch size={22} /></div>
          <div>
            <div className="brand-name">Saakshya</div>
            <div className="brand-sub">Ask questions across evidence · cited · verifiable</div>
          </div>
        </div>
        <h1>Every answer, traced back to its evidence.</h1>
        <ul className="auth-points">
          <li><IconChat size={18} /> Answers with exact citations, or an honest “insufficient evidence”.</li>
          <li><IconVault size={18} /> Every file sealed with SHA-256 and checked automatically.</li>
          <li><IconShield size={18} /> Private cases: each investigator sees only their own work.</li>
        </ul>
        <div className="auth-note">Use synthetic or authorised data only. Received a report? <button className="link" onClick={onVerify}>Verify a report →</button></div>
      </section>
      <section className="auth-card pop" key={mode}>
        {mode === 'login'
          ? <Login onLoggedIn={onLoggedIn} goRegister={() => { setNotice(''); setMode('register') }} initialEmail={email} notice={notice} />
          : <Register goLogin={(em, msg) => { setEmail(em); setNotice(msg); setMode('login') }} />}
      </section>
    </div>
  )
}
