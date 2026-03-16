"""
ats/emitter.py
─────────────────────────────────────────────────────────────────────────
ATSEmitter — publishes ATS events to Pub/Sub topic `agentic-ats`.

Design rules:
  • Zero-crash: all publish calls are wrapped; failures logged but never raised.
  • Ordering: ordering_key = tx_id ensures per-transaction event ordering.
  • Idempotency key: event_id (UUID) in the message attributes.
  • Async-friendly: publish() returns immediately (Pub/Sub client is async internally).
  • Local dev: if Pub/Sub client unavailable, falls back to structured log only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from typing import Optional

from .schema import ATSEvent, EventType, GoalType, ContainmentLevel

logger = logging.getLogger(__name__)

_PROJECT = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_ATS_TOPIC = os.environ.get("ATS_TOPIC", "agentic-ats")

_publisher = None


def _get_publisher():
    global _publisher
    if _publisher is None:
        try:
            from google.cloud import pubsub_v1
            # Enable message ordering on the publisher
            _publisher = pubsub_v1.PublisherClient(
                publisher_options=pubsub_v1.types.PublisherOptions(
                    enable_message_ordering=True,
                )
            )
            logger.info("ATSEmitter: Pub/Sub publisher initialised (topic=%s)", _ATS_TOPIC)
        except Exception as exc:
            logger.warning("ATSEmitter: Pub/Sub unavailable, using log-only mode: %s", exc)
    return _publisher


class ATSEmitter:
    """
    Singleton-style ATS event emitter.

    Usage:
        emitter = ATSEmitter()
        emitter.emit(ATSEvent.goal_revised(...))
    """

    def __init__(
        self,
        project: str = _PROJECT,
        topic: str = _ATS_TOPIC,
    ):
        self._project = project
        self._topic = topic
        self._topic_path: Optional[str] = None

    def _topic_fqn(self) -> str:
        if not self._topic_path:
            self._topic_path = f"projects/{self._project}/topics/{self._topic}"
        return self._topic_path

    # ── Public API ─────────────────────────────────────────────────────────────

    def emit(self, event: ATSEvent) -> None:
        """
        Publish one ATS event.  Non-blocking, never raises.

        The event is always logged at DEBUG/INFO level regardless of
        whether Pub/Sub publish succeeds, so local dev always has output.
        """
        try:
            payload = event.to_dict()
            data = json.dumps(payload, default=str).encode("utf-8")

            logger.debug(
                "[ATS] emit %s tx=%s goal=%s→%s confidence=%.2f",
                event.event_type, event.tx_id,
                event.previous_goal, event.new_goal,
                event.confidence or 0.0,
            )

            pub = _get_publisher()
            if pub:
                future = pub.publish(
                    self._topic_fqn(),
                    data,
                    # Message attributes (filterable in Pub/Sub subscriptions)
                    event_type=event.event_type,
                    agent_id=event.agent_id,
                    monitored_system=event.monitored_system,
                    # Ordering key ensures all events for a tx_id arrive in order
                    ordering_key=event.tx_id,
                )
                future.add_done_callback(
                    lambda f: self._on_publish(f, event.event_id, event.tx_id)
                )
            else:
                # Fallback: emit as structured log (Cloud Logging picks this up)
                logger.info("[ATS][log-only] %s", json.dumps(payload, default=str))

        except Exception as exc:
            logger.warning("[ATS] emit failed (non-fatal): %s", exc)

    def emit_goal_revised(
        self,
        tx_id: str,
        agent_id: str,
        previous_goal: GoalType,
        new_goal: GoalType,
        reason: str,
        confidence: float,
        context: dict,
        revision_number: int,
        risk_score: Optional[float] = None,
        escalation_level: Optional[str] = None,
    ) -> None:
        """Convenience wrapper for the most common event type."""
        evidence_hash = self._hash_context(context)
        event = ATSEvent.goal_revised(
            tx_id=tx_id,
            agent_id=agent_id,
            previous_goal=previous_goal,
            new_goal=new_goal,
            reason=reason,
            confidence=confidence,
            evidence_hash=evidence_hash,
            revision_number=revision_number,
            risk_score=risk_score,
            escalation_level=escalation_level,
        )
        self.emit(event)

    # ── Internal ───────────────────────────────────────────────────────────────

    @staticmethod
    def _on_publish(future, event_id: str, tx_id: str) -> None:
        try:
            msg_id = future.result(timeout=5)
            logger.debug("[ATS] published event_id=%s tx=%s msg_id=%s", event_id, tx_id, msg_id)
        except Exception as exc:
            logger.warning("[ATS] publish failed event_id=%s tx=%s: %s", event_id, tx_id, exc)

    @staticmethod
    def _hash_context(context: dict) -> str:
        """SHA-256 fingerprint of the evidence context dict."""
        try:
            raw = json.dumps(context, sort_keys=True, default=str).encode()
            return hashlib.sha256(raw).hexdigest()[:16]
        except Exception:
            return "unknown"


# ── Module-level singleton ─────────────────────────────────────────────────────
# Import and reuse this anywhere in the app:
#   from ..ats.emitter import ats_emitter
#   ats_emitter.emit_goal_revised(...)

ats_emitter = ATSEmitter()
