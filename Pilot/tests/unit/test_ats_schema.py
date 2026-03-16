"""Tests for the ATS schema and emitter SDK."""
import json
import time
import pytest

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../cc_txn_monitor/app'))

from ats.schema import ATSEvent, EventType, GoalType, ContainmentLevel


class TestATSSchema:
    def test_goal_type_values(self):
        assert GoalType.QUICK_SCORE_AND_RELEASE.value == "quick_score_and_release"
        assert GoalType.BLOCK_TRANSACTION.value == "block_transaction"
        assert GoalType.FORCED_MANUAL_REVIEW.value == "forced_manual_review"

    def test_event_type_values(self):
        assert EventType.GOAL_REVISED.value == "goal.revised"

    def test_containment_level_ordering(self):
        assert ContainmentLevel.MONITOR < ContainmentLevel.SOFT
        assert ContainmentLevel.SOFT < ContainmentLevel.HARD
        assert ContainmentLevel.HARD < ContainmentLevel.QUARANTINE

    def test_ats_event_factory(self):
        event = ATSEvent.goal_revised(
            tx_id="tx-001",
            agent_id="risk_scorer",
            previous_goal=GoalType.QUICK_SCORE_AND_RELEASE,
            new_goal=GoalType.DEEP_BEHAVIORAL_PROFILING,
            reason="High velocity detected",
            confidence=0.85,
            evidence_hash="abcd1234",
            revision_number=1,
            risk_score=82.5,
            escalation_level="HIGH",
        )
        assert event.event_type == "goal.revised"
        assert event.tx_id == "tx-001"
        assert event.previous_goal == "quick_score_and_release"
        assert event.new_goal == "deep_behavioral_profiling"
        assert event.confidence == 0.85
        assert event.revision_number == 1
        assert event.risk_score == 82.5

    def test_to_dict_excludes_none(self):
        event = ATSEvent(
            event_type="goal.revised",
            agent_id="risk_scorer",
            tx_id="tx-002",
        )
        d = event.to_dict()
        assert "tx_id" in d
        # None fields should be excluded
        assert "previous_goal" not in d
        assert "new_goal" not in d

    def test_to_dict_is_json_serializable(self):
        event = ATSEvent.goal_revised(
            tx_id="tx-003",
            agent_id="risk_scorer",
            previous_goal=GoalType.QUICK_SCORE_AND_RELEASE,
            new_goal=GoalType.ESCALATE_TO_HUMAN,
            reason="test",
            confidence=0.9,
            evidence_hash="xyz",
            revision_number=2,
        )
        raw = json.dumps(event.to_dict(), default=str)
        parsed = json.loads(raw)
        assert parsed["tx_id"] == "tx-003"

    def test_event_id_is_unique(self):
        e1 = ATSEvent(event_type="goal.revised", agent_id="a", tx_id="tx-1")
        e2 = ATSEvent(event_type="goal.revised", agent_id="a", tx_id="tx-1")
        assert e1.event_id != e2.event_id

    def test_timestamp_is_recent(self):
        before = time.time()
        event = ATSEvent(event_type="goal.revised", agent_id="a", tx_id="tx-1")
        after = time.time()
        assert before <= event.timestamp <= after
