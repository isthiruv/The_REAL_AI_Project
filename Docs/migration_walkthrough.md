# Local-First Migration Walkthrough

This document details the changes made to decouple the project from GCP-specific dependencies (Spanner, BigQuery, Pub/Sub) and enable local development using Postgres and Kafka.

## 1. Multi-Database System Architecture

We have introduced a **Provider Abstraction Layer** that allows the system to toggle between GCP and local infrastructure via environment variables.

### Key Components:
- **SQLProvider**: Abstracts database operations. Implemented for Postgres (local) and GCP (Spanner/BigQuery).
- **MessagingProvider**: Abstracts event-driven communication. Implemented for Kafka (local) and GCP (Pub/Sub).

## 2. Infrastructure Setup

### Postgres Schema
The Postgres instance now hosts two databases:
- `cc_monitor`: Stores card status, alerts, and transaction history (replacing Spanner and BigQuery).
- `risk_platform`: Stores drift incidents, goal revision events, and containment logs (replacing Spanner).

The initialization script is located at:
[001_databases.sql](file:///Users/varad/code/The_REAL_AI_Project/infra/postgres/init/001_databases.sql)

### Kafka Topics
- `alerts-output`: Dispatched fraud alerts.
- `agentic-ats`: Agent Telemetry Stream events.
- `containment-signals`: Signals for L2/L3 containment.

## 3. Configuration & Toggles

In `cc_txn_monitor/app/config.py`, we added:
- `sql_provider`: `gcp` | `postgres`
- `messaging_provider`: `gcp` | `kafka`
- `database_url`: Postgres DSN.
- `kafka_bootstrap_servers`: Kafka endpoint.

## 4. Refactored Services

### CC Transaction Monitor
- **Risk Scorer Agent**: Now queries velocity and card status via `SQLProvider`.
- **Alert Agent**: Persists alerts and notifies via `SQLProvider` and `MessagingProvider`.
- **ATS Emitter**: Publishes telemetry to Kafka instead of Pub/Sub.
- **Containment Receiver**: Consumes signals from Kafka.

### Pilot Risk Platform API
- **Incidents & Reports**: All data retrieval and reporting logic moved to `DBProvider`, supporting both Spanner and Postgres.
- **Containment API**: Manual overrides now publish to the `MessagingProvider`.

## 5. Local Development Workflow

1.  **Start Infrastructure**:
    ```bash
    docker-compose up -d
    ```
2.  **Seed Data**:
    ```bash
    export DATABASE_URL="postgresql://realai:realai_password@localhost:5432/cc_monitor"
    python cc_txn_monitor/scripts/seed_transactions.py
    ```
3.  **Run Application**:
    ```bash
    export SQL_PROVIDER=postgres
    export MESSAGING_PROVIDER=kafka
    python cc_txn_monitor/app/main.py
    ```

> [!TIP]
> The `GCP` providers act as wrappers around the existing tools to maintain backward compatibility with the production environment.
