"""API routes — /analyze, /analyze/batch, /health, /patterns."""

import asyncio
import logging
from fastapi import APIRouter, HTTPException, BackgroundTasks

from .models import (
    TransactionRequest, AnalysisResponse,
    BatchRequest, BatchResponse,
    HealthResponse,
)
from ..agents.graph import monitoring_graph
from ..config import get_settings
from ..tools.neo4j_tool import get_patterns

logger = logging.getLogger(__name__)
router = APIRouter()


def _run_analysis(txn_req: TransactionRequest) -> AnalysisResponse:
    """Run the LangGraph monitoring pipeline for a single transaction."""
    settings = get_settings()

    initial_state = {
        "transaction": txn_req.model_dump(),
        "messages": [],
        "risk_score": None,
        "risk_factors": None,
        "velocity_count": None,
        "card_status": None,
        "pattern_matches": None,
        "anomaly_flags": None,
        "pattern_risk_delta": None,
        "explanation": None,
        "alert_id": None,
        "alert_published": None,
        "escalation_level": None,
        "processing_complete": None,
        "error": None,
    }

    try:
        final_state = monitoring_graph.invoke(initial_state)
    except Exception as exc:
        logger.error("Pipeline error for %s: %s", txn_req.transaction_id, exc)
        raise HTTPException(status_code=500, detail=f"Pipeline error: {exc}")

    risk_score = final_state.get("risk_score") or 0.0
    return AnalysisResponse(
        transaction_id=txn_req.transaction_id,
        risk_score=round(risk_score, 2),
        escalation_level=final_state.get("escalation_level") or "LOW",
        is_flagged=risk_score >= settings.alert_threshold,
        pattern_matches=final_state.get("pattern_matches") or [],
        anomaly_flags=final_state.get("anomaly_flags") or [],
        risk_factors=final_state.get("risk_factors") or [],
        explanation=final_state.get("explanation"),
        alert_id=final_state.get("alert_id"),
        alert_published=final_state.get("alert_published") or False,
    )


@router.post("/analyze", response_model=AnalysisResponse, summary="Analyze a single transaction")
async def analyze_transaction(request: TransactionRequest):
    """
    Run the full multi-agent monitoring pipeline on a single transaction.
    Returns risk score, matched patterns, flags, and explanation.
    """
    logger.info("POST /analyze — transaction_id=%s", request.transaction_id)
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, _run_analysis, request)
    return result


@router.post("/analyze/batch", response_model=BatchResponse, summary="Analyze multiple transactions")
async def analyze_batch(request: BatchRequest):
    """
    Analyze up to 100 transactions concurrently.
    Returns aggregated results with flagged count.
    """
    logger.info("POST /analyze/batch — %d transactions", len(request.transactions))
    loop = asyncio.get_event_loop()

    tasks = [
        loop.run_in_executor(None, _run_analysis, txn)
        for txn in request.transactions
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    ok_results = []
    for r in results:
        if isinstance(r, Exception):
            logger.error("Batch item failed: %s", r)
        else:
            ok_results.append(r)

    return BatchResponse(
        total=len(ok_results),
        flagged=sum(1 for r in ok_results if r.is_flagged),
        results=ok_results,
    )


@router.get("/health", response_model=HealthResponse, summary="Service health check")
async def health_check():
    """Returns service health and connectivity status of downstream services."""
    settings = get_settings()
    services: dict[str, str] = {}

    # BigQuery
    try:
        from google.cloud import bigquery
        bigquery.Client(project=settings.gcp_project)
        services["bigquery"] = "ok"
    except Exception as e:
        services["bigquery"] = f"error: {e}"

    # Spanner
    try:
        from google.cloud import spanner
        client = spanner.Client(project=settings.gcp_project)
        client.instance(settings.spanner_instance)
        services["spanner"] = "ok" if settings.spanner_enabled else "disabled"
    except Exception as e:
        services["spanner"] = f"error: {e}"

    # Neo4j
    services["neo4j"] = "ok" if settings.neo4j_enabled else "disabled (using built-in patterns)"

    # Vertex AI
    services["vertex_ai"] = "enabled" if settings.vertex_ai_enabled else "disabled (using template)"

    # Pub/Sub
    services["pubsub"] = "enabled" if settings.pubsub_enabled else "disabled"

    return HealthResponse(
        status="healthy",
        version=settings.api_version,
        services=services,
    )


@router.get("/patterns", summary="List anomaly patterns loaded from Neo4j / built-in")
async def list_patterns():
    """List all anomaly patterns currently in use (Neo4j or built-in fallback)."""
    settings = get_settings()
    patterns = get_patterns(
        neo4j_enabled=settings.neo4j_enabled,
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )
    return {
        "source": "neo4j" if settings.neo4j_enabled else "built-in",
        "count": len(patterns),
        "patterns": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "severity": p.severity,
                "risk_score_contribution": p.risk_score_contribution,
                "applies_to_categories": p.applies_to_categories,
            }
            for p in patterns
        ],
    }
