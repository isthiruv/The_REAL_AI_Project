"""Cloud Pub/Sub tool — publish alert notifications to the alerts-output topic."""

import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def publish_alert(
    alert_id: str,
    transaction_id: str,
    card_id: str,
    risk_score: float,
    escalation_level: str,
    anomaly_flags: list[str],
    explanation: Optional[str],
    project: str,
    topic_id: str,
) -> bool:
    """Publish an alert message to Pub/Sub. Returns True on success."""
    try:
        from google.cloud import pubsub_v1

        publisher = pubsub_v1.PublisherClient()
        topic_path = publisher.topic_path(project, topic_id)

        payload = {
            "alert_id": alert_id,
            "transaction_id": transaction_id,
            "card_id": card_id,
            "risk_score": risk_score,
            "escalation_level": escalation_level,
            "anomaly_flags": anomaly_flags,
            "explanation": explanation or "",
        }

        future = publisher.publish(
            topic_path,
            data=json.dumps(payload).encode("utf-8"),
            alert_id=alert_id,
            escalation_level=escalation_level,
        )
        msg_id = future.result(timeout=10)
        logger.info("Alert published to Pub/Sub (msg_id=%s)", msg_id)
        return True

    except Exception as exc:
        logger.error("Failed to publish alert to Pub/Sub: %s", exc)
        return False
