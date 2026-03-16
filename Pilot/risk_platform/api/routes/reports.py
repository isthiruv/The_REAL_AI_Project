"""api/routes/reports.py — Risk posture metrics and CSV/PDF report endpoints."""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..db import get_db

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/summary", summary="Daily risk posture summary")
def risk_summary():
    """Returns today's goal drift metrics: incident count, containment rate, severity breakdown."""
    db = get_db()
    if not db:
        return _mock_summary()

    try:
        with db.snapshot() as snap:
            rows = list(snap.execute_sql("""
                SELECT
                  COUNT(*)                                                   AS total_incidents,
                  COUNTIF(containment_fired)                                 AS containments_fired,
                  COUNTIF(human_review_required)                             AS human_reviews,
                  COUNTIF(fast_path_severity = 'HIGH')                      AS high_severity,
                  COUNTIF(fast_path_severity = 'MEDIUM')                    AS medium_severity,
                  COUNTIF(status = 'OPEN')                                  AS open_incidents,
                  AVG(CAST(revision_count AS FLOAT64))                      AS avg_revisions,
                  MAX(revision_count)                                        AS max_revisions
                FROM drift_incidents
                WHERE detected_at >= TIMESTAMP_TRUNC(CURRENT_TIMESTAMP(), DAY)
            """))

        cols = ["total_incidents", "containments_fired", "human_reviews",
                "high_severity", "medium_severity", "open_incidents",
                "avg_revisions", "max_revisions"]
        return dict(zip(cols, rows[0])) if rows else _mock_summary()

    except Exception as exc:
        logger.error("risk_summary error: %s", exc)
        return _mock_summary()


@router.get("/trend", summary="Hourly incident trend for the last 24 hours")
def incident_trend():
    """Returns hourly resolution of drift incidents for sparkline charts."""
    db = get_db()
    if not db:
        return {"trend": _mock_trend()}

    try:
        with db.snapshot() as snap:
            rows = list(snap.execute_sql("""
                SELECT
                  TIMESTAMP_TRUNC(detected_at, HOUR) AS hour,
                  COUNT(*)                            AS count,
                  COUNTIF(containment_fired)          AS containments
                FROM drift_incidents
                WHERE detected_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
                GROUP BY hour
                ORDER BY hour
            """))
        return {"trend": [{"hour": str(r[0]), "count": r[1], "containments": r[2]} for r in rows]}
    except Exception as exc:
        logger.error("incident_trend error: %s", exc)
        return {"trend": _mock_trend()}


@router.get("/export/csv", summary="Export incidents as CSV")
def export_csv(limit: int = 1000):
    """Download all open incidents as a CSV file."""
    db = get_db()

    rows_data = []
    cols = ["incident_id", "tx_id", "detected_at", "revision_count",
            "oscillation_pattern", "fast_path_severity", "llm_severity",
            "containment_level", "containment_fired", "status"]

    if db:
        try:
            with db.snapshot() as snap:
                rows = list(snap.execute_sql(
                    f"SELECT {', '.join(cols)} FROM drift_incidents "
                    f"ORDER BY detected_at DESC LIMIT @limit",
                    params={"limit": limit},
                    param_types={"limit": __import__(
                        "google.cloud.spanner_v1", fromlist=["param_types"]).param_types.INT64},
                ))
                rows_data = [dict(zip(cols, r)) for r in rows]
        except Exception as exc:
            logger.error("export_csv spanner error: %s", exc)
            rows_data = _mock_incidents_data()
    else:
        rows_data = _mock_incidents_data()

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=cols)
    writer.writeheader()
    writer.writerows([{k: str(v) for k, v in r.items()} for r in rows_data])
    output.seek(0)

    filename = f"goal_drift_incidents_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Mock data ──────────────────────────────────────────────────────────────────
def _mock_summary():
    return {
        "total_incidents": 12, "containments_fired": 8, "human_reviews": 2,
        "high_severity": 6, "medium_severity": 4, "open_incidents": 5,
        "avg_revisions": 3.8, "max_revisions": 9, "mock": True,
    }

def _mock_trend():
    return [{"hour": f"2026-03-16T{h:02d}:00:00Z", "count": max(0, h - 3), "containments": max(0, h - 6)}
            for h in range(24)]

def _mock_incidents_data():
    return [
        {"incident_id": "mock-001", "tx_id": "tx-abc123", "detected_at": "2026-03-16T05:00:00Z",
         "revision_count": 5, "oscillation_pattern": "flip_flop",
         "fast_path_severity": "HIGH", "llm_severity": "HIGH",
         "containment_level": 1, "containment_fired": True, "status": "OPEN"},
    ]
