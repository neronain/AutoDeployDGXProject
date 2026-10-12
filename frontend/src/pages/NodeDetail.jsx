import { useParams } from 'react-router-dom'
import { api } from '../api'
import { SeverityBadge } from '../components/Badge'
import { Sparkline } from '../components/Sparkline'
import { HUB_KEY, entryFor, formatNumber, severityOf, sourceFromRoute, sourceLabel } from '../fleet'
import { usePoll } from '../hooks/usePoll'
import { useSnapshot } from '../hooks/useSnapshot'

export function NodeDetail() {
  const { name: routeParam } = useParams()
  const name = sourceFromRoute(routeParam)
  const { snapshot } = useSnapshot()
  const { data: health } = usePoll(api.healthFleet, 15000)
  const { data: historyAll } = usePoll(api.historyFleet, 60000)

  const entry = entryFor(snapshot, name)
  const host = entry?.data?.host
  const models = entry?.data?.models || []
  const findingsEntry = health && (name === HUB_KEY ? health.host : health.nodes?.[name])
  const findings = findingsEntry?.findings || []
  const history = historyAll && (name === HUB_KEY ? historyAll.host : historyAll.nodes?.[name])

  if (!entry) {
    return <div className="empty-state">ยังไม่มีข้อมูลของเครื่องนี้ — รอ refresher สำรวจรอบแรก</div>
  }

  return (
    <>
      <h2 className="page-title">{sourceLabel(name, host)}</h2>
      <p className="page-sub">
        <SeverityBadge severity={entry.stale ? 'unknown' : severityOf(findings)} />{' '}
        {host?.ip ? `· ${host.ip}` : ''} {entry.age_seconds != null ? `· ข้อมูลอายุ ${entry.age_seconds.toFixed(0)} วิ` : ''}
      </p>

      {findings.length ? (
        <div className="finding-list" style={{ marginBottom: 20 }}>
          {findings.map((f, i) => (
            <div key={i} className={`finding ${f.severity}`}>
              <div>
                <div className="finding-title">{f.title}</div>
                <div className="finding-detail">{f.detail}</div>
              </div>
            </div>
          ))}
        </div>
      ) : null}

      <div className="grid grid-cards">
        {(host?.gpus || []).map((gpu, i) => (
          <div className="card" key={i}>
            <h3 style={{ marginTop: 0 }}>{gpu.name || `GPU ${i}`}</h3>
            <p className="dim">
              {gpu.temperature_c != null ? `${gpu.temperature_c.toFixed(0)}°C` : '— °C'} ·{' '}
              {gpu.power_w != null ? `${gpu.power_w.toFixed(0)}W` : '— W'} ·{' '}
              {gpu.utilization_pct != null ? `${gpu.utilization_pct}% util` : '— % util'}
            </p>
            {history ? (
              <Sparkline
                points={history.map((p) => ({ value: p.gpus?.[i]?.temperature_c ?? null }))}
                unit="°C"
              />
            ) : <div className="dim">ยังไม่มีประวัติ</div>}
          </div>
        ))}

        <div className="card">
          <h3 style={{ marginTop: 0 }}>RAM ว่าง</h3>
          <p className="dim">
            {host?.ram_total_gb != null && host?.ram_used_gb != null
              ? `${(host.ram_total_gb - host.ram_used_gb).toFixed(1)}GB ว่าง จาก ${host.ram_total_gb.toFixed(1)}GB`
              : '—'}
          </p>
          {history ? <Sparkline points={history.map((p) => ({ value: p.ram_free_gb }))} unit="GB" /> : null}
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>ดิสก์ว่าง</h3>
          <p className="dim">{host?.disk_free_gb != null ? `${host.disk_free_gb.toFixed(1)}GB` : '—'}</p>
          {history ? <Sparkline points={history.map((p) => ({ value: p.disk_free_gb }))} unit="GB" /> : null}
        </div>
      </div>

      <div className="card" style={{ marginTop: 14 }}>
        <h3 style={{ marginTop: 0 }}>โมเดลบนเครื่องนี้</h3>
        <table>
          <thead>
            <tr><th>โมเดล</th><th>สถานะ</th><th>คำขอ 24 ชม.</th><th>Prompt tok.</th><th>Generated tok.</th></tr>
          </thead>
          <tbody>
            {models.map((m) => (
              <tr key={m.slug}>
                <td>{m.slug}</td>
                <td><SeverityBadge severity={m.running ? (m.healthy ? 'ok' : 'warn') : 'unknown'}>
                  {m.running ? (m.healthy ? 'รันอยู่' : 'รันอยู่ แต่ไม่ healthy') : 'หยุดอยู่'}
                </SeverityBadge></td>
                <td>{formatNumber(m.usage?.requests_24h)}</td>
                <td>{formatNumber(m.usage?.prompt_tokens_24h)}</td>
                <td>{formatNumber(m.usage?.generated_tokens_24h)}</td>
              </tr>
            ))}
            {!models.length ? <tr><td colSpan={5} className="empty-state">ไม่มีโมเดลบนเครื่องนี้</td></tr> : null}
          </tbody>
        </table>
      </div>
    </>
  )
}
