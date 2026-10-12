import { Link } from 'react-router-dom'
import { api } from '../api'
import { SeverityBadge } from '../components/Badge'
import { StatCard } from '../components/StatCard'
import {
  HUB_KEY, entryFor, fleetSources, formatNumber, routeFor, runningModelCount, severityOf, sourceLabel,
} from '../fleet'
import { usePoll } from '../hooks/usePoll'
import { useSnapshot } from '../hooks/useSnapshot'

export function Overview() {
  const { snapshot, connected } = useSnapshot()
  const { data: health } = usePoll(api.healthFleet, 15000)
  const { data: usage } = usePoll(api.usageFleet, 15000)

  const sources = fleetSources(snapshot)
  const totalRunning = sources.reduce((sum, name) => sum + runningModelCount(entryFor(snapshot, name)), 0)

  let critical = 0, warn = 0
  const rows = sources.map((name) => {
    const entry = entryFor(snapshot, name)
    const findingsEntry = health && (name === HUB_KEY ? health.host : health.nodes?.[name])
    const findings = findingsEntry?.findings || []
    const sev = severityOf(findings)
    if (sev === 'critical') critical += 1
    else if (sev === 'warn') warn += 1
    return { name, entry, findings, sev }
  })

  const topFindings = rows
    .flatMap((r) => r.findings.map((f) => ({ ...f, source: sourceLabel(r.name, r.entry?.data?.host) })))
    .sort((a, b) => (a.severity === b.severity ? 0 : a.severity === 'critical' ? -1 : 1))
    .slice(0, 6)

  return (
    <>
      <h2 className="page-title">ภาพรวมฟลีต</h2>
      <p className="page-sub">
        {connected ? 'เชื่อมต่อสด' : 'กำลังเชื่อมต่อ…'} · {sources.length} เครื่อง
      </p>

      <div className="grid grid-stats">
        <StatCard label="เครื่องทั้งหมด" value={sources.length} />
        <StatCard label="โมเดลที่รันอยู่" value={totalRunning} />
        <StatCard label="เครื่องมีปัญหาวิกฤต" value={critical} sub={warn ? `+ เตือน ${warn} เครื่อง` : ''} />
        <StatCard label="คำขอ 24 ชม. (ฟลีต)" value={formatNumber(usage?.fleet_total?.requests_24h)} />
        <StatCard label="Prompt tokens 24 ชม." value={formatNumber(usage?.fleet_total?.prompt_tokens_24h)} />
        <StatCard label="Generated tokens 24 ชม." value={formatNumber(usage?.fleet_total?.generated_tokens_24h)} />
      </div>

      <div className="grid grid-cards">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>เครื่องในฟลีต</h3>
          <table>
            <thead>
              <tr><th>เครื่อง</th><th>สถานะ</th><th>โมเดลที่รัน</th></tr>
            </thead>
            <tbody>
              {rows.map(({ name, entry, sev }) => (
                <tr key={name} className="row-link" onClick={() => (window.location.hash = `#/nodes/${routeFor(name)}`)}>
                  <td>{sourceLabel(name, entry?.data?.host)}</td>
                  <td><SeverityBadge severity={entry?.stale ? 'unknown' : sev} /></td>
                  <td>{runningModelCount(entry)}</td>
                </tr>
              ))}
              {!rows.length ? <tr><td colSpan={3} className="empty-state">ยังไม่มีข้อมูล</td></tr> : null}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>แจ้งเตือนล่าสุด</h3>
          {topFindings.length ? (
            <div className="finding-list">
              {topFindings.map((f, i) => (
                <div key={i} className={`finding ${f.severity}`}>
                  <div>
                    <div className="finding-title">{f.title}</div>
                    <div className="finding-detail">{f.detail}</div>
                    <div className="finding-source">{f.source}</div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">ไม่พบปัญหาในฟลีตตอนนี้</div>
          )}
          <p style={{ marginTop: 12 }}><Link to="/health">ดูทั้งหมด →</Link></p>
        </div>
      </div>
    </>
  )
}
