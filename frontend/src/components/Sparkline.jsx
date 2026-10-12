// กราฟเส้นเล็ก ๆ วาดด้วย SVG มือเปล่า — ไม่ดึงไลบรารีชาร์ตเพิ่ม (repo นี้ไม่มี build tool มาก่อน
// การเพิ่ม dependency ใหญ่สำหรับกราฟเส้นเดียวไม่คุ้ม) จุดที่เป็น null (เครื่องต่อไม่ได้ตอนนั้น) ถูก
// เว้นช่องว่างในเส้น ไม่ลากทะลุ ไม่งั้นจะดูเหมือนค่าจริงที่ลดลงมา 0
export function Sparkline({ points, width = 260, height = 48, color = 'var(--accent)', unit = '' }) {
  const values = points.map((p) => p.value)
  const known = values.filter((v) => v != null)
  if (known.length < 2) {
    return <div className="dim">ข้อมูลยังไม่พอวาดกราฟ</div>
  }
  const min = Math.min(...known)
  const max = Math.max(...known)
  const span = max - min || 1
  const stepX = width / (points.length - 1)

  const segments = []
  let current = []
  points.forEach((p, i) => {
    const x = i * stepX
    if (p.value == null) {
      if (current.length) segments.push(current)
      current = []
      return
    }
    const y = height - ((p.value - min) / span) * (height - 6) - 3
    current.push(`${x.toFixed(1)},${y.toFixed(1)}`)
  })
  if (current.length) segments.push(current)

  const last = known[known.length - 1]

  return (
    <div>
      <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} width={width} height={height}>
        {segments.map((seg, i) => (
          <polyline key={i} points={seg.join(' ')} fill="none" stroke={color} strokeWidth="1.6"
                    strokeLinecap="round" strokeLinejoin="round" />
        ))}
      </svg>
      <div className="dim">ล่าสุด {last.toFixed(1)}{unit} · ต่ำสุด {min.toFixed(1)} · สูงสุด {max.toFixed(1)}</div>
    </div>
  )
}
