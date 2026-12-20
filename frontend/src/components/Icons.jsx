// Small inline SVG icon set (no icon library needed).
const base = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' }
const I = (paths) => function Icon({ size = 18, ...rest }) {
  return <svg {...base} width={size} height={size} aria-hidden="true" {...rest}>{paths}</svg>
}

export const IconSearch = I(<><circle cx="11" cy="11" r="7" /><line x1="16.5" y1="16.5" x2="21" y2="21" /></>)
export const IconPencil = I(<><path d="M4 20h4L19 9l-4-4L4 16v4z" /><path d="M14 6l4 4" /></>)
export const IconTrash = I(<><path d="M4 7h16" /><path d="M10 11v6M14 11v6" /><path d="M6 7l1 13h10l1-13" /><path d="M9 7V4h6v3" /></>)
export const IconPlus = I(<><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></>)
export const IconChevronLeft = I(<polyline points="15 18 9 12 15 6" />)
export const IconChevronRight = I(<polyline points="9 18 15 12 9 6" />)
export const IconChevronsLeft = I(<><polyline points="11 17 6 12 11 7" /><polyline points="18 17 13 12 18 7" /></>)
export const IconChevronsRight = I(<><polyline points="13 17 18 12 13 7" /><polyline points="6 17 11 12 6 7" /></>)
export const IconCamera = I(<><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></>)
export const IconChat = I(<path d="M4 5h16v11H9l-5 4z" />)
export const IconVault = I(<><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="12" cy="12" r="3" /><path d="M12 9V7M12 17v-2" /></>)
export const IconLink = I(<><path d="M10 14a4 4 0 0 0 5.6 0l3-3a4 4 0 0 0-5.6-5.6l-1 1" /><path d="M14 10a4 4 0 0 0-5.6 0l-3 3a4 4 0 0 0 5.6 5.6l1-1" /></>)
export const IconClock = I(<><circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" /></>)
export const IconShield = I(<><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" /><polyline points="9 12 11 14 15 10" /></>)
export const IconCheck = I(<polyline points="5 12 10 17 19 7" />)
export const IconX = I(<><line x1="6" y1="6" x2="18" y2="18" /><line x1="18" y1="6" x2="6" y2="18" /></>)
export const IconRefresh = I(<><path d="M20 11a8 8 0 1 0-2.3 5.7" /><polyline points="20 4 20 11 13 11" /></>)
export const IconUser = I(<><circle cx="12" cy="8" r="4" /><path d="M4 21c1-4 4-6 8-6s7 2 8 6" /></>)
export const IconFolder = I(<path d="M3 6h6l2 2h10v11H3z" />)
export const IconDatabase = I(<><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5" /><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></>)
export const IconCpu = I(<><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>)
export const IconEye = I(<><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>)
export const IconFile = I(<><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v4h4" /><path d="M9 13h6M9 17h6" /></>)
export const IconGraph = I(<><circle cx="6" cy="6" r="2.5" /><circle cx="18" cy="7" r="2.5" /><circle cx="12" cy="18" r="2.5" /><path d="M8.2 7l7.4.5M7.3 8.2l3.6 7.6M16.8 9.2l-3.7 6.9" /></>)
export const IconAlert = I(<><path d="M12 3l10 18H2z" /><line x1="12" y1="10" x2="12" y2="14" /><circle cx="12" cy="17.5" r=".6" /></>)
