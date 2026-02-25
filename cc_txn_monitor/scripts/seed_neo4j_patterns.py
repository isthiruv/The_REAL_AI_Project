"""Seed Neo4j AuraDB with anomaly pattern nodes.

Run this after Neo4j AuraDB is provisioned and credentials are set.

Usage:
    NEO4J_URI=bolt+s://<host>:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=<pw> \
    python3 scripts/seed_neo4j_patterns.py
"""

import os
from neo4j import GraphDatabase

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

ANOMALY_PATTERNS = [
    {
        "id": "VEL001", "name": "High Velocity",
        "description": "More than 5 transactions in 60 minutes on the same card",
        "severity": "HIGH", "risk_score_contribution": 40.0,
        "threshold": 5.0, "time_window_minutes": 60,
        "applies_to_categories": [],
    },
    {
        "id": "AMT001", "name": "Unusually High Amount",
        "description": "Transaction amount exceeds 5x the card average for the merchant category",
        "severity": "MEDIUM", "risk_score_contribution": 30.0,
        "threshold": 5.0, "time_window_minutes": None,
        "applies_to_categories": [],
    },
    {
        "id": "GEO001", "name": "Foreign Country Transaction",
        "description": "Transaction in a country different from the card home country",
        "severity": "HIGH", "risk_score_contribution": 35.0,
        "threshold": None, "time_window_minutes": None,
        "applies_to_categories": [],
    },
    {
        "id": "MCH001", "name": "High-Risk Merchant Category",
        "description": "Transaction at a high-risk merchant category",
        "severity": "MEDIUM", "risk_score_contribution": 25.0,
        "threshold": None, "time_window_minutes": None,
        "applies_to_categories": ["GAMBLING", "CRYPTOCURRENCY", "WIRE_TRANSFER", "MONEY_SERVICES", "ONLINE_GAMING"],
    },
    {
        "id": "RND001", "name": "Round Amount Carding",
        "description": "Exact round-number transaction amount — potential carding test",
        "severity": "MEDIUM", "risk_score_contribution": 20.0,
        "threshold": 100.0, "time_window_minutes": None,
        "applies_to_categories": [],
    },
    {
        "id": "ATM001", "name": "High-Value ATM Withdrawal",
        "description": "ATM withdrawal exceeding $500",
        "severity": "MEDIUM", "risk_score_contribution": 25.0,
        "threshold": 500.0, "time_window_minutes": None,
        "applies_to_categories": ["ATM"],
    },
    {
        "id": "NIGHT001", "name": "Unusual Hour Transaction",
        "description": "Transaction between 01:00 and 05:00 local time",
        "severity": "LOW", "risk_score_contribution": 15.0,
        "threshold": None, "time_window_minutes": None,
        "applies_to_categories": [],
    },
    {
        "id": "FRZ001", "name": "Transaction on Frozen Card",
        "description": "Transaction attempted on a frozen or blocked card",
        "severity": "CRITICAL", "risk_score_contribution": 70.0,
        "threshold": None, "time_window_minutes": None,
        "applies_to_categories": [],
    },
    {
        "id": "ONLINE001", "name": "High-Value Online Transaction",
        "description": "Online transaction exceeding $1000",
        "severity": "HIGH", "risk_score_contribution": 35.0,
        "threshold": 1000.0, "time_window_minutes": None,
        "applies_to_categories": ["ONLINE", "E-COMMERCE"],
    },
    {
        "id": "MULTI_CTY001", "name": "Multi-Country Transaction Sequence",
        "description": "Transactions in 2+ different countries within 4 hours (impossible travel)",
        "severity": "CRITICAL", "risk_score_contribution": 65.0,
        "threshold": None, "time_window_minutes": 240,
        "applies_to_categories": [],
    },
]

# Relationships between patterns for richer graph traversal
PATTERN_RELATIONSHIPS = [
    ("VEL001", "OFTEN_CO_OCCURS_WITH", "RND001"),
    ("GEO001", "OFTEN_CO_OCCURS_WITH", "MULTI_CTY001"),
    ("MCH001", "OFTEN_CO_OCCURS_WITH", "AMT001"),
    ("FRZ001", "ESCALATES_TO", "MULTI_CTY001"),
    ("VEL001", "ESCALATES_TO", "FRZ001"),
]


def seed(driver):
    with driver.session() as session:
        # Clear existing patterns
        session.run("MATCH (p:AnomalyPattern) DETACH DELETE p")
        print("Cleared existing AnomalyPattern nodes")

        # Create pattern nodes
        for pattern in ANOMALY_PATTERNS:
            session.run(
                """
                CREATE (p:AnomalyPattern {
                    id: $id, name: $name, description: $description,
                    severity: $severity, risk_score_contribution: $risk_score_contribution,
                    threshold: $threshold, time_window_minutes: $time_window_minutes,
                    applies_to_categories: $applies_to_categories
                })
                """,
                **pattern,
            )
            print(f"  ✓ Created pattern: {pattern['id']} — {pattern['name']}")

        # Create relationships
        for src, rel, dst in PATTERN_RELATIONSHIPS:
            session.run(
                f"MATCH (a:AnomalyPattern {{id: $src}}), (b:AnomalyPattern {{id: $dst}}) "
                f"CREATE (a)-[:{rel}]->(b)",
                src=src, dst=dst,
            )
            print(f"  ✓ Relationship: {src} -{rel}-> {dst}")

        count = session.run("MATCH (p:AnomalyPattern) RETURN count(p) AS cnt").single()["cnt"]
        print(f"\n✓ Neo4j seeded with {count} AnomalyPattern nodes")


if __name__ == "__main__":
    print(f"Connecting to Neo4j at {NEO4J_URI}...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    driver.verify_connectivity()
    seed(driver)
    driver.close()
    print("Done!")
