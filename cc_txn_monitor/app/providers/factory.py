from .base import SQLProvider, MessagingProvider
from .postgres_provider import PostgresProvider
from .kafka_provider import KafkaProvider
from .gcp_provider import GCPSQLProvider, GCPMessagingProvider
from ..config import get_settings

def get_sql_provider() -> SQLProvider:
    settings = get_settings()
    provider_type = settings.sql_provider.lower()
    if provider_type == "postgres" or provider_type == "local":
        return PostgresProvider(settings.database_url)
    return GCPSQLProvider()

def get_messaging_provider() -> MessagingProvider:
    settings = get_settings()
    provider_type = settings.messaging_provider.lower()
    if provider_type == "kafka" or provider_type == "local" or provider_type == "redpanda":
        return KafkaProvider(settings.kafka_bootstrap_servers)
    return GCPMessagingProvider()
