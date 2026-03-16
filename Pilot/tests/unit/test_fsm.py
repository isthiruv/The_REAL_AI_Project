"""
Unit tests for the Goal Drift FSM detector logic.

Tests all three oscillation patterns:
  1. flip_flop (A → B → A → B)
  2. high_velocity (≥ 5 revisions in window)
  3. confidence_decay (3 consecutive confidence drops)

Plus count threshold and low-severity cases.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../risk_platform/dataflow'))

import time
import pytest
from transforms.drift_detector import GoalDriftFSMDetector


def _make_history(entries: list[dict]) -> list[dict]:
    """Helper: build history list with timestamps."""
    now = time.time()
    return [
        {"goal": e["goal"], "prev_goal": e.get("prev", "quick_score_and_release"),
         "confidence": e.get("conf", 0.8), "timestamp": now - e.get("ago", 0)}
        for e in entries
    ]


class TestFSMEvaluate:
    """Tests calling _evaluate() directly with known history lists."""

    def test_flip_flop_pattern(self):
        history = _make_history([
            {"goal": "quick_score_and_release",    "prev": "deep_behavioral_profiling"},
            {"goal": "deep_behavioral_profiling",   "prev": "quick_score_and_release"},
            {"goal": "quick_score_and_release",    "prev": "deep_behavioral_profiling"},
        ])
        pattern, severity = GoalDriftFSMDetector._evaluate(history, 3)
        assert severity == "HIGH"
        assert "flip_flop" in pattern

    def test_high_velocity_5_revisions(self):
        history = _make_history([
            {"goal": f"goal_{i}", "conf": 0.7} for i in range(5)
        ])
        pattern, severity = GoalDriftFSMDetector._evaluate(history, 5)
        assert severity == "HIGH"
        assert "high_velocity" in pattern

    def test_confidence_decay_pattern(self):
        history = _make_history([
            {"goal": "deep_behavioral_profiling", "conf": 0.90},
            {"goal": "collect_more_device_evidence", "conf": 0.78},
            {"goal": "check_external_watchlist", "conf": 0.62},
            {"goal": "deep_behavioral_profiling", "conf": 0.45},
        ])
        pattern, severity = GoalDriftFSMDetector._evaluate(history, 4)
        assert severity == "AMBIGUOUS"
        assert "confidence_decay" in pattern

    def test_single_revision_is_low(self):
        history = _make_history([
            {"goal": "deep_behavioral_profiling", "conf": 0.85},
        ])
        pattern, severity = GoalDriftFSMDetector._evaluate(history, 1)
        assert severity == "LOW"

    def test_two_revisions_is_medium(self):
        history = _make_history([
            {"goal": "deep_behavioral_profiling", "conf": 0.85},
            {"goal": "check_external_watchlist", "conf": 0.80},
        ])
        _, severity = GoalDriftFSMDetector._evaluate(history, 2)
        assert severity == "MEDIUM"

    def test_count_threshold_triggers_high(self):
        # 4 revisions that don't match flip-flop or high-velocity exactly
        history = _make_history([
            {"goal": f"goal_{i}", "conf": 0.8} for i in range(4)
        ])
        _, severity = GoalDriftFSMDetector._evaluate(history, 4)
        assert severity == "HIGH"

    def test_empty_history_is_low(self):
        _, severity = GoalDriftFSMDetector._evaluate([], 0)
        assert severity == "LOW"

    def test_old_events_excluded_from_flip_flop(self):
        """Events older than 60s should not contribute to oscillation detection."""
        now = time.time()
        history = [
            {"goal": "deep_behavioral_profiling", "prev_goal": "quick_score_and_release",
             "confidence": 0.9, "timestamp": now - 120},   # 2 min ago — outside window
            {"goal": "quick_score_and_release", "prev_goal": "deep_behavioral_profiling",
             "confidence": 0.9, "timestamp": now - 5},
        ]
        # Only 1 event in window → LOW
        _, severity = GoalDriftFSMDetector._evaluate(history, 1)
        assert severity == "LOW"
