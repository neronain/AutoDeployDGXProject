// คุยกับ endpoint เดิมของ LMDS (`/api/...`) ด้วยกติกาเดียวกับ console เก่า (static/index.html):
// token เก็บที่ localStorage คีย์ "lmds:token" (คีย์เดียวกัน — เข้าเครื่องเดียวแล้วไม่ต้อง login ซ้ำ
// ระหว่างสองหน้า เพราะ /dashboard อยู่ origin เดียวกับ /) ส่งทาง header `x-lmds-token`

export const TOKEN_KEY = 'lmds:token'

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function setToken(value) {
  try {
    localStorage.setItem(TOKEN_KEY, value)
  } catch {
    // private window / storage ถูกบล็อก — ยังใช้ต่อได้ในหน่วยความจำของแท็บนี้ แค่ไม่จำข้ามรีโหลด
  }
}

class AuthRequiredError extends Error {}

async function request(path) {
  const token = getToken()
  const res = await fetch(path, {
    headers: token ? { 'x-lmds-token': token } : {},
  })
  if (res.status === 401) throw new AuthRequiredError('token ไม่ถูกต้องหรือไม่ได้ใส่')
  if (!res.ok) throw new Error(`${path} → ${res.status}`)
  return res.json()
}

export { AuthRequiredError }

export const api = {
  authMode: () => request('/api/auth'),
  checkToken: async (token) => {
    const res = await fetch('/api/auth', { method: 'POST', headers: { 'x-lmds-token': token } })
    return res.ok
  },
  host: () => request('/api/host'),
  models: () => request('/api/models'),
  healthFleet: () => request('/api/health/fleet'),
  usageFleet: () => request('/api/usage/fleet'),
  historyFleet: () => request('/api/history/fleet'),
}
