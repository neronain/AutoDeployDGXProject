import { createContext, useContext, useEffect, useState } from 'react'
import { AuthRequiredError, api, getToken, setToken } from './api'

// รู้จัก token หมดอายุ/ผิดได้สองทาง: ตรวจตอนเปิดหน้า (authMode + ลองคำขอจริงหนึ่งครั้ง) และตอน
// ใดก็ตามที่ usePoll เจอ 401 กลางทาง (กด reload token บน hub ระหว่างเปิดหน้าทิ้งไว้) — ทั้งสองทาง
// ต้องพาคนกลับมาที่ฟอร์ม login เดียวกัน ไม่ใช่โชว์หน้าเปล่า ๆ เงียบ ๆ
const AuthContext = createContext({ authed: false, reportAuthError: () => {} })

export function useAuth() {
  return useContext(AuthContext)
}

export function AuthProvider({ children }) {
  const [state, setState] = useState('checking') // checking | authed | needs-token
  const [checkError, setCheckError] = useState('')

  useEffect(() => {
    let cancelled = false
    api.authMode()
      .then(({ required }) => {
        if (cancelled) return
        if (!required) return setState('authed')
        if (!getToken()) return setState('needs-token')
        // มี token เก็บไว้แล้ว — ลองยืนยันจริงสักครั้งก่อนเชื่อ ไม่งั้น token ที่ถูก revoke แล้ว
        // จะทำให้ทุก poll แรกของทุกหน้าพร้อมกันยิง 401 กระจาย แทนที่จะเจอครั้งเดียวตรงนี้
        api.checkToken(getToken())
          .then((ok) => !cancelled && setState(ok ? 'authed' : 'needs-token'))
          .catch(() => !cancelled && setState('needs-token'))
      })
      .catch((err) => !cancelled && (setCheckError(String(err)), setState('needs-token')))
    return () => { cancelled = true }
  }, [])

  const reportAuthError = () => setState('needs-token')

  async function submit(typed) {
    const ok = await api.checkToken(typed)
    if (!ok) return false
    setToken(typed)
    setState('authed')
    return true
  }

  if (state === 'checking') return null
  if (state === 'needs-token') return <LoginScreen onSubmit={submit} initialError={checkError} />

  return (
    <AuthContext.Provider value={{ authed: true, reportAuthError }}>
      {children}
    </AuthContext.Provider>
  )
}

function LoginScreen({ onSubmit, initialError }) {
  const [typed, setTyped] = useState('')
  const [err, setErr] = useState(initialError ? 'เชื่อมต่อ hub ไม่ได้ — ลองใหม่' : '')
  const [busy, setBusy] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const ok = await onSubmit(typed)
      if (!ok) setErr('token ไม่ถูกต้อง')
    } catch {
      setErr('เชื่อมต่อ hub ไม่ได้ — ลองใหม่')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-screen">
      <form className="login-box" onSubmit={handleSubmit}>
        <h1>LMDS Dashboard</h1>
        {err ? <div className="err">{err}</div> : null}
        <input
          type="password"
          placeholder="token"
          value={typed}
          autoFocus
          onChange={(e) => setTyped(e.target.value)}
        />
        <button type="submit" disabled={busy || !typed}>{busy ? 'กำลังตรวจ…' : 'เข้าสู่ระบบ'}</button>
      </form>
    </div>
  )
}

export { AuthRequiredError }
