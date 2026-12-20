import { createContext, useContext } from 'react'

// Privacy mask: hides most of every identifier on screen. Evidence on the server is never changed.
const DOT = '\u2022'
const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+/g
const UPI = /(?<![\w.@])([A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z]{2,20})(?![\w@])(?!\.[A-Za-z])/g
const IP = /(?<![\d.])((?:\d{1,3}\.){3}\d{1,3})(?![\d.]*\d)/g
const PHONE = /(?<![\d\w])(?:\+?91[\s-]?)?([6-9]\d{4})[\s-]?(\d{5})(?!\d)/g
const TXN = /\b((?:UTR|TXN|REF)[-:]?\s?[A-Z0-9]{6,})\b/g
const DIGITS = /\b\d{9,18}\b/g

const local = (addr) => { const [l, d] = addr.split('@'); return `${l.slice(0, 2)}${DOT.repeat(3)}@${d}` }

export function maskText(text) {
  if (!text || typeof text !== 'string') return text
  return text
    .replace(EMAIL, (m) => local(m.replace(/\.$/, '')))
    .replace(UPI, (m, id) => m.replace(id, local(id)))
    .replace(IP, (m, ip) => { const p = ip.split('.'); return p.every((x) => +x <= 255) ? m.replace(ip, `${p[0]}.${p[1]}.x.x`) : m })
    .replace(PHONE, (m, a, b) => { const d = a + b; return `+91 ${d.slice(0, 2)}${DOT.repeat(3)} ${DOT.repeat(3)}${d.slice(-2)}` })
    .replace(TXN, (m, id) => id.slice(0, 5) + DOT.repeat(4) + id.slice(-3))
    .replace(DIGITS, (m) => DOT.repeat(m.length - 4) + m.slice(-4))
}

export const MaskContext = createContext(false)
export function useMask() {
  const on = useContext(MaskContext)
  return on ? maskText : (t) => t
}
