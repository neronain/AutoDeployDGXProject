import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { SeverityBadge } from '../components/Badge'
import { HUB_KEY, entryFor, fleetSources, routeFor, runningModelCount, severityOf, sourceLabel } from '../fleet'
import { usePoll } from '../hooks/usePoll'
import { useSnapshot } from '../hooks/useSnapshot'

function gpuSummary(entry) {
  const gpus = entry?.data?.host?.gpus || []
  if (!gpus.length) return '—'
  return gpus
    .map((g) => (g.temperature_c != null ? `${g.temperature_c.toFixed(0)}°C` : '?'))
    .join(' · ')
}

export function Nodes() {
  const { snapshot } = useSnapshot()
  const { data: health } = usePoll(api.healthFleet, 15000)
  const navigate = useNavigate()

  const sources = fleetSources(snapshot)

  return (
    <>
      <h2 className="page-title">เครื่องในฟลีต</h2>
      <p className="page-sub">{sources.length} เครื่อง · อัปเดตสดจาก /api/events</p>
      <div className="card">
        <table>
          <thead>
            <tr><th>เครื่อง</th><th>สถานะ</th><th>GPU</th><th>โมเดลที่รัน</th><th>ข้อมูลเก่าแค่ไหน</th></tr>
          </thead>
          <tbody>
            {sources.map((name) => {
              const entry = entryFor(snapshot, name)
              const findingsEntry = health && (name === HUB_KEY ? health.host : health.nodes?.[name])
              const sev = entry?.stale ? 'unknown' : severityOf(findingsEntry?.findings)
              return (
                <tr key={name} className="row-link" onClick={() => navigate(`/nodes/${routeFor(name)}`)}>
                  <td>{sourceLabel(name, entry?.data?.host)}</td>
                  <td><SeverityBadge severity={sev} /></td>
                  <td>{gpuSummary(entry)}</td>
                  <td>{runningModelCount(entry)}</td>
                  <td className="dim">{entry?.age_seconds != null ? `${entry.age_seconds.toFixed(0)} วิ` : '—'}</td>
                </tr>
              )
            })}
            {!sources.length ? <tr><td colSpan={5} className="empty-state">ยังไม่มีข้อมูล</td></tr> : null}
          </tbody>
        </table>
      </div>
    </>
  )
}
