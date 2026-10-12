import { NavLink } from 'react-router-dom'

export function Sidebar() {
  return (
    <aside className="sidebar">
      <h1><a href="#/">LMDS Dashboard</a></h1>
      <nav>
        <NavLink to="/" end className={({ isActive }) => (isActive ? 'active' : '')}>ภาพรวมฟลีต</NavLink>
        <NavLink to="/nodes" className={({ isActive }) => (isActive ? 'active' : '')}>เครื่อง</NavLink>
        <NavLink to="/tokens" className={({ isActive }) => (isActive ? 'active' : '')}>Token / Usage</NavLink>
        <NavLink to="/health" className={({ isActive }) => (isActive ? 'active' : '')}>Health / Alerts</NavLink>
      </nav>
      <div className="back-link">
        <a href="/">← กลับไปคอนโซลหลัก</a>
      </div>
    </aside>
  )
}
