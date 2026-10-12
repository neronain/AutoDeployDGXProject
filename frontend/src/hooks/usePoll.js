import { useEffect, useRef, useState } from 'react'
import { AuthRequiredError } from '../api'
import { useAuth } from '../auth'

// endpoint ที่ดึงมาคืออ่านจากแคชของ refresher (web/state.py) เสมอ — ไม่มี SSH ต่อคำขอ
// จึง poll ถี่ได้โดยไม่เพิ่มภาระเครื่องจริง ต่างจากถ้าเป็น endpoint ที่คุยกับ node ตรง ๆ
export function usePoll(fetcher, intervalMs, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher
  const { reportAuthError } = useAuth()

  useEffect(() => {
    let stopped = false
    let timer = null

    async function tick() {
      try {
        const result = await fetcherRef.current()
        if (!stopped) {
          setData(result)
          setError(null)
        }
      } catch (err) {
        if (!stopped) setError(err)
        // token ถูกเปลี่ยน/revoke ระหว่างเปิดหน้าทิ้งไว้ — พากลับไปหน้า login ทันที ไม่ใช่โชว์การ์ดว่าง
        if (err instanceof AuthRequiredError) reportAuthError()
      } finally {
        if (!stopped) timer = setTimeout(tick, intervalMs)
      }
    }

    tick()
    return () => {
      stopped = true
      if (timer) clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { data, error }
}
