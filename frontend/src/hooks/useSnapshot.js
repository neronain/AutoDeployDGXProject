import { useEffect, useRef, useState } from 'react'
import { getToken } from '../api'

// สนามเดียวที่มี host/models ของ "ทุกเครื่อง" (hub + node) พร้อมกันคือ SSE ของ /api/events
// (/api/host ตอบแค่เครื่องนี้ — ดูคอมเมนต์ใน web/api.py) ใช้ EventSource ตัวเดียวกับคอนโซลเดิมเป๊ะ
// รวม token ทาง query เพราะ EventSource ใส่ header เองไม่ได้ — เบราว์เซอร์ reconnect อัตโนมัติอยู่แล้ว
// เมื่อ connection หลุด จึงไม่ต้องเขียน backoff/polling fallback เองสำหรับ v1 นี้
export function useSnapshot() {
  const [snapshot, setSnapshot] = useState(null)
  const [connected, setConnected] = useState(false)
  const esRef = useRef(null)

  useEffect(() => {
    const token = getToken()
    const url = '/api/events' + (token ? `?token=${encodeURIComponent(token)}` : '')
    const es = new EventSource(url)
    esRef.current = es
    es.onopen = () => setConnected(true)
    es.onmessage = (e) => {
      try {
        setSnapshot(JSON.parse(e.data))
      } catch {
        // เฟรมเสีย — ข้ามไป รอเฟรมถัดไป
      }
    }
    es.onerror = () => setConnected(false)
    return () => es.close()
  }, [])

  return { snapshot, connected }
}
