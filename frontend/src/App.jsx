import { HashRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth'
import { Sidebar } from './components/Sidebar'
import { Health } from './pages/Health'
import { NodeDetail } from './pages/NodeDetail'
import { Nodes } from './pages/Nodes'
import { Overview } from './pages/Overview'
import { Tokens } from './pages/Tokens'

// HashRouter ตั้งใจเลือก — เสิร์ฟด้วย StaticFiles ล้วน ๆ (ดู web/api.py mount("/dashboard", ...))
// ไม่ต้องเขียน catch-all route ฝั่ง FastAPI ให้ /dashboard/nodes/msi-1 เด้งกลับมาที่ index.html เอง
export default function App() {
  return (
    <AuthProvider>
      <HashRouter>
        <div className="shell">
          <Sidebar />
          <main className="main">
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/nodes" element={<Nodes />} />
              <Route path="/nodes/:name" element={<NodeDetail />} />
              <Route path="/tokens" element={<Tokens />} />
              <Route path="/health" element={<Health />} />
            </Routes>
          </main>
        </div>
      </HashRouter>
    </AuthProvider>
  )
}
