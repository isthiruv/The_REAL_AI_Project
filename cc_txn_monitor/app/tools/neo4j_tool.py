"""Neo4j tool — query anomaly patterns stored in the graph DB.

Falls back to built-in pattern definitions when Neo4j is unavailable.
Each AnomalyPattern node in Neo4j has the schema:
  (p:AnomalyPattern {
      id, name, description, severity,
      risk_score_contribution,
      applies_to_categories: list[str]  (optional),
      threshold: float                  (optional),
      time_window_minutes: int          (optional)
  })
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AnomalyPattern:
    id: str
    name: str
    description: str
    severity: str                       # LOW | MEDIUM | HIGH | CRITICAL
    risk_score_contribution: float      # Points added to risk score on match
    applies_to_categories: list[str] = field(default_factory=list)
    threshold: Optional[float] = None
    time_window_minutes: Optional[int] = None


# ── Built-in fallback patterns (used when Neo4j is unavailable) ──────────────
BUILTIN_PATTERNS: list[AnomalyPattern] = [
    AnomalyPattern(
        id="VEL001",
        name="High Velocity",
        description="More than 5 transactions in 60 minutes on the same card",
        severity="HIGH",
        risk_score_contribution=40.0,
        threshold=5,
        time_window_minutes=60,
    ),
    AnomalyPattern(
        id="AMT001",
        name="Unusually High Amount",
        description="Transaction amount exceeds 5x the card's average for this merchant category",
        severity="MEDIUM",
        risk_score_contribution=30.0,
        threshold=5.0,
    ),
    AnomalyPattern(
        id="GEO001",
        name="Foreign Country Transaction",
        description="Transaction originates from a country different from the card's home country",
        severity="HIGH",
        risk_score_contribution=35.0,
    ),
    AnomalyPattern(
        id="MCH001",
        name="High-Risk Merchant Category",
        description="Transaction at a high-risk merchant category",
        severity="MEDIUM",
        risk_score_contribution=25.0,
        applies_to_categories=["GAMBLING", "CRYPTOCURRENCY", "WIRE_TRANSFER", "MONEY_SERVICES", "ONLINE_GAMING"],
    ),
    AnomalyPattern(
        id="RND001",
        name="Round Amount Carding",
        description="Transaction amount is a suspiciously round number (potential carding test)",
        severity="MEDIUM",
        risk_score_contribution=20.0,
    ),
    AnomalyPattern(
        id="ATM001",
        name="High-Value ATM Withdrawal",
        description="ATM withdrawal exceeding $500",
        severity="MEDIUM",
        risk_score_contribution=25.0,
        applies_to_categories=["ATM"],
        threshold=500.0,
    ),
    AnomalyPattern(
        id="NIGHT001",
        name="Unusual Hour Transaction",
        description="Transaction between 01:00 and 05:00 local time",
        severity="LOW",
        risk_score_contribution=15.0,
    ),
    AnomalyPattern(
        id="FRZ001",
        name="Transaction on Frozen Card",
        description="Attempted transaction on a card that is frozen or blocked",
        severity="CRITICAL",
        risk_score_contribution=70.0,
    ),
    AnomalyPattern(
        id="ONLINE001",
        name="High-Value Online Transaction",
        description="Online transaction exceeding $1000 with no prior online history",
        severity="HIGH",
        risk_score_contribution=35.0,
        applies_to_categories=["ONLINE"],
        threshold=1000.0,
    ),
]


def get_neo4j_driver(uri: str, user: str, password: str):
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri, auth=(user, password))


def fetch_all_patterns_from_neo4j(uri: str, user: str, password: str) -> list[AnomalyPattern]:
    """Load all AnomalyPattern nodes from Neo4j."""
    try:
        driver = get_neo4j_driver(uri, user, password)
        with driver.session() as session:
            result = session.run(
                """
                MATCH (p:AnomalyPattern)
                RETURN p.id AS id, p.name AS name, p.description AS description,
                       p.severity AS severity, p.risk_score_contribution AS contribution,
                       p.applies_to_categories AS categories,
                       p.threshold AS threshold,
                       p.time_window_minutes AS time_window
                """
            )
            patterns = []
            for record in result:
                patterns.append(AnomalyPattern(
                    id=record["id"],
                    name=record["name"],
                    description=record["description"],
                    severity=record["severity"],
                    risk_score_contribution=float(record["contribution"]),
                    applies_to_categories=record["categories"] or [],
                    threshold=record["threshold"],
                    time_window_minutes=record["time_window"],
                ))
        driver.close()
        logger.info("Loaded %d anomaly patterns from Neo4j", len(patterns))
        return patterns
    except Exception as exc:
        logger.warning("Neo4j unavailable (%s), using built-in patterns", exc)
        return BUILTIN_PATTERNS


def get_patterns(neo4j_enabled: bool, uri: str, user: str, password: str) -> list[AnomalyPattern]:
    """Return patterns from Neo4j if enabled, otherwise built-in fallback."""
    if neo4j_enabled:
        return fetch_all_patterns_from_neo4j(uri, user, password)
    return BUILTIN_PATTERNS


def match_patterns(
    patterns: list[AnomalyPattern],
    merchant_category: str,
    amount: float,
    channel: str,
    card_status: str,
    velocity_count: int,
    transaction_hour: int,
    avg_amount: Optional[float],
    merchant_country: str,
    home_country: str = "US",
) -> tuple[list[str], list[str], float]:
    """
    Evaluate all patterns against the transaction context.
    Returns: (matched_pattern_ids, anomaly_flags, total_risk_delta)
    """
    matched_ids: list[str] = []
    flags: list[str] = []
    total_delta: float = 0.0

    for p in patterns:
        matched = False

        if p.id == "VEL001" and velocity_count >= (p.threshold or 5):
            matched = True
            flags.append(f"High velocity: {velocity_count} transactions in last 60 min")

        elif p.id == "AMT001" and avg_amount and amount > (p.threshold or 5.0) * avg_amount:
            matched = True
            flags.append(f"Amount ${amount:.2f} is {amount/avg_amount:.1f}x above average ${avg_amount:.2f}")

        elif p.id == "GEO001" and merchant_country and merchant_country.upper() != home_country.upper():
            matched = True
            flags.append(f"Foreign transaction in {merchant_country} (home: {home_country})")

        elif p.id == "MCH001" and merchant_category.upper() in [c.upper() for c in p.applies_to_categories]:
            matched = True
            flags.append(f"High-risk merchant category: {merchant_category}")

        elif p.id == "RND001" and amount % 1 == 0 and amount % 10 == 0 and amount >= 100:
            matched = True
            flags.append(f"Suspicious round amount: ${amount:.0f}")

        elif p.id == "ATM001" and channel.upper() == "ATM" and amount > (p.threshold or 500):
            matched = True
            flags.append(f"High-value ATM withdrawal: ${amount:.2f}")

        elif p.id == "NIGHT001" and 1 <= transaction_hour <= 5:
            matched = True
            flags.append(f"Unusual hour transaction at {transaction_hour:02d}:00")

        elif p.id == "FRZ001" and card_status in ("FROZEN", "BLOCKED"):
            matched = True
            flags.append(f"Transaction attempted on {card_status} card")

        elif p.id == "ONLINE001" and channel.upper() in ("ONLINE", "E-COMMERCE") and amount > (p.threshold or 1000):
            matched = True
            flags.append(f"High-value online transaction: ${amount:.2f}")

        if matched:
            matched_ids.append(p.id)
            total_delta += p.risk_score_contribution

    return matched_ids, flags, total_delta
