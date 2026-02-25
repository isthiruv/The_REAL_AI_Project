"""Alert agent — writes the alert to Spanner and publishes to Pub/Sub."""

import logging
from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..tools.spanner_tool import write_alert
from ..tools.pubsub_tool import publish_alert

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

    all_factors = list(set(risk_factors + anomaly_flags))

    alert_id = None
    alert_published = False

    # ── Write to Spanner ─────────────────────────────────────────────────
    if settings.spanner_enabled:
        alert_id = write_alert(
            transaction_id=txn["transaction_id"],
            card_id=txn["card_id"],
            risk_score=risk_score,
            risk_factors=all_factors,
            explanation=explanation,
            escalation_level=escalation,
            instance_id=settings.spanner_instance,
            database_id=settings.spanner_database,
            project=settings.gcp_project,
        )
    else:
        import uuid
        alert_id = str(uuid.uuid4())
        logger.info("Spanner disabled — alert_id generated locally: %s", alert_id)

    # ── Publish to Pub/Sub ───────────────────────────────────────────────
    if alert_id and settings.pubsub_enabled:
        alert_published = publish_alert(
            alert_id=alert_id,
            transaction_id=txn["transaction_id"],
            card_id=txn["card_id"],
            risk_score=risk_score,
            escalation_level=escalation,
            anomaly_flags=all_factors,
            explanation=explanation,
            project=settings.gcp_project,
            topic_id=settings.pubsub_alerts_topic,
        )

    status = "✓ persisted + published" if alert_published else "✓ persisted (Pub/Sub skipped)"
    logger.info("Alert Agent: alert_id=%s, status=%s, level=%s, score=%.1f",
                alert_id, status, escalation, risk_score)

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
    return {
        "messages": [AIMessage(
            content=f"[Alert Agent] No alert needed. Score={risk_score:.1f} ({escalation}) — below threshold."
        )],
        "alert_id": None,
        "alert_published": False,
        "processing_complete": True,
    }
