// ช่วยรวมข้อมูลจากสามแหล่ง (SSE snapshot, /api/health/fleet, /api/usage/fleet, /api/history/fleet)
// เข้าด้วยกัน — backend ใช้ "_host" แทนตัว hub เอง (ดู web/state.py, web/history.py) แปลงเป็นชื่อ
// ที่อ่านง่ายและ URL-safe ("hub") ที่ชั้นนี้ที่เดียว ไม่ให้หลุดไปปนกับ route param ของ node จริง

export const HUB_KEY = '_host'
export const HUB_ROUTE = 'hub'

export function routeFor(sourceName) {
  return sourceName === HUB_KEY ? HUB_ROUTE : sourceName
}

export function sourceFromRoute(routeParam) {
  return routeParam === HUB_ROUTE ? HUB_KEY : routeParam
}

export function sourceLabel(name, hostData) {
  if (name === HUB_KEY) return (hostData && hostData.hostname) || 'hub (เครื่องนี้)'
  return name
}

// รายชื่อ source ทั้งหมด (hub + node) ตามลำดับที่ snapshot ส่งมา
export function fleetSources(snapshot) {
  if (!snapshot) return []
  return [HUB_KEY, ...Object.keys(snapshot.nodes || {})]
}

export function entryFor(snapshot, name) {
  if (!snapshot) return null
  return name === HUB_KEY ? snapshot.host : (snapshot.nodes || {})[name]
}

export function severityOf(findings) {
  if (!findings || !findings.length) return 'ok'
  return findings.some((f) => f.severity === 'critical') ? 'critical' : 'warn'
}

export function runningModelCount(entry) {
  const models = (entry && entry.data && entry.data.models) || []
  return models.filter((m) => m.running).length
}

// ผลรวม requests/prompt/generated tokens ของจุดเดียวใน history (ข้าม model ที่ไม่มี usage ตอนนั้น)
export function sumUsageAtPoint(point) {
  const rows = Object.values((point && point.usage) || {})
  const sum = (field) => {
    const known = rows.map((r) => r[field]).filter((v) => v != null)
    return known.length ? known.reduce((a, b) => a + b, 0) : null
  }
  return {
    requests_24h: sum('requests_24h'),
    prompt_tokens_24h: sum('prompt_tokens_24h'),
    generated_tokens_24h: sum('generated_tokens_24h'),
  }
}

export function formatNumber(value) {
  if (value == null) return '—'
  return value.toLocaleString('en-US')
}
