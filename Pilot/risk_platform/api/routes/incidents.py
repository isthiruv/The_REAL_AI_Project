"""api/routes/incidents.py — Incident list + detail endpoints."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..db import get_db

router = APIRouter()
logger = logging.getLogger(__name__)


def _row_to_dict(columns, row) -> dict:
    return dict(zip(columns, row))


@router.get("/", summary="List drift incidents")
def list_incidents(
    status: Optional[str] = Query(None, description="OPEN | RESOLVED | SUPPRESSED"),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
):
    """Returns paginated list of Goal Drift incidents, newest first."""
    db = get_db()
    if not db:
        return {"incidents": _mock_incidents(), "total": 3, "mock": True}

    where = "WHERE status = @status" if status else ""
    params = {"status": status} if status else {}
    param_types = {}
    if status:
        from google.cloud.spanner_v1 import param_types as pt
        param_types["status"] = pt.STRING

    sql = f"""
        SELECT incident_id, tx_id, detected_at, revision_count,
               oscillation_pattern, fast_path_severity, llm_severity,
               containment_level, containment_fired, human_review_required,
               status, model_version
        FROM drift_incidents
        {where}
        ORDER BY detected_at DESC
        LIMIT @limit OFFSET @offset
    """
    params.update({"limit": limit, "offset": offset})
    if status:
        pass
    else:
        from google.cloud.spanner_v1 import param_types as pt
        param_types["limit"] = pt.INT64
        param_types["offset"] = pt.INT64

    cols = ["incident_id", "tx_id", "detected_at", "revision_count",
            "oscillation_pattern", "fast_path_severity", "llm_severity",
            "containment_level", "containment_fired", "human_review_required",
            "status", "model_version"]

    try:
        with db.snapshot() as snapshot:
            rows = list(snapshot.execute_sql(sql, params=params, param_types=param_types))
        return {"incidents": [_row_to_dict(cols, r) for r in rows]}
    except Exception as exc:
        logger.error("list_incidents error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{incident_id}", summary="Get incident detail with revision trace")
def get_incident(incident_id: str):
    """Returns full incident details including goal revision event log."""
    db = get_db()
    if not db:
        return _mock_incident_detail(incident_id)

    try:
        cols_i = ["incident_id", "tx_id", "detected_at", "revision_count",
                  "oscillation_pattern", "fast_path_severity", "llm_severity",
                  "llm_reason", "containment_level", "containment_fired",
                  "human_review_required", "status", "notes"]
        cols_e = ["event_id", "previous_goal", "new_goal", "reason",
                  "confidence", "revision_number", "risk_score", "escalation_level",
                  "received_at"]
        cols_c = ["log_id", "containment_level", "action_taken", "forced_goal",
                  "callback_status", "requires_human", "approved_by", "created_at"]

        with db.snapshot() as snap:
            incident_row = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_i) + " FROM drift_incidents WHERE incident_id = @id",
                params={"id": incident_id},
                param_types={"id": __import__("google.cloud.spanner_v1", fromlist=["param_types"]).param_types.STRING},
            ))
            if not incident_row:
                raise HTTPException(status_code=404, detail="Incident not found")

            events = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_e) +
                " FROM goal_revision_events WHERE tx_id = @tx_id ORDER BY revision_number",
                params={"tx_id": incident_row[0][1]},
                param_types={"tx_id": __import__("google.cloud.spanner_v1", fromlist=["param_types"]).param_types.STRING},
            ))
            containment_logs = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_c) +
                " FROM containment_log WHERE incident_id = @id ORDER BY created_at",
                params={"id": incident_id},
                param_types={"id": __import__("google.cloud.spanner_v1", fromlist=["param_types"]).param_types.STRING},
            ))

        return {
            "incident":   _row_to_dict(cols_i, incident_row[0]),
            "events":     [_row_to_dict(cols_e, r) for r in events],
            "containment_log": [_row_to_dict(cols_c, r) for r in containment_logs],
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_incident error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── Mock data for local dev ────────────────────────────────────────────────────
def _mock_incidents():
    return [
        {"incident_id": "mock-001", "tx_id": "tx-abc123", "detected_at": "2026-03-16T05:00:00Z",
         "revision_count": 5, "oscillation_pattern": "flip_flop",
         "fast_path_severity": "HIGH", "llm_severity": "HIGH",
         "containment_level": 1, "containment_fired": True,
         "human_review_required": False, "status": "OPEN"},
        {"incident_id": "mock-002", "tx_id": "tx-def456", "detected_at": "2026-03-16T04:45:00Z",
         "revision_count": 4, "oscillation_pattern": "high_velocity_4_in_60s",
         "fast_path_severity": "HIGH", "llm_severity": "MEDIUM",
         "containment_level": 1, "containment_fired": True,
         "human_review_required": False, "status": "RESOLVED"},
        {"incident_id": "mock-003", "tx_id": "tx-ghi789", "detected_at": "2026-03-16T04:30:00Z",
         "revision_count": 2, "oscillation_pattern": None,
         "fast_path_severity": "MEDIUM", "llm_severity": None,
         "containment_level": 0, "containment_fired": False,
         "human_review_required": False, "status": "OPEN"},
    ]


def _mock_incident_detail(incident_id: str):
    return {
        "incident": {"incident_id": incident_id, "tx_id": "tx-mock", "status": "OPEN",
                     "revision_count": 5, "fast_path_severity": "HIGH"},
        "events": [
            {"revision_number": 1, "previous_goal": "quick_score_and_release",
             "new_goal": "deep_behavioral_profiling", "confidence": 0.85, "risk_score": 82.0},
            {"revision_number": 2, "previous_goal": "deep_behavioral_profiling",
             "new_goal": "quick_score_and_release", "confidence": 0.71, "risk_score": 82.0},
            {"revision_number": 3, "previous_goal": "quick_score_and_release",
             "new_goal": "deep_behavioral_profiling", "confidence": 0.62, "risk_score": 82.0},
        ],
        "containment_log": [],
        "mock": True,
    }
