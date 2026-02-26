"""
observability/invariants.py
─────────────────────────────────────────────────────────────────────────────
State invariant checker — validates that the AgentState remains internally
coherent at every handoff point. Catches:

  • Out-of-range risk scores
  • Escalation label / score mismatches (goal drift proxy)
  • Alert agent triggered below threshold (governance breach)
  • Missing required fields at critical nodes

All violations are logged with severity ERROR/CRITICAL and emitted as metrics.
A violation is NEVER raised as an exception that stops processing — it is
logged, measured, and the pipeline continues (fail-open with full audit trail).
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Import lazily so this module loads even without the full app installed
_ESCALATION_SCORE_MAP = {
    "LOW":      (0.0,  59.9),
    "MEDIUM":   (60.0, 79.9),
    "HIGH":     (80.0, 89.9),
    "CRITICAL": (90.0, 100.0),
}


def check_state(
    state: dict,
    node: str,
    alert_threshold: float = 80.0,
    explain_threshold: float = 60.0,
) -> list[str]:
    """
    Validate AgentState invariants at the entry of a node.

    Returns a list of violation strings (empty = clean).
    Logs each violation and emits a Cloud Monitoring metric.

    Args:
        state:            The current AgentState dict
        node:             Name of the agent node being entered ("risk_scorer", etc.)
        alert_threshold:  Score above which alert_agent should be triggered
        explain_threshold: Score above which explainer should be triggered
    """
    violations: list[str] = []

    txn_id = (state.get("transaction") or {}).get("transaction_id", "UNKNOWN")

    # ── 1. Risk score bounds ────────────────────────────────────────────────
    score: Optional[float] = state.get("risk_score")
    if score is not None:
        if score < 0 or score > 100:
            _violation(violations, node, txn_id,
                       f"risk_score={score:.2f} is out of valid range [0, 100]",
                       severity="ERROR")

    # ── 2. Escalation label / score coherence ──────────────────────────────
    escalation: Optional[str] = state.get("escalation_level")
    if score is not None and escalation and escalation in _ESCALATION_SCORE_MAP:
        lo, hi = _ESCALATION_SCORE_MAP[escalation]
        if not (lo <= score <= hi + 0.1):   # +0.1 for float rounding
            _violation(violations, node, txn_id,
                       f"escalation={escalation} expects score in [{lo}, {hi}] "
                       f"but got {score:.1f} — possible GOAL DRIFT",
                       severity="WARNING",
                       metric="goal_drift_escalation_mismatch")

    # ── 3. Alert agent governance gate ─────────────────────────────────────
    if node == "alert_agent" and score is not None and score < alert_threshold:
        _violation(violations, node, txn_id,
                   f"GOVERNANCE BREACH: alert_agent entered with score={score:.1f} "
                   f"below alert_threshold={alert_threshold}",
                   severity="CRITICAL",
                   metric="governance_breach_alert_below_threshold")

    # ── 4. Explainer should only run above explain_threshold ───────────────
    if node == "explainer" and score is not None and score < explain_threshold:
        _violation(violations, node, txn_id,
                   f"ROUTING ERROR: explainer entered with score={score:.1f} "
                   f"below explain_threshold={explain_threshold}",
                   severity="ERROR",
                   metric="routing_error_explainer_below_threshold")

    # ── 5. Required fields at key nodes ────────────────────────────────────
    _required: dict[str, list[str]] = {
        "risk_scorer":       ["transaction"],
        "pattern_detector":  ["transaction", "risk_score", "card_status"],
        "explainer":         ["transaction", "risk_score", "escalation_level"],
        "alert_agent":       ["transaction", "risk_score", "escalation_level"],
    }
    for field in _required.get(node, []):
        if not state.get(field):
            _violation(violations, node, txn_id,
                       f"MISSING REQUIRED FIELD: '{field}' is None/missing at entry to {node}",
                       severity="ERROR",
                       metric="state_missing_required_field")

    # ── 6. processing_complete sanity ──────────────────────────────────────
    if state.get("processing_complete") is True and node not in ("alert_agent", "no_alert"):
        _violation(violations, node, txn_id,
                   f"ZOMBIE NODE: processing_complete=True but {node} was entered",
                   severity="WARNING")

    return violations


def _violation(
    violations: list[str],
    node: str,
    txn_id: str,
    message: str,
    severity: str = "WARNING",
    metric: Optional[str] = None,
) -> None:
    """Record a violation: append to list, log it, optionally emit a metric."""
    violations.append(message)

    log_fn = {
        "DEBUG": logger.debug,
        "INFO": logger.info,
        "WARNING": logger.warning,
        "ERROR": logger.error,
        "CRITICAL": logger.critical,
    }.get(severity, logger.warning)

    log_fn("[INVARIANT][%s] txn=%s — %s", node, txn_id, message)

    if metric:
        try:
            from .sensors import emit_metric, emit_agent_event
            emit_metric(metric, 1.0, labels={"node": node})
            emit_agent_event(
                event="invariant_violation",
                agent=node,
                transaction_id=txn_id,
                severity=severity,
                violation=message,
                metric=metric,
            )
        except Exception:
            pass  # Never crash on observability failure
