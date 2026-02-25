"""Cloud Spanner tool — read card status and write alert records."""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


def get_spanner_client(instance_id: str, database_id: str, project: str):
    from google.cloud import spanner
    client = spanner.Client(project=project)
    instance = client.instance(instance_id)
    return instance.database(database_id)


def get_card_status(card_id: str, instance_id: str, database_id: str, project: str) -> Optional[str]:
    """Return card status: ACTIVE, FROZEN, BLOCKED, or None if not found."""
    try:
        db = get_spanner_client(instance_id, database_id, project)
        with db.snapshot() as snapshot:
            results = snapshot.execute_sql(
                "SELECT status FROM Cards WHERE card_id = @card_id",
                params={"card_id": card_id},
                param_types={"card_id": spanner.param_types.STRING},
            )
            row = next(iter(results), None)
            return row[0] if row else "UNKNOWN"
    except Exception as exc:
        logger.warning("Spanner card status query failed: %s", exc)
        return "UNKNOWN"


def write_alert(
    transaction_id: str,
    card_id: str,
    risk_score: float,
    risk_factors: list[str],
    explanation: str,
    escalation_level: str,
    instance_id: str,
    database_id: str,
    project: str,
) -> Optional[str]:
    """Write a fraud alert to the Spanner Alerts table. Returns alert_id."""
    try:
        from google.cloud import spanner
        db = get_spanner_client(instance_id, database_id, project)
        alert_id = str(uuid.uuid4())

        import json
        with db.batch() as batch:
            batch.insert(
                table="Alerts",
                columns=[
                    "alert_id", "transaction_id", "card_id",
                    "risk_score", "risk_factors", "explanation",
                    "status", "created_at",
                ],
                values=[[
                    alert_id,
                    transaction_id,
                    card_id,
                    risk_score,
                    json.dumps(risk_factors),
                    explanation or "",
                    escalation_level,
                    spanner.COMMIT_TIMESTAMP,
                ]],
            )
        logger.info("Alert %s written to Spanner for transaction %s", alert_id, transaction_id)
        return alert_id
    except Exception as exc:
        logger.error("Failed to write alert to Spanner: %s", exc)
        return None
