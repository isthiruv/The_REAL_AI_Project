import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { AlertCircle, ShieldAlert, Activity, TrendingUp } from 'lucide-react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { format, parseISO } from 'date-fns'

const API = import.meta.env.VITE_API_BASE ?? '/api'

function useSummary() {
    return useQuery({
        queryKey: ['summary'],
        queryFn: () => axios.get(`${API}/reports/summary`).then(r => r.data),
        refetchInterval: 30_000,
    })
}

function useTrend() {
    return useQuery({
        queryKey: ['trend'],
        queryFn: () => axios.get(`${API}/reports/trend`).then(r => r.data.trend),
        refetchInterval: 60_000,
    })
}

function useRecentIncidents() {
    return useQuery({
        queryKey: ['incidents', 'recent'],
        queryFn: () => axios.get(`${API}/incidents/?limit=5`).then(r => r.data.incidents),
        refetchInterval: 15_000,
    })
}

function SeverityBadge({ sev }: { sev: string }) {
    const cls = sev === 'HIGH' ? 'badge-high' :
        sev === 'AMBIGUOUS' ? 'badge-ambiguous' :
            sev === 'MEDIUM' ? 'badge-medium' : 'badge-low'
    return <span className={`badge ${cls}`}>{sev}</span>
}

function LevelBar({ level }: { level: number }) {
    return (
        <div className="level-bar" title={`Level ${level}`}>
            {[0, 1, 2, 3].map(i => (
                <div key={i} className={`level-pip ${i <= level ? `active-${level}` : ''}`} />
            ))}
        </div>
    )
}

export default function Dashboard() {
    const { data: summary, isLoading: sumLoading } = useSummary()
    const { data: trend } = useTrend()
    const { data: incidents } = useRecentIncidents()

    const trendData = (trend || []).map((t: any) => ({
        ...t,
        label: (() => { try { return format(parseISO(t.hour), 'HH:mm') } catch { return t.hour } })(),
    }))

    return (
        <>
            <div className="page-header">
                <div>
                    <h1>Dashboard</h1>
                    <p>Real-time Goal Drift risk posture — cc-txn-monitor-prod</p>
                </div>
                <a href={`${API}/reports/export/csv`} className="btn btn-ghost btn-sm" download>
                    ↓ Export CSV
                </a>
            </div>

            {/* Stat tiles */}
            <div className="stat-grid">
                <div className="stat-tile blue">
                    <div className="stat-label">Total Incidents</div>
                    <div className="stat-value">{sumLoading ? '—' : summary?.total_incidents ?? 0}</div>
                    <div className="stat-sub">today</div>
                </div>
                <div className="stat-tile red">
                    <div className="stat-label">Containments Fired</div>
                    <div className="stat-value">{sumLoading ? '—' : summary?.containments_fired ?? 0}</div>
                    <div className="stat-sub">
                        {summary ? `${summary.containment_rate_pct ?? Math.round((summary.containments_fired / summary.total_incidents || 0) * 100)}% rate` : ''}
                    </div>
                </div>
                <div className="stat-tile yellow">
                    <div className="stat-label">Human Reviews</div>
                    <div className="stat-value">{sumLoading ? '—' : summary?.human_reviews ?? 0}</div>
                    <div className="stat-sub">L2 / L3 required</div>
                </div>
                <div className="stat-tile green">
                    <div className="stat-label">Open Incidents</div>
                    <div className="stat-value">{sumLoading ? '—' : summary?.open_incidents ?? 0}</div>
                    <div className="stat-sub">avg {summary?.avg_revisions?.toFixed(1) ?? '—'} revisions</div>
                </div>
            </div>

            {/* Trend chart */}
            <div className="card" style={{ marginBottom: 24 }}>
                <div className="card-title">Incident Trend — Last 24 Hours</div>
                <ResponsiveContainer width="100%" height={200}>
                    <LineChart data={trendData} margin={{ top: 0, right: 16, bottom: 0, left: -20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                        <XAxis dataKey="label" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                        <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                        <Tooltip
                            contentStyle={{
                                background: 'var(--bg-card)', border: '1px solid var(--border)',
                                borderRadius: 8, fontSize: 12
                            }}
                        />
                        <Line type="monotone" dataKey="count" stroke="var(--accent)" strokeWidth={2}
                            dot={false} name="Incidents" />
                        <Line type="monotone" dataKey="containments" stroke="var(--red)" strokeWidth={2}
                            dot={false} name="Containments" strokeDasharray="5 3" />
                    </LineChart>
                </ResponsiveContainer>
            </div>

            {/* Recent incidents */}
            <div className="card">
                <div className="card-title">Recent Incidents</div>
                {!incidents
                    ? <div className="loading">Loading…</div>
                    : incidents.length === 0
                        ? <div className="empty">No incidents today ✓</div>
                        : (
                            <div className="table-wrap">
                                <table>
                                    <thead>
                                        <tr>
                                            <th>TX ID</th>
                                            <th>Detection</th>
                                            <th>Revisions</th>
                                            <th>Pattern</th>
                                            <th>Severity</th>
                                            <th>Containment</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {incidents.map((inc: any) => (
                                            <tr key={inc.incident_id}>
                                                <td><span className="tx-id">{inc.tx_id?.slice(0, 16)}…</span></td>
                                                <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                                                    {inc.detected_at ? (() => { try { return format(parseISO(inc.detected_at), 'HH:mm:ss') } catch { return inc.detected_at } })() : '—'}
                                                </td>
                                                <td style={{ fontWeight: 600 }}>{inc.revision_count}</td>
                                                <td style={{ fontSize: 12, color: 'var(--text-dim)', fontFamily: 'var(--mono)' }}>
                                                    {inc.oscillation_pattern ?? '—'}
                                                </td>
                                                <td><SeverityBadge sev={inc.fast_path_severity} /></td>
                                                <td><LevelBar level={inc.containment_level} /></td>
                                                <td>
                                                    <span className={`badge ${inc.status === 'OPEN' ? 'badge-open' : 'badge-resolved'}`}>
                                                        {inc.status}
                                                    </span>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )
                }
            </div>
        </>
    )
}
