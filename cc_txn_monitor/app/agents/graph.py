"""LangGraph StateGraph — wires all agent nodes into the monitoring pipeline.

Flow:
  START
    └─▶ supervisor
          └─▶ risk_scorer
                └─▶ pattern_detector
                      ├─▶ explainer    (if risk_score >= explain_threshold)
                      │     └─▶ alert_agent  (if risk_score >= alert_threshold)
                      └─▶ alert_agent  (if risk_score >= alert_threshold, no explanation needed)
                      └─▶ no_alert     (if risk_score < alert_threshold)
  END
"""

import logging
import time
from langgraph.graph import StateGraph, END

from ..state import AgentState
from ..config import get_settings
from .supervisor import supervisor_node
from .risk_scorer import risk_scorer_node
from .pattern_detector import pattern_detector_node
from .explainer import explainer_node
from .alert_agent import alert_agent_node, no_alert_node
from ..observability.sensors import record_handoff, emit_metric, get_tracer

logger = logging.getLogger(__name__)


def _route_after_pattern_detector(state: AgentState) -> str:
    """
    Conditional routing after Pattern Detector:
    - score >= explain_threshold → explainer
    - score >= alert_threshold (but < explain) → alert_agent (rare edge case)
    - else → no_alert
    """
    settings = get_settings()
    score = state.get("risk_score") or 0.0
    txn_id = (state.get("transaction") or {}).get("transaction_id", "UNKNOWN")

    if score >= settings.explain_threshold:
        decision = "explainer"
    elif score >= settings.alert_threshold:
        decision = "alert_agent"
    else:
        decision = "no_alert"

    # ── SENSOR: Routing gate event ──────────────────────────────────────
    record_handoff(
        from_agent="pattern_detector",
        to_agent=decision,
        transaction_id=txn_id,
        risk_score=score,
        escalation=state.get("escalation_level") or "LOW",
        reason="conditional_score_routing",
        explain_threshold=settings.explain_threshold,
        alert_threshold=settings.alert_threshold,
        pattern_matches=state.get("pattern_matches") or [],
    )
    emit_metric("routing_decision", 1.0,
                labels={"gate": "pattern_detector", "routed_to": decision})

    return decision


def _route_after_explainer(state: AgentState) -> str:
    """After explanation: alert if score >= threshold, otherwise done."""
    settings = get_settings()
    score = state.get("risk_score") or 0.0
    txn_id = (state.get("transaction") or {}).get("transaction_id", "UNKNOWN")
    decision = "alert_agent" if score >= settings.alert_threshold else "no_alert"

    # ── SENSOR: Post-explainer routing gate ───────────────────────────
    record_handoff(
        from_agent="explainer",
        to_agent=decision,
        transaction_id=txn_id,
        risk_score=score,
        escalation=state.get("escalation_level") or "MEDIUM",
        reason="post_explainer_alert_threshold_check",
        alert_threshold=settings.alert_threshold,
    )
    emit_metric("routing_decision", 1.0,
                labels={"gate": "explainer", "routed_to": decision})

    return decision


def build_graph() -> StateGraph:
    """Build and compile the LangGraph monitoring pipeline."""
    graph = StateGraph(AgentState)

    # ── Add nodes ──────────────────────────────────────────────────────────
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("risk_scorer", risk_scorer_node)
    graph.add_node("pattern_detector", pattern_detector_node)
    graph.add_node("explainer", explainer_node)
    graph.add_node("alert_agent", alert_agent_node)
    graph.add_node("no_alert", no_alert_node)

    # ── Entry point ────────────────────────────────────────────────────────
    graph.set_entry_point("supervisor")

    # ── Edges ──────────────────────────────────────────────────────────────
    graph.add_edge("supervisor", "risk_scorer")
    graph.add_edge("risk_scorer", "pattern_detector")

    graph.add_conditional_edges(
        "pattern_detector",
        _route_after_pattern_detector,
        {
            "explainer": "explainer",
            "alert_agent": "alert_agent",
            "no_alert": "no_alert",
        },
    )

    graph.add_conditional_edges(
        "explainer",
        _route_after_explainer,
        {
            "alert_agent": "alert_agent",
            "no_alert": "no_alert",
        },
    )

    graph.add_edge("alert_agent", END)
    graph.add_edge("no_alert", END)

    return graph.compile()


# Module-level compiled graph (created once at import time)
monitoring_graph = build_graph()
