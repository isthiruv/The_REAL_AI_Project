"""Alert agent — writes the alert to Spanner and publishes to Pub/Sub."""

import logging
from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..providers import get_sql_provider, get_messaging_provider
from ..observability.sensors import emit_agent_event, emit_metric
from ..observability.invariants import check_state

logger = logging.getLogger(__name__)


def alert_agent_node(state: AgentState) -> dict:
    """
    Persists the fraud alert to Cloud Spanner and publishes a notification
    to the Cloud Pub/Sub alerts-output topic.
    Triggered only when risk_score >= alert_threshold (default: 80).
    """
    settings = get_settings()
    txn = state["transaction"]
    risk_score = state.get("risk_score") or 0.0
    escalation = state.get("escalation_level") or "HIGH"
    risk_factors = state.get("risk_factors") or []
    anomaly_flags = state.get("anomaly_flags") or []
    explanation = state.get("explanation") or ""

    # ── SENSOR: Invariant check + governance gate ───────────────────────
    check_state(state, "alert_agent",
                alert_threshold=settings.alert_threshold,
                explain_threshold=settings.explain_threshold)

    all_factors = list(set(risk_factors + anomaly_flags))

    alert_id = None
    alert_published = False

    # Providers
    sql_provider = get_sql_provider()
    messaging_provider = get_messaging_provider()

    # ── Write Alert (SQL) ────────────────────────────────────────────────
    if settings.spanner_enabled or settings.sql_provider == "postgres":
        alert_id = sql_provider.insert_alert({
            "transaction_id": txn["transaction_id"],
            "card_id": txn["card_id"],
            "risk_score": risk_score,
            "risk_factors": all_factors,
            "explanation": explanation,
            "status": escalation,
        })
    else:
        import uuid
        alert_id = str(uuid.uuid4())
        logger.info("SQL persistence disabled — alert_id generated locally: %s", alert_id)

    # ── Emit Alert (Messaging) ───────────────────────────────────────────
    if alert_id and (settings.pubsub_enabled or settings.messaging_provider == "kafka"):
        alert_published = messaging_provider.publish(
            topic=settings.pubsub_alerts_topic,
            message={
                "alert_id": alert_id,
                "transaction_id": txn["transaction_id"],
                "card_id": txn["card_id"],
                "risk_score": risk_score,
                "escalation_level": escalation,
                "anomaly_flags": all_factors,
                "explanation": explanation,
            }
        )

    status = "✓ persisted + published" if alert_published else "✓ persisted (Pub/Sub skipped)"
    logger.info("Alert Agent: alert_id=%s, status=%s, level=%s, score=%.1f",
                alert_id, status, escalation, risk_score)

    # ── SENSOR: Terminal action audit event ─────────────────────────────
    _sev = "CRITICAL" if escalation == "CRITICAL" else "WARNING"
    emit_agent_event(
        event="alert_dispatched",
        agent="alert_agent",
        transaction_id=txn["transaction_id"],
        severity=_sev,
        alert_id=alert_id,
        card_id=txn["card_id"],
        risk_score=risk_score,
        escalation_level=escalation,
        spanner_written=alert_id is not None,
        pubsub_published=alert_published,
        agent_chain="supervisor→risk_scorer→pattern_detector→explainer→alert_agent",
        pattern_matches=state.get("pattern_matches") or [],
        all_factors=all_factors,
    )
    emit_metric("alert_dispatched", 1.0, labels={"escalation": escalation, "agent": "alert_agent"})
    emit_metric("final_risk_score", risk_score, labels={"escalation": escalation})

    return {
        "messages": [AIMessage(
            content=f"[Alert Agent] Alert {alert_id} created ({escalation}, score={risk_score:.1f}). {status}"
        )],
        "alert_id": alert_id,
        "alert_published": alert_published,
        "processing_complete": True,
    }


def no_alert_node(state: AgentState) -> dict:
    """Finalise processing when risk is below alert threshold — no alert needed."""
    txn = state["transaction"]
    risk_score = state.get("risk_score") or 0.0
    escalation = state.get("escalation_level") or "LOW"

    logger.info("No alert for %s — score=%.1f (%s)", txn["transaction_id"], risk_score, escalation)

    # ── SENSOR: No-alert terminal event ─────────────────────────────────
    emit_agent_event(
        event="no_alert_dispatched",
        agent="no_alert",
        transaction_id=txn["transaction_id"],
        severity="INFO",
        risk_score=risk_score,
        escalation_level=escalation,
        pattern_matches=state.get("pattern_matches") or [],
    )
    emit_metric("no_alert", 1.0, labels={"escalation": escalation})

    return {
        "messages": [AIMessage(
            content=f"[Alert Agent] No alert needed. Score={risk_score:.1f} ({escalation}) — below threshold."
        )],
        "alert_id": None,
        "alert_published": False,
        "processing_complete": True,
    }
