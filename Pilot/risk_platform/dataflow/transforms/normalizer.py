"""
transforms/normalizer.py
─────────────────────────────────────────────────────────────────────────
Apache Beam DoFn: ATS event normaliser.

Responsibilities:
  1. Validate incoming Pub/Sub message against the ATSEvent schema
  2. Deduplicate by (tx_id + event_id) using a stateful set (Beam State API)
  3. Enrich with metadata: monitored_system_id, pipeline_received_at
  4. Route goal.revised events downstream; drop others with a counter

Input:  Raw Pub/Sub message bytes
Output: Validated dict (only goal.revised events pass through)
"""
from __future__ import annotations

import json
import logging
import time
from typing import Optional

import apache_beam as beam
from apache_beam.transforms.userstate import BagStateSpec
from apache_beam.coders import StrUtf8Coder

logger = logging.getLogger(__name__)

# Schema required fields for goal.revised events
_REQUIRED = {"event_type", "agent_id", "tx_id", "event_id", "timestamp",
             "previous_goal", "new_goal", "confidence"}

# Valid goal vocabulary
_VALID_GOALS = {
    "quick_score_and_release", "collect_more_device_evidence",
    "check_external_watchlist", "deep_behavioral_profiling",
    "escalate_to_human_reviewer", "block_transaction",
    "forced_manual_review", "frozen_by_containment",
}


class NormalizeATSEvent(beam.DoFn):
    """
    Validate, deduplicate, and enrich incoming ATS events.

    Outputs:
      Main output: validated & enriched event dict
      Side output 'invalid': events that fail validation (for DLQ)
    """

    INVALID_TAG = "invalid"

    # Stateful deduplication: store processed event_ids per tx_id
    # Using BagState keyed by tx_id (Beam partitions by key)
    SEEN_IDS = BagStateSpec("seen_event_ids", StrUtf8Coder())

    def process(
        self,
        element: tuple,           # (tx_id, message_bytes) after keying
        seen_ids=beam.DoFn.StateParam(SEEN_IDS),
        *args, **kwargs,
    ):
        tx_id, raw = element
        pipeline_received_at = time.time()

        # ── Parse ──────────────────────────────────────────────────────────────
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            event = json.loads(raw)
        except Exception as exc:
            logger.warning("[Normalizer] JSON parse failed: %s | raw=%r", exc, str(raw)[:200])
            yield beam.pvalue.TaggedOutput(self.INVALID_TAG, {"raw": str(raw)[:500], "error": str(exc)})
            return

        # ── Filter: only process goal.revised ─────────────────────────────────
        if event.get("event_type") != "goal.revised":
            return   # silently drop non-goal events

        # ── Validate schema ────────────────────────────────────────────────────
        missing = _REQUIRED - set(event.keys())
        if missing:
            logger.warning("[Normalizer] Missing fields %s for tx=%s", missing, tx_id)
            yield beam.pvalue.TaggedOutput(
                self.INVALID_TAG,
                {"event": event, "error": f"missing_fields:{missing}"},
            )
            return

        if event.get("previous_goal") not in _VALID_GOALS or event.get("new_goal") not in _VALID_GOALS:
            yield beam.pvalue.TaggedOutput(
                self.INVALID_TAG,
                {"event": event, "error": "invalid_goal_value"},
            )
            return

        # ── Deduplicate by event_id ────────────────────────────────────────────
        event_id = event["event_id"]
        seen = set(seen_ids.read())
        if event_id in seen:
            logger.debug("[Normalizer] Duplicate event_id=%s tx=%s; skipping", event_id, tx_id)
            return
        seen_ids.add(event_id)

        # ── Enrich ─────────────────────────────────────────────────────────────
        event["_pipeline_received_at"] = pipeline_received_at
        event["_monitored_system_id"]  = event.get("monitored_system", "cc_txn_monitor")
        event["_deployment_env"]       = event.get("deployment_env", "prod")
        event["confidence"]            = float(event.get("confidence") or 0.5)
        event["revision_number"]       = int(event.get("revision_number") or 0)

        yield event
