import logging
import psycopg2
from psycopg2.extras import RealDictCursor
from .base import DBProvider
from typing import Optional, List, Any

logger = logging.getLogger(__name__)

class PostgresDBProvider(DBProvider):
    def __init__(self, dsn: str):
        self.dsn = dsn

    def _get_conn(self):
        return psycopg2.connect(self.dsn)

    def list_incidents(self, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[dict]:
        where = "WHERE status = %(status)s" if status else ""
        query = f"""
            SELECT incident_id, tx_id, detected_at, revision_count,
                   oscillation_pattern, fast_path_severity, llm_severity,
                   llm_reason, containment_level, containment_fired,
                   human_review_required, status, model_version, notes
            FROM drift_incidents
            {where}
            ORDER BY detected_at DESC
            LIMIT %(limit)s OFFSET %(offset)s
        """
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, {"status": status, "limit": limit, "offset": offset})
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Postgres list_incidents failed: {e}")
            return []

    def get_incident(self, incident_id: str) -> Optional[dict]:
        query = "SELECT * FROM drift_incidents WHERE incident_id = %(id)s"
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, {"id": incident_id})
                    row = cur.fetchone()
                    return dict(row) if row else None
        except Exception as e:
            logger.error(f"Postgres get_incident failed: {e}")
            return None

    def get_events(self, tx_id: str) -> List[dict]:
        query = "SELECT * FROM goal_revision_events WHERE tx_id = %(tx_id)s ORDER BY revision_number"
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, {"tx_id": tx_id})
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Postgres get_events failed: {e}")
            return []

    def get_containment_log(self, incident_id: str) -> List[dict]:
        query = "SELECT * FROM containment_log WHERE incident_id = %(id)s ORDER BY created_at"
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, {"id": incident_id})
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Postgres get_containment_log failed: {e}")
            return []

    def approve_containment(self, incident_id: str, approved_by: str, notes: str) -> bool:
        try:
            with self._get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE drift_incidents 
                        SET human_approved_at = CURRENT_TIMESTAMP, human_approved_by = %(by)s, notes = %(notes)s
                        WHERE incident_id = %(id)s
                    """, {"by": approved_by, "notes": notes, "id": incident_id})
                    cur.execute("""
                        UPDATE containment_log
                        SET approved_by = %(by)s, approved_at = CURRENT_TIMESTAMP
                        WHERE incident_id = %(id)s
                    """, {"by": approved_by, "id": incident_id})
                    conn.commit()
            return True
        except Exception as e:
            logger.error(f"Postgres approve_containment failed: {e}")
            return False

    def resolve_incident(self, incident_id: str, status: str, notes: str) -> bool:
        try:
            with self._get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE drift_incidents
                        SET status = %(status)s, resolved_at = CURRENT_TIMESTAMP, notes = %(notes)s
                        WHERE incident_id = %(id)s
                    """, {"status": status, "notes": notes, "id": incident_id})
                    conn.commit()
            return True
        except Exception as e:
            logger.error(f"Postgres resolve_incident failed: {e}")
            return False

    def get_summary(self) -> dict:
        query = """
            SELECT
              COUNT(*)                                                   AS total_incidents,
              COUNT(*) FILTER (WHERE containment_fired)                  AS containments_fired,
              COUNT(*) FILTER (WHERE human_review_required)              AS human_reviews,
              COUNT(*) FILTER (WHERE fast_path_severity = 'HIGH')       AS high_severity,
              COUNT(*) FILTER (WHERE fast_path_severity = 'MEDIUM')     AS medium_severity,
              COUNT(*) FILTER (WHERE status = 'OPEN')                    AS open_incidents,
              AVG(revision_count)                                        AS avg_revisions,
              MAX(revision_count)                                        AS max_revisions
            FROM drift_incidents
            WHERE detected_at >= DATE_TRUNC('day', CURRENT_TIMESTAMP)
        """
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query)
                    row = cur.fetchone()
                    return dict(row) if row else {}
        except Exception as e:
            logger.error(f"Postgres get_summary failed: {e}")
            return {}

    def get_trend(self) -> List[dict]:
        query = """
            SELECT
              DATE_TRUNC('hour', detected_at) AS hour,
              COUNT(*)                        AS count,
              COUNT(*) FILTER (WHERE containment_fired) AS containments
            FROM drift_incidents
            WHERE detected_at >= CURRENT_TIMESTAMP - INTERVAL '24 hours'
            GROUP BY hour
            ORDER BY hour
        """
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query)
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Postgres get_trend failed: {e}")
            return []

    def get_export_data(self, limit: int = 1000) -> List[dict]:
        cols = ["incident_id", "tx_id", "detected_at", "revision_count",
                "oscillation_pattern", "fast_path_severity", "llm_severity",
                "containment_level", "containment_fired", "status"]
        query = f"SELECT {', '.join(cols)} FROM drift_incidents ORDER BY detected_at DESC LIMIT {limit}"
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query)
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Postgres get_export_data failed: {e}")
            return []
