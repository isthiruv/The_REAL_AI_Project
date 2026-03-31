"""api/routes/reports.py — Risk posture metrics and CSV/PDF report endpoints."""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from providers.factory import get_db_provider

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/summary", summary="Daily risk posture summary")
def risk_summary():
    """Returns today's goal drift metrics: incident count, containment rate, severity breakdown."""
    db = get_db_provider()
    try:
        summary = db.get_summary()
        if not summary:
            return _mock_summary()
        return summary
    except Exception as exc:
        logger.error("risk_summary error: %s", exc)
        return _mock_summary()


@router.get("/trend", summary="Hourly incident trend for the last 24 hours")
def incident_trend():
    """Returns hourly resolution of drift incidents for sparkline charts."""
    db = get_db_provider()
    try:
        trend = db.get_trend()
        if not trend:
            return {"trend": _mock_trend()}
        return {"trend": trend}
    except Exception as exc:
        logger.error("incident_trend error: %s", exc)
        return {"trend": _mock_trend()}


@router.get("/export/csv", summary="Export incidents as CSV")
def export_csv(limit: int = 1000):
    """Download all open incidents as a CSV file."""
    db = get_db_provider()
    cols = ["incident_id", "tx_id", "detected_at", "revision_count",
            "oscillation_pattern", "fast_path_severity", "llm_severity",
            "containment_level", "containment_fired", "status"]
    
    try:
        rows_data = db.get_export_data(limit=limit)
        if not rows_data:
            rows_data = _mock_incidents_data()
    except Exception as exc:
        logger.error("export_csv error: %s", exc)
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
