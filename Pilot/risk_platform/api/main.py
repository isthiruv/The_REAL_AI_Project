"""
api/main.py — Risk Platform FastAPI application.
Exposes incidents, containment, and report endpoints.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import routes.incidents as incidents
import routes.containment as containment
import routes.reports as reports

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_PROJECT = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Risk Platform API starting (project=%s)", _PROJECT)
    yield
    logger.info("Risk Platform API shutting down")


app = FastAPI(
    title="Agentic AI Risk Platform API",
    description=(
        "Runtime Goal Drift monitoring for the CC Transaction Monitor agentic pipeline. "
        "Exposes incident data, containment controls, and audit reports."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in prod with specific portal origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(incidents.router,   prefix="/api/incidents",   tags=["Incidents"])
app.include_router(containment.router, prefix="/api/containment", tags=["Containment"])
app.include_router(reports.router,     prefix="/api/reports",     tags=["Reports"])


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "risk-platform-api"}


@app.get("/healthz", tags=["Health"])
def healthz():
    """Alias for /health — kept for backward compatibility."""
    return {"status": "ok", "service": "risk-platform-api"}
