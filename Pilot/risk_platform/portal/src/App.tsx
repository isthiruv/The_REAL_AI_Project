import { BrowserRouter, Routes, Route, NavLink, useNavigate } from 'react-router-dom'
import { LayoutDashboard, AlertTriangle, ShieldCheck, FileBarChart2 } from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Incidents from './pages/Incidents'
import ContainmentReview from './pages/ContainmentReview'

const NAV = [
    { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/incidents', icon: AlertTriangle, label: 'Incidents' },
    { to: '/containment', icon: ShieldCheck, label: 'Containment' },
]

function Sidebar() {
    return (
        <aside className="sidebar">
            <div className="sidebar-logo">
                <h2>⚡ Risk Platform</h2>
                <p>Goal Drift Monitor</p>
            </div>
            <nav>
                {NAV.map(({ to, icon: Icon, label }) => (
                    <NavLink
                        key={to}
                        to={to}
                        end={to === '/'}
                        className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
                    >
                        <Icon size={16} />
                        {label}
                    </NavLink>
                ))}
            </nav>
            <div style={{ marginTop: 'auto', padding: '16px 20px', borderTop: '1px solid var(--border)' }}>
                <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                    cc-txn-monitor-prod<br />
                    <span style={{ color: 'var(--green)' }}>● Live</span>
                </div>
            </div>
        </aside>
    )
}

export default function App() {
    return (
        <BrowserRouter>
            <div className="layout">
                <Sidebar />
                <main className="main">
                    <Routes>
                        <Route path="/" element={<Dashboard />} />
                        <Route path="/incidents" element={<Incidents />} />
                        <Route path="/containment" element={<ContainmentReview />} />
                    </Routes>
                </main>
            </div>
        </BrowserRouter>
    )
}
