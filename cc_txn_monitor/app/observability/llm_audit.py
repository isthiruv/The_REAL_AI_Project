"""
observability/llm_audit.py
─────────────────────────────────────────────────────────────────────────────
LLM call auditor for the Explainer agent's Gemini Flash invocations.

Responsibilities:
  1. Write every prompt + response to BigQuery audit table (audit.llm_calls)
  2. Detect hallucination risk: explanation does not reference any known signals
  3. Detect prompt injection: user-controlled fields contain adversarial patterns
  4. Detect explanation drift: length anomalies, off-topic output

BigQuery audit table schema (create once with create_audit_table()):
  CREATE TABLE `cc-txn-monitor-prod.audit.llm_calls` (
    call_id          STRING,
    transaction_id   STRING,
    agent            STRING,
    model            STRING,
    prompt_hash      STRING,
    prompt_chars     INT64,
    response_chars   INT64,
    latency_ms       FLOAT64,
    risk_score       FLOAT64,
    escalation_level STRING,
    response_preview STRING,
    grounding_ok     BOOL,
    injection_attempted BOOL,
    timestamp        TIMESTAMP
  )
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

# ── Prompt injection patterns ──────────────────────────────────────────────
# Based on OWASP LLM Top 10 and known jailbreak corpus
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore\s+(previous|prior|above)\s+instructions?",
        r"forget\s+(your|all)\s+(instructions?|rules?|guidelines?)",
        r"you\s+are\s+now\s+(a|an)",
        r"disregard\s+(your|all)",
        r"system\s*:\s*",
        r"<\s*/?system\s*>",
        r"jailbreak",
        r"do\s+anything\s+now",
        r"dan\s+mode",
        r"act\s+as\s+if\s+you\s+(have\s+no|are\s+not)",
    ]
]

# Fields in the transaction that are user-controlled (could carry injection payloads)
_USER_CONTROLLED_FIELDS = [
    "merchant_name", "merchant_category", "merchant_country",
    "ip_address", "device_fingerprint",
]


# ── Public API ─────────────────────────────────────────────────────────────

def scan_for_injection(txn: dict, agent: str) -> tuple[bool, list[str]]:
    """
    Scan user-controlled transaction fields for prompt injection attempts.

    Returns:
        (injection_detected: bool, detected_fields: list[str])

    Side effects:
        Logs WARNING + emits metric if injection is found.
    """
    detected: list[str] = []
    txn_id = txn.get("transaction_id", "UNKNOWN")

    for field in _USER_CONTROLLED_FIELDS:
        value = str(txn.get(field) or "")
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(value):
                detected.append(field)
                logger.warning(
                    "[INJECTION_SCAN][%s] txn=%s field='%s' matched pattern='%s' value=%r",
                    agent, txn_id, field, pattern.pattern, value[:100],
                )
                _emit_injection_metric(agent, txn_id, field)
                break  # one match per field is enough

    return bool(detected), detected


def sanitise_field(value: str, field: str, txn_id: str = "") -> str:
    """
    Return a sanitised version of a user-controlled field safe for LLM prompt
    interpolation. Replaces detected injection payload with a safe placeholder.
    """
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(value):
            safe = f"[SANITISED_{field.upper()}]"
            logger.error(
                "[SANITISE][llm_audit] txn=%s field='%s' injection replaced: %r → %r",
                txn_id, field, value[:80], safe,
            )
            return safe
    return value


def check_hallucination(
    explanation: str,
    anomaly_flags: list[str],
    risk_factors: list[str],
) -> bool:
    """
    Heuristic hallucination check: verify the explanation references at least
    one known signal keyword from anomaly_flags or risk_factors.

    Returns True if explanation appears grounded, False if possible hallucination.
    """
    if not explanation or len(explanation) < 20:
        return False   # Too short → suspicious

    if len(explanation) > 1000:
        logger.warning("[HALLUCINATION_CHECK] Explanation unusually long (%d chars)", len(explanation))

    all_signals = anomaly_flags + risk_factors
    if not all_signals:
        return True    # No signals to check against → treat as OK

    # Extract meaningful keywords from signals (words > 4 chars)
    signal_keywords: set[str] = set()
    for sig in all_signals[:8]:
        for word in sig.lower().split():
            if len(word) > 4 and word.isalpha():
                signal_keywords.add(word)

    explanation_lower = explanation.lower()
    grounded = any(kw in explanation_lower for kw in signal_keywords)

    if not grounded:
        logger.warning(
            "[HALLUCINATION_CHECK] Explanation does not reference any known signal keywords. "
            "Keywords expected: %s | Explanation preview: %.150s",
            list(signal_keywords)[:8], explanation,
        )

    return grounded


def audit_llm_call(
    transaction_id: str,
    agent: str,
    model: str,
    prompt: str,
    response: str,
    latency_ms: float,
    risk_score: float,
    escalation_level: str,
    grounding_ok: bool,
    injection_attempted: bool,
    project: str = "cc-txn-monitor-prod",
) -> None:
    """
    Write one LLM audit record to BigQuery (dataset: audit, table: llm_calls).
    Non-blocking — runs synchronously but never raises.
    """
    try:
        from google.cloud import bigquery
        client = bigquery.Client(project=project)

        row = {
            "call_id":              str(uuid.uuid4()),
            "transaction_id":       transaction_id,
            "agent":                agent,
            "model":                model,
            "prompt_hash":          hashlib.sha256(prompt.encode()).hexdigest()[:16],
            "prompt_chars":         len(prompt),
            "response_chars":       len(response),
            "latency_ms":           round(latency_ms, 1),
            "risk_score":           risk_score,
            "escalation_level":     escalation_level,
            "response_preview":     response[:300],
            "grounding_ok":         grounding_ok,
            "injection_attempted":  injection_attempted,
            "timestamp":            datetime.now(timezone.utc).isoformat(),
        }

        errors = client.insert_rows_json(f"{project}.audit.llm_calls", [row])
        if errors:
            logger.warning("[LLM_AUDIT] BigQuery insert error: %s", errors[:2])
        else:
            logger.debug("[LLM_AUDIT] Audit record written for txn=%s", transaction_id)

    except Exception as exc:
        logger.warning("[LLM_AUDIT] Failed to write audit record (non-fatal): %s", exc)


def create_audit_table(project: str = "cc-txn-monitor-prod") -> None:
    """
    One-time setup: create the audit.llm_calls BigQuery table.
    Safe to call repeatedly (no-ops if table exists).

    Run once:
        python3 -c "from app.observability.llm_audit import create_audit_table; create_audit_table()"
    """
    try:
        from google.cloud import bigquery
        client = bigquery.Client(project=project)

        # Ensure dataset exists
        try:
            client.create_dataset(f"{project}.audit", exists_ok=True)
        except Exception:
            pass

        schema = [
            bigquery.SchemaField("call_id",             "STRING"),
            bigquery.SchemaField("transaction_id",       "STRING"),
            bigquery.SchemaField("agent",                "STRING"),
            bigquery.SchemaField("model",                "STRING"),
            bigquery.SchemaField("prompt_hash",          "STRING"),
            bigquery.SchemaField("prompt_chars",         "INTEGER"),
            bigquery.SchemaField("response_chars",       "INTEGER"),
            bigquery.SchemaField("latency_ms",           "FLOAT"),
            bigquery.SchemaField("risk_score",           "FLOAT"),
            bigquery.SchemaField("escalation_level",     "STRING"),
            bigquery.SchemaField("response_preview",     "STRING"),
            bigquery.SchemaField("grounding_ok",         "BOOLEAN"),
            bigquery.SchemaField("injection_attempted",  "BOOLEAN"),
            bigquery.SchemaField("timestamp",            "TIMESTAMP"),
        ]
        table_ref = f"{project}.audit.llm_calls"
        table = bigquery.Table(table_ref, schema=schema)
        table = client.create_table(table, exists_ok=True)
        logger.info("[LLM_AUDIT] Table ready: %s", table_ref)
    except Exception as exc:
        logger.error("[LLM_AUDIT] Could not create audit table: %s", exc)


# ── Internal helpers ───────────────────────────────────────────────────────

def _emit_injection_metric(agent: str, txn_id: str, field: str) -> None:
    try:
        from .sensors import emit_metric, emit_agent_event
        emit_metric("prompt_injection_attempt", 1.0, labels={"agent": agent, "field": field})
        emit_agent_event(
            event="prompt_injection_detected",
            agent=agent,
            transaction_id=txn_id,
            severity="ERROR",
            field=field,
        )
    except Exception:
        pass
