# Local-First Migration Plan (Kafka + Postgres + Cloud Dependency Removal)

## Problem statement
The project is currently GCP-native across two tightly coupled systems:
- `cc_txn_monitor` (FastAPI + LangGraph) uses BigQuery, Spanner, Pub/Sub, Vertex AI, and GCP observability.
- `Pilot/risk_platform` (Beam/Dataflow + FastAPI + React) uses Pub/Sub, Spanner, Cloud Storage WORM, Dataflow runner, and Vertex AI.

Goal: produce a reliable local setup that runs both systems end-to-end, replacing cloud-managed data/messaging/storage services with local equivalents. Keep Vertex AI optional initially (not mandatory for first local milestone).

## Proposed approach
Use a phased migration that preserves behavior while introducing a provider abstraction layer and local infrastructure via Docker Compose.

High-level targets:
- Pub/Sub → Kafka (Redpanda/Kafka + consumer groups)
- Spanner → Postgres
- BigQuery → Postgres analytical tables/materialized views
- Cloud Storage WORM → local object storage (MinIO) with retention policy simulation
- Cloud Scheduler → local cron/job runner
- Cloud Monitoring/Logging/Trace → OpenTelemetry + Prometheus + Grafana + local logs
- DataflowRunner → Beam DirectRunner with Kafka I/O (first milestone)

## One-command local dependencies bootstrap

### Added dependency images (root `docker-compose.yml`)
- `postgres:16-alpine` (primary local SQL datastore)
- `redpandadata/redpanda:v24.3.6` (Kafka-compatible broker)
- `redpandadata/redpanda:v24.3.6` as `kafka-init` (creates topics)
- `minio/minio:RELEASE.2025-01-20T14-49-07Z` (object storage)
- `minio/mc:RELEASE.2025-01-17T23-25-50Z` as `minio-init` (creates bucket)
- `neo4j:5.26` (graph DB used by current app)

### Files added for local setup
- `docker-compose.yml`
- `.env.local.example`
- `infra/postgres/init/001_databases.sql`

### Start local dependencies
```bash
cp .env.local.example .env.local

docker compose --env-file .env.local up -d
```

### Verify dependencies
```bash
docker compose --env-file .env.local ps
```

## Environment variables (local)
Use `.env.local.example` as the source of truth for local dependency and app settings.

Key groups included:
1. Docker dependency config
- Postgres, Kafka/Redpanda, MinIO, Neo4j ports/credentials.

2. Shared app config
- Existing app env vars preserved (`GCP_*`, `SPANNER_*`, `PUBSUB_*`, `ATS_*`, `CONTAINMENT_*`, `WORM_BUCKET`, etc.) with local-safe defaults.

3. Migration-target env vars
- Added local adapter env vars now so migration can be incremental:
  - Kafka: `KAFKA_*`
  - Postgres: `POSTGRES_*`, `DATABASE_URL`
  - MinIO/S3: `S3_*`

4. LLM toggles
- `VERTEX_AI_ENABLED=false` and `GOAL_PLANNER_ENABLED=false` by default for local-first boot.

## How to use env file in each app

### `cc_txn_monitor`
```bash
cp .env.local .env
cd cc_txn_monitor/app
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

### `Pilot/risk_platform/api`
```bash
cp .env.local .env
cd Pilot/risk_platform/api
pip install -r requirements.txt
uvicorn main:app --reload --port 8081
```

### `Pilot/risk_platform/portal`
```bash
cd Pilot/risk_platform/portal
cp ../../.env.local .env.local   # then keep only VITE_* entries if desired
npm install
npm run dev
```

## Cloud dependency inventory and replacement map
1. Messaging
- Current: Pub/Sub in `cc_txn_monitor/app/tools/pubsub_tool.py`, `app/ats/emitter.py`, `app/ats/containment_receiver.py`, `Pilot/risk_platform/dataflow/pipeline.py`, `Pilot/risk_platform/api/routes/containment.py`.
- Replace with: Kafka topics (`agentic-ats`, `containment-signals`, `alerts-output`) and consumer groups.

2. Transaction/risk datastore
- Current: Spanner in `cc_txn_monitor/app/tools/spanner_tool.py`, `Pilot/risk_platform/api/db.py`, `Pilot/risk_platform/dataflow/transforms/containment.py`, `Pilot/risk_platform/reporting/daily_report.py`.
- Replace with: Postgres tables + indexes + migrations.

3. Historical analytics/audit data
- Current: BigQuery in `cc_txn_monitor/app/tools/bigquery_tool.py`, `app/observability/llm_audit.py`, seed scripts.
- Replace with: Postgres tables + SQL views/materialized views for velocity and averages.

4. Object storage / immutable audit artifacts
- Current: Cloud Storage writes in `Pilot/risk_platform/dataflow/pipeline.py` and reporting job.
- Replace with: MinIO bucket for incidents/reports; retention/immutability simulated by policy + append-only naming conventions.

5. Stream processing runtime
- Current: Beam pipeline configured for Dataflow + Pub/Sub.
- Replace with: Beam DirectRunner with Kafka source/sink first; keep Dataflow-specific deployment path optional.

6. LLM provider
- Current: Vertex AI in `cc_txn_monitor/app/agents/risk_scorer.py`, `app/agents/explainer.py`, `Pilot/risk_platform/dataflow/transforms/llm_scorer.py`.
- Plan: keep optional in phase 1; add provider toggle so local runs can use fallback/template behavior.

7. GCP observability
- Current: Cloud Logging/Monitoring/Trace in `cc_txn_monitor/app/observability/sensors.py`.
- Replace with: OpenTelemetry exporter + Prometheus/Grafana + structured local logs.

## Implementation todos
1. Baseline and dependency freeze
- Confirm current run/test baseline for both systems.
- Capture env vars and startup order.

2. Introduce provider abstraction layer
- Add interfaces/adapters for messaging, SQL store, object store, metrics/audit.
- Keep existing GCP adapters while adding local adapters.

3. Build local infrastructure stack
- Create Docker Compose services: Postgres, Kafka/Redpanda, MinIO, optional UI/monitoring.
- Define bootstrap scripts for topics, buckets, DB schema, seed data.

4. Migrate Spanner schemas and DAL to Postgres
- Convert `Cards`, `Alerts`, `drift_incidents`, `containment_log`, `goal_revision_events` to Postgres DDL.
- Replace Spanner-specific commit timestamp logic and batch APIs with SQLAlchemy/psycopg patterns.

5. Migrate Pub/Sub flows to Kafka
- `alerts-output` publishing in `cc_txn_monitor`.
- ATS emission and containment receiver in `cc_txn_monitor`.
- Pilot containment publish path and ingestion path.

6. Keep Beam, swap transport/runtime
- Update Beam pipeline IO from Pub/Sub to Kafka.
- Run with DirectRunner for local E2E.

7. Migrate BigQuery analytics to Postgres
- Rework velocity/history/avg-amount queries to Postgres SQL.
- Move LLM audit table writes from BigQuery to Postgres (or local analytics DB schema).

8. Replace Cloud Storage + Scheduler
- Write incidents/reports to MinIO.
- Run reporting via local scheduler/cron.

9. Configure local observability
- Keep existing structured logs; route metrics/traces to local stack where possible.

10. Local runbook and verification
- Document one-command bootstrap and service health checks.
- Add/adjust tests for adapters and end-to-end local flow.

## Execution order and dependencies
- Must do (2) before (4), (5), (8), (9).
- Must do (3) before running local integration tests for (4)-(8).
- (6) depends on (5) messaging contract.
- (10) depends on all migration steps.

## Local target architecture (phase-1)
- `cc_txn_monitor` FastAPI local
- `Pilot/risk_platform/api` local
- Beam pipeline local (DirectRunner + Kafka I/O)
- Postgres for operational + analytics tables
- Kafka for ATS/containment/alerts event bus
- MinIO for incidents/reports artifacts
- Vertex AI optional (feature flag off by default in local profile)

## Risks/notes
- Beam Kafka IO package compatibility must match current Beam version.
- Spanner-to-Postgres type/PK differences require careful migration for composite keys and timestamps.
- Some current code uses broad non-fatal fallbacks; migration must preserve visible error signaling and avoid silent data loss.
