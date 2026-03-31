import logging
import json
import uuid
import os
from typing import Optional, List, Any, Callable
from .base import SQLProvider, MessagingProvider

logger = logging.getLogger(__name__)

class GCPSQLProvider(SQLProvider):
    # This provider wraps the logic from existing tools until we can switch over fully
    def get_card_status(self, card_id: str) -> str:
        from ..tools.spanner_tool import get_card_status
        return get_card_status(
            card_id,
            os.environ.get("SPANNER_INSTANCE", "cc-monitor-instance"),
            os.environ.get("SPANNER_DATABASE", "risk-platform-db"),
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
        )

    def insert_alert(self, alert_data: dict) -> str:
        from ..tools.spanner_tool import write_alert
        return write_alert(
            alert_data["transaction_id"],
            alert_data["card_id"],
            alert_data["risk_score"],
            alert_data["risk_factors"],
            alert_data["explanation"],
            alert_data["status"],
            os.environ.get("SPANNER_INSTANCE", "cc-monitor-instance"),
            os.environ.get("SPANNER_DATABASE", "risk-platform-db"),
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
        )

    def query_velocity(self, card_id: str, ts: str) -> int:
        from ..tools.bigquery_tool import query_velocity
        return query_velocity(
            card_id, ts,
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod"),
            os.environ.get("BQ_DATASET", "transactions"),
            os.environ.get("BQ_TABLE", "synthetic_transactions")
        )

    def query_transaction_history(self, card_id: str, limit: int = 10) -> List[dict]:
        from ..tools.bigquery_tool import query_transaction_history
        return query_transaction_history(
            card_id,
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod"),
            os.environ.get("BQ_DATASET", "transactions"),
            os.environ.get("BQ_TABLE", "synthetic_transactions"),
            limit=limit
        )

    def compute_avg_amount(self, card_id: str, merchant_category: str) -> Optional[float]:
        from ..tools.bigquery_tool import compute_avg_amount
        return compute_avg_amount(
            card_id, merchant_category,
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod"),
            os.environ.get("BQ_DATASET", "transactions"),
            os.environ.get("BQ_TABLE", "synthetic_transactions")
        )

    def execute_query(self, query: str, params: Optional[dict] = None) -> List[dict]:
        # This is harder to implement generically for GCP tools as they handle their own SQL
        raise NotImplementedError("Generic execute_query not implemented for GCP SQL provider.")

class GCPMessagingProvider(MessagingProvider):
    def publish(self, topic: str, message: dict, **kwargs) -> bool:
        from ..tools.pubsub_tool import publish_alert
        return publish_alert(
            message.get("alert_id", ""),
            message.get("transaction_id", ""),
            message.get("card_id", ""),
            message.get("risk_score", 0.0),
            message.get("escalation_level", ""),
            message.get("anomaly_flags", []),
            message.get("explanation", ""),
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod"),
            topic
        )

    def subscribe(self, topic: str, callback: Callable[[dict], None], **kwargs):
        subscription = kwargs.get('subscription')
        if not subscription:
            logger.error("Subscription ID required for GCP subscribe")
            return
        
        from google.cloud import pubsub_v1
        subscriber = pubsub_v1.SubscriberClient()
        subscription_path = subscriber.subscription_path(
            os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod"),
            subscription
        )
        stop_event = kwargs.get('stop_event')

        def wrapper(message):
            try:
                payload = json.loads(message.data.decode("utf-8"))
                callback(payload)
                message.ack()
            except Exception as e:
                logger.error(f"Error handling message: {e}")
                message.nack()

        streaming_pull_future = subscriber.subscribe(subscription_path, callback=wrapper)
        logger.info(f"Subscribed to {subscription_path}")

        try:
            while not (stop_event and stop_event.is_set()):
                streaming_pull_future.result(timeout=1.0)
        except Exception:
            streaming_pull_future.cancel()
            streaming_pull_future.result()
