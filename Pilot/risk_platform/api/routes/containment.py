"""api/routes/containment.py — Containment approval and override endpoints."""
from __future__ import annotations

import logging
import os
import time

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from ..db import get_db

router = APIRouter()
logger = logging.getLogger(__name__)

_PROJECT = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_CONTAINMENT_TOPIC = os.environ.get("CONTAINMENT_TOPIC", "containment-signals")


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
    db = get_db()
    if not db:
        return {"approved": True, "incident_id": incident_id, "mock": True}

    try:
        from google.cloud.spanner_v1 import param_types
        with db.batch() as batch:
            batch.update(
                table="drift_incidents",
                columns=["incident_id", "human_approved_at", "human_approved_by", "notes"],
                values=[(
                    incident_id,
                    "spanner.commit_timestamp()",
                    body.approved_by,
                    body.notes,
                )],
            )
            batch.update(
                table="containment_log",
                columns=["incident_id", "approved_by", "approved_at"],
                values=[(incident_id, body.approved_by, "spanner.commit_timestamp()")],
            )

        logger.info("[ContainmentAPI] Incident %s approved by %s", incident_id, body.approved_by)
        return {"approved": True, "incident_id": incident_id, "approved_by": body.approved_by}

    except Exception as exc:
        logger.error("approve_containment error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{incident_id}/resolve", summary="Resolve / suppress an incident")
def resolve_incident(incident_id: str, status: str = "RESOLVED", notes: str = ""):
    """Mark an incident as RESOLVED or SUPPRESSED."""
    db = get_db()
    if not db:
        return {"updated": True, "incident_id": incident_id, "status": status, "mock": True}

    try:
        with db.batch() as batch:
            batch.update(
                table="drift_incidents",
                columns=["incident_id", "status", "resolved_at", "notes"],
                values=[(incident_id, status, "spanner.commit_timestamp()", notes)],
            )
        return {"updated": True, "incident_id": incident_id, "status": status}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/manual", summary="Trigger manual containment for a transaction")
def manual_containment(body: ManualContainmentRequest):
    """
    Operator-initiated containment (e.g., from the portal dashboard).
    Publishes directly to containment-signals.
    """
    import json
    try:
        from google.cloud import pubsub_v1
        publisher = pubsub_v1.PublisherClient()
        topic = f"projects/{_PROJECT}/topics/{_CONTAINMENT_TOPIC}"

        forced_goal = None
        if body.containment_level == 1:
            forced_goal = "frozen_by_containment"
        elif body.containment_level >= 2:
            forced_goal = "forced_manual_review"

        payload = json.dumps({
            "tx_id":             body.tx_id,
            "containment_level": body.containment_level,
            "forced_goal":       forced_goal,
            "reason":            body.reason,
            "incident_id":       f"manual-{int(time.time())}",
            "expires_at":        time.time() + 600,
        }).encode()

        future = publisher.publish(topic, payload, ordering_key=body.tx_id)
        msg_id = future.result(timeout=10)

        logger.info("[ContainmentAPI] Manual containment tx=%s level=%d by %s",
                    body.tx_id, body.containment_level, body.operator)
        return {"published": True, "msg_id": msg_id, "tx_id": body.tx_id}

    except Exception as exc:
        logger.error("manual_containment error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
