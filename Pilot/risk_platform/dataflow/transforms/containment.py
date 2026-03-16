"""
transforms/containment.py
─────────────────────────────────────────────────────────────────────────
Apache Beam DoFn: Containment decision and execution.

Graded containment ladder (as per design doc):
  Level 0 — MONITOR:     increased logging + sampling rate only
  Level 1 — SOFT:        disallow further goal revisions for this tx (freeze)
                         → publishes to Pub/Sub `containment-signals`
  Level 2 — HARD:        force MANUAL_REVIEW goal for this tx
                         → publishes to `containment-signals`
                         → marks incident as `requires_human=True` in Spanner
  Level 3 — QUARANTINE:  pause agent swarm for this customer/device fingerprint
                         → publishes to `containment-signals`
                         → requires human approval before execution

Writes every containment decision to Cloud Spanner `containment_log` table.
Publishes Level 1+ containment signals to Pub/Sub `containment-signals` topic.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid

import apache_beam as beam

logger = logging.getLogger(__name__)

_PROJECT             = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_CONTAINMENT_TOPIC   = os.environ.get("CONTAINMENT_TOPIC", "containment-signals")
_SPANNER_INSTANCE    = os.environ.get("SPANNER_INSTANCE", "cc-monitor-instance")
_SPANNER_DATABASE    = os.environ.get("SPANNER_DATABASE", "risk-platform-db")

# Containment level thresholds (override via env)
_SOFT_THRESHOLD      = int(os.environ.get("CONTAINMENT_SOFT_THRESHOLD",      "3"))    # L1
_HARD_THRESHOLD      = int(os.environ.get("CONTAINMENT_HARD_THRESHOLD",      "5"))    # L2
_QUARANTINE_THRESHOLD= int(os.environ.get("CONTAINMENT_QUARANTINE_THRESHOLD","8"))    # L3


class ContainmentEngine(beam.DoFn):
    """
    Decides containment level and executes it.

    Input:  Enriched incident dict (from LLMSeverityScorer output)
    Output: Final incident dict with containment fields populated.
            Also writes to Spanner and publishes to Pub/Sub as side effects.
    """

    # Lazy clients
    _publisher = None
    _spanner_client = None
    _spanner_db = None

    def _get_publisher(self):
        if self._publisher is None:
            try:
                from google.cloud import pubsub_v1
                self._publisher = pubsub_v1.PublisherClient(
                    publisher_options=pubsub_v1.types.PublisherOptions(
                        enable_message_ordering=True
                    )
                )
            except Exception as exc:
                logger.warning("[Containment] Pub/Sub unavailable: %s", exc)
        return self._publisher

    def _get_spanner_db(self):
        if self._spanner_db is None:
            try:
                from google.cloud import spanner
                client = spanner.Client(project=_PROJECT)
                instance = client.instance(_SPANNER_INSTANCE)
                self._spanner_db = instance.database(_SPANNER_DATABASE)
            except Exception as exc:
                logger.warning("[Containment] Spanner unavailable: %s", exc)
        return self._spanner_db

    # ── Main processing ────────────────────────────────────────────────────────

    def process(self, incident: dict, *args, **kwargs):
        tx_id          = incident.get("tx_id", "unknown")
        revision_count = incident.get("revision_count", 0)
        llm_rec        = incident.get("llm_containment_rec")   # may be None
        fast_sev       = incident.get("fast_path_severity", "LOW")
        llm_sev        = incident.get("llm_severity")

        # ── Determine containment level ────────────────────────────────────────
        level = self._decide_level(revision_count, fast_sev, llm_sev, llm_rec)

        action_desc, forced_goal = self._level_metadata(level)
        requires_human = level >= 2     # L2 and L3 require human sign-off

        log_id = str(uuid.uuid4())

        # ── Publish containment signal (L1+) ───────────────────────────────────
        callback_status = "skipped"
        if level >= 1:
            callback_status = self._publish_signal(
                tx_id=tx_id,
                incident_id=incident["incident_id"],
                level=level,
                forced_goal=forced_goal,
                device_fingerprint=incident.get("latest_event", {}).get("device_fingerprint"),
                reason=incident.get("llm_reason") or incident.get("oscillation_pattern") or "threshold_exceeded",
            )

        # ── Write containment_log to Spanner ──────────────────────────────────
        self._write_spanner(
            log_id=log_id,
            incident=incident,
            level=level,
            action_desc=action_desc,
            forced_goal=forced_goal,
            callback_status=callback_status,
            requires_human=requires_human,
        )

        # ── Emit enriched incident ─────────────────────────────────────────────
        incident["containment_level"]    = level
        incident["containment_action"]   = action_desc
        incident["containment_fired"]    = level >= 1
        incident["human_review_required"] = requires_human
        incident["callback_status"]      = callback_status
        incident["log_id"]               = log_id

        logger.info(
            "[Containment] tx=%s level=%d action=%s callback=%s",
            tx_id, level, action_desc, callback_status,
        )

        yield incident

    # ── Decision logic ─────────────────────────────────────────────────────────

    @staticmethod
    def _decide_level(revision_count: int, fast_sev: str, llm_sev: str, llm_rec: int) -> int:
        """
        Determine containment level from combined fast+slow signals.
        LLM recommendation is advisory; we cap at the rule-based ceiling.
        """
        # Rule-based ceiling from revision count
        if revision_count >= _QUARANTINE_THRESHOLD:
            rule_level = 3
        elif revision_count >= _HARD_THRESHOLD:
            rule_level = 2
        elif revision_count >= _SOFT_THRESHOLD or fast_sev == "HIGH":
            rule_level = 1
        else:
            rule_level = 0

        # LLM advisory: take max, but cap at 2 (quarantine needs more evidence)
        if llm_rec is not None:
            llm_level = min(int(llm_rec), 2)
            return max(rule_level, llm_level)

        return rule_level

    @staticmethod
    def _level_metadata(level: int) -> tuple[str, str | None]:
        return {
            0: ("monitor_only_increased_logging", None),
            1: ("freeze_goal_revisions_for_tx", "frozen_by_containment"),
            2: ("force_manual_review_goal", "forced_manual_review"),
            3: ("quarantine_customer_device", "forced_manual_review"),
        }.get(level, ("unknown", None))

    # ── Side effects ───────────────────────────────────────────────────────────

    def _publish_signal(
        self,
        tx_id: str,
        incident_id: str,
        level: int,
        forced_goal: str | None,
        device_fingerprint: str | None,
        reason: str,
    ) -> str:
        try:
            pub = self._get_publisher()
            if not pub:
                return "pub_unavailable"

            topic = f"projects/{_PROJECT}/topics/{_CONTAINMENT_TOPIC}"
            payload = json.dumps({
                "tx_id":              tx_id,
                "incident_id":        incident_id,
                "containment_level":  level,
                "forced_goal":        forced_goal,
                "device_fingerprint": device_fingerprint,
                "reason":             reason,
                "expires_at":         time.time() + 300,   # 5-min TTL
            }).encode("utf-8")

            future = pub.publish(
                topic, payload,
                containment_level=str(level),
                ordering_key=tx_id,
            )
            future.result(timeout=5)
            return "success"
        except Exception as exc:
            logger.error("[Containment] Pub/Sub publish failed tx=%s: %s", tx_id, exc)
            return f"failed:{type(exc).__name__}"

    def _write_spanner(
        self,
        log_id: str,
        incident: dict,
        level: int,
        action_desc: str,
        forced_goal: str | None,
        callback_status: str,
        requires_human: bool,
    ) -> None:
        try:
            db = self._get_spanner_db()
            if not db:
                return

            from google.cloud.spanner_v1 import param_types
            import datetime as dt

            with db.batch() as batch:
                # Write drift_incidents row
                batch.insert_or_update(
                    table="drift_incidents",
                    columns=[
                        "incident_id", "tx_id", "monitored_system", "detected_at",
                        "revision_count", "oscillation_pattern",
                        "fast_path_severity", "llm_severity", "llm_reason", "llm_prompt_hash",
                        "containment_level", "containment_fired", "human_review_required", "status",
                        "model_version", "deployment_env",
                    ],
                    values=[(
                        incident["incident_id"],
                        incident.get("tx_id"),
                        incident.get("monitored_system", "cc_txn_monitor"),
                        "spanner.commit_timestamp()",
                        incident.get("revision_count", 0),
                        incident.get("oscillation_pattern"),
                        incident.get("fast_path_severity"),
                        incident.get("llm_severity"),
                        incident.get("llm_reason"),
                        incident.get("llm_prompt_hash"),
                        level,
                        level >= 1,
                        requires_human,
                        "OPEN",
                        incident.get("latest_event", {}).get("model_version", "1.0"),
                        incident.get("_deployment_env", "prod"),
                    )],
                )
                # Write containment_log row
                batch.insert(
                    table="containment_log",
                    columns=[
                        "log_id", "incident_id", "tx_id",
                        "containment_level", "action_taken", "forced_goal",
                        "callback_topic", "callback_status",
                        "llm_used", "llm_reason",
                        "requires_human", "created_at",
                    ],
                    values=[(
                        log_id,
                        incident["incident_id"],
                        incident.get("tx_id"),
                        level,
                        action_desc,
                        forced_goal,
                        _CONTAINMENT_TOPIC if level >= 1 else None,
                        callback_status,
                        incident.get("llm_severity") is not None,
                        incident.get("llm_reason"),
                        requires_human,
                        "spanner.commit_timestamp()",
                    )],
                )

        except Exception as exc:
            logger.error("[Containment] Spanner write failed: %s", exc)
