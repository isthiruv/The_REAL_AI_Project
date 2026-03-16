"""ATS (Agent Telemetry Stream) sub-package for cc_txn_monitor.

Exports the emitter SDK and schema types used by agents to publish
goal.revised events to the Pub/Sub agentic-ats topic.
"""
from .schema import ATSEvent, EventType, GoalType, ContainmentLevel
from .emitter import ATSEmitter

__all__ = ["ATSEvent", "EventType", "GoalType", "ContainmentLevel", "ATSEmitter"]
