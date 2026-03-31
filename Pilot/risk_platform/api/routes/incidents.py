"""api/routes/incidents.py — Incident list + detail endpoints."""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from providers.factory import get_db_provider

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/", summary="List drift incidents")
def list_incidents(
    status: Optional[str] = Query(None, description="OPEN | RESOLVED | SUPPRESSED"),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
):
    """Returns paginated list of Goal Drift incidents, newest first."""
    db = get_db_provider()
    try:
        incidents = db.list_incidents(status=status, limit=limit, offset=offset)
        if not incidents and os.getenv("SQL_PROVIDER") != "postgres":
             # Fallback to mock only if explicitly not using postgres
             return {"incidents": _mock_incidents(), "total": 3, "mock": True}
        return {"incidents": incidents}
    except Exception as exc:
        logger.error("list_incidents error: %s", exc)
        return {"incidents": _mock_incidents(), "total": 3, "mock": True}


@router.get("/{incident_id}", summary="Get incident detail with revision trace")
def get_incident(incident_id: str):
    """Returns full incident details including goal revision event log and containment history."""
    db = get_db_provider()
    try:
        incident = db.get_incident(incident_id)
        if not incident:
            if os.getenv("SQL_PROVIDER") == "postgres":
                raise HTTPException(status_code=404, detail="Incident not found")
            return _mock_incident_detail(incident_id)

        events = db.get_events(incident["tx_id"])
        containment_log = db.get_containment_log(incident_id)

        return {
            "incident":        incident,
            "events":          events,
            "containment_log": containment_log,
        }
    except Exception as exc:
        logger.error("get_incident error: %s", exc)
        if isinstance(exc, HTTPException): raise exc
        return _mock_incident_detail(incident_id)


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
