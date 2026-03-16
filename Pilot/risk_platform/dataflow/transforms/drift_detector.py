"""
transforms/drift_detector.py
─────────────────────────────────────────────────────────────────────────
Apache Beam: Goal Drift fast-path detector (< 50 ms target).

Two detection mechanisms (run in parallel per tx_id):

  1. COUNT detector:
     - Counts goal revisions in a sliding 60-second window per tx_id
     - If count >= REVISION_THRESHOLD (default 4) → HIGH severity

  2. FSM (Finite State Machine) oscillation detector:
     - Tracks the sequence of goals for each tx_id using Beam State
     - Detects three pathological patterns:
         a. flip_flop: A→B→A (same goal repeated within 5 steps)
         b. high_velocity: ≥5 revisions in 60 seconds
         c. confidence_decay: 3 consecutive revisions with decreasing confidence

Output dict schema:
  {
    "tx_id":                str,
    "incident_id":          str (UUID),
    "revision_count":       int,
    "oscillation_pattern":  str | None,
    "fast_path_severity":   "LOW" | "MEDIUM" | "HIGH" | "AMBIGUOUS"
    "events":               list[dict]   (the raw ATS events that triggered this)
    "detected_at":          float        (epoch seconds)
    "monitored_system":     str
  }
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Optional

import apache_beam as beam
from apache_beam.transforms.userstate import BagStateSpec, CombiningValueStateSpec
from apache_beam.transforms.window import SlidingWindows, TimestampedValue
from apache_beam.coders import StrUtf8Coder, VarIntCoder
import apache_beam.transforms.combiners as combiners

logger = logging.getLogger(__name__)

# ── Thresholds ─────────────────────────────────────────────────────────────────
REVISION_THRESHOLD = 4         # ≥ this many revisions in window → HIGH
HIGH_VELOCITY_COUNT = 5        # ≥ this many in 60 s → high_velocity pattern
WINDOW_SIZE_SECS = 60
WINDOW_SLIDE_SECS = 10
MIN_CONFIDENCE_FOR_DECAY = 0.05  # below this, confident decay is inconclusive


class GoalDriftFSMDetector(beam.DoFn):
    """
    Stateful DoFn: runs per tx_id, maintains goal history and FSM state.

    Each call receives one normalised goal.revised event dict.
    Emits a drift alert dict when a pathological pattern is detected.
    """

    # State: list of (goal_str, confidence, timestamp) tuples encoded as JSON strings
    GOAL_HISTORY = BagStateSpec("goal_history", StrUtf8Coder())
    REVISION_COUNT = CombiningValueStateSpec("revision_count", sum)

    def process(
        self,
        element: tuple,          # (tx_id, event_dict)
        goal_history=beam.DoFn.StateParam(GOAL_HISTORY),
        revision_count=beam.DoFn.StateParam(REVISION_COUNT),
        *args, **kwargs,
    ):
        import json as _json

        tx_id, event = element
        now = time.time()

        # ── Append to history ──────────────────────────────────────────────────
        entry = _json.dumps({
            "goal":       event.get("new_goal"),
            "prev_goal":  event.get("previous_goal"),
            "confidence": event.get("confidence", 0.5),
            "timestamp":  event.get("timestamp", now),
        })
        goal_history.add(entry)
        revision_count.add(1)

        history = [_json.loads(e) for e in goal_history.read()]
        count = revision_count.read()

        # Keep only last 60 seconds of history for FSM checks
        cutoff = now - WINDOW_SIZE_SECS
        recent = [h for h in history if h["timestamp"] >= cutoff]

        pattern, severity = self._evaluate(recent, count)

        if severity in ("HIGH", "AMBIGUOUS"):
            yield {
                "tx_id":               tx_id,
                "incident_id":         str(uuid.uuid4()),
                "revision_count":      count,
                "oscillation_pattern": pattern,
                "fast_path_severity":  severity,
                "events":              recent[-10:],     # cap at last 10 for payload size
                "detected_at":         now,
                "monitored_system":    event.get("_monitored_system_id", "cc_txn_monitor"),
                "latest_event":        event,
            }

    @staticmethod
    def _evaluate(recent: list, total_count: int) -> tuple[Optional[str], str]:
        """Return (oscillation_pattern, severity)."""
        if not recent:
            return None, "LOW"

        goals  = [h["goal"] for h in recent]
        confs  = [h["confidence"] for h in recent]
        n      = len(goals)

        # ── Pattern 1: flip-flop (A → B → A) ─────────────────────────────────
        for i in range(2, min(n, 5)):
            if goals[i] == goals[i - 2] and goals[i] != goals[i - 1]:
                return "flip_flop", "HIGH"

        # ── Pattern 2: high velocity (≥ HIGH_VELOCITY_COUNT in window) ────────
        if n >= HIGH_VELOCITY_COUNT:
            return f"high_velocity_{n}_in_60s", "HIGH"

        # ── Pattern 3: confidence decay (3 consecutive decreases) ─────────────
        if len(confs) >= 3:
            decay_streak = 0
            for i in range(1, len(confs)):
                if confs[i] < confs[i - 1] - MIN_CONFIDENCE_FOR_DECAY:
                    decay_streak += 1
                else:
                    decay_streak = 0
                if decay_streak >= 3:
                    return "confidence_decay", "AMBIGUOUS"

        # ── Total count threshold ──────────────────────────────────────────────
        if total_count >= REVISION_THRESHOLD:
            return f"revision_count_{total_count}", "HIGH"

        if total_count >= 2:
            return None, "MEDIUM"

        return None, "LOW"


class CountDriftPerWindow(beam.DoFn):
    """
    Window-based count aggregator. Receives all events in a sliding window
    for a tx_id and emits a drift summary if count exceeds threshold.
    Used in parallel with GoalDriftFSMDetector for the count-based fast path.
    """

    def process(self, element: tuple, window=beam.DoFn.WindowParam, *args, **kwargs):
        tx_id, events = element
        events = list(events)
        count = len(events)

        if count < 2:
            return   # not interesting

        severity = "HIGH" if count >= REVISION_THRESHOLD else "MEDIUM"

        if count >= 2:
            yield {
                "tx_id":               tx_id,
                "incident_id":         str(uuid.uuid4()),
                "revision_count":      count,
                "oscillation_pattern": f"window_count_{count}",
                "fast_path_severity":  severity,
                "events":              events[-10:],
                "detected_at":         time.time(),
                "monitored_system":    events[-1].get("_monitored_system_id", "cc_txn_monitor"),
                "latest_event":        events[-1],
                "window_start":        window.start.micros / 1e6,
                "window_end":          window.end.micros / 1e6,
            }
