import { IconChat, IconSearch, IconShield, IconVault } from './Icons.jsx'

const PILLARS = [
  { icon: IconChat, title: 'Cited answers', text: 'Every sentence points to its source' },
  { icon: IconSearch, title: 'Knows its limits', text: 'Says “insufficient evidence” instead of guessing' },
  { icon: IconVault, title: 'Integrity first', text: 'SHA-256 sealed, read-only evidence' },
  { icon: IconShield, title: 'Tamper-evident', text: 'Hash-chained record of every action' },
]

export default function Footer() {
  return (
    <footer className="footer">
      <div className="footer-top">
        <div className="footer-brand-block">
          <div className="footer-logo"><IconSearch size={20} /></div>
          <div>
            <div className="footer-brand">Saakshya</div>
            <div className="footer-tag">Every answer, traced back to its evidence.</div>
          </div>
        </div>
        <div className="pillars">
          {PILLARS.map((p) => {
            const Icon = p.icon
            return (
              <div key={p.title} className="pillar">
                <span className="pillar-icon"><Icon size={16} /></span>
                <div>
                  <div className="pillar-title">{p.title}</div>
                  <div className="pillar-text">{p.text}</div>
                </div>
              </div>
            )
          })}
        </div>
      </div>
      <div className="footer-bottom">
        <span>© 2026 Saakshya</span>
        <span className="sep">•</span>
        <span>Evidence intelligence for investigators</span>
      </div>
    </footer>
  )
}
