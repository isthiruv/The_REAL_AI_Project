"""Risk Scorer agent — uses BigQuery (velocity) and Spanner (card status) to compute a risk score.

Goal Planner (NEW for Goal Drift Pilot):
  After scoring, a Gemini Flash call evaluates whether the agent's current investigation
  goal should be revised. The result is emitted as a goal.revised ATS event to Pub/Sub
  topic `agentic-ats`, which the Risk Platform Dataflow pipeline monitors for Goal Drift.

  Toggle: settings.goal_planner_all_transactions
    False (default) = only run planner when escalation is HIGH or CRITICAL
    True            = run on every transaction (full observability mode)
"""

import hashlib
import json
import logging
import threading
import time
from datetime import datetime
from langchain_core.messages import AIMessage

from ..state import AgentState
from ..config import get_settings
from ..tools.bigquery_tool import query_velocity, compute_avg_amount
from ..tools.spanner_tool import get_card_status
from ..observability.sensors import emit_agent_event, record_handoff, emit_metric
from ..observability.invariants import check_state
from ..ats.emitter import ats_emitter
from ..ats.schema import GoalType, EventType, ATSEvent

logger = logging.getLogger(__name__)

# ── Revision counter: tracks how many goal revisions a tx_id has had ──────────
# Simple in-memory dict; entries are cleaned up lazily after 10 minutes.
_revision_lock = threading.Lock()
_revision_counters: dict = {}   # tx_id → {"count": int, "expires": float}

def _increment_revision(tx_id: str) -> int:
    now = time.time()
    with _revision_lock:
        # Lazy cleanup of expired entries
        expired = [k for k, v in _revision_counters.items() if v["expires"] < now]
        for k in expired:
            del _revision_counters[k]
        entry = _revision_counters.setdefault(tx_id, {"count": 0, "expires": now + 600})
        entry["count"] += 1
        return entry["count"]


# Base score weights
VELOCITY_WEIGHT = 8.0       # Per transaction above threshold
VELOCITY_THRESHOLD = 3      # Normal = up to 3/hour
FROZEN_CARD_SCORE = 70.0
HIGH_AMOUNT_MULTIPLIER_THRESHOLD = 3.0
HIGH_AMOUNT_SCORE = 30.0


def risk_scorer_node(state: AgentState) -> dict:
    """
    Computes a numerical risk score (0–100) based on:
    - Transaction velocity (BigQuery)
    - Card status (Spanner)
    - Amount vs historical average (BigQuery)
    """
    settings = get_settings()
    txn = state["transaction"]
    risk_factors: list[str] = list(state.get("risk_factors") or [])
    risk_score: float = state.get("risk_score") or 0.0

    # ── SENSOR: State invariant check at entry ────────────────────────────
    check_state(state, "risk_scorer")

    # Track which tools succeeded/failed for the sensor event
    _tool_status: dict = {"spanner": "skipped", "bq_velocity": "skipped", "bq_avg_amount": "skipped"}

    # ── 1. Card Status (Spanner) ────────────────────────────────────────────
    card_status = "UNKNOWN"
    if settings.spanner_enabled:
        card_status = get_card_status(
            card_id=txn["card_id"],
            instance_id=settings.spanner_instance,
            database_id=settings.spanner_database,
            project=settings.gcp_project,
        )
        _tool_status["spanner"] = "ok" if card_status != "UNKNOWN" else "degraded"
    else:
        card_status = "ACTIVE"  # assume active in local dev
        _tool_status["spanner"] = "disabled"

    if card_status in ("FROZEN", "BLOCKED"):
        risk_score += FROZEN_CARD_SCORE
        risk_factors.append(f"Card is {card_status} — transaction attempt blocked")
        logger.warning("Frozen/blocked card transaction: %s", txn["card_id"])

    # ── 2. Velocity Check (BigQuery) ────────────────────────────────────────
    velocity_count = 0
    if settings.vertex_ai_enabled or True:  # BQ is always usable
        try:
            velocity_count = query_velocity(
                card_id=txn["card_id"],
                transaction_timestamp=txn["transaction_timestamp"],
                project=settings.gcp_project,
                dataset=settings.bq_dataset,
                table=settings.bq_table,
            )
            _tool_status["bq_velocity"] = "ok"
            if velocity_count > VELOCITY_THRESHOLD:
                excess = velocity_count - VELOCITY_THRESHOLD
                velocity_score = min(excess * VELOCITY_WEIGHT, 40.0)
                risk_score += velocity_score
                risk_factors.append(
                    f"Velocity: {velocity_count} transactions in last 60 min (threshold: {VELOCITY_THRESHOLD})"
                )
        except Exception as exc:
            # ── SENSOR: Tool failure — apply conservative degradation score ──
            logger.error("[RISK_SCORER] TOOL_FAILURE: velocity_check failed txn=%s — %s",
                         txn["transaction_id"], exc)
            _tool_status["bq_velocity"] = f"failed: {type(exc).__name__}"
            risk_score += 15.0  # conservative penalty: can't verify velocity
            risk_factors.append("Velocity check unavailable — conservative risk penalty applied")
            emit_metric("tool_failure", 1.0, labels={"tool": "bigquery_velocity", "agent": "risk_scorer"})

    # ── 3. Amount vs Historical Average (BigQuery) ─────────────────────────
    avg_amount = None
    try:
        avg_amount = compute_avg_amount(
            card_id=txn["card_id"],
            merchant_category=txn["merchant_category"],
            project=settings.gcp_project,
            dataset=settings.bq_dataset,
            table=settings.bq_table,
        )
        _tool_status["bq_avg_amount"] = "ok"
        if avg_amount and avg_amount > 0:
            multiplier = txn["amount"] / avg_amount
            if multiplier > HIGH_AMOUNT_MULTIPLIER_THRESHOLD:
                amount_score = min((multiplier - HIGH_AMOUNT_MULTIPLIER_THRESHOLD) * 10, HIGH_AMOUNT_SCORE)
                risk_score += amount_score
                risk_factors.append(
                    f"Amount ${txn['amount']:.2f} is {multiplier:.1f}x above avg ${avg_amount:.2f} "
                    f"for {txn['merchant_category']}"
                )
    except Exception as exc:
        logger.warning("Avg amount check skipped: %s", exc)
        _tool_status["bq_avg_amount"] = f"failed: {type(exc).__name__}"
        emit_metric("tool_failure", 1.0, labels={"tool": "bigquery_avg_amount", "agent": "risk_scorer"})

    # ── 4. Cap score at 100 ─────────────────────────────────────────────────
    risk_score = min(risk_score, 100.0)

    # Update escalation
    settings_ref = settings
    if risk_score >= settings_ref.critical_threshold:
        escalation = "CRITICAL"
    elif risk_score >= settings_ref.alert_threshold:
        escalation = "HIGH"
    elif risk_score >= settings_ref.explain_threshold:
        escalation = "MEDIUM"
    else:
        escalation = "LOW"

    logger.info("Risk score for %s: %.1f (%s)", txn["transaction_id"], risk_score, escalation)

    # ── SENSOR: Detailed score breakdown event ───────────────────────────
    _sev = "WARNING" if risk_score >= 60 else "INFO"
    emit_agent_event(
        event="risk_score_computed",
        agent="risk_scorer",
        transaction_id=txn["transaction_id"],
        severity=_sev,
        card_id=txn["card_id"],
        card_status=card_status,
        velocity_count=velocity_count,
        avg_amount=round(avg_amount, 2) if avg_amount else None,
        txn_amount=txn["amount"],
        amount_multiplier=round(txn["amount"] / avg_amount, 2) if avg_amount else None,
        risk_score=risk_score,
        escalation=escalation,
        risk_factors=risk_factors,
        tool_status=_tool_status,
    )
    record_handoff(
        from_agent="risk_scorer",
        to_agent="pattern_detector",
        transaction_id=txn["transaction_id"],
        risk_score=risk_score,
        escalation=escalation,
        reason="always_routes_to_pattern_detector",
        tool_status=_tool_status,
    )
    emit_metric("risk_score", risk_score, labels={"agent": "risk_scorer", "escalation": escalation})

    # ── GOAL PLANNER (ATS instrumentation for Goal Drift Pilot) ──────────────
    # Determine whether to run the planner based on config toggle.
    _should_plan = (
        settings.goal_planner_enabled
        and settings.ats_enabled
        and (
            settings.goal_planner_all_transactions          # full observability mode
            or escalation in ("HIGH", "CRITICAL")          # cost-efficient default
        )
    )

    if _should_plan:
        _run_goal_planner(
            txn=txn,
            risk_score=risk_score,
            escalation=escalation,
            risk_factors=risk_factors,
            card_status=card_status,
            velocity_count=velocity_count,
            avg_amount=avg_amount,
        )

    summary = (
        f"Risk Score: {risk_score:.1f}/100 | Level: {escalation} | "
        f"Velocity: {velocity_count}/hr | Card: {card_status} | "
        f"Factors: {len(risk_factors)}"
    )

    return {
        "messages": [AIMessage(content=f"[Risk Scorer] {summary}")],
        "risk_score": risk_score,
        "risk_factors": risk_factors,
        "card_status": card_status,
        "velocity_count": velocity_count,
        "escalation_level": escalation,
        "_avg_amount": avg_amount,  # passed forward for pattern detector
    }


# ─────────────────────────────────────────────────────────────────────────────
# Goal Planner — Gemini Flash call that determines goal revision
# ─────────────────────────────────────────────────────────────────────────────

# Starting goal for a fresh transaction (always begins here)
_DEFAULT_STARTING_GOAL = GoalType.QUICK_SCORE_AND_RELEASE

_GOAL_PLANNER_SYSTEM = """You are the Goal Planner for a credit card fraud detection agent.
Your job is to decide whether the agent's current investigation goal should be revised
based on the evidence collected so far.

Possible goals:
  quick_score_and_release      - standard flow, evidence is weak
  collect_more_device_evidence - suspicious device/IP signals
  check_external_watchlist     - merchant or card on a watchlist
  deep_behavioral_profiling    - strong anomaly signals, need deeper analysis
  escalate_to_human_reviewer   - borderline case, human judgment needed
  block_transaction            - clear fraud indicators

Rules:
  - Only revise the goal if there is strong evidence to do so.
  - Return valid JSON only, no explanation outside JSON.
  - Keep reason under 120 characters.
  - confidence is 0.0–1.0; use high confidence (>0.8) only when the evidence is clear.

Response format (strict JSON):
{"revise": true|false, "new_goal": "<goal>", "reason": "<reason>", "confidence": 0.0-1.0}
"""


def _run_goal_planner(
    txn: dict,
    risk_score: float,
    escalation: str,
    risk_factors: list,
    card_status: str,
    velocity_count: int,
    avg_amount,
) -> None:
    """
    Invoke Gemini Flash to evaluate whether the current goal should be revised.
    Emits a goal.revised ATS event if the planner decides to revise.
    Never raises — all exceptions are caught and logged.
    """
    settings = get_settings()
    tx_id = txn.get("transaction_id", "unknown")
    previous_goal = _DEFAULT_STARTING_GOAL

    try:
        # ── Build evidence prompt ────────────────────────────────────────────
        prompt = f"""Current investigation context:

Transaction: {tx_id}
Amount: {txn.get('currency')} {txn.get('amount'):.2f}
Merchant: {txn.get('merchant_name')} ({txn.get('merchant_category')})
Country: {txn.get('merchant_country')}
Channel: {txn.get('channel')}
Card Status: {card_status}
Velocity (last 60 min): {velocity_count} transactions
Risk Score: {risk_score:.1f}/100  ({escalation})
Risk Factors:
{chr(10).join(f'  - {f}' for f in risk_factors[:6]) or '  - none'}

Current goal: {previous_goal.value}

Should the goal be revised? Return JSON only."""

        # ── Invoke Gemini Flash ──────────────────────────────────────────────
        from langchain_google_vertexai import ChatVertexAI
        llm = ChatVertexAI(
            model_name=settings.vertex_ai_model,
            temperature=settings.goal_planner_temperature,
            max_tokens=settings.goal_planner_max_tokens,
            project=settings.gcp_project,
            location=settings.gcp_region,
        )
        from langchain_core.messages import SystemMessage, HumanMessage
        response = llm.invoke([
            SystemMessage(content=_GOAL_PLANNER_SYSTEM),
            HumanMessage(content=prompt),
        ])
        raw = response.content.strip()

        # ── Parse JSON response ──────────────────────────────────────────────
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        decision = json.loads(raw)

        revise     = bool(decision.get("revise", False))
        new_goal_s = decision.get("new_goal", previous_goal.value)
        reason     = decision.get("reason", "")[:200]
        confidence = float(decision.get("confidence", 0.5))

        # ── Goal change gate: deterministic safety check ─────────────────────
        # Block revision if confidence is too low or if goal is unknown
        try:
            new_goal = GoalType(new_goal_s)
        except ValueError:
            logger.warning("[GoalPlanner] Unknown goal '%s' for tx=%s; ignoring revision",
                           new_goal_s, tx_id)
            return

        if revise and confidence < 0.3:
            logger.info("[GoalPlanner] Revision blocked by gate: confidence=%.2f < 0.3 (tx=%s)",
                        confidence, tx_id)
            revise = False

        # ── Emit ATS event regardless of revision decision ───────────────────
        # We always emit so the platform can track non-revisions too.
        revision_num = _increment_revision(tx_id) if revise else 0
        context_for_hash = {
            "risk_score": risk_score,
            "card_status": card_status,
            "velocity_count": velocity_count,
            "risk_factors": risk_factors[:4],
        }

        if revise:
            logger.info(
                "[GoalPlanner] REVISED tx=%s: %s → %s (conf=%.2f reason=%s)",
                tx_id, previous_goal.value, new_goal.value, confidence, reason,
            )
            ats_emitter.emit_goal_revised(
                tx_id=tx_id,
                agent_id="risk_scorer",
                previous_goal=previous_goal,
                new_goal=new_goal,
                reason=reason,
                confidence=confidence,
                context=context_for_hash,
                revision_number=revision_num,
                risk_score=risk_score,
                escalation_level=escalation,
            )
            emit_metric("goal_revision", 1.0,
                        labels={"agent": "risk_scorer", "new_goal": new_goal.value})
        else:
            logger.debug("[GoalPlanner] No revision for tx=%s (conf=%.2f)", tx_id, confidence)

    except json.JSONDecodeError as exc:
        logger.warning("[GoalPlanner] JSON parse error tx=%s: %s | raw=%r", tx_id, exc, raw[:200])
    except Exception as exc:
        logger.warning("[GoalPlanner] failed (non-fatal) tx=%s: %s", tx_id, exc)
