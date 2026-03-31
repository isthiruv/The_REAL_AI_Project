"""api/routes/containment.py — Containment approval and override endpoints."""
from __future__ import annotations

import logging
import os
import time

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from providers.factory import get_db_provider, get_messaging_provider

router = APIRouter()
logger = logging.getLogger(__name__)


class ApprovalRequest(BaseModel):
    approved_by: str
    notes: str = ""


class ManualContainmentRequest(BaseModel):
    tx_id: str
    containment_level: int   # 0-3
    reason: str
    operator: str


@router.post("/{incident_id}/approve", summary="Approve L2/L3 containment (human review)")
def approve_containment(incident_id: str, body: ApprovalRequest):
    """
    Human review approval for Level 2 (HARD) or Level 3 (QUARANTINE) containment.
    Triggers the containment callback to the monitored system.
    """
    db = get_db_provider()
    try:
        success = db.approve_containment(incident_id, body.approved_by, body.notes)
        if not success:
            if os.getenv("SQL_PROVIDER") == "postgres":
                 raise HTTPException(status_code=500, detail="Failed to approve containment")
            return {"approved": True, "incident_id": incident_id, "mock": True}

        logger.info("[ContainmentAPI] Incident %s approved by %s", incident_id, body.approved_by)
        return {"approved": True, "incident_id": incident_id, "approved_by": body.approved_by}

    except Exception as exc:
        logger.error("approve_containment error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{incident_id}/resolve", summary="Resolve / suppress an incident")
def resolve_incident(incident_id: str, status: str = "RESOLVED", notes: str = ""):
    """Mark an incident as RESOLVED or SUPPRESSED."""
    db = get_db_provider()
    try:
        success = db.resolve_incident(incident_id, status, notes)
        if not success:
            if os.getenv("SQL_PROVIDER") == "postgres":
                 raise HTTPException(status_code=500, detail="Failed to resolve incident")
            return {"updated": True, "incident_id": incident_id, "status": status, "mock": True}
        return {"updated": True, "incident_id": incident_id, "status": status}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/manual", summary="Trigger manual containment for a transaction")
def manual_containment(body: ManualContainmentRequest):
    """
    Operator-initiated containment (e.g., from the portal dashboard).
    Publishes directly to containment-signals.
    """
    messaging = get_messaging_provider()
    try:
        forced_goal = None
        if body.containment_level == 1:
            forced_goal = "frozen_by_containment"
        elif body.containment_level >= 2:
            forced_goal = "forced_manual_review"

        payload = {
            "tx_id":             body.tx_id,
            "containment_level": body.containment_level,
            "forced_goal":       forced_goal,
            "reason":            body.reason,
            "incident_id":       f"manual-{int(time.time())}",
            "expires_at":        time.time() + 600,
        }

        success = messaging.publish_containment(payload)

        logger.info("[ContainmentAPI] Manual containment tx=%s level=%d by %s",
                    body.tx_id, body.containment_level, body.operator)
        return {"published": success, "tx_id": body.tx_id}

    except Exception as exc:
        logger.error("manual_containment error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
