"""
observability/sensors.py
─────────────────────────────────────────────────────────────────────────────
Central hub for all diagnostic sensors in the CC Transaction Monitor agent
pipeline. Provides:

  • emit_agent_event()   — structured JSON log → Cloud Logging (per-agent sensor)
  • emit_metric()        — custom metric → Cloud Monitoring
  • record_handoff()     — handoff-specific structured event with routing context
  • get_tracer()         — OpenTelemetry tracer wired to Cloud Trace

Design principles
  • Zero-crash guarantee: every function wraps its own body in try/except so that
    an observability failure can NEVER break the agent pipeline.
  • Lazy imports: GCP client libraries are imported on first use, not at module
    load, so local dev without credentials still works.
  • Consistent schema: every event emitted shares the same top-level fields so
    Cloud Logging dashboards / BigQuery log sinks can parse them uniformly.

GCP wiring (automatic when running on Cloud Run):
  • Cloud Logging  : default credentials picked up by google-cloud-logging
  • Cloud Monitoring: google-cloud-monitoring custom metrics
  • Cloud Trace    : opentelemetry-exporter-gcp-trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

_stdlib_logger = logging.getLogger(__name__)

# ── Lazy GCP client singletons ─────────────────────────────────────────────

_logging_client = None
_monitoring_client = None
_project: str = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")


def _get_logging_client():
    global _logging_client
    if _logging_client is None:
        try:
            import google.cloud.logging as gcl
            _logging_client = gcl.Client(project=_project)
        except Exception as exc:
            _stdlib_logger.debug("Cloud Logging client unavailable: %s", exc)
    return _logging_client


def _get_monitoring_client():
    global _monitoring_client
    if _monitoring_client is None:
        try:
            from google.cloud import monitoring_v3
            _monitoring_client = monitoring_v3.MetricServiceClient()
        except Exception as exc:
            _stdlib_logger.debug("Cloud Monitoring client unavailable: %s", exc)
    return _monitoring_client


# ── Core sensor: structured event emitter ─────────────────────────────────

def emit_agent_event(
    event: str,
    agent: str,
    transaction_id: str,
    severity: str = "INFO",
    **fields: Any,
) -> None:
    """
    Emit one structured diagnostic event from an agent node.

    Args:
        event:          Machine-readable event name  e.g. "supervisor_handoff"
        agent:          Agent node name              e.g. "supervisor"
        transaction_id: The transaction being processed
        severity:       Cloud Logging severity       "DEBUG"|"INFO"|"WARNING"|"ERROR"|"CRITICAL"
        **fields:       Any additional key-value context to include
    """
    try:
        payload = {
            "event": event,
            "agent": agent,
            "transaction_id": transaction_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "trace_id": _current_trace_id(),
            **fields,
        }

        # Always echo to stdlib logger for local dev visibility
        _stdlib_logger.log(
            _sev_to_level(severity),
            "[SENSOR][%s] %s | txn=%s | %s",
            agent, event, transaction_id,
            json.dumps({k: v for k, v in fields.items() if k != "timestamp"}, default=str),
        )

        cl = _get_logging_client()
        if cl:
            cl.logger(f"agent.{agent}").log_struct(payload, severity=severity)

    except Exception as exc:
        _stdlib_logger.debug("emit_agent_event failed (non-fatal): %s", exc)


# ── Handoff sensor ─────────────────────────────────────────────────────────

def record_handoff(
    from_agent: str,
    to_agent: str,
    transaction_id: str,
    risk_score: float,
    escalation: str,
    reason: str = "",
    **extra: Any,
) -> None:
    """
    Record an explicit agent-to-agent handoff transition.
    Creates a dedicated 'agent_handoff' log category to make handoff
    analysis easy to filter in Cloud Logging.
    """
    emit_agent_event(
        event="agent_handoff",
        agent=from_agent,
        transaction_id=transaction_id,
        severity="INFO",
        from_agent=from_agent,
        to_agent=to_agent,
        risk_score=risk_score,
        escalation=escalation,
        reason=reason,
        **extra,
    )


# ── Custom metric emitter ──────────────────────────────────────────────────

def emit_metric(
    metric_name: str,
    value: float,
    labels: Optional[dict[str, str]] = None,
    metric_kind: str = "GAUGE",
) -> None:
    """
    Write a custom metric data point to Cloud Monitoring.

    Metric will appear under:
      custom.googleapis.com/cc_monitor/<metric_name>

    Args:
        metric_name: Short name, e.g. "risk_score", "alert_rate", "llm_latency_ms"
        value:       Numeric value
        labels:      Optional string label dict, e.g. {"agent": "risk_scorer"}
        metric_kind: "GAUGE" (point-in-time) or "CUMULATIVE" (counter)
    """
    try:
        client = _get_monitoring_client()
        if not client:
            return

        from google.cloud import monitoring_v3
        from google.protobuf import timestamp_pb2

        series = monitoring_v3.TimeSeries()
        series.metric.type = f"custom.googleapis.com/cc_monitor/{metric_name}"
        series.resource.type = "global"

        if labels:
            for k, v in labels.items():
                series.metric.labels[k] = str(v)

        now = time.time()
        seconds = int(now)
        nanos = int((now - seconds) * 1e9)

        interval = monitoring_v3.TimeInterval(
            end_time={"seconds": seconds, "nanos": nanos}
        )
        point = monitoring_v3.Point(
            interval=interval,
            value=monitoring_v3.TypedValue(double_value=value),
        )
        series.points.append(point)

        project_name = f"projects/{_project}"
        client.create_time_series(name=project_name, time_series=[series])

    except Exception as exc:
        _stdlib_logger.debug("emit_metric failed (non-fatal): %s", exc)


# ── OpenTelemetry tracer ───────────────────────────────────────────────────

_tracer = None


def get_tracer():
    """
    Return an OpenTelemetry tracer wired to Cloud Trace.
    Falls back to a no-op tracer if GCP exporter is not installed.
    """
    global _tracer
    if _tracer is not None:
        return _tracer

    try:
        from opentelemetry import trace as otel_trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider()
        provider.add_span_processor(
            BatchSpanProcessor(CloudTraceSpanExporter(project_id=_project))
        )
        otel_trace.set_tracer_provider(provider)
        _tracer = otel_trace.get_tracer("cc-monitor-agents")
        _stdlib_logger.info("Cloud Trace exporter initialised")
    except Exception as exc:
        _stdlib_logger.debug("Cloud Trace unavailable, using no-op tracer: %s", exc)
        try:
            from opentelemetry import trace as otel_trace
            _tracer = otel_trace.get_tracer("cc-monitor-agents")
        except Exception:
            _tracer = _NoOpTracer()

    return _tracer


class _NoOpTracer:
    """Fallback tracer that does nothing — prevents import errors in bare envs."""
    def start_as_current_span(self, name, **kwargs):
        return _NoOpSpan()


class _NoOpSpan:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def set_attribute(self, *args): pass
    def record_exception(self, *args): pass
    def set_status(self, *args): pass


# ── Helpers ────────────────────────────────────────────────────────────────

def _current_trace_id() -> str:
    """Extract current OpenTelemetry trace ID if available, else generate one."""
    try:
        from opentelemetry import trace
        span = trace.get_current_span()
        ctx = span.get_span_context()
        if ctx.is_valid:
            return format(ctx.trace_id, "032x")
    except Exception:
        pass
    return str(uuid.uuid4()).replace("-", "")


def _sev_to_level(severity: str) -> int:
    return {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }.get(severity.upper(), logging.INFO)


def hash_content(content: str) -> str:
    """SHA-256 hash of a string — used for prompt deduplication in audit logs."""
    return hashlib.sha256(content.encode()).hexdigest()[:16]
