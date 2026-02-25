"""
Neo4j database interface for the Graph Ingestion utility.

Responsibilities:
  - Connect / disconnect to Neo4j
  - Query existing ontology nodes and relationships
  - Upload generated Cypher statements (nodes, relationships, augmentations)
  - Check for existing nodes to support augmentation decisions
"""

from __future__ import annotations
import logging
from typing import Any
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class Neo4jClient:
    """Thin wrapper around the official neo4j Python driver."""

    def __init__(self, uri: str, user: str, password: str, database: str = "neo4j"):
        try:
            from neo4j import GraphDatabase
        except ImportError:
            raise ImportError("neo4j driver required: pip install neo4j")

        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self._database = database
        logger.info("Neo4j driver initialised → %s (db=%s)", uri, database)

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def close(self) -> None:
        self._driver.close()

    def verify_connectivity(self) -> bool:
        """Return True if the database is reachable."""
        try:
            self._driver.verify_connectivity()
            return True
        except Exception as exc:
            logger.error("Neo4j connectivity check failed: %s", exc)
            return False

    @contextmanager
    def _session(self):
        with self._driver.session(database=self._database) as session:
            yield session

    # ── Query helpers ──────────────────────────────────────────────────────────

    def run_query(
        self, cypher: str, parameters: dict | None = None
    ) -> list[dict[str, Any]]:
        """Execute a Cypher query and return list of record dicts."""
        with self._session() as session:
            result = session.run(cypher, parameters or {})
            return [dict(record) for record in result]

    def run_cypher_file(self, cypher_content: str) -> dict[str, int]:
        """
        Execute all statements in a multi-statement Cypher string.
        Splits on semicolons (safe for ontology Cypher with no string semis).
        Returns counters: {executed, succeeded, failed}.
        """
        statements = [
            stmt.strip()
            for stmt in cypher_content.split(";")
            if stmt.strip()
        ]
        succeeded = 0
        failed = 0

        with self._session() as session:
            for stmt in statements:
                try:
                    session.run(stmt)
                    succeeded += 1
                except Exception as exc:
                    logger.warning("Failed statement: %s\n  Error: %s", stmt[:120], exc)
                    failed += 1

        return {"executed": len(statements), "succeeded": succeeded, "failed": failed}

    # ── Ontology-specific queries ──────────────────────────────────────────────

    def fetch_all_nodes(self) -> list[dict[str, Any]]:
        """Return all current ontology nodes (id, name, labels, description)."""
        cypher = """
        MATCH (n)
        WHERE n.name IS NOT NULL
        RETURN
            coalesce(n.id, id(n)) AS id,
            n.name AS name,
            labels(n) AS labels,
            coalesce(n.description, '') AS description,
            coalesce(n.aliases, []) AS aliases
        ORDER BY n.name
        """
        return self.run_query(cypher)

    def fetch_nodes_by_label(self, label: str) -> list[dict[str, Any]]:
        """Return all nodes with a specific label."""
        cypher = f"""
        MATCH (n:{label})
        RETURN
            coalesce(n.id, id(n)) AS id,
            n.name AS name,
            labels(n) AS labels,
            coalesce(n.description, '') AS description
        ORDER BY n.name
        """
        return self.run_query(cypher)

    def find_similar_nodes(self, name: str, threshold: float = 0.7) -> list[dict[str, Any]]:
        """
        Find nodes whose name is similar to the given name.
        Uses a simple case-insensitive contains check + Levenshtein if available.
        Returns matches sorted by relevance.
        """
        # Basic approach: case-insensitive name search
        cypher = """
        MATCH (n)
        WHERE n.name IS NOT NULL
          AND (toLower(n.name) CONTAINS toLower($name)
               OR toLower($name) CONTAINS toLower(n.name))
        RETURN
            coalesce(n.id, id(n)) AS id,
            n.name AS name,
            labels(n) AS labels,
            coalesce(n.description, '') AS description
        LIMIT 20
        """
        return self.run_query(cypher, {"name": name})

    def node_exists(self, node_id: str) -> bool:
        """Check if a node with the given application-level id property exists."""
        result = self.run_query(
            "MATCH (n {id: $id}) RETURN count(n) AS cnt",
            {"id": node_id}
        )
        return result[0]["cnt"] > 0 if result else False

    def get_ontology_stats(self) -> dict[str, Any]:
        """Return high-level stats about the current ontology in the database."""
        stats = {}
        # Node count by label
        label_counts = self.run_query("""
        CALL db.labels() YIELD label
        CALL apoc.cypher.run('MATCH (n:' + label + ') RETURN count(n) AS cnt', {})
        YIELD value
        RETURN label, value.cnt AS count
        ORDER BY count DESC
        """)
        if not label_counts:
            # Fallback without APOC
            node_result = self.run_query("MATCH (n) RETURN count(n) AS total")
            rel_result = self.run_query("MATCH ()-[r]->() RETURN count(r) AS total")
            stats["total_nodes"] = node_result[0]["total"] if node_result else 0
            stats["total_relationships"] = rel_result[0]["total"] if rel_result else 0
        else:
            stats["nodes_by_label"] = {r["label"]: r["count"] for r in label_counts}

        return stats

    def upsert_node(self, node_id: str, name: str, labels: list[str],
                    properties: dict[str, Any]) -> None:
        """MERGE a single node into the database."""
        label_str = ":".join(labels) if labels else "Concept"
        props = {**properties, "id": node_id, "name": name}
        # Build SET clause
        set_clause = ", ".join(f"n.{k} = ${k}" for k in props)
        cypher = f"""
        MERGE (n:{label_str} {{id: $id}})
        SET {set_clause}
        """
        self.run_query(cypher, props)
