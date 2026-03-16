import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ShieldAlert, ShieldCheck, UserCheck } from 'lucide-react'

const API = '/api'

function useOpenIncidents() {
    return useQuery({
        queryKey: ['incidents', 'OPEN'],
        queryFn: () => axios.get(`${API}/incidents/`, { params: { status: 'OPEN' } })
            .then(r => r.data.incidents),
        refetchInterval: 15_000,
    })
}

const LEVEL_LABELS = ['Monitor Only', 'Freeze Revisions', 'Force Manual Review', 'Quarantine']
const LEVEL_COLORS = ['var(--green)', 'var(--yellow)', 'var(--orange)', 'var(--red)']

function containmentDescription(level: number) {
    return {
        0: 'Increased logging and sampling. No intervention on agent.',
        1: 'Goal revisions are frozen for this transaction. Current goal is locked.',
        2: 'Agent goal is forced to MANUAL_REVIEW. Requires human approval.',
        3: 'Agent swarm paused for this customer/device fingerprint. Requires human approval.',
    }[level] ?? '—'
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

    // Pending human review = L2 or L3 that haven't been approved
    const awaitingReview = (incidents || []).filter(
        (i: any) => i.human_review_required && i.containment_level >= 2
    )

    const approveMutation = useMutation({
        mutationFn: ({ id, approvedBy, notes }: { id: string; approvedBy: string; notes: string }) =>
            axios.post(`${API}/containment/${id}/approve`, { approved_by: approvedBy, notes }),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: ['incidents'] })
            setSelectedId(null)
            setApproverName('')
            setNotes('')
        },
    })

    const resolveMutation = useMutation({
        mutationFn: (id: string) =>
            axios.post(`${API}/containment/${id}/resolve`, null, { params: { status: 'RESOLVED' } }),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['incidents'] }),
    })

    const manualMutation = useMutation({
        mutationFn: () => axios.post(`${API}/containment/manual`, {
            tx_id: manualTxId,
            containment_level: manualLevel,
            reason: manualReason,
            operator: 'portal-user',
        }),
        onSuccess: () => { setManualTxId(''); setManualReason(''); },
    })

    return (
        <>
            <div className="page-header">
                <div>
                    <h1>Containment Review</h1>
                    <p>Approve L2/L3 containment actions and trigger manual interventions</p>
                </div>
            </div>

            {/* Awaiting human review */}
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
                            <div key={inc.incident_id} style={{
                                background: 'var(--bg)', borderRadius: 8, padding: 16, marginBottom: 12,
                                border: `1px solid ${LEVEL_COLORS[inc.containment_level] || 'var(--border)'}33`,
                            }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                                    <div>
                                        <div style={{ fontWeight: 600, marginBottom: 4 }}>
                                            L{inc.containment_level} — {LEVEL_LABELS[inc.containment_level]}
                                        </div>
                                        <div style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--text-dim)' }}>
                                            {inc.tx_id}
                                        </div>
                                        <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 6 }}>
                                            {containmentDescription(inc.containment_level)}<br />
                                            Revisions: <strong>{inc.revision_count}</strong> · Pattern: {inc.oscillation_pattern ?? 'count threshold'}
                                        </div>
                                    </div>
                                    <div style={{ display: 'flex', gap: 8 }}>
                                        <button
                                            className="btn btn-ghost btn-sm"
                                            onClick={() => resolveMutation.mutate(inc.incident_id)}
                                        >
                                            Suppress
                                        </button>
                                        <button
                                            className="btn btn-primary btn-sm"
                                            onClick={() => setSelectedId(inc.incident_id)}
                                        >
                                            <UserCheck size={13} /> Approve
                                        </button>
                                    </div>
                                </div>

                                {/* Inline approval form */}
                                {selectedId === inc.incident_id && (
                                    <div style={{ marginTop: 16, paddingTop: 16, borderTop: '1px solid var(--border)' }}>
                                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 12 }}>
                                            <div>
                                                <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>
                                                    Your name *
                                                </label>
                                                <input
                                                    value={approverName}
                                                    onChange={e => setApproverName(e.target.value)}
                                                    placeholder="e.g. Thiru"
                                                    style={{
                                                        width: '100%', background: 'var(--bg-card)', border: '1px solid var(--border)',
                                                        color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13
                                                    }}
                                                />
                                            </div>
                                            <div>
                                                <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>
                                                    Notes
                                                </label>
                                                <input
                                                    value={notes}
                                                    onChange={e => setNotes(e.target.value)}
                                                    placeholder="Optional notes"
                                                    style={{
                                                        width: '100%', background: 'var(--bg-card)', border: '1px solid var(--border)',
                                                        color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13
                                                    }}
                                                />
                                            </div>
                                        </div>
                                        <div style={{ display: 'flex', gap: 8 }}>
                                            <button
                                                className="btn btn-primary btn-sm"
                                                disabled={!approverName || approveMutation.isPending}
                                                onClick={() => approveMutation.mutate({
                                                    id: inc.incident_id, approvedBy: approverName, notes
                                                })}
                                            >
                                                {approveMutation.isPending ? 'Approving…' : '✓ Confirm Approval'}
                                            </button>
                                            <button className="btn btn-ghost btn-sm" onClick={() => setSelectedId(null)}>
                                                Cancel
                                            </button>
                                        </div>
                                    </div>
                                )}
                            </div>
                        ))
                }
            </div>

            {/* Manual containment */}
            <div className="card">
                <div className="card-title">Manual Containment</div>
                <p style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 16 }}>
                    Trigger a containment signal directly for a specific transaction ID.
                    Use this for out-of-band situations not detected by the pipeline.
                </p>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 120px 1fr', gap: 12, marginBottom: 12 }}>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>
                            Transaction ID *
                        </label>
                        <input
                            value={manualTxId}
                            onChange={e => setManualTxId(e.target.value)}
                            placeholder="tx-..."
                            style={{
                                width: '100%', background: 'var(--bg)', border: '1px solid var(--border)',
                                color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13
                            }}
                        />
                    </div>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>
                            Level
                        </label>
                        <select
                            value={manualLevel}
                            onChange={e => setManualLevel(Number(e.target.value))}
                            style={{
                                width: '100%', background: 'var(--bg)', border: '1px solid var(--border)',
                                color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13
                            }}
                        >
                            <option value={1}>L1 — Freeze</option>
                            <option value={2}>L2 — Manual Review</option>
                            <option value={3}>L3 — Quarantine</option>
                        </select>
                    </div>
                    <div>
                        <label style={{ fontSize: 12, color: 'var(--text-muted)', display: 'block', marginBottom: 4 }}>
                            Reason *
                        </label>
                        <input
                            value={manualReason}
                            onChange={e => setManualReason(e.target.value)}
                            placeholder="Reason for manual override"
                            style={{
                                width: '100%', background: 'var(--bg)', border: '1px solid var(--border)',
                                color: 'var(--text)', borderRadius: 6, padding: '7px 10px', fontSize: 13
                            }}
                        />
                    </div>
                </div>
                <button
                    className="btn btn-danger"
                    disabled={!manualTxId || !manualReason || manualMutation.isPending}
                    onClick={() => manualMutation.mutate()}
                >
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
