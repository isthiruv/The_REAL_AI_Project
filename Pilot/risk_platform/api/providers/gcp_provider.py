import logging
import os
import json
from typing import Optional, List, Any
from .base import DBProvider, MessagingProvider

logger = logging.getLogger(__name__)

class GCPMessagingProvider(MessagingProvider):
    def __init__(self, project: str, topic: str):
        self.project = project
        self.topic = topic

    def publish_containment(self, payload: dict) -> bool:
        from google.cloud import pubsub_v1
        publisher = pubsub_v1.PublisherClient()
        topic_path = f"projects/{self.project}/topics/{self.topic}"
        data = json.dumps(payload).encode("utf-8")
        future = publisher.publish(topic_path, data)
        return future.result() is not None

class GCPDBProvider(DBProvider):
    def __init__(self, db):
        self.db = db

    def list_incidents(self, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[dict]:
        from google.cloud.spanner_v1 import param_types as pt
        where = "WHERE status = @status" if status else ""
        params: dict = {"limit": limit, "offset": offset}
        param_types: dict = {"limit": pt.INT64, "offset": pt.INT64}
        if status:
            params["status"] = status
            param_types["status"] = pt.STRING

        sql = f"""
            SELECT incident_id, tx_id, detected_at, revision_count,
                   oscillation_pattern, fast_path_severity, llm_severity,
                   llm_reason, containment_level, containment_fired,
                   human_review_required, status, model_version, notes
            FROM drift_incidents
            {where}
            ORDER BY detected_at DESC
            LIMIT @limit OFFSET @offset
        """
        cols = ["incident_id", "tx_id", "detected_at", "revision_count",
                "oscillation_pattern", "fast_path_severity", "llm_severity",
                "llm_reason", "containment_level", "containment_fired",
                "human_review_required", "status", "model_version", "notes"]

        with self.db.snapshot() as snapshot:
            rows = list(snapshot.execute_sql(sql, params=params, param_types=param_types))
        return [dict(zip(cols, r)) for r in rows]

    def get_incident(self, incident_id: str) -> Optional[dict]:
        cols_i = ["incident_id", "tx_id", "detected_at", "revision_count",
                  "oscillation_pattern", "fast_path_severity", "llm_severity",
                  "llm_reason", "containment_level", "containment_fired",
                  "human_review_required", "status", "notes"]
        from google.cloud.spanner_v1 import param_types as pt
        with self.db.snapshot() as snap:
            incident_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_i) +
                " FROM drift_incidents WHERE incident_id = @id",
                params={"id": incident_id},
                param_types={"id": pt.STRING},
            ))
        if not incident_rows:
            return None
        return dict(zip(cols_i, incident_rows[0]))

    def get_events(self, tx_id: str) -> List[dict]:
        cols_e = ["event_id", "previous_goal", "new_goal", "reason",
                  "confidence", "revision_number", "risk_score",
                  "received_at"]
        from google.cloud.spanner_v1 import param_types as pt
        with self.db.snapshot() as snap:
            event_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_e) +
                " FROM goal_revision_events"
                " WHERE tx_id = @tx_id ORDER BY revision_number",
                params={"tx_id": tx_id},
                param_types={"tx_id": pt.STRING},
            ))
        return [dict(zip(cols_e, r)) for r in event_rows]

    def get_containment_log(self, incident_id: str) -> List[dict]:
        cols_c = ["log_id", "containment_level", "action_taken",
                  "requires_human", "approved_by", "created_at"]
        from google.cloud.spanner_v1 import param_types as pt
        with self.db.snapshot() as snap:
            containment_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_c) +
                " FROM containment_log WHERE incident_id = @id ORDER BY created_at",
                params={"id": incident_id},
                param_types={"id": pt.STRING},
            ))
        return [dict(zip(cols_c, r)) for r in containment_rows]

    def approve_containment(self, incident_id: str, approved_by: str, notes: str) -> bool:
        with self.db.batch() as batch:
            batch.update(
                table="drift_incidents",
                columns=["incident_id", "human_approved_at", "human_approved_by", "notes"],
                values=[(incident_id, "spanner.commit_timestamp()", approved_by, notes)],
            )
            batch.update(
                table="containment_log",
                columns=["incident_id", "approved_by", "approved_at"],
                values=[(incident_id, approved_by, "spanner.commit_timestamp()")],
            )
        return True

    def resolve_incident(self, incident_id: str, status: str, notes: str) -> bool:
        with self.db.batch() as batch:
            batch.update(
                table="drift_incidents",
                columns=["incident_id", "status", "resolved_at", "notes"],
                values=[(incident_id, status, "spanner.commit_timestamp()", notes)],
            )
        return True

    def get_summary(self) -> dict:
        with self.db.snapshot() as snap:
            rows = list(snap.execute_sql("""
                SELECT
                  COUNT(*)                                                   AS total_incidents,
                  COUNTIF(containment_fired)                                 AS containments_fired,
                  COUNTIF(human_review_required)                             AS human_reviews,
                  COUNTIF(fast_path_severity = 'HIGH')                      AS high_severity,
                  COUNTIF(fast_path_severity = 'MEDIUM')                    AS medium_severity,
                  COUNTIF(status = 'OPEN')                                  AS open_incidents,
                  AVG(CAST(revision_count AS FLOAT64))                      AS avg_revisions,
                  MAX(revision_count)                                        AS max_revisions
                FROM drift_incidents
                WHERE detected_at >= TIMESTAMP_TRUNC(CURRENT_TIMESTAMP(), DAY)
            """))
        cols = ["total_incidents", "containments_fired", "human_reviews",
                "high_severity", "medium_severity", "open_incidents",
                "avg_revisions", "max_revisions"]
        return dict(zip(cols, rows[0])) if rows else {}

    def get_trend(self) -> List[dict]:
        with self.db.snapshot() as snap:
            rows = list(snap.execute_sql("""
                SELECT
                  TIMESTAMP_TRUNC(detected_at, HOUR) AS hour,
                  COUNT(*)                            AS count,
                  COUNTIF(containment_fired)          AS containments
                FROM drift_incidents
                WHERE detected_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
                GROUP BY hour
                ORDER BY hour
            """))
        return [{"hour": str(r[0]), "count": r[1], "containments": r[2]} for r in rows]

    def get_export_data(self, limit: int = 1000) -> List[dict]:
        cols = ["incident_id", "tx_id", "detected_at", "revision_count",
                "oscillation_pattern", "fast_path_severity", "llm_severity",
                "containment_level", "containment_fired", "status"]
        from google.cloud.spanner_v1 import param_types as pt
        with self.db.snapshot() as snap:
            rows = list(snap.execute_sql(
                f"SELECT {', '.join(cols)} FROM drift_incidents "
                f"ORDER BY detected_at DESC LIMIT @limit",
                params={"limit": limit},
                param_types={"limit": pt.INT64},
            ))
        return [dict(zip(cols, r)) for r in rows]
