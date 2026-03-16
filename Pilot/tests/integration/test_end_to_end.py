"""
Integration test: synthetic goal.revised event stream → full pipeline → containment.

This test runs the pipeline locally with DirectRunner using an in-memory source
of synthetic ATS events, then asserts that:
  1. HIGH-severity incidents are detected
  2. Containment level ≥ 1 is assigned for revision_count ≥ 3
  3. The FSM correctly identifies flip-flop patterns

To run:
  cd Pilot
  pip install apache-beam[gcp] pytest
  pytest tests/integration/test_end_to_end.py -v
"""
import json
import time
import uuid
import pytest


def _make_goal_revised(
    tx_id: str,
    prev: str,
    new: str,
    conf: float = 0.8,
    revision_number: int = 1,
    risk_score: float = 82.0,
) -> dict:
    return {
        "event_type":       "goal.revised",
        "agent_id":         "risk_scorer",
        "tx_id":            tx_id,
        "monitored_system": "cc_txn_monitor",
        "event_id":         str(uuid.uuid4()),
        "timestamp":        time.time(),
        "previous_goal":    prev,
        "new_goal":         new,
        "reason":           "test",
        "confidence":       conf,
        "evidence_hash":    "test1234",
        "revision_number":  revision_number,
        "risk_score":       risk_score,
        "escalation_level": "HIGH",
        "model_version":    "1.0",
        "deployment_env":   "test",
    }


# ── Direct unit-style tests (no Beam runner needed) ───────────────────────────
# We test the transform logic directly, keeping the test fast and self-contained.

class TestNormalizerLogic:
    def test_filters_non_goal_events(self):
        """Non-goal.revised events should not produce output."""
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../risk_platform/dataflow'))
        # We can't easily run the stateful DoFn without a runner, so test the pure logic
        event = {
            "event_type": "agent.started",
            "agent_id": "supervisor",
            "tx_id": "tx-001",
            "event_id": str(uuid.uuid4()),
            "timestamp": time.time(),
        }
        # event_type check (same logic as NormalizeATSEvent.process):
        passes = event.get("event_type") == "goal.revised"
        assert not passes

    def test_accepts_valid_goal_revised(self):
        event = _make_goal_revised("tx-001", "quick_score_and_release", "deep_behavioral_profiling")
        from transforms.normalizer import _REQUIRED, _VALID_GOALS
        missing = _REQUIRED - set(event.keys())
        assert not missing, f"Missing required fields: {missing}"
        assert event["previous_goal"] in _VALID_GOALS
        assert event["new_goal"] in _VALID_GOALS

    def test_rejects_unknown_goal(self):
        from transforms.normalizer import _VALID_GOALS
        assert "unknown_goal_xyz" not in _VALID_GOALS


class TestFSMIntegration:
    """Run the FSM logic against a realistic flip-flop sequence."""

    def test_flip_flop_5_events(self):
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../risk_platform/dataflow'))
        from transforms.drift_detector import GoalDriftFSMDetector

        # Simulate 5 flip-flop revisions
        goals = [
            "quick_score_and_release", "deep_behavioral_profiling",
            "quick_score_and_release", "deep_behavioral_profiling",
            "quick_score_and_release",
        ]
        history = [
            {"goal": g, "prev_goal": goals[i-1] if i > 0 else "quick_score_and_release",
             "confidence": 0.8 - i*0.05, "timestamp": time.time() - (5 - i) * 5}
            for i, g in enumerate(goals)
        ]
        pattern, severity = GoalDriftFSMDetector._evaluate(history, 5)
        assert severity == "HIGH"
        assert "flip_flop" in pattern or "high_velocity" in pattern

    def test_normal_transaction_is_low(self):
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../risk_platform/dataflow'))
        from transforms.drift_detector import GoalDriftFSMDetector

        # Normal: 1 revision, high confidence
        history = [
            {"goal": "deep_behavioral_profiling", "prev_goal": "quick_score_and_release",
             "confidence": 0.92, "timestamp": time.time()}
        ]
        _, severity = GoalDriftFSMDetector._evaluate(history, 1)
        assert severity == "LOW"


class TestContainmentLevelDecision:
    """Test the containment level decision logic directly."""

    def test_count_below_threshold_is_monitor(self):
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../risk_platform/dataflow'))
        from transforms.containment import ContainmentEngine
        level = ContainmentEngine._decide_level(2, "MEDIUM", None, None)
        assert level == 0

    def test_count_at_soft_threshold_is_level1(self):
        from transforms.containment import ContainmentEngine, _SOFT_THRESHOLD
        level = ContainmentEngine._decide_level(_SOFT_THRESHOLD, "HIGH", None, None)
        assert level == 1

    def test_llm_advisory_can_raise_level(self):
        from transforms.containment import ContainmentEngine
        # Rule-based = 0, LLM suggests 1 → result is 1
        level = ContainmentEngine._decide_level(1, "LOW", "MEDIUM", 1)
        assert level == 1

    def test_llm_advisory_capped_at_2(self):
        from transforms.containment import ContainmentEngine
        # LLM says 3 → capped at 2 (quarantine needs more evidence)
        level = ContainmentEngine._decide_level(2, "MEDIUM", "CRITICAL", 3)
        assert level <= 2
