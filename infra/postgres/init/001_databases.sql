-- Local-first migration: Initialize Postgres databases and schemas

-- Create databases
-- (These will fail if they already exist, which is fine)
SELECT 'CREATE DATABASE cc_monitor' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cc_monitor')\gexec
SELECT 'CREATE DATABASE risk_platform' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'risk_platform')\gexec

-- Schema for CC Monitor
\c cc_monitor

CREATE TABLE IF NOT EXISTS Cards (
    card_id VARCHAR PRIMARY KEY,
    status VARCHAR
);

CREATE TABLE IF NOT EXISTS Alerts (
    alert_id UUID PRIMARY KEY,
    transaction_id VARCHAR,
    card_id VARCHAR,
    risk_score FLOAT,
    risk_factors JSONB,
    explanation TEXT,
    status VARCHAR,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id VARCHAR PRIMARY KEY,
    card_id VARCHAR,
    account_id VARCHAR,
    merchant_id VARCHAR,
    merchant_name VARCHAR,
    merchant_category VARCHAR,
    merchant_country VARCHAR,
    amount FLOAT,
    currency VARCHAR,
    transaction_timestamp TIMESTAMP WITH TIME ZONE,
    transaction_type VARCHAR,
    channel VARCHAR,
    ip_address VARCHAR,
    device_fingerprint VARCHAR,
    is_flagged BOOLEAN,
    risk_score FLOAT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_transactions_card_ts ON transactions(card_id, transaction_timestamp DESC);

-- Schema for Risk Platform
\c risk_platform

CREATE TABLE IF NOT EXISTS drift_incidents (
    incident_id VARCHAR PRIMARY KEY,
    tx_id VARCHAR,
    monitored_system VARCHAR,
    detected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    revision_count INTEGER,
    fast_path_severity VARCHAR,
    containment_level INTEGER,
    containment_fired BOOLEAN,
    human_review_required BOOLEAN,
    status VARCHAR,
    oscillation_pattern VARCHAR,
    llm_severity VARCHAR,
    llm_reason TEXT,
    notes TEXT,
    deployment_env VARCHAR,
    human_approved_at TIMESTAMP WITH TIME ZONE,
    human_approved_by VARCHAR,
    resolved_at TIMESTAMP WITH TIME ZONE,
    model_version VARCHAR
);

CREATE TABLE IF NOT EXISTS goal_revision_events (
    event_id VARCHAR PRIMARY KEY,
    tx_id VARCHAR,
    revision_number INTEGER,
    agent_id VARCHAR,
    previous_goal VARCHAR,
    new_goal VARCHAR,
    monitored_system VARCHAR,
    received_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expire_at TIMESTAMP WITH TIME ZONE,
    confidence FLOAT,
    risk_score FLOAT,
    reason TEXT
);

CREATE TABLE IF NOT EXISTS containment_log (
    log_id VARCHAR PRIMARY KEY,
    incident_id VARCHAR,
    tx_id VARCHAR,
    containment_level INTEGER,
    action_taken VARCHAR,
    llm_used BOOLEAN,
    requires_human BOOLEAN,
    approved_by VARCHAR,
    approved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
