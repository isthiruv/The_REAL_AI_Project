"""
ats/containment_receiver.py
─────────────────────────────────────────────────────────────────────────
ContainmentReceiver — listens on Pub/Sub topic `containment-signals` and
stores pending goal overrides in an in-memory dict keyed by tx_id.

The Decision Agent (alert_agent) calls `check_containment(tx_id)` before
making its final BLOCK/APPROVE/MANUAL_REVIEW decision.

Lifecycle:
  start()  — called once at app startup (FastAPI lifespan / main.py)
  stop()   — called at shutdown

Thread safety: uses threading.Lock for the pending_overrides dict.

Containment signal schema (from risk platform):
  {
    "tx_id":              "...",
    "card_id":            "...",
    "device_fingerprint": "...",      # for L3 quarantine
    "containment_level":  0|1|2|3,
    "forced_goal":        "forced_manual_review" | "frozen_by_containment" | null,
    "reason":             "...",
    "incident_id":        "...",
    "expires_at":         1234567890.0   # epoch seconds (TTL)
  }
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Optional

from .schema import ContainmentLevel, GoalType

logger = logging.getLogger(__name__)

from ..providers import get_messaging_provider
from ..config import get_settings


class ContainmentReceiver:
    """
    Background thread that pulls containment signals from Pub/Sub and
    makes them available to the agent pipeline via `check_containment()`.
    """

    def __init__(self, subscription: Optional[str] = None):
        self._subscription = subscription or get_settings().containment_subscription
        self._messaging_provider = get_messaging_provider()
        self._overrides: dict[str, dict] = {}   # tx_id → containment payload
        self._quarantines: set[str] = set()     # device_fingerprints quarantined
        self._lock         = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event   = threading.Event()

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start background subscriber thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="containment-receiver",
            daemon=True,
        )
        self._thread.start()
        logger.info("[ContainmentReceiver] started, sub=%s", self._sub_path)

    def stop(self) -> None:
        """Signal the background thread to stop."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("[ContainmentReceiver] stopped")

    # ── Agent-facing API ───────────────────────────────────────────────────────

    def check_containment(
        self,
        tx_id: str,
        device_fingerprint: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Called by Decision Agent before finalising outcome.

        Returns the containment override dict if one is active for this
        tx_id (or device quarantine), otherwise None.

        Automatically expires overrides whose TTL has passed.
        """
        now = time.time()
        with self._lock:
            # Check device quarantine (L3)
            if device_fingerprint and device_fingerprint in self._quarantines:
                logger.warning(
                    "[Containment] QUARANTINE active for device=%s tx=%s",
                    device_fingerprint, tx_id,
                )
                return {
                    "containment_level": ContainmentLevel.QUARANTINE,
                    "forced_goal": GoalType.FORCED_MANUAL_REVIEW.value,
                    "reason": "device_quarantine",
                }

            override = self._overrides.get(tx_id)
            if override:
                if override.get("expires_at", 0) < now:
                    # TTL expired — clean up
                    del self._overrides[tx_id]
                    return None
                return override

        return None

    def get_active_overrides_count(self) -> int:
        with self._lock:
            return len(self._overrides)

    # ── Background thread ──────────────────────────────────────────────────────

    def _run(self) -> None:
        settings = get_settings()
        # Default fallback for topic name if not in settings
        topic = getattr(settings, 'containment_topic', 'containment-signals')
        
        self._messaging_provider.subscribe(
            topic=topic,
            callback=self._handle_message_payload,
            subscription=self._subscription,
            stop_event=self._stop_event,
            group_id=settings.kafka_group_id
        )

    def _handle_message_payload(self, payload: dict) -> None:
        try:
            tx_id   = payload.get("tx_id")
            level   = payload.get("containment_level", 0)
            device  = payload.get("device_fingerprint")
            expires = payload.get("expires_at", time.time() + 300)  # default 5 min TTL

            logger.warning(
                "[ContainmentReceiver] signal received: tx=%s level=%s reason=%s",
                tx_id, level, payload.get("reason"),
            )

            with self._lock:
                if level == ContainmentLevel.QUARANTINE and device:
                    self._quarantines.add(device)
                    logger.warning(
                        "[ContainmentReceiver] QUARANTINE added for device=%s", device
                    )
                elif tx_id:
                    self._overrides[tx_id] = {**payload, "expires_at": expires}

        except Exception as exc:
            logger.warning("[ContainmentReceiver] message handle error: %s", exc)


# ── Module-level singleton ─────────────────────────────────────────────────────
containment_receiver = ContainmentReceiver()
