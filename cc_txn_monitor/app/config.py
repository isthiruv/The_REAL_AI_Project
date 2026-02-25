"""Application configuration — reads from environment variables or .env file."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # GCP
    gcp_project: str = "cc-txn-monitor-prod"
    gcp_region: str = "us-central1"

    # Vertex AI / LLM
    vertex_ai_model: str = "gemini-1.5-flash-001"
    vertex_ai_enabled: bool = True

    # BigQuery
    bq_dataset: str = "transactions"
    bq_table: str = "synthetic_transactions"

    # Cloud Spanner
    spanner_instance: str = "cc-monitor-instance"
    spanner_database: str = "cc-monitor-db"
    spanner_enabled: bool = True

    # Neo4j (AuraDB or self-hosted)
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"
    neo4j_enabled: bool = False  # disabled until AuraDB is provisioned

    # Cloud Pub/Sub
    pubsub_alerts_topic: str = "alerts-output"
    pubsub_enabled: bool = True

    # Agent thresholds
    explain_threshold: float = 60.0    # Explainer agent triggers above this score
    alert_threshold: float = 80.0      # Alert agent triggers above this score
    critical_threshold: float = 90.0   # CRITICAL escalation level

    # API
    api_title: str = "CC Transaction Monitor API"
    api_version: str = "1.0.0"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
