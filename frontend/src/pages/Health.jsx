import { api } from '../api'
import { SeverityBadge } from '../components/Badge'
import { HUB_KEY, routeFor, sourceLabel } from '../fleet'
import { usePoll } from '../hooks/usePoll'
import { useSnapshot } from '../hooks/useSnapshot'

export function Health() {
  const { snapshot } = useSnapshot()
  const { data: health } = usePoll(api.healthFleet, 15000)

  if (!health) return <div className="empty-state">กำลังโหลด…</div>

  const sources = [[HUB_KEY, health.host], ...Object.entries(health.nodes || {})]
  const rows = sources
    .flatMap(([name, entry]) => (entry.findings || []).map((f) => ({ name, ...f })))
    .sort((a, b) => (a.severity === b.severity ? 0 : a.severity === 'critical' ? -1 : 1))

  const unreachable = sources.filter(([, entry]) => entry.stale && entry.error)

  return (
    <>
      <h2 className="page-title">Health / Alerts</h2>
      <p className="page-sub">เกณฑ์ GPU temp / RAM ว่าง / ดิสก์ว่าง — ดู src/lmds/hardware/health.py</p>

      {rows.length ? (
        <div className="finding-list">
          {rows.map((f, i) => (
            <div key={i} className={`finding ${f.severity}`}>
              <div style={{ flex: 1 }}>
                <div className="finding-title">{f.title}</div>
                <div className="finding-detail">{f.detail}</div>
                <div className="finding-source">
                  <a href={`#/nodes/${routeFor(f.name)}`}>{sourceLabel(f.name, snapshot && (f.name === HUB_KEY ? snapshot.host?.data?.host : snapshot.nodes?.[f.name]?.data?.host))}</a>
                </div>
              </div>
              <SeverityBadge severity={f.severity} />
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-state">ไม่พบปัญหาในฟลีตตอนนี้</div>
      )}

      {unreachable.length ? (
        <div className="card" style={{ marginTop: 20 }}>
          <h3 style={{ marginTop: 0 }}>เครื่องที่ยังประเมินไม่ได้</h3>
          <p className="dim">ยังไม่มีข้อมูลให้ประเมิน (ไม่ใช่ "ปกติ") — เครื่องต่อไม่ได้หรือยังไม่สำรวจรอบแรก</p>
          <ul>
            {unreachable.map(([name, entry]) => (
              <li key={name}>{name}: {entry.error}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  )
}
