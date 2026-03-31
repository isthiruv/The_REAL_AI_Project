import os
from .base import DBProvider, MessagingProvider
from .postgres_provider import PostgresDBProvider
from .kafka_provider import KafkaMessagingProvider
from .gcp_provider import GCPDBProvider, GCPMessagingProvider
from db import get_db

def get_db_provider() -> DBProvider:
    provider_type = os.getenv("SQL_PROVIDER", "gcp").lower()
    if provider_type == "postgres" or provider_type == "local":
        return PostgresDBProvider(os.getenv("DATABASE_URL"))
    return GCPDBProvider(get_db())

def get_messaging_provider() -> MessagingProvider:
    provider_type = os.getenv("MESSAGING_PROVIDER", "gcp").lower()
    if provider_type == "kafka" or provider_type == "local" or provider_type == "redpanda":
        return KafkaMessagingProvider(
            os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:19092"),
            os.getenv("CONTAINMENT_TOPIC", "containment-signals")
        )
    return GCPMessagingProvider(
        os.getenv("GCP_PROJECT", "cc-txn-monitor-prod"),
        os.getenv("CONTAINMENT_TOPIC", "containment-signals")
    )
