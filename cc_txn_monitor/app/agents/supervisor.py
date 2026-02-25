"""Supervisor agent — entry point that validates the transaction and sets initial context."""

import logging
from langchain_core.messages import SystemMessage, HumanMessage
from ..state import AgentState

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
    return {
        "messages": messages,
        "risk_score": prelim_score,
        "escalation_level": escalation,
        "anomaly_flags": initial_flags,
        "risk_factors": [],
    }
