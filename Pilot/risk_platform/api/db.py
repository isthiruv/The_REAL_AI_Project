"""api/db.py — Spanner client singleton for the Risk Platform API."""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import Optional

logger = logging.getLogger(__name__)

_PROJECT  = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_INSTANCE = os.environ.get("SPANNER_INSTANCE", "cc-monitor-instance")
_DATABASE = os.environ.get("SPANNER_DATABASE", "risk-platform-db")


@lru_cache(maxsize=1)
def get_db():
    """Return a Spanner Database object (cached singleton)."""
    try:
        from google.cloud import spanner
        client = spanner.Client(project=_PROJECT)
        instance = client.instance(_INSTANCE)
        db = instance.database(_DATABASE)
        logger.info("Spanner DB ready: %s/%s/%s", _PROJECT, _INSTANCE, _DATABASE)
        return db
    except Exception as exc:
        logger.warning("Spanner unavailable: %s — returning None (mock mode)", exc)
        return None
