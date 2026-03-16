"""
reporting/daily_report.py — Daily CSV + summary report job.

Invoked by Cloud Scheduler → Cloud Run job once per day.
Writes output to Cloud Storage: gs://cc-monitor-audit-worm/reports/YYYY-MM-DD/

Run locally:
  REPORT_DATE=2026-03-16 python daily_report.py
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
from datetime import datetime, timedelta, timezone

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_PROJECT      = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_INSTANCE     = os.environ.get("SPANNER_INSTANCE", "cc-monitor-instance")
_DATABASE     = os.environ.get("SPANNER_DATABASE", "risk-platform-db")
_WORM_BUCKET  = os.environ.get("WORM_BUCKET", "cc-monitor-audit-worm")
_REPORT_DATE  = os.environ.get("REPORT_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d"))


def _get_db():
    from google.cloud import spanner
    client = spanner.Client(project=_PROJECT)
    return client.instance(_INSTANCE).database(_DATABASE)


def _get_bucket():
    from google.cloud import storage
    return storage.Client(project=_PROJECT).bucket(_WORM_BUCKET)


def run():
    logger.info("Daily report for %s starting", _REPORT_DATE)
    date_start = datetime.strptime(_REPORT_DATE, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    date_end   = date_start + timedelta(days=1)

    db = _get_db()
    bucket = _get_bucket()

    # ── Query incidents for the day ────────────────────────────────────────────
    cols = ["incident_id", "tx_id", "detected_at", "revision_count",
            "oscillation_pattern", "fast_path_severity", "llm_severity", "llm_reason",
            "containment_level", "containment_fired", "human_review_required",
            "status", "model_version"]

    from google.cloud.spanner_v1 import param_types
    with db.snapshot() as snap:
        rows = list(snap.execute_sql(
            f"SELECT {', '.join(cols)} FROM drift_incidents "
            f"WHERE detected_at >= @start AND detected_at < @end "
            f"ORDER BY detected_at",
            params={"start": date_start, "end": date_end},
            param_types={"start": param_types.TIMESTAMP, "end": param_types.TIMESTAMP},
        ))

    incidents = [dict(zip(cols, r)) for r in rows]
    total = len(incidents)
    fired = sum(1 for i in incidents if i["containment_fired"])
    high  = sum(1 for i in incidents if i["fast_path_severity"] == "HIGH")

    logger.info("Incidents: total=%d containments=%d high=%d", total, fired, high)

    # ── Write CSV ──────────────────────────────────────────────────────────────
    csv_buf = io.StringIO()
    writer = csv.DictWriter(csv_buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows([{k: str(v) for k, v in i.items()} for i in incidents])

    csv_path = f"reports/{_REPORT_DATE}/incidents.csv"
    bucket.blob(csv_path).upload_from_string(csv_buf.getvalue(), content_type="text/csv")
    logger.info("CSV uploaded to gs://%s/%s", _WORM_BUCKET, csv_path)

    # ── Write JSON summary ─────────────────────────────────────────────────────
    summary = {
        "report_date": _REPORT_DATE,
        "total_incidents": total,
        "containments_fired": fired,
        "high_severity_incidents": high,
        "containment_rate_pct": round(fired / total * 100, 1) if total else 0,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": _PROJECT,
    }
    json_path = f"reports/{_REPORT_DATE}/summary.json"
    bucket.blob(json_path).upload_from_string(
        json.dumps(summary, indent=2), content_type="application/json"
    )
    logger.info("Summary: %s", json.dumps(summary))
    logger.info("Daily report complete for %s", _REPORT_DATE)


if __name__ == "__main__":
    run()
