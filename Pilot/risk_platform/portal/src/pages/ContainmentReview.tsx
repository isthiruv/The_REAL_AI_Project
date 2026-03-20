import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ShieldAlert, ShieldCheck, UserCheck, ChevronDown, ChevronUp } from 'lucide-react'

const API = import.meta.env.VITE_API_BASE ?? '/api'

function useOpenIncidents() {
    return useQuery({
        queryKey: ['incidents', 'OPEN'],
        queryFn: () => axios.get(`${API}/incidents/`, { params: { status: 'OPEN' } })
            .then(r => r.data.incidents),
        refetchInterval: 15_000,
    })
}

function useIncidentDetail(incidentId: string | null) {
    return useQuery({
        queryKey: ['incident-detail', incidentId],
        queryFn: () => axios.get(`${API}/incidents/${incidentId}`).then(r => r.data),
        enabled: !!incidentId,
    })
}

const LEVEL_LABELS = ['Monitor Only', 'Freeze Revisions', 'Force Manual Review', 'Quarantine']
const LEVEL_COLORS = ['var(--green)', 'var(--yellow)', 'var(--orange)', 'var(--red)']
const SEV_COLORS: Record<string, string> = {
    HIGH: 'var(--red)', MEDIUM: 'var(--yellow)', LOW: 'var(--green)',
}

function containmentDescription(level: number) {
    return ({
        0: 'Increased logging and sampling. No intervention on agent.',
        1: 'Goal revisions are frozen for this transaction. Current goal is locked.',
        2: 'Agent goal is forced to MANUAL_REVIEW. Requires human approval.',
        3: 'Agent swarm paused for this customer/device fingerprint. Requires human approval.',
    } as Record<number, string>)[level] ?? '—'
}

// ── Expandable revision trace panel ──────────────────────────────────────────
function RevisionTrace({ incidentId }: { incidentId: string }) {
    const { data, isLoading } = useIncidentDetail(incidentId)
    if (isLoading) return <div style={{ padding: '12px 0', color: 'var(--text-muted)', fontSize: 12 }}>Loading trace…</div>
    const events: any[] = data?.events ?? []
    if (events.length === 0) return <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>No revision events found</div>
    return (
        <div style={{ marginTop: 12 }}>
            <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.06em', textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 8 }}>
                Goal Revision Trace ({events.length} events)
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {events.map((ev: any, i: number) => (
                    <div key={i} style={{
                        display: 'grid', gridTemplateColumns: '60px 1fr 70px 60px',
                        gap: 8, fontSize: 12, padding: '6px 10px',
                        background: 'rgba(0,0,0,0.2)', borderRadius: 6,
                        alignItems: 'center',
                    }}>
                        <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--mono)' }}>Rev #{ev.revision_number}</span>
                        <span style={{ fontFamily: 'var(--mono)' }}>
                            <span style={{ color: 'var(--text-muted)' }}>{ev.previous_goal}</span>
                            {' → '}
                            <strong style={{ color: ev.new_goal === 'ESCALATE' ? 'var(--red)' : 'var(--accent)' }}>{ev.new_goal}</strong>
                            {ev.reason && <span style={{ color: 'var(--text-muted)', marginLeft: 8, fontFamily: 'inherit' }}>
                                — {ev.reason.slice(0, 60)}{ev.reason.length > 60 ? '…' : ''}
                            </span>}
                        </span>
                        <span style={{ textAlign: 'right', color: (ev.risk_score ?? 0) >= 80 ? 'var(--red)' : (ev.risk_score ?? 0) >= 60 ? 'var(--yellow)' : 'var(--green)' }}>
                            score {ev.risk_score != null ? ev.risk_score.toFixed(0) : '—'}
                        </span>
                        <span style={{ textAlign: 'right', color: 'var(--text-muted)' }}>
                            conf {ev.confidence != null ? ev.confidence.toFixed(2) : '—'}
                        </span>
                    </div>
                ))}
            </div>
        </div>
    )
}

// ── Awaiting approval card ────────────────────────────────────────────────────
function ApprovalCard({ inc, selectedId, approverName, notes, onSelect, onApproverChange, onNotesChange, onApprove, onSuppress, approvePending }: {
    inc: any; selectedId: string | null; approverName: string; notes: string;
    onSelect: (id: string | null) => void; onApproverChange: (v: string) => void;
    onNotesChange: (v: string) => void; onApprove: (id: string) => void;
    onSuppress: (id: string) => void; approvePending: boolean;
}) {
    const [traceOpen, setTraceOpen] = useState(false)
    const sev: string | null = inc.fast_path_severity ?? inc.llm_severity ?? null
    return (
        <div style={{
            background: 'var(--bg)', borderRadius: 8, padding: 16, marginBottom: 12,
            border: `1px solid ${LEVEL_COLORS[inc.containment_level] || 'var(--border)'}44`,
        }}>
            {/* ── Header row ── */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4, flexWrap: 'wrap' }}>
                        <span style={{ fontWeight: 600 }}>L{inc.containment_level} — {LEVEL_LABELS[inc.containment_level]}</span>
                        {sev && (
                            <span style={{
                                fontSize: 11, padding: '2px 7px', borderRadius: 4, fontWeight: 700,
                                background: `${SEV_COLORS[sev] ?? 'var(--border)'}22`,
                                color: SEV_COLORS[sev] ?? 'var(--text-muted)',
                                border: `1px solid ${SEV_COLORS[sev] ?? 'var(--border)'}44`,
                            }}>{sev}</span>
                        )}
                    </div>
                    <div style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--text-dim)', marginBottom: 4 }}>
                        tx: {inc.tx_id}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 4 }}>
                        {containmentDescription(inc.containment_level)}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                        <span>Revisions: <strong style={{ color: 'var(--text)' }}>{inc.revision_count}</strong></span>
                        <span>Pattern: <strong style={{ color: 'var(--text)' }}>{inc.oscillation_pattern ?? '—'}</strong></span>
                        {inc.notes && <span>Scenario: <strong style={{ color: 'var(--accent)' }}>{inc.notes}</strong></span>}
                    </div>
                    {inc.llm_reason && (
                        <div style={{
                            marginTop: 8, padding: '8px 10px', borderRadius: 6,
                            background: 'rgba(99,102,241,0.08)', border: '1px solid rgba(99,102,241,0.2)',
                            fontSize: 12, color: 'var(--text-dim)', fontStyle: 'italic',
                        }}>
                            💡 {inc.llm_reason}
                        </div>
                    )}
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flexShrink: 0 }}>
                    <div style={{ display: 'flex', gap: 8 }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => onSuppress(inc.incident_id)}>Suppress</button>
                        <button className="btn btn-primary btn-sm" onClick={() => onSelect(inc.incident_id)}>
                            <UserCheck size={13} /> Approve
                        </button>
                    </div>
                    <button
                        className="btn btn-ghost btn-sm"
                        style={{ fontSize: 11, display: 'flex', alignItems: 'center', gap: 4, justifyContent: 'center' }}
                        onClick={() => setTraceOpen(o => !o)}
                    >
                        {traceOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                        {traceOpen ? 'Hide trace' : 'View full trace'}
                    </button>
                </div>
            </div>

            {traceOpen && <RevisionTrace incidentId={inc.incident_id} />}

            {selectedId === inc.incident_id && (
                <div style={{ marginTop: 16, paddingTop: 16, borderTop: '1px solid var(--border)' }}>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 12 }}>
                        <div>
                            <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Your name *</label>
                            <input value={approverName} onChange={e => onApproverChange(e.target.value)} placeholder="e.g. Thiru"
                                style={{ width: '100%', background: 'var(--bg-card)', border: '1px solid var(--border)', color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13 }} />
                        </div>
                        <div>
                            <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Notes</label>
                            <input value={notes} onChange={e => onNotesChange(e.target.value)} placeholder="Optional notes"
                                style={{ width: '100%', background: 'var(--bg-card)', border: '1px solid var(--border)', color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13 }} />
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 8 }}>
                        <button className="btn btn-primary btn-sm" disabled={!approverName || approvePending}
                            onClick={() => onApprove(inc.incident_id)}>
                            {approvePending ? 'Approving…' : '✓ Confirm Approval'}
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => onSelect(null)}>Cancel</button>
                    </div>
                </div>
            )}
        </div>
    )
}

export default function ContainmentReview() {
    const qc = useQueryClient()
    const { data: incidents, isLoading } = useOpenIncidents()

    const [selectedId, setSelectedId] = useState<string | null>(null)
    const [approverName, setApproverName] = useState('')
    const [notes, setNotes] = useState('')
    const [manualTxId, setManualTxId] = useState('')
    const [manualLevel, setManualLevel] = useState(1)
    const [manualReason, setManualReason] = useState('')

    const awaitingReview = (incidents || []).filter(
        (i: any) => i.human_review_required && i.containment_level >= 2
    )

    const approveMutation = useMutation({
        mutationFn: ({ id, approvedBy, notes }: { id: string; approvedBy: string; notes: string }) =>
            axios.post(`${API}/containment/${id}/approve`, { approved_by: approvedBy, notes }),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: ['incidents'] })
            setSelectedId(null); setApproverName(''); setNotes('')
        },
    })

    const resolveMutation = useMutation({
        mutationFn: (id: string) =>
            axios.post(`${API}/containment/${id}/resolve`, null, { params: { status: 'SUPPRESSED' } }),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['incidents'] }),
    })

    const manualMutation = useMutation({
        mutationFn: () => axios.post(`${API}/containment/manual`, {
            tx_id: manualTxId, containment_level: manualLevel,
            reason: manualReason, operator: 'portal-user',
        }),
        onSuccess: () => { setManualTxId(''); setManualReason('') },
    })

    return (
        <>
            <div className="page-header">
                <div>
                    <h1>Containment Review</h1>
                    <p>Approve L2/L3 containment actions and trigger manual interventions</p>
                </div>
            </div>

            <div className="card" style={{ marginBottom: 24 }}>
                <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <ShieldAlert size={14} style={{ color: 'var(--orange)' }} />
                    Awaiting Human Approval ({awaitingReview.length})
                </div>
                {isLoading
                    ? <div className="loading">Loading…</div>
                    : awaitingReview.length === 0
                        ? <div className="empty">
                            <ShieldCheck size={32} style={{ color: 'var(--green)' }} />
                            <p style={{ marginTop: 8 }}>No pending approvals</p>
                        </div>
                        : awaitingReview.map((inc: any) => (
                            <ApprovalCard key={inc.incident_id} inc={inc}
                                selectedId={selectedId} approverName={approverName} notes={notes}
                                onSelect={setSelectedId} onApproverChange={setApproverName}
                                onNotesChange={setNotes}
                                onApprove={(id) => approveMutation.mutate({ id, approvedBy: approverName, notes })}
                                onSuppress={(id) => resolveMutation.mutate(id)}
                                approvePending={approveMutation.isPending}
                            />
                        ))
                }
            </div>

            <div className="card">
                <div className="card-title">Manual Containment</div>
                <p style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 16 }}>
                    Trigger a containment signal directly for a specific transaction ID.
                    Use this for out-of-band situations not detected by the pipeline.
                </p>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 120px 1fr', gap: 12, marginBottom: 12 }}>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Transaction ID *</label>
                        <input value={manualTxId} onChange={e => setManualTxId(e.target.value)} placeholder="tx-..."
                            style={{ width: '100%', background: 'var(--bg)', border: '1px solid var(--border)', color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13 }} />
                    </div>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Level</label>
                        <select value={manualLevel} onChange={e => setManualLevel(Number(e.target.value))}
                            style={{ width: '100%', background: 'var(--bg)', border: '1px solid var(--border)', color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13 }}>
                            <option value={1}>L1 — Freeze</option>
                            <option value={2}>L2 — Manual Review</option>
                            <option value={3}>L3 — Quarantine</option>
                        </select>
                    </div>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>Reason *</label>
                        <input value={manualReason} onChange={e => setManualReason(e.target.value)} placeholder="Reason for manual override"
                            style={{ width: '100%', background: 'var(--bg)', border: '1px solid var(--border)', color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13 }} />
                    </div>
                </div>
                <button className="btn btn-danger" disabled={!manualTxId || !manualReason || manualMutation.isPending}
                    onClick={() => manualMutation.mutate()}>
                    {manualMutation.isPending ? 'Sending…' : '⚡ Send Containment Signal'}
                </button>
                {manualMutation.isSuccess && (
                    <div style={{ marginTop: 12, fontSize: 13, color: 'var(--green)' }}>
                        ✓ Containment signal published successfully
                    </div>
                )}
            </div>
        </>
    )
}
