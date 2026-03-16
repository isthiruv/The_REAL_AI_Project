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

_PROJECT          = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_CONTAINMENT_SUB  = os.environ.get("CONTAINMENT_SUBSCRIPTION", "containment-signals-sub")


class ContainmentReceiver:
    """
    Background thread that pulls containment signals from Pub/Sub and
    makes them available to the agent pipeline via `check_containment()`.
    """

    def __init__(self, project: str = _PROJECT, subscription: str = _CONTAINMENT_SUB):
        self._project      = project
        self._subscription = subscription
        self._sub_path     = f"projects/{project}/subscriptions/{subscription}"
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
        try:
            from google.cloud import pubsub_v1

            subscriber = pubsub_v1.SubscriberClient()
            logger.info("[ContainmentReceiver] Pub/Sub subscriber connected")

            while not self._stop_event.is_set():
                try:
                    response = subscriber.pull(
                        request={
                            "subscription": self._sub_path,
                            "max_messages": 50,
                        },
                        timeout=5,
                    )
                    ack_ids = []
                    for msg in response.received_messages:
                        ack_ids.append(msg.ack_id)
                        self._handle_message(msg.message)

                    if ack_ids:
                        subscriber.acknowledge(
                            request={"subscription": self._sub_path, "ack_ids": ack_ids}
                        )
                except Exception as exc:
                    if not self._stop_event.is_set():
                        logger.warning("[ContainmentReceiver] pull error: %s", exc)
                        time.sleep(2)

        except ImportError:
            logger.warning("[ContainmentReceiver] google-cloud-pubsub not installed; "
                           "containment overrides will not be received")
        except Exception as exc:
            logger.error("[ContainmentReceiver] fatal error: %s", exc)

    def _handle_message(self, message) -> None:
        try:
            payload = json.loads(message.data.decode("utf-8"))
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
            logger.warning("[ContainmentReceiver] message parse error: %s", exc)


# ── Module-level singleton ─────────────────────────────────────────────────────
containment_receiver = ContainmentReceiver()
