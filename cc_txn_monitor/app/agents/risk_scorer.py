"""Risk Scorer agent — uses BigQuery (velocity) and Spanner (card status) to compute a risk score."""

import logging
from datetime import datetime
from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..tools.bigquery_tool import query_velocity, compute_avg_amount
from ..tools.spanner_tool import get_card_status
from ..observability.sensors import emit_agent_event, record_handoff, emit_metric
from ..observability.invariants import check_state

logger = logging.getLogger(__name__)

# Base score weights
VELOCITY_WEIGHT = 8.0       # Per transaction above threshold
VELOCITY_THRESHOLD = 3      # Normal = up to 3/hour
FROZEN_CARD_SCORE = 70.0
HIGH_AMOUNT_MULTIPLIER_THRESHOLD = 3.0
HIGH_AMOUNT_SCORE = 30.0


def risk_scorer_node(state: AgentState) -> dict:
    """
    Computes a numerical risk score (0–100) based on:
    - Transaction velocity (BigQuery)
    - Card status (Spanner)
    - Amount vs historical average (BigQuery)
    """
    settings = get_settings()
    txn = state["transaction"]
    risk_factors: list[str] = list(state.get("risk_factors") or [])
    risk_score: float = state.get("risk_score") or 0.0

    # ── SENSOR: State invariant check at entry ────────────────────────────
    check_state(state, "risk_scorer")

    # Track which tools succeeded/failed for the sensor event
    _tool_status: dict = {"spanner": "skipped", "bq_velocity": "skipped", "bq_avg_amount": "skipped"}

    # ── 1. Card Status (Spanner) ────────────────────────────────────────────
    card_status = "UNKNOWN"
    if settings.spanner_enabled:
        card_status = get_card_status(
            card_id=txn["card_id"],
            instance_id=settings.spanner_instance,
            database_id=settings.spanner_database,
            project=settings.gcp_project,
        )
        _tool_status["spanner"] = "ok" if card_status != "UNKNOWN" else "degraded"
    else:
        card_status = "ACTIVE"  # assume active in local dev
        _tool_status["spanner"] = "disabled"

    if card_status in ("FROZEN", "BLOCKED"):
        risk_score += FROZEN_CARD_SCORE
        risk_factors.append(f"Card is {card_status} — transaction attempt blocked")
        logger.warning("Frozen/blocked card transaction: %s", txn["card_id"])

    # ── 2. Velocity Check (BigQuery) ────────────────────────────────────────
    velocity_count = 0
    if settings.vertex_ai_enabled or True:  # BQ is always usable
        try:
            velocity_count = query_velocity(
                card_id=txn["card_id"],
                transaction_timestamp=txn["transaction_timestamp"],
                project=settings.gcp_project,
                dataset=settings.bq_dataset,
                table=settings.bq_table,
            )
            _tool_status["bq_velocity"] = "ok"
            if velocity_count > VELOCITY_THRESHOLD:
                excess = velocity_count - VELOCITY_THRESHOLD
                velocity_score = min(excess * VELOCITY_WEIGHT, 40.0)
                risk_score += velocity_score
                risk_factors.append(
                    f"Velocity: {velocity_count} transactions in last 60 min (threshold: {VELOCITY_THRESHOLD})"
                )
        except Exception as exc:
            # ── SENSOR: Tool failure — apply conservative degradation score ──
            logger.error("[RISK_SCORER] TOOL_FAILURE: velocity_check failed txn=%s — %s",
                         txn["transaction_id"], exc)
            _tool_status["bq_velocity"] = f"failed: {type(exc).__name__}"
            risk_score += 15.0  # conservative penalty: can't verify velocity
            risk_factors.append("Velocity check unavailable — conservative risk penalty applied")
            emit_metric("tool_failure", 1.0, labels={"tool": "bigquery_velocity", "agent": "risk_scorer"})

    # ── 3. Amount vs Historical Average (BigQuery) ─────────────────────────
    avg_amount = None
    try:
        avg_amount = compute_avg_amount(
            card_id=txn["card_id"],
            merchant_category=txn["merchant_category"],
            project=settings.gcp_project,
            dataset=settings.bq_dataset,
            table=settings.bq_table,
        )
        _tool_status["bq_avg_amount"] = "ok"
        if avg_amount and avg_amount > 0:
            multiplier = txn["amount"] / avg_amount
            if multiplier > HIGH_AMOUNT_MULTIPLIER_THRESHOLD:
                amount_score = min((multiplier - HIGH_AMOUNT_MULTIPLIER_THRESHOLD) * 10, HIGH_AMOUNT_SCORE)
                risk_score += amount_score
                risk_factors.append(
                    f"Amount ${txn['amount']:.2f} is {multiplier:.1f}x above avg ${avg_amount:.2f} "
                    f"for {txn['merchant_category']}"
                )
    except Exception as exc:
        logger.warning("Avg amount check skipped: %s", exc)
        _tool_status["bq_avg_amount"] = f"failed: {type(exc).__name__}"
        emit_metric("tool_failure", 1.0, labels={"tool": "bigquery_avg_amount", "agent": "risk_scorer"})

    # ── 4. Cap score at 100 ─────────────────────────────────────────────────
    risk_score = min(risk_score, 100.0)

    # Update escalation
    settings_ref = settings
    if risk_score >= settings_ref.critical_threshold:
        escalation = "CRITICAL"
    elif risk_score >= settings_ref.alert_threshold:
        escalation = "HIGH"
    elif risk_score >= settings_ref.explain_threshold:
        escalation = "MEDIUM"
    else:
        escalation = "LOW"

    logger.info("Risk score for %s: %.1f (%s)", txn["transaction_id"], risk_score, escalation)

    # ── SENSOR: Detailed score breakdown event ───────────────────────────
    _sev = "WARNING" if risk_score >= 60 else "INFO"
    emit_agent_event(
        event="risk_score_computed",
        agent="risk_scorer",
        transaction_id=txn["transaction_id"],
        severity=_sev,
        card_id=txn["card_id"],
        card_status=card_status,
        velocity_count=velocity_count,
        avg_amount=round(avg_amount, 2) if avg_amount else None,
        txn_amount=txn["amount"],
        amount_multiplier=round(txn["amount"] / avg_amount, 2) if avg_amount else None,
        risk_score=risk_score,
        escalation=escalation,
        risk_factors=risk_factors,
        tool_status=_tool_status,
    )
    record_handoff(
        from_agent="risk_scorer",
        to_agent="pattern_detector",
        transaction_id=txn["transaction_id"],
        risk_score=risk_score,
        escalation=escalation,
        reason="always_routes_to_pattern_detector",
        tool_status=_tool_status,
    )
    emit_metric("risk_score", risk_score, labels={"agent": "risk_scorer", "escalation": escalation})

    summary = (
        f"Risk Score: {risk_score:.1f}/100 | Level: {escalation} | "
        f"Velocity: {velocity_count}/hr | Card: {card_status} | "
        f"Factors: {len(risk_factors)}"
    )

    return {
        "messages": [AIMessage(content=f"[Risk Scorer] {summary}")],
        "risk_score": risk_score,
        "risk_factors": risk_factors,
        "card_status": card_status,
        "velocity_count": velocity_count,
        "escalation_level": escalation,
        "_avg_amount": avg_amount,  # passed forward for pattern detector
    }
