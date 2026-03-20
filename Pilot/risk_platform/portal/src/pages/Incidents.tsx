import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { format, parseISO } from 'date-fns'
import { useNavigate } from 'react-router-dom'

const API = import.meta.env.VITE_API_BASE ?? '/api'

function SeverityBadge({ sev }: { sev: string | null }) {
    if (!sev) return <span style={{ color: 'var(--text-muted)' }}>—</span>
    const cls = sev === 'HIGH' ? 'badge-high' : sev === 'AMBIGUOUS' ? 'badge-ambiguous' :
        sev === 'MEDIUM' ? 'badge-medium' : 'badge-low'
    return <span className={`badge ${cls}`}>{sev}</span>
}

function StatusBadge({ status }: { status: string }) {
    const cls = status === 'OPEN' ? 'badge-open' : 'badge-resolved'
    return <span className={`badge ${cls}`}>{status}</span>
}

function LevelBar({ level }: { level: number }) {
    const colors = ['var(--green)', 'var(--yellow)', 'var(--orange)', 'var(--red)']
    return (
        <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
            {[0, 1, 2, 3].map(i => (
                <div key={i} style={{
                    width: 18, height: 6, borderRadius: 3,
                    background: i <= level ? colors[level] : 'var(--border)',
                }} />
            ))}
            <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 4 }}>L{level}</span>
        </div>
    )
}

// ── Incident detail expand row ─────────────────────────────────────────────────
function IncidentDetail({ incidentId }: { incidentId: string }) {
    const { data, isLoading } = useQuery({
        queryKey: ['incident', incidentId],
        queryFn: () => axios.get(`${API}/incidents/${incidentId}`).then(r => r.data),
    })

    if (isLoading) return <div style={{ padding: 24, color: 'var(--text-muted)' }}>Loading detail…</div>
    if (!data) return null

    const events: any[] = data.events || []
    const containmentLog: any[] = data.containment_log || []

    return (
        <div style={{ padding: '16px 24px', background: 'rgba(0,0,0,0.2)', borderTop: '1px solid var(--border)' }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24 }}>
                {/* Goal revision timeline */}
                <div>
                    <div style={{
                        fontSize: 11, fontWeight: 600, letterSpacing: '0.06em', textTransform: 'uppercase',
                        color: 'var(--text-muted)', marginBottom: 12
                    }}>
                        Goal Revision Trace
                    </div>
                    {events.length === 0
                        ? <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No revisions found</div>
                        : (
                            <div className="timeline">
                                {events.map((ev: any, i: number) => (
                                    <div key={i} className="timeline-item">
                                        <div className="timeline-time">Rev #{ev.revision_number} · conf {(ev.confidence || 0).toFixed(2)}</div>
                                        <div className="timeline-label" style={{ fontFamily: 'var(--mono)', fontSize: 12 }}>
                                            {ev.previous_goal} → <strong style={{ color: 'var(--accent)' }}>{ev.new_goal}</strong>
                                        </div>
                                        {ev.reason && <div className="timeline-sub">{ev.reason}</div>}
                                        {ev.risk_score != null &&
                                            <div className="timeline-sub">score: {ev.risk_score?.toFixed(1)}</div>}
                                    </div>
                                ))}
                            </div>
                        )
                    }
                </div>
                {/* Containment log */}
                <div>
                    <div style={{
                        fontSize: 11, fontWeight: 600, letterSpacing: '0.06em', textTransform: 'uppercase',
                        color: 'var(--text-muted)', marginBottom: 12
                    }}>
                        Containment Actions
                    </div>
                    {containmentLog.length === 0
                        ? <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No containment actions</div>
                        : containmentLog.map((c: any, i: number) => (
                            <div key={i} style={{
                                marginBottom: 12, padding: 12,
                                background: 'var(--bg)', borderRadius: 8, fontSize: 13
                            }}>
                                <div style={{ fontWeight: 600, marginBottom: 4 }}>Level {c.containment_level}: {c.action_taken}</div>
                                {c.forced_goal && <div style={{ color: 'var(--text-muted)', fontFamily: 'var(--mono)', fontSize: 12 }}>
                                    → {c.forced_goal}
                                </div>}
                                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                                    Callback: <span style={{ color: c.callback_status === 'success' ? 'var(--green)' : 'var(--yellow)' }}>
                                        {c.callback_status}
                                    </span>
                                </div>
                            </div>
                        ))
                    }
                </div>
            </div>
        </div>
    )
}


export default function Incidents() {
    const [statusFilter, setStatusFilter] = useState<string>('')
    const [expandedId, setExpandedId] = useState<string | null>(null)

    const { data, isLoading, refetch } = useQuery({
        queryKey: ['incidents', statusFilter],
        queryFn: () => axios.get(`${API}/incidents/`, {
            params: statusFilter ? { status: statusFilter } : {},
        }).then(r => r.data.incidents),
        refetchInterval: 15_000,
    })

    const toggle = (id: string) => setExpandedId(prev => prev === id ? null : id)

    return (
        <>
            <div className="page-header">
                <div>
                    <h1>Goal Drift Incidents</h1>
                    <p>All detected goal drift events, with revision traces and containment history</p>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                    <select
                        value={statusFilter}
                        onChange={e => setStatusFilter(e.target.value)}
                        style={{
                            background: 'var(--bg-card)', border: '1px solid var(--border)',
                            color: 'var(--text)', borderRadius: 8, padding: '6px 12px', fontSize: 13
                        }}
                    >
                        <option value="">All statuses</option>
                        <option value="OPEN">Open</option>
                        <option value="RESOLVED">Resolved</option>
                        <option value="SUPPRESSED">Suppressed</option>
                    </select>
                    <button className="btn btn-ghost btn-sm" onClick={() => refetch()}>↻ Refresh</button>
                </div>
            </div>

            <div className="card">
                {isLoading
                    ? <div className="loading">Loading incidents…</div>
                    : !data || data.length === 0
                        ? <div className="empty">No incidents found</div>
                        : (
                            <div className="table-wrap">
                                <table>
                                    <thead>
                                        <tr>
                                            <th>TX ID</th>
                                            <th>Detected</th>
                                            <th>Revisions</th>
                                            <th>Pattern</th>
                                            <th>Fast-path</th>
                                            <th>LLM</th>
                                            <th>Containment</th>
                                            <th>Status</th>
                                            <th></th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {(data as any[]).map((inc) => (
                                            <>
                                                <tr key={inc.incident_id} style={{ cursor: 'pointer' }}
                                                    onClick={() => toggle(inc.incident_id)}>
                                                    <td><span className="tx-id">{inc.tx_id?.slice(0, 20)}</span></td>
                                                    <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                                                        {(() => { try { return format(parseISO(inc.detected_at), 'MMM d HH:mm:ss') } catch { return inc.detected_at } })()}
                                                    </td>
                                                    <td style={{ fontWeight: 700, color: inc.revision_count >= 4 ? 'var(--red)' : 'var(--text)' }}>
                                                        {inc.revision_count}
                                                    </td>
                                                    <td style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--text-dim)' }}>
                                                        {inc.oscillation_pattern ?? '—'}
                                                    </td>
                                                    <td><SeverityBadge sev={inc.fast_path_severity} /></td>
                                                    <td><SeverityBadge sev={inc.llm_severity} /></td>
                                                    <td><LevelBar level={inc.containment_level} /></td>
                                                    <td><StatusBadge status={inc.status} /></td>
                                                    <td style={{ textAlign: 'right' }}>
                                                        <button className="btn btn-ghost btn-sm">
                                                            {expandedId === inc.incident_id ? '▲' : '▼'}
                                                        </button>
                                                    </td>
                                                </tr>
                                                {expandedId === inc.incident_id && (
                                                    <tr key={`${inc.incident_id}-detail`}>
                                                        <td colSpan={9} style={{ padding: 0 }}>
                                                            <IncidentDetail incidentId={inc.incident_id} />
                                                        </td>
                                                    </tr>
                                                )}
                                            </>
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
