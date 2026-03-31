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

    # Providers (added for local-first migration)
    sql_provider: str = "gcp"         # gcp | postgres
    messaging_provider: str = "gcp"   # gcp | kafka
    storage_provider: str = "gcp"     # gcp | s3

    # Kafka configuration
    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_security_protocol: str = "PLAINTEXT"
    kafka_group_id: str = "cc-txn-monitor"

    # Postgres configuration
    database_url: str = "postgresql://realai:realai_password@localhost:5432/cc_monitor"

    # ATS (Agent Telemetry Stream) — Goal Drift pilot
    ats_topic: str = "agentic-ats"           # Pub/Sub topic for emitting ATS events
    containment_topic: str = "containment-signals"
    containment_subscription: str = "containment-signals-sub"  # Pub/Sub sub for receiving containment
    ats_enabled: bool = True                 # master switch for all ATS emission

    # Goal Planner (Gemini Flash — Goal Drift instrumentation)
    goal_planner_enabled: bool = True        # enable the Gemini Goal Planner in Risk Scorer
    # Toggle: False = run only on HIGH/CRITICAL escalation (cost-efficient default)
    #         True  = run on ALL transactions (full observability mode)
    # Override via env:  GOAL_PLANNER_ALL_TRANSACTIONS=true
    goal_planner_all_transactions: bool = False
    goal_planner_temperature: float = 0.1   # low temp for deterministic goal revisions
    goal_planner_max_tokens: int = 256       # JSON response is small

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
