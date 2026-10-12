import { api } from '../api'
import { Sparkline } from '../components/Sparkline'
import { StatCard } from '../components/StatCard'
import { HUB_KEY, formatNumber, sourceLabel, sumUsageAtPoint } from '../fleet'
import { usePoll } from '../hooks/usePoll'
import { useSnapshot } from '../hooks/useSnapshot'

export function Tokens() {
  const { snapshot } = useSnapshot()
  const { data: usage } = usePoll(api.usageFleet, 15000)
  const { data: history } = usePoll(api.historyFleet, 60000)

  if (!usage) return <div className="empty-state">กำลังโหลด…</div>

  const sources = [[HUB_KEY, usage.host], ...Object.entries(usage.nodes || {})]
  // `m` มีคีย์ "source" ของตัวเอง (metrics/docker-log/server-log จาก inventory.request_usage) —
  // ใส่ชื่อเครื่องเป็น hostName แทน ไม่ทับคีย์นั้น ไม่งั้นคอลัมน์ "เครื่อง" จะโชว์ "metrics" แทนชื่อจริง
  const modelRows = sources.flatMap(([name, entry]) =>
    (entry.models || []).map((m) => ({ hostName: name, ...m })))

  return (
    <>
      <h2 className="page-title">Token / Usage</h2>
      <p className="page-sub">หน้าต่างย้อนหลัง 24 ชม. รวมทั้งฟลีต — รวมจากแคชที่ inventory.request_usage() เก็บไว้แล้ว</p>

      <div className="grid grid-stats">
        <StatCard label="คำขอ 24 ชม." value={formatNumber(usage.fleet_total.requests_24h)} />
        <StatCard label="Prompt tokens 24 ชม." value={formatNumber(usage.fleet_total.prompt_tokens_24h)} />
        <StatCard label="Generated tokens 24 ชม." value={formatNumber(usage.fleet_total.generated_tokens_24h)} />
        <StatCard label="โมเดลที่มีข้อมูล" value={usage.fleet_total.models_counted} />
      </div>

      {history ? (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3 style={{ marginTop: 0 }}>เทรนด์คำขอรวมทั้งฟลีต ({history.retention_hours} ชม. ล่าสุด)</h3>
          <Sparkline
            points={[history.host, ...Object.values(history.nodes || {})]
              .flat()
              .sort((a, b) => a.ts - b.ts)
              .reduce((acc, p) => {
                // รวมทุก source เข้า bucket เดียวตามรอบเวลาที่สุ่มจริง (ทุกเครื่องถูก sample
                // พร้อมกันในลูปเดียวของ history.py จึง group ด้วย ts ที่ปัดแล้วได้)
                const bucket = Math.round(p.ts / 60) * 60
                const found = acc.find((a) => a.ts === bucket)
                const sum = sumUsageAtPoint(p)
                if (found) found.value = (found.value || 0) + (sum.requests_24h || 0)
                else acc.push({ ts: bucket, value: sum.requests_24h })
                return acc
              }, [])}
            unit=" req"
            width={560}
            height={64}
          />
        </div>
      ) : null}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>ตามโมเดล</h3>
        <table>
          <thead>
            <tr><th>เครื่อง</th><th>โมเดล</th><th>คำขอ 24 ชม.</th><th>Prompt tok.</th><th>Generated tok.</th><th>แหล่งข้อมูล</th></tr>
          </thead>
          <tbody>
            {modelRows.map((m, i) => (
              <tr key={i}>
                <td>{sourceLabel(m.hostName, snapshot && (m.hostName === HUB_KEY ? snapshot.host?.data?.host : snapshot.nodes?.[m.hostName]?.data?.host))}</td>
                <td>{m.slug}</td>
                <td>{formatNumber(m.requests_24h)}</td>
                <td>{formatNumber(m.prompt_tokens_24h)}</td>
                <td>{formatNumber(m.generated_tokens_24h)}</td>
                <td className="dim" title={m.note || ''}>{m.source}</td>
              </tr>
            ))}
            {!modelRows.length ? <tr><td colSpan={6} className="empty-state">ไม่มีโมเดลที่มีข้อมูล usage</td></tr> : null}
          </tbody>
        </table>
      </div>
    </>
  )
}
