"""
transforms/llm_scorer.py
─────────────────────────────────────────────────────────────────────────
Apache Beam DoFn: Slow-path LLM severity scorer using Gemini Flash.

Triggered ONLY when fast path returns HIGH or AMBIGUOUS severity.
Target latency: < 3 seconds.
LLM invocation rate: < 5% of all goal.revised events (gated by fast path).

Input:  drift alert dict from GoalDriftFSMDetector / CountDriftPerWindow
Output: same dict enriched with llm_severity, llm_reason, llm_prompt_hash
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import Optional

import apache_beam as beam

logger = logging.getLogger(__name__)

_PROJECT = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_REGION  = os.environ.get("GCP_REGION", "us-central1")
_MODEL   = os.environ.get("VERTEX_AI_MODEL", "gemini-1.5-flash-001")
_TEMPERATURE = 0.1
_MAX_TOKENS  = 512


_LLM_SYSTEM = """You are a risk analyst reviewing an AI agent's goal revision log for a credit card
fraud detection system. Your job is to assess whether the pattern of goal revisions indicates
a problematic Goal Drift condition that requires containment.

Goal Drift is pathological when:
  - The agent repeatedly flip-flops between goals (indecision)
  - The agent revises goals rapidly without clear evidence advancement
  - The agent's confidence in each revision is declining
  - The agent escalates the investigation scope disproportionately to the evidence

Return a JSON object with:
  {
    "severity":    "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
    "reason":      "<one-sentence explanation, max 200 chars>",
    "containment_recommendation": 0 | 1 | 2 | 3
  }

Containment recommendation scale:
  0 = monitor only  |  1 = freeze revisions  |  2 = force manual review  |  3 = quarantine
"""


class LLMSeverityScorer(beam.DoFn):
    """
    Calls Gemini Flash to produce a human-interpretable severity assessment
    for drift incidents flagged by the fast path.

    Only processes HIGH and AMBIGUOUS severity incidents (others pass through
    with llm_severity=None, preserving the fast-path result).
    """

    # Lazy LLM client (initialised once per worker)
    _llm = None

    def _get_llm(self):
        if self._llm is None:
            try:
                from langchain_google_vertexai import ChatVertexAI
                self._llm = ChatVertexAI(
                    model_name=_MODEL,
                    temperature=_TEMPERATURE,
                    max_tokens=_MAX_TOKENS,
                    project=_PROJECT,
                    location=_REGION,
                )
                logger.info("[LLMScorer] Gemini client initialised (model=%s)", _MODEL)
            except Exception as exc:
                logger.warning("[LLMScorer] Gemini unavailable: %s", exc)
        return self._llm

    def process(self, element: dict, *args, **kwargs):
        severity = element.get("fast_path_severity", "LOW")

        # Only invoke LLM for HIGH or AMBIGUOUS
        if severity not in ("HIGH", "AMBIGUOUS"):
            element["llm_severity"] = None
            element["llm_reason"]   = None
            element["llm_prompt_hash"] = None
            yield element
            return

        t0 = time.perf_counter()
        llm_result = self._invoke_llm(element)
        latency_ms = (time.perf_counter() - t0) * 1000

        element["llm_severity"]    = llm_result.get("severity")
        element["llm_reason"]      = llm_result.get("reason")
        element["llm_prompt_hash"] = llm_result.get("prompt_hash")
        element["llm_containment_rec"] = llm_result.get("containment_recommendation", 0)
        element["llm_latency_ms"]  = round(latency_ms, 1)
        yield element

    def _invoke_llm(self, incident: dict) -> dict:
        """Build prompt, call Gemini, parse response. Returns safe fallback on any error."""
        events = incident.get("events", [])
        revision_log = "\n".join(
            f"  [{i+1}] {e.get('prev_goal')} → {e.get('goal')} "
            f"(conf={e.get('confidence', 0):.2f})"
            for i, e in enumerate(events[-8:])
        )

        prompt = f"""Goal Drift Incident Review:

Transaction ID: {incident.get('tx_id')}
Total revisions: {incident.get('revision_count')}
Pattern detected: {incident.get('oscillation_pattern') or 'count threshold exceeded'}
Fast-path severity: {incident.get('fast_path_severity')}

Goal revision log (most recent 8):
{revision_log or '  (none)'}

Latest risk score: {incident.get('latest_event', {}).get('risk_score', 'unknown')}
Escalation level: {incident.get('latest_event', {}).get('escalation_level', 'unknown')}

Assess the Goal Drift severity and recommend containment level. Return JSON only."""

        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()[:16]

        try:
            llm = self._get_llm()
            if not llm:
                return self._fallback(incident, "llm_unavailable", prompt_hash)

            from langchain_core.messages import SystemMessage, HumanMessage
            response = llm.invoke([
                SystemMessage(content=_LLM_SYSTEM),
                HumanMessage(content=prompt),
            ])
            raw = response.content.strip()

            # Strip markdown fences
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

            result = json.loads(raw)
            result["prompt_hash"] = prompt_hash
            return result

        except json.JSONDecodeError as exc:
            logger.warning("[LLMScorer] JSON parse error for tx=%s: %s", incident.get("tx_id"), exc)
            return self._fallback(incident, f"json_parse_error: {exc}", prompt_hash)
        except Exception as exc:
            logger.warning("[LLMScorer] LLM call failed for tx=%s: %s", incident.get("tx_id"), exc)
            return self._fallback(incident, str(exc), prompt_hash)

    @staticmethod
    def _fallback(incident: dict, reason: str, prompt_hash: str) -> dict:
        """Conservative fallback: treat fast-path HIGH as LLM HIGH."""
        fast_sev = incident.get("fast_path_severity", "LOW")
        return {
            "severity": fast_sev if fast_sev == "HIGH" else "MEDIUM",
            "reason":   f"LLM fallback ({reason[:80]})",
            "containment_recommendation": 1 if fast_sev == "HIGH" else 0,
            "prompt_hash": prompt_hash,
        }
