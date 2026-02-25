"""Risk Scorer agent — uses BigQuery (velocity) and Spanner (card status) to compute a risk score."""

import logging
from datetime import datetime
from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..tools.bigquery_tool import query_velocity, compute_avg_amount
from ..tools.spanner_tool import get_card_status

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

    # ── 1. Card Status (Spanner) ────────────────────────────────────────────
    card_status = "UNKNOWN"
    if settings.spanner_enabled:
        card_status = get_card_status(
            card_id=txn["card_id"],
            instance_id=settings.spanner_instance,
            database_id=settings.spanner_database,
            project=settings.gcp_project,
        )
    else:
        card_status = "ACTIVE"  # assume active in local dev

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
            if velocity_count > VELOCITY_THRESHOLD:
                excess = velocity_count - VELOCITY_THRESHOLD
                velocity_score = min(excess * VELOCITY_WEIGHT, 40.0)
                risk_score += velocity_score
                risk_factors.append(
                    f"Velocity: {velocity_count} transactions in last 60 min (threshold: {VELOCITY_THRESHOLD})"
                )
        except Exception as exc:
            logger.warning("Velocity check skipped: %s", exc)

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
