import { HashRouter, Routes, Route, NavLink } from 'react-router-dom'
import { LayoutDashboard, AlertTriangle, ShieldCheck } from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Incidents from './pages/Incidents'
import ContainmentReview from './pages/ContainmentReview'

const NAV = [
    { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/incidents', icon: AlertTriangle, label: 'Incidents' },
    { to: '/containment', icon: ShieldCheck, label: 'Containment' },
]

// Derive a short project label from the API base URL or env
const PROJECT_LABEL = (import.meta.env.VITE_API_BASE ?? '')
    .replace('https://', '')
    .split('.')[0]
    .replace('risk-platform-api-', '')
    || 'realai-goaldrift-pilot'

function Sidebar() {
    return (
        <aside className="sidebar">
            <div className="sidebar-logo">
                <h2>⚡ RISK PLATFORM</h2>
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
                    {PROJECT_LABEL}<br />
                    <span style={{ color: 'var(--green)' }}>● Live</span>
                </div>
            </div>
        </aside>
    )
}

export default function App() {
    return (
        <HashRouter>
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
        </HashRouter>
    )
}
