"""Supervisor agent — entry point that validates the transaction and sets initial context."""

import logging
from langchain_core.messages import SystemMessage, HumanMessage
from ..state import AgentState
from ..observability.sensors import emit_agent_event, record_handoff, emit_metric
from ..observability.invariants import check_state
from ..observability.llm_audit import scan_for_injection

logger = logging.getLogger(__name__)

SUPERVISOR_SYSTEM = """You are the Supervisor Agent for a Credit Card Transaction Monitoring system.
Your role is to:
1. Validate the incoming transaction data
2. Assess the initial context (transaction type, channel, amount tier)
3. Set the initial escalation level based on basic heuristics
4. Route the transaction to the Risk Scorer for detailed analysis

Be concise — downstream agents will perform the detailed analysis."""


def supervisor_node(state: AgentState) -> dict:
    """
    Entry node: validates transaction, sets initial escalation level.
    Always routes to risk_scorer next.
    """
    txn = state["transaction"]
    logger.info("Supervisor processing transaction %s (card: %s, amount: %.2f %s)",
                txn["transaction_id"], txn["card_id"], txn["amount"], txn["currency"])

    # ── SENSOR: State invariant check at entry ────────────────────────────
    check_state(state, "supervisor")

    # ── SENSOR: Prompt injection scan on user-controlled fields ───────────
    injection_found, injection_fields = scan_for_injection(txn, agent="supervisor")
    if injection_found:
        logger.error("[SUPERVISOR] Injection attempt in fields: %s — txn=%s",
                     injection_fields, txn["transaction_id"])

    # Quick pre-screening: flag obviously suspicious properties
    initial_flags = []
    prelim_score = 0.0

    if txn["amount"] > 5000:
        initial_flags.append(f"Very high amount: {txn['currency']} {txn['amount']:.2f}")
        prelim_score += 10

    if txn["transaction_type"] in ("WIRE_TRANSFER", "CRYPTO_PURCHASE"):
        initial_flags.append(f"High-risk transaction type: {txn['transaction_type']}")
        prelim_score += 15

    if txn["channel"] == "ONLINE" and txn["amount"] > 2000:
        initial_flags.append("Large online transaction")
        prelim_score += 5

    # Initial escalation tier
    if prelim_score >= 20:
        escalation = "MEDIUM"
    else:
        escalation = "LOW"

    messages = [
        SystemMessage(content=SUPERVISOR_SYSTEM),
        HumanMessage(content=(
            f"Transaction {txn['transaction_id']}: "
            f"{txn['currency']} {txn['amount']:.2f} at {txn['merchant_name']} "
            f"({txn['merchant_category']}) via {txn['channel']} in {txn['merchant_country']}. "
            f"Initial flags: {initial_flags or 'none'}. Routing to Risk Scorer."
        )),
    ]

    logger.info("Supervisor: initial escalation=%s, pre-score=%.1f", escalation, prelim_score)

    # ── SENSOR: Structured handoff event ─────────────────────────────────
    emit_agent_event(
        event="supervisor_handoff",
        agent="supervisor",
        transaction_id=txn["transaction_id"],
        severity="INFO",
        card_id=txn["card_id"],
        amount=txn["amount"],
        currency=txn["currency"],
        channel=txn["channel"],
        merchant_country=txn["merchant_country"],
        transaction_type=txn["transaction_type"],
        initial_flags=initial_flags,
        prelim_score=prelim_score,
        initial_escalation=escalation,
        injection_attempted=injection_found,
    )
    record_handoff(
        from_agent="supervisor",
        to_agent="risk_scorer",
        transaction_id=txn["transaction_id"],
        risk_score=prelim_score,
        escalation=escalation,
        reason="always_routes_to_risk_scorer",
    )
    emit_metric("prelim_risk_score", prelim_score, labels={"agent": "supervisor"})

    return {
        "messages": messages,
        "risk_score": prelim_score,
        "escalation_level": escalation,
        "anomaly_flags": initial_flags,
        "risk_factors": [],
    }
