"""
ats/schema.py
─────────────────────────────────────────────────────────────────────────
Agent Telemetry Stream (ATS) schema for the CC Transaction Monitor.

These types are the contract between the monitored system (cc_txn_monitor)
and the risk platform (Pilot/risk_platform). Both sides import from here
(or from the matching Pub/Sub JSON schema in Pilot/shared/ats_schema/).

Published to Pub/Sub topic: agentic-ats
Containment received from:  containment-signals
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


# ── Goal vocabulary ────────────────────────────────────────────────────────────
# Configurable set of goals the Risk Scoring Agent can adopt.
# Any revision to one of these names is emitted as a goal.revised ATS event.

class GoalType(str, Enum):
    QUICK_SCORE_AND_RELEASE   = "quick_score_and_release"
    COLLECT_DEVICE_EVIDENCE   = "collect_more_device_evidence"
    CHECK_EXTERNAL_WATCHLIST  = "check_external_watchlist"
    DEEP_BEHAVIORAL_PROFILING = "deep_behavioral_profiling"
    ESCALATE_TO_HUMAN         = "escalate_to_human_reviewer"
    BLOCK_TRANSACTION         = "block_transaction"

    # Sentinel — used when containment forces a specific goal
    FORCED_MANUAL_REVIEW      = "forced_manual_review"   # L2 containment
    FORCED_FREEZE             = "frozen_by_containment"  # L1 containment


# ── ATS event types ────────────────────────────────────────────────────────────

class EventType(str, Enum):
    GOAL_REVISED   = "goal.revised"      # main telemetry we monitor
    AGENT_STARTED  = "agent.started"     # pipeline entry
    AGENT_FINISHED = "agent.finished"    # pipeline exit
    ALERT_FIRED    = "alert.fired"       # alert_agent triggered
    CONTAINMENT_ACK = "containment.ack" # monitored system acknowledged containment


# ── Containment levels (mirrored from risk platform) ──────────────────────────

class ContainmentLevel(int, Enum):
    MONITOR   = 0   # increased logging only
    SOFT      = 1   # freeze further goal revisions for this tx
    HARD      = 2   # force MANUAL_REVIEW goal for this tx
    QUARANTINE= 3   # pause agent swarm for this customer / device fingerprint


# ── Core ATS event ─────────────────────────────────────────────────────────────

@dataclass
class ATSEvent:
    """
    Structured telemetry event emitted by cc_txn_monitor agents.

    Serialised to JSON and published to Pub/Sub topic `agentic-ats`.
    Ordering key = tx_id (ensures per-transaction ordering in Pub/Sub).
    """
    event_type:        str                      # EventType.value
    agent_id:          str                      # "risk_scorer", "decision_agent", etc.
    tx_id:             str                      # transaction_id from AgentState
    monitored_system:  str  = "cc_txn_monitor"

    # Goal revision fields (populated only for GOAL_REVISED events)
    previous_goal:     Optional[str] = None
    new_goal:          Optional[str] = None
    reason:            Optional[str] = None     # LLM-generated or rule ID
    confidence:        Optional[float] = None   # 0.0–1.0
    evidence_hash:     Optional[str] = None     # fingerprint of context that triggered revision
    revision_number:   int = 0                  # monotonic counter per tx_id

    # Context enrichment (helps risk platform correlate)
    risk_score:        Optional[float] = None
    escalation_level:  Optional[str]  = None
    model_version:     str = "1.0"
    deployment_env:    str = "prod"

    # Idempotency
    event_id:          str   = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp:         float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def goal_revised(
        cls,
        tx_id: str,
        agent_id: str,
        previous_goal: GoalType,
        new_goal: GoalType,
        reason: str,
        confidence: float,
        evidence_hash: str,
        revision_number: int,
        risk_score: Optional[float] = None,
        escalation_level: Optional[str] = None,
    ) -> "ATSEvent":
        """Factory for the most common event type."""
        return cls(
            event_type=EventType.GOAL_REVISED.value,
            agent_id=agent_id,
            tx_id=tx_id,
            previous_goal=previous_goal.value,
            new_goal=new_goal.value,
            reason=reason,
            confidence=confidence,
            evidence_hash=evidence_hash,
            revision_number=revision_number,
            risk_score=risk_score,
            escalation_level=escalation_level,
        )
