"""Pattern Detector agent — queries Neo4j anomaly patterns and matches against the transaction."""

import logging
from datetime import datetime

from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..tools.neo4j_tool import get_patterns, match_patterns

logger = logging.getLogger(__name__)


def pattern_detector_node(state: AgentState) -> dict:
    """
    Loads anomaly patterns from Neo4j (or built-in fallback) and evaluates
    which patterns match the current transaction. Adds pattern risk delta to
    the existing risk score.
    """
    settings = get_settings()
    txn = state["transaction"]

    # Parse transaction hour for time-based patterns
    try:
        ts = datetime.fromisoformat(txn["transaction_timestamp"].replace("Z", "+00:00"))
        transaction_hour = ts.hour
    except Exception:
        transaction_hour = 12  # default noon if parse fails

    # ── Load patterns (Neo4j or built-in fallback) ────────────────────────
    patterns = get_patterns(
        neo4j_enabled=settings.neo4j_enabled,
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )

    # ── Evaluate all patterns ────────────────────────────────────────────
    avg_amount = state.get("_avg_amount")  # passed from risk scorer

    matched_ids, new_flags, risk_delta = match_patterns(
        patterns=patterns,
        merchant_category=txn.get("merchant_category", ""),
        amount=txn["amount"],
        channel=txn.get("channel", ""),
        card_status=state.get("card_status") or "UNKNOWN",
        velocity_count=state.get("velocity_count") or 0,
        transaction_hour=transaction_hour,
        avg_amount=avg_amount,
        merchant_country=txn.get("merchant_country", "US"),
        home_country="US",  # TODO: load from Spanner card profile
    )

    # Merge with existing anomaly flags
    existing_flags = list(state.get("anomaly_flags") or [])
    all_flags = existing_flags + [f for f in new_flags if f not in existing_flags]

    # Update risk score
    current_score = state.get("risk_score") or 0.0
    new_score = min(current_score + risk_delta, 100.0)

    # Re-evaluate escalation
    settings_ref = settings
    if new_score >= settings_ref.critical_threshold:
        escalation = "CRITICAL"
    elif new_score >= settings_ref.alert_threshold:
        escalation = "HIGH"
    elif new_score >= settings_ref.explain_threshold:
        escalation = "MEDIUM"
    else:
        escalation = "LOW"

    logger.info(
        "Pattern Detector for %s: %d patterns matched, risk_delta=%.1f, new_score=%.1f (%s)",
        txn["transaction_id"], len(matched_ids), risk_delta, new_score, escalation,
    )

    source = "Neo4j" if settings.neo4j_enabled else "built-in fallback"
    summary = (
        f"Patterns checked: {len(patterns)} ({source}) | "
        f"Matched: {len(matched_ids)} [{', '.join(matched_ids) or 'none'}] | "
        f"Risk delta: +{risk_delta:.1f} | New score: {new_score:.1f} ({escalation})"
    )

    return {
        "messages": [AIMessage(content=f"[Pattern Detector] {summary}")],
        "pattern_matches": matched_ids,
        "anomaly_flags": all_flags,
        "pattern_risk_delta": risk_delta,
        "risk_score": new_score,
        "escalation_level": escalation,
    }
