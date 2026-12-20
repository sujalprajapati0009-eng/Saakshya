import { useEffect, useRef, useState } from 'react'

// Ask by voice: uses the browser's built-in speech recognition (Edge / Chrome). Nothing is installed.
// While you speak the words appear in the question box; when you stop, the question is asked automatically.
const Recognition = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null
const LANGS = [{ id: 'en-IN', label: 'EN' }, { id: 'hi-IN', label: 'HI' }]

function Mic({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><line x1="12" y1="18" x2="12" y2="21" />
    </svg>
  )
}

export default function VoiceButton({ onText, onFinal, disabled }) {
  const [listening, setListening] = useState(false)
  const [lang, setLang] = useState(() => { try { return localStorage.getItem('fq_voice_lang') || 'en-IN' } catch { return 'en-IN' } })
  const [hint, setHint] = useState('')
  const recRef = useRef(null)
  const finalRef = useRef('')

  useEffect(() => () => recRef.current?.abort(), [])

  if (!Recognition) {
    return <button type="button" className="mic-btn off" disabled title="Voice input needs Microsoft Edge or Google Chrome"><Mic /></button>
  }

  const start = () => {
    const rec = new Recognition()
    rec.lang = lang
    rec.interimResults = true
    rec.continuous = false
    finalRef.current = ''
    rec.onresult = (e) => {
      let text = ''
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript
      finalRef.current = text
      onText(text)
    }
    rec.onerror = (e) => {
      setHint(e.error === 'not-allowed' ? 'Microphone permission was blocked. Allow it in the address bar.' :
        e.error === 'no-speech' ? 'No speech heard. Try again.' : e.error === 'network' ? 'Voice needs an internet connection.' : `Voice error: ${e.error}`)
      setTimeout(() => setHint(''), 4000)
    }
    rec.onend = () => {
      setListening(false)
      const t = finalRef.current.trim()
      if (t.length >= 3) onFinal(t.replace(/\s+/g, ' '))
    }
    recRef.current = rec
    setHint('')
    setListening(true)
    rec.start()
  }
  const stop = () => recRef.current?.stop()
  const toggleLang = () => {
    const next = lang === 'en-IN' ? 'hi-IN' : 'en-IN'
    setLang(next)
    try { localStorage.setItem('fq_voice_lang', next) } catch { /* storage unavailable */ }
  }

  return (
    <div className="voice">
      <button type="button" className="lang-btn" onClick={toggleLang} disabled={listening} title="Speech language: English (India) or Hindi">
        {LANGS.find((l) => l.id === lang)?.label}
      </button>
      <button type="button" className={`mic-btn ${listening ? 'on' : ''}`} onClick={listening ? stop : start} disabled={disabled}
        title={listening ? 'Listening… click to stop' : 'Ask by voice'} aria-label={listening ? 'Stop listening' : 'Ask by voice'}>
        <Mic />{listening && <span className="mic-ring" />}
      </button>
      {(listening || hint) && <div className="voice-hint pop">{listening ? 'Listening… speak your question' : hint}</div>}
    </div>
  )
}
