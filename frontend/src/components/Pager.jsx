import { IconChevronLeft, IconChevronRight } from './Icons.jsx'

// Gmail-style page switcher: "1–10 of 85  ‹  ›"
export default function Pager({ from, to, total, canPrev, canNext, onPrev, onNext, prevLabel = 'Newer', nextLabel = 'Older' }) {
  if (!total) return null
  return (
    <div className="gpager">
      <span className="gpager-text">{from}–{to} of {total}</span>
      <button className="gpager-btn" onClick={onPrev} disabled={!canPrev} aria-label={prevLabel} title={prevLabel}><IconChevronLeft size={18} /></button>
      <button className="gpager-btn" onClick={onNext} disabled={!canNext} aria-label={nextLabel} title={nextLabel}><IconChevronRight size={18} /></button>
    </div>
  )
}
