"""Explainer agent — uses Gemini Flash to generate a human-readable explanation of the risk assessment."""

import logging
import time
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage

from ..state import AgentState
from ..config import get_settings
from ..observability.sensors import emit_agent_event, emit_metric
from ..observability.invariants import check_state
from ..observability.llm_audit import (
    scan_for_injection, sanitise_field, check_hallucination, audit_llm_call
)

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

    # ── SENSOR: State invariant check at entry ────────────────────────────
    check_state(state, "explainer",
                alert_threshold=settings.alert_threshold,
                explain_threshold=settings.explain_threshold)

    # ── SENSOR: Injection scan before any prompt construction ────────────
    injection_found, injection_fields = scan_for_injection(txn, agent="explainer")
    merchant_name_safe = sanitise_field(
        txn["merchant_name"], "merchant_name", txn["transaction_id"]
    )
    merchant_cat_safe = sanitise_field(
        txn["merchant_category"], "merchant_category", txn["transaction_id"]
    )

    all_signals = list(set(risk_factors + anomaly_flags))

    prompt = f"""Transaction flagged for review:

Transaction ID: {txn['transaction_id']}
Card ID: {txn['card_id']}
Amount: {txn['currency']} {txn['amount']:.2f}
Merchant: {merchant_name_safe} ({merchant_cat_safe})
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
    _latency_ms = 0.0
    _used_llm = False

    if settings.vertex_ai_enabled:
        try:
            llm = _get_llm()
            if llm:
                messages = [
                    SystemMessage(content=EXPLAINER_SYSTEM),
                    HumanMessage(content=prompt),
                ]
                _t0 = time.perf_counter()
                response = llm.invoke(messages)
                _latency_ms = (time.perf_counter() - _t0) * 1000
                explanation = response.content.strip()
                _used_llm = True
                logger.info("Explainer generated LLM explanation for %s (%.0fms)",
                            txn["transaction_id"], _latency_ms)
        except Exception as exc:
            logger.warning("LLM explanation failed, using template: %s", exc)

    # ── SENSOR: Hallucination check ────────────────────────────────────
    _grounding_ok = True
    if explanation and _used_llm:
        _grounding_ok = check_hallucination(explanation, anomaly_flags, risk_factors)
        if not _grounding_ok:
            logger.warning("[EXPLAINER] Hallucination risk — falling back to template for txn=%s",
                           txn["transaction_id"])
            explanation = _build_fallback_explanation(txn, risk_score, escalation, all_signals)
            _used_llm = False   # flag that fallback was used
            emit_metric("hallucination_fallback", 1.0, labels={"agent": "explainer"})

    if not explanation:
        explanation = _build_fallback_explanation(txn, risk_score, escalation, all_signals)
        logger.info("Explainer used template fallback for %s", txn["transaction_id"])

    # ── SENSOR: LLM audit log ───────────────────────────────────────
    audit_llm_call(
        transaction_id=txn["transaction_id"],
        agent="explainer",
        model=settings.vertex_ai_model,
        prompt=prompt,
        response=explanation,
        latency_ms=_latency_ms,
        risk_score=risk_score,
        escalation_level=escalation,
        grounding_ok=_grounding_ok,
        injection_attempted=injection_found,
        project=settings.gcp_project,
    )
    emit_agent_event(
        event="explainer_complete",
        agent="explainer",
        transaction_id=txn["transaction_id"],
        severity="INFO",
        llm_used=_used_llm,
        latency_ms=round(_latency_ms, 1),
        grounding_ok=_grounding_ok,
        injection_attempted=injection_found,
        response_chars=len(explanation),
        escalation=escalation,
        risk_score=risk_score,
    )
    emit_metric("llm_latency_ms", _latency_ms, labels={"agent": "explainer"})
    emit_metric("llm_calls_total", 1.0 if _used_llm else 0.0, labels={"agent": "explainer"})

    return {
        "messages": [AIMessage(content=f"[Explainer] {explanation}")],
        "explanation": explanation,
    }
