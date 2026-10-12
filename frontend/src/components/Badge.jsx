const SEVERITY_LABEL = { critical: 'วิกฤต', warn: 'เตือน', ok: 'ปกติ', unknown: 'ไม่รู้สถานะ' }
const SEVERITY_CLASS = { critical: 'badge-bad', warn: 'badge-warn', ok: 'badge-ok', unknown: 'badge-muted' }

export function SeverityBadge({ severity, children }) {
  const cls = SEVERITY_CLASS[severity] || 'badge-muted'
  return <span className={`badge ${cls}`}>{children || SEVERITY_LABEL[severity] || severity}</span>
}
