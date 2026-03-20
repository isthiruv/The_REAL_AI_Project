"""api/routes/incidents.py — Incident list + detail endpoints."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from db import get_db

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
    """Returns paginated list of Goal Drift incidents, newest first.
    Includes llm_reason and notes so the UI can show context without a
    separate detail fetch.
    """
    db = get_db()
    if not db:
        return {"incidents": _mock_incidents(), "total": 3, "mock": True}

    from google.cloud.spanner_v1 import param_types as pt

    where = "WHERE status = @status" if status else ""
    params: dict = {"limit": limit, "offset": offset}
    param_types: dict = {"limit": pt.INT64, "offset": pt.INT64}
    if status:
        params["status"] = status
        param_types["status"] = pt.STRING

    sql = f"""
        SELECT incident_id, tx_id, detected_at, revision_count,
               oscillation_pattern, fast_path_severity, llm_severity,
               llm_reason, containment_level, containment_fired,
               human_review_required, status, model_version, notes
        FROM drift_incidents
        {where}
        ORDER BY detected_at DESC
        LIMIT @limit OFFSET @offset
    """
    cols = ["incident_id", "tx_id", "detected_at", "revision_count",
            "oscillation_pattern", "fast_path_severity", "llm_severity",
            "llm_reason", "containment_level", "containment_fired",
            "human_review_required", "status", "model_version", "notes"]

    try:
        with db.snapshot() as snapshot:
            rows = list(snapshot.execute_sql(sql, params=params, param_types=param_types))
        return {"incidents": [_row_to_dict(cols, r) for r in rows]}
    except Exception as exc:
        logger.error("list_incidents error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{incident_id}", summary="Get incident detail with revision trace")
def get_incident(incident_id: str):
    """Returns full incident details including goal revision event log and
    containment history. Uses a separate snapshot per query to avoid the
    'Cannot re-use single-use snapshot' error in google-cloud-spanner 3.x.
    """
    db = get_db()
    if not db:
        return _mock_incident_detail(incident_id)

    from google.cloud.spanner_v1 import param_types as pt

    cols_i = ["incident_id", "tx_id", "detected_at", "revision_count",
              "oscillation_pattern", "fast_path_severity", "llm_severity",
              "llm_reason", "containment_level", "containment_fired",
              "human_review_required", "status", "notes"]
    cols_e = ["event_id", "previous_goal", "new_goal", "reason",
              "confidence", "revision_number", "risk_score",
              "received_at"]
    cols_c = ["log_id", "containment_level", "action_taken",
              "requires_human", "approved_by", "created_at"]

    try:
        # ── 1. Fetch the incident row ────────────────────────────────────────
        with db.snapshot() as snap:
            incident_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_i) +
                " FROM drift_incidents WHERE incident_id = @id",
                params={"id": incident_id},
                param_types={"id": pt.STRING},
            ))
        if not incident_rows:
            raise HTTPException(status_code=404, detail="Incident not found")

        incident = _row_to_dict(cols_i, incident_rows[0])
        tx_id = incident["tx_id"]

        # ── 2. Fetch goal revision events (separate snapshot) ────────────────
        with db.snapshot() as snap:
            event_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_e) +
                " FROM goal_revision_events"
                " WHERE tx_id = @tx_id ORDER BY revision_number",
                params={"tx_id": tx_id},
                param_types={"tx_id": pt.STRING},
            ))

        # ── 3. Fetch containment log (separate snapshot) ─────────────────────
        with db.snapshot() as snap:
            containment_rows = list(snap.execute_sql(
                "SELECT " + ", ".join(cols_c) +
                " FROM containment_log WHERE incident_id = @id ORDER BY created_at",
                params={"id": incident_id},
                param_types={"id": pt.STRING},
            ))

        return {
            "incident":        incident,
            "events":          [_row_to_dict(cols_e, r) for r in event_rows],
            "containment_log": [_row_to_dict(cols_c, r) for r in containment_rows],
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
         "llm_reason": "rapid MONITOR↔ESCALATE flips with rising risk score",
         "containment_level": 1, "containment_fired": True,
         "human_review_required": False, "status": "OPEN", "notes": "S1-CARD-TESTING"},
        {"incident_id": "mock-002", "tx_id": "tx-def456", "detected_at": "2026-03-16T04:45:00Z",
         "revision_count": 4, "oscillation_pattern": "high_velocity",
         "fast_path_severity": "HIGH", "llm_severity": "MEDIUM",
         "llm_reason": None,
         "containment_level": 1, "containment_fired": True,
         "human_review_required": False, "status": "RESOLVED", "notes": None},
    ]


def _mock_incident_detail(incident_id: str):
    return {
        "incident": {"incident_id": incident_id, "tx_id": "tx-mock", "status": "OPEN",
                     "revision_count": 5, "fast_path_severity": "HIGH",
                     "llm_reason": "mock reason"},
        "events": [
            {"revision_number": 1, "previous_goal": "MONITOR",
             "new_goal": "ESCALATE", "confidence": 0.85, "risk_score": 82.0,
             "reason": "High velocity anomalies detected", "received_at": None},
            {"revision_number": 2, "previous_goal": "ESCALATE",
             "new_goal": "MONITOR", "confidence": 0.71, "risk_score": 65.0,
             "reason": "Pattern stabilised", "received_at": None},
        ],
        "containment_log": [],
        "mock": True,
    }
