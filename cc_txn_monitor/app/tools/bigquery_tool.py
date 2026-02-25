"""BigQuery tool — queries transaction history and velocity for a card."""

import logging
from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


def get_bq_client():
    from google.cloud import bigquery
    return bigquery.Client()


def query_velocity(card_id: str, transaction_timestamp: str, project: str, dataset: str, table: str) -> int:
    """Count transactions for a card in the last 60 minutes."""
    try:
        client = get_bq_client()
        query = f"""
            SELECT COUNT(*) AS cnt
            FROM `{project}.{dataset}.{table}`
            WHERE card_id = @card_id
              AND transaction_timestamp BETWEEN
                  TIMESTAMP_SUB(TIMESTAMP(@ts), INTERVAL 60 MINUTE)
                  AND TIMESTAMP(@ts)
        """
        job_config = client.QueryJobConfig(
            query_parameters=[
                client.query.ScalarQueryParameter("card_id", "STRING", card_id),
                client.query.ScalarQueryParameter("ts", "STRING", transaction_timestamp),
            ]
        )
        result = list(client.query(query, job_config=job_config).result())
        return result[0]["cnt"] if result else 0
    except Exception as exc:
        logger.warning("BigQuery velocity query failed: %s", exc)
        return 0


def query_transaction_history(card_id: str, project: str, dataset: str, table: str, limit: int = 10) -> list[dict]:
    """Fetch recent transactions for a card (last N transactions)."""
    try:
        client = get_bq_client()
        query = f"""
            SELECT
              transaction_id, card_id, merchant_category, merchant_country,
              amount, currency, transaction_timestamp, channel,
              transaction_type, is_flagged, risk_score
            FROM `{project}.{dataset}.{table}`
            WHERE card_id = @card_id
            ORDER BY transaction_timestamp DESC
            LIMIT {limit}
        """
        job_config = client.QueryJobConfig(
            query_parameters=[
                client.query.ScalarQueryParameter("card_id", "STRING", card_id),
            ]
        )
        rows = list(client.query(query, job_config=job_config).result())
        return [dict(row) for row in rows]
    except Exception as exc:
        logger.warning("BigQuery history query failed: %s", exc)
        return []


def compute_avg_amount(card_id: str, merchant_category: str, project: str, dataset: str, table: str) -> Optional[float]:
    """Return the average transaction amount for this card's merchant category."""
    try:
        client = get_bq_client()
        query = f"""
            SELECT AVG(amount) AS avg_amount
            FROM `{project}.{dataset}.{table}`
            WHERE card_id = @card_id
              AND merchant_category = @merchant_category
              AND is_flagged = FALSE
        """
        job_config = client.QueryJobConfig(
            query_parameters=[
                client.query.ScalarQueryParameter("card_id", "STRING", card_id),
                client.query.ScalarQueryParameter("merchant_category", "STRING", merchant_category),
            ]
        )
        result = list(client.query(query, job_config=job_config).result())
        if result and result[0]["avg_amount"] is not None:
            return float(result[0]["avg_amount"])
        return None
    except Exception as exc:
        logger.warning("BigQuery avg amount query failed: %s", exc)
        return None
