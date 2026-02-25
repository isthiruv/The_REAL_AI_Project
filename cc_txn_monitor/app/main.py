"""FastAPI application entry point for the CC Transaction Monitor."""

import logging
import structlog
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .api.routes import router

# ── Structured logging ─────────────────────────────────────────────────────
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
)

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.log_level, logging.INFO))
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("CC Transaction Monitor starting up — project: %s", settings.gcp_project)
    logger.info("Services: BQ=enabled, Spanner=%s, Neo4j=%s, VertexAI=%s, PubSub=%s",
                settings.spanner_enabled, settings.neo4j_enabled,
                settings.vertex_ai_enabled, settings.pubsub_enabled)

    # Warm up the LangGraph (avoid cold-start delay on first request)
    from .agents.graph import monitoring_graph  # noqa: F401
    logger.info("LangGraph pipeline compiled and ready")
    yield
    logger.info("CC Transaction Monitor shutting down")


app = FastAPI(
    title=settings.api_title,
    description=(
        "Multi-agent AI system for real-time credit card transaction monitoring. "
        "Uses LangGraph + Gemini Flash to flag anomalies via predefined patterns in Neo4j."
    ),
    version=settings.api_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ───────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # restrict in prod
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ── Routes ─────────────────────────────────────────────────────────────────
app.include_router(router, prefix="/v1")


@app.get("/", include_in_schema=False)
async def root():
    return {"service": settings.api_title, "version": settings.api_version, "docs": "/docs"}


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": str(exc)})
