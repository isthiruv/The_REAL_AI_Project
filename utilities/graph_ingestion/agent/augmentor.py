"""
Augmentation Agent
──────────────────
Compares a newly extracted OntologyGraph against existing nodes in Neo4j
and produces an AugmentationPlan.

Decision logic (per new node):
  - MERGE   → name is very similar to an existing node; update properties in-place
  - LINK    → related but distinct; create new node + SIMILAR_TO edge
  - CREATE  → genuinely new concept; insert without linking
  - SKIP    → duplicate; discard
"""

from __future__ import annotations
import logging
import textwrap
from difflib import SequenceMatcher

from schemas import (
    OntologyGraph, OntologyNode, OntologyRelationship,
    NodeMatch, AugmentationPlan,
)
from config import settings

logger = logging.getLogger(__name__)


# ── Similarity helpers ─────────────────────────────────────────────────────────

def _normalise(text: str) -> str:
    return text.lower().strip().replace("-", " ").replace("_", " ")


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalise(a), _normalise(b)).ratio()


def _is_alias_match(new_node: OntologyNode, existing: dict) -> bool:
    """Check if new node's name matches any alias of the existing node."""
    existing_aliases = existing.get("aliases", []) or []
    for alias in existing_aliases:
        if _similarity(new_node.name, alias) > 0.85:
            return True
    return False


# ── LLM-assisted disambiguation ────────────────────────────────────────────────

def _llm_classify_match(
    new_node: OntologyNode,
    existing: dict,
    similarity_score: float,
) -> str:
    """
    Use the LLM to decide MERGE / LINK / CREATE_NEW / SKIP when similarity
    is ambiguous (0.55 – 0.85 range).
    Falls back to rule-based logic if LLM is unavailable.
    """
    if not settings.has_openai():
        # Rule-based fallback
        if similarity_score > 0.80:
            return "MERGE"
        elif similarity_score > 0.65:
            return "LINK"
        else:
            return "CREATE_NEW"

    try:
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import SystemMessage, HumanMessage

        llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=0.0,
            max_tokens=50,
            api_key=settings.openai_api_key,
        )
        prompt = textwrap.dedent(f"""
        Compare two knowledge graph nodes and decide how to handle the new one.

        EXISTING node:
          Name: {existing.get('name', '')}
          Labels: {existing.get('labels', [])}
          Description: {existing.get('description', '')}

        NEW node:
          Name: {new_node.name}
          Labels: {new_node.labels}
          Description: {new_node.description}

        Similarity score: {similarity_score:.2f}

        Choose ONE:
        - MERGE    → same concept; update existing with new properties
        - LINK     → related but distinct; create new node + link to existing
        - CREATE_NEW → genuinely different concept
        - SKIP     → exact duplicate; discard new node

        Respond with ONLY the action word.
        """).strip()

        result = llm.invoke([
            SystemMessage(content="You are a knowledge graph expert."),
            HumanMessage(content=prompt),
        ])
        decision = result.content.strip().upper()
        if decision in ("MERGE", "LINK", "CREATE_NEW", "SKIP"):
            return decision
    except Exception as exc:
        logger.warning("LLM disambiguation failed: %s — falling back to rules", exc)

    # Fallback
    return "MERGE" if similarity_score > 0.80 else "LINK"


# ── Main Augmentation Agent ────────────────────────────────────────────────────

class AugmentationAgent:
    """
    Compares new graph nodes against existing Neo4j nodes and produces
    a structured AugmentationPlan.

    Usage:
        agent = AugmentationAgent(neo4j_client)
        plan  = agent.plan(new_graph)
    """

    # Thresholds
    EXACT_THRESHOLD = 0.92      # → SKIP
    HIGH_THRESHOLD = 0.80       # → MERGE (rule-based)
    AMBIGUOUS_LOW = 0.55        # Below this → CREATE_NEW without LLM call

    def __init__(self, neo4j_client=None) -> None:
        self._db = neo4j_client  # May be None in offline mode

    def plan(self, new_graph: OntologyGraph) -> AugmentationPlan:
        """
        For each node in new_graph, decide how to integrate it with
        the existing Neo4j ontology.
        """
        logger.info(
            "Augmentation planning for %d nodes …", len(new_graph.nodes)
        )

        existing_nodes = self._fetch_existing()
        logger.info("  Found %d existing nodes in DB", len(existing_nodes))

        truly_new: list[OntologyNode] = []
        matched: list[NodeMatch] = []

        for new_node in new_graph.nodes:
            best_match, best_score = self._find_best_match(new_node, existing_nodes)

            if best_match is None or best_score < self.AMBIGUOUS_LOW:
                truly_new.append(new_node)
                continue

            if best_score >= self.EXACT_THRESHOLD:
                recommendation = "SKIP"
            elif best_score >= self.HIGH_THRESHOLD:
                recommendation = "MERGE"
            else:
                recommendation = _llm_classify_match(new_node, best_match, best_score)

            matched.append(NodeMatch(
                new_node=new_node,
                existing_node_id=str(best_match.get("id", "")),
                existing_node_name=best_match.get("name", ""),
                existing_labels=best_match.get("labels", []),
                existing_description=best_match.get("description", ""),
                similarity_reason=f"Name similarity: {best_score:.2f}",
                recommendation=recommendation,
            ))

        logger.info(
            "  Plan: %d new | %d matched (%s merges, %s links, %s skips)",
            len(truly_new),
            len(matched),
            sum(1 for m in matched if m.recommendation == "MERGE"),
            sum(1 for m in matched if m.recommendation == "LINK"),
            sum(1 for m in matched if m.recommendation == "SKIP"),
        )

        return AugmentationPlan(
            truly_new_nodes=truly_new,
            matched_nodes=matched,
            new_relationships=new_graph.relationships,
            source_graph=new_graph,
        )

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _fetch_existing(self) -> list[dict]:
        """Fetch all existing nodes from Neo4j, or return empty list if offline."""
        if self._db is None:
            return []
        try:
            return self._db.fetch_all_nodes()
        except Exception as exc:
            logger.warning("Could not fetch existing nodes: %s", exc)
            return []

    def _find_best_match(
        self, new_node: OntologyNode, existing_nodes: list[dict]
    ) -> tuple[dict | None, float]:
        """Return (best_existing_dict, similarity_score) for the new node."""
        best_match = None
        best_score = 0.0

        for existing in existing_nodes:
            name_score = _similarity(new_node.name, existing.get("name", ""))
            alias_boost = 0.15 if _is_alias_match(new_node, existing) else 0.0
            score = min(1.0, name_score + alias_boost)

            if score > best_score:
                best_score = score
                best_match = existing

        return best_match, best_score
