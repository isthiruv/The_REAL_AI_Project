import logging
import os
import json
import uuid
import psycopg2
from psycopg2.extras import RealDictCursor
from .base import SQLProvider
from typing import Optional, List, Any

logger = logging.getLogger(__name__)

class PostgresProvider(SQLProvider):
    def __init__(self, dsn: str):
        self.dsn = dsn

    def _get_conn(self):
        return psycopg2.connect(self.dsn)

    def execute_query(self, query: str, params: Optional[dict] = None) -> List[dict]:
        try:
            with self._get_conn() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, params)
                    if cur.description:
                        return [dict(row) for row in cur.fetchall()]
                    return []
        except Exception as e:
            logger.error(f"Postgres query failed: {e}")
            return []

    def insert_alert(self, alert_data: dict) -> str:
        try:
            alert_id = str(uuid.uuid4())
            query = """
                INSERT INTO Alerts (
                    alert_id, transaction_id, card_id, risk_score, 
                    risk_factors, explanation, status
                ) VALUES (
                    %(alert_id)s, %(transaction_id)s, %(card_id)s, %(risk_score)s, 
                    %(risk_factors)s, %(explanation)s, %(status)s
                )
            """
            params = {
                "alert_id": alert_id,
                "transaction_id": alert_data["transaction_id"],
                "card_id": alert_data["card_id"],
                "risk_score": alert_data["risk_score"],
                "risk_factors": json.dumps(alert_data["risk_factors"]),
                "explanation": alert_data["explanation"],
                "status": alert_data["status"]
            }
            with self._get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    conn.commit()
            return alert_id
        except Exception as e:
            logger.error(f"Failed to insert alert into Postgres: {e}")
            return None

    def get_card_status(self, card_id: str) -> str:
        query = "SELECT status FROM Cards WHERE card_id = %(card_id)s"
        res = self.execute_query(query, {"card_id": card_id})
        return res[0]["status"] if res else "UNKNOWN"

    def query_velocity(self, card_id: str, ts: str) -> int:
        query = """
            SELECT COUNT(*) AS cnt
            FROM transactions
            WHERE card_id = %(card_id)s
              AND transaction_timestamp BETWEEN
                  (%(ts)s::TIMESTAMP - INTERVAL '60 minutes')
                  AND %(ts)s::TIMESTAMP
        """
        res = self.execute_query(query, {"card_id": card_id, "ts": ts})
        return res[0]["cnt"] if res else 0

    def query_transaction_history(self, card_id: str, limit: int = 10) -> List[dict]:
        query = f"""
            SELECT
              transaction_id, card_id, merchant_category, merchant_country,
              amount, currency, transaction_timestamp, channel,
              transaction_type, is_flagged, risk_score
            FROM transactions
            WHERE card_id = %(card_id)s
            ORDER BY transaction_timestamp DESC
            LIMIT {limit}
        """
        return self.execute_query(query, {"card_id": card_id})

    def compute_avg_amount(self, card_id: str, merchant_category: str) -> Optional[float]:
        query = """
            SELECT AVG(amount) AS avg_amount
            FROM transactions
            WHERE card_id = %(card_id)s
              AND merchant_category = %(merchant_category)s
              AND is_flagged = FALSE
        """
        res = self.execute_query(query, {"card_id": card_id, "merchant_category": merchant_category})
        if res and res[0]["avg_amount"] is not None:
            return float(res[0]["avg_amount"])
        return None
