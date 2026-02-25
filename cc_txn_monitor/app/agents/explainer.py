"""Explainer agent — uses Gemini Flash to generate a human-readable explanation of the risk assessment."""

import logging
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage

from ..state import AgentState
from ..config import get_settings

logger = logging.getLogger(__name__)

EXPLAINER_SYSTEM = """You are a fraud analyst AI at a credit card company. 
Your job is to produce a clear, concise explanation of why a transaction has been flagged as suspicious.

Rules:
- Be specific about which signals triggered the alert
- Use plain language that a customer service agent can understand
- Keep it under 4 sentences
- State the escalation level and recommended action
- Do NOT use jargon or technical field names"""


def _get_llm():
    """Return Gemini Flash via Vertex AI, or None if unavailable."""
    try:
        from langchain_google_vertexai import ChatVertexAI
        settings = get_settings()
        return ChatVertexAI(
            model=settings.vertex_ai_model,
            project=settings.gcp_project,
            location=settings.gcp_region,
            temperature=0.2,
            max_tokens=256,
        )
    except Exception as exc:
        logger.warning("Vertex AI LLM unavailable: %s", exc)
        return None


def _build_fallback_explanation(txn: dict, risk_score: float, escalation: str, flags: list[str]) -> str:
    """Simple template-based explanation when LLM is unavailable."""
    flags_text = "; ".join(flags[:3]) if flags else "multiple risk signals"
    return (
        f"Transaction {txn['transaction_id']} on card {txn['card_id']} "
        f"({txn['currency']} {txn['amount']:.2f} at {txn['merchant_name']}) "
        f"has been flagged with risk score {risk_score:.0f}/100 ({escalation}). "
        f"Key concerns: {flags_text}. "
        f"Recommended action: {'Immediately freeze card and contact cardholder' if escalation == 'CRITICAL' else 'Review and monitor'}"
    )


def explainer_node(state: AgentState) -> dict:
    """
    Uses Gemini Flash to generate a human-readable explanation.
    Falls back to a template if Vertex AI is unavailable.
    """
    settings = get_settings()
    txn = state["transaction"]
    risk_score = state.get("risk_score") or 0.0
    escalation = state.get("escalation_level") or "MEDIUM"
    risk_factors = state.get("risk_factors") or []
    anomaly_flags = state.get("anomaly_flags") or []
    pattern_matches = state.get("pattern_matches") or []
    card_status = state.get("card_status") or "UNKNOWN"
    velocity = state.get("velocity_count") or 0

    all_signals = list(set(risk_factors + anomaly_flags))

    prompt = f"""Transaction flagged for review:

Transaction ID: {txn['transaction_id']}
Card ID: {txn['card_id']}
Amount: {txn['currency']} {txn['amount']:.2f}
Merchant: {txn['merchant_name']} ({txn['merchant_category']})
Channel: {txn['channel']}
Country: {txn['merchant_country']}
Card Status: {card_status}
Velocity (last 60 min): {velocity} transactions
Risk Score: {risk_score:.1f}/100
Escalation Level: {escalation}
Anomaly Patterns Matched: {', '.join(pattern_matches) or 'none'}
Risk Signals:
{chr(10).join(f'  - {s}' for s in all_signals[:6]) if all_signals else '  - General risk indicators'}

Write a brief explanation for a fraud analyst."""

    explanation = None

    if settings.vertex_ai_enabled:
        try:
            llm = _get_llm()
            if llm:
                messages = [
                    SystemMessage(content=EXPLAINER_SYSTEM),
                    HumanMessage(content=prompt),
                ]
                response = llm.invoke(messages)
                explanation = response.content.strip()
                logger.info("Explainer generated LLM explanation for %s", txn["transaction_id"])
        except Exception as exc:
            logger.warning("LLM explanation failed, using template: %s", exc)

    if not explanation:
        explanation = _build_fallback_explanation(txn, risk_score, escalation, all_signals)
        logger.info("Explainer used template fallback for %s", txn["transaction_id"])

    return {
        "messages": [AIMessage(content=f"[Explainer] {explanation}")],
        "explanation": explanation,
    }
