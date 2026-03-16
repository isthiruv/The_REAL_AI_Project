-- ─────────────────────────────────────────────────────────────────────────────
-- Pilot Risk Platform — Spanner DDL
-- Instance:  pilot-instance
-- Database:  risk-platform-db
--
-- Run with:
--   gcloud spanner databases ddl update risk-platform-db \
--     --instance=pilot-instance \
--     --ddl-file=audit_tables.sql \
--     --project=realai-goaldrift-pilot
-- ─────────────────────────────────────────────────────────────────────────────

-- ── 1. drift_incidents ───────────────────────────────────────────────────────
CREATE TABLE drift_incidents (
  incident_id         STRING(36)    NOT NULL,
  tx_id               STRING(64)    NOT NULL,
  monitored_system    STRING(64)    NOT NULL,
  detected_at         TIMESTAMP     NOT NULL  OPTIONS (allow_commit_timestamp=true),
  revision_count      INT64         NOT NULL,
  oscillation_pattern STRING(128),
  fast_path_severity  STRING(16)    NOT NULL,
  llm_severity        STRING(16),
  llm_reason          STRING(2048),
  llm_prompt_hash     STRING(16),
  containment_level   INT64         NOT NULL,
  containment_fired   BOOL          NOT NULL,
  human_review_required BOOL        NOT NULL,
  human_approved_at   TIMESTAMP,
  human_approved_by   STRING(64),
  status              STRING(32)    NOT NULL,
  resolved_at         TIMESTAMP,
  notes               STRING(1024),
  model_version       STRING(32),
  deployment_env      STRING(16)
) PRIMARY KEY (incident_id);

CREATE INDEX drift_incidents_by_tx
  ON drift_incidents (tx_id, detected_at DESC);

CREATE INDEX drift_incidents_by_status
  ON drift_incidents (status, detected_at DESC);


-- ── 2. containment_log ───────────────────────────────────────────────────────
CREATE TABLE containment_log (
  log_id              STRING(36)    NOT NULL,
  incident_id         STRING(36)    NOT NULL,
  tx_id               STRING(64)    NOT NULL,
  card_id             STRING(64),
  device_fingerprint  STRING(128),
  containment_level   INT64         NOT NULL,
  action_taken        STRING(128)   NOT NULL,
  forced_goal         STRING(64),
  callback_topic      STRING(128),
  callback_status     STRING(32),
  callback_latency_ms FLOAT64,
  llm_used            BOOL          NOT NULL,
  llm_prompt          STRING(MAX),
  llm_response        STRING(MAX),
  requires_human      BOOL          NOT NULL,
  approved_by         STRING(64),
  approved_at         TIMESTAMP,
  created_at          TIMESTAMP     NOT NULL  OPTIONS (allow_commit_timestamp=true)
) PRIMARY KEY (log_id);

CREATE INDEX containment_log_by_incident
  ON containment_log (incident_id, created_at DESC);


-- ── 3. goal_revision_events ──────────────────────────────────────────────────
CREATE TABLE goal_revision_events (
  event_id            STRING(36)    NOT NULL,
  tx_id               STRING(64)    NOT NULL,
  agent_id            STRING(64)    NOT NULL,
  previous_goal       STRING(64)    NOT NULL,
  new_goal            STRING(64)    NOT NULL,
  reason              STRING(1024),
  confidence          FLOAT64,
  evidence_hash       STRING(16),
  revision_number     INT64         NOT NULL,
  risk_score          FLOAT64,
  escalation_level    STRING(16),
  monitored_system    STRING(64)    NOT NULL,
  model_version       STRING(32),
  received_at         TIMESTAMP     NOT NULL  OPTIONS (allow_commit_timestamp=true),
  expire_at           TIMESTAMP     NOT NULL
) PRIMARY KEY (tx_id, revision_number);

CREATE INDEX goal_revisions_by_event
  ON goal_revision_events (event_id);

CREATE INDEX goal_revisions_recent
  ON goal_revision_events (received_at DESC);
